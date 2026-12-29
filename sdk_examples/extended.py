"""Collect independent development experiments with offline, revision-bound checks."""

from __future__ import annotations

import ast
import io
import json
import os
import platform
import re
import secrets
import time
import tokenize
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from app import db, ingest, receipts
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from .collect import LIB, PinnedId, Row, fingerprint, sha

COUNT = 165
CHECK = "stdlib-crosscheck-v1"
DATASET = "extended-dev-1"
SEED = "verdikt-extended-1"
MODULE = "package-census"
CALENDAR = "iso-calendar"
PACKAGES = [
    "asyncio",
    "collections",
    "ctypes",
    "curses",
    "dbm",
    "email",
    "encodings",
    "http",
    "idlelib",
    "importlib",
    "json",
    "logging",
    "multiprocessing",
    "sqlite3",
    "tkinter",
    "unittest",
    "urllib",
    "wsgiref",
    "xmlrpc",
]
SELECTION = (
    "Development only. SHA256 verdikt-extended-1 plus module path or year. "
    "First 165 distinct CPython package sources and 165 years in 1800–2199. "
    "One date per year within three days of January 1. Both versions, no outcome filtering."
)


def rank(value: str) -> str:
    return sha((SEED + value).encode())


@dataclass(frozen=True)
class Task:
    workflow: str
    item: str
    target: str

    @property
    def task_id(self) -> str:
        return "extended-" + rank(self.workflow + self.item)[:16]

    @property
    def family(self) -> str:
        return (
            f"module-{self.item}"
            if self.workflow == MODULE
            else "newyear-"
            + str((date.fromisoformat(self.item) + timedelta(days=3)).year)
        )

    @property
    def instruction(self) -> str:
        if self.workflow == MODULE:
            return f"Count direct module-level function declarations in {self.item}, including async functions."
        return f"Convert {self.item} to an ISO week date with weekday, in YYYY-Www-D format."


def tasks() -> dict[str, Task]:
    paths = [
        p
        for pkg in PACKAGES
        for p in (LIB / pkg).glob("*.py")
        if not p.name.startswith("_")
        and not p.is_symlink()
        and not p.parent.is_symlink()
    ]
    inventory = []
    seen = set()
    for path in sorted(paths, key=lambda p: rank(p.relative_to(LIB).as_posix())):
        source = path.read_bytes()
        digest = sha(source)
        if not source.strip() or digest in seen:
            continue
        seen.add(digest)
        inventory.append(Task(MODULE, path.relative_to(LIB).as_posix(), digest))
        if len(inventory) == COUNT:
            break
    for year in sorted(range(1800, 2200), key=lambda y: rank(str(y)))[:COUNT]:
        offset = int(rank("day" + str(year)), 16) % 7 - 3
        item = (date(year, 1, 1) + timedelta(days=offset)).isoformat()
        inventory.append(Task(CALENDAR, item, sha(item.encode())))
    if (
        len({t.task_id for t in inventory}) != 2 * COUNT
        or len({t.family for t in inventory}) != 2 * COUNT
    ):
        raise ValueError("Unexpected CPython inventory")
    return {t.task_id: t for t in inventory}


def freeze(inventory: dict[str, Task], folder: Path) -> Row:
    path = folder / "extended.json"
    previous = json.loads(path.read_bytes()) if path.exists() else None
    ids = (
        {(e["task_id"], e["version"]): e["trace_id"] for e in previous["rows"]}
        if previous
        else {}
    )
    rows = []
    for key, t in inventory.items():
        for version in ("v1", "v2"):
            rows.append(
                {
                    "trace_id": ids.get((key, version)) or secrets.token_hex(16),
                    "revision": 1,
                    "family": t.family,
                    "task_id": key,
                    "version": version,
                    "target_sha": t.target,
                    "environment": f"CPython-{platform.python_version()}",
                    "check_version": CHECK,
                    "repeat": 0,
                    "dataset_version": DATASET,
                    "budget": 3,
                    "must_pass": False,
                    "split": "development",
                    "repository": "cpython/" + t.workflow,
                    "agent_revision": version,
                    "model_config_id": "deterministic-" + t.workflow,
                    "capture_profile": "metadata-and-tools",
                    "provenance": "collected",
                }
            )
    doc = {
        "selection": SELECTION,
        "source_sha256": sha(Path(__file__).read_bytes()),
        "rows": rows,
    }
    stamp = path.with_suffix(".sha256")
    if previous is None and not stamp.exists():
        with path.open("x") as f:
            json.dump(doc, f, indent=2)
        with stamp.open("x") as f:
            f.write(db.digest(doc) + "\n")
    elif (
        doc != previous
        or len(set(ids.values())) != len(rows)
        or not stamp.exists()
        or stamp.read_text().strip() != db.digest(doc)
    ):
        raise ValueError("Extended manifest or implementation changed")
    return doc


def source(t: Task) -> bytes:
    path = (LIB / t.item).resolve()
    if (
        path.parent.parent != LIB.resolve()
        or path.parent.name not in PACKAGES
        or path.suffix != ".py"
    ):
        raise ValueError("Invalid package source")
    data = path.read_bytes()
    if sha(data) != t.target:
        raise ValueError("Changed package source")
    return data


def verify(t: Task, answer: str) -> tuple[str, str]:
    if t.workflow == MODULE:
        depth = count = 0
        for token in tokenize.tokenize(io.BytesIO(source(t)).readline):
            if token.type == tokenize.INDENT:
                depth += 1
            elif token.type == tokenize.DEDENT:
                depth -= 1
            elif depth == 0 and token.type == tokenize.NAME and token.string == "def":
                count += 1
        reference = str(count)
    else:
        y, w, d = date.fromisoformat(t.item).isocalendar()
        reference = f"{y:04}-W{w:02}-{d}"
    return (
        "pass" if reference == answer else "fail",
        db.digest({"target": t.target, "observed": answer, "reference": reference}),
    )


def execute(t: Task, row: Row) -> tuple[str, tuple]:
    sink = InMemorySpanExporter()
    provider = TracerProvider(
        resource=Resource(
            {"service.name": t.workflow, "service.version": row["version"]}
        ),
        id_generator=PinnedId(row["trace_id"]),
        shutdown_on_exit=False,
    )
    provider.add_span_processor(SimpleSpanProcessor(sink))
    tracer = provider.get_tracer("verdikt.extended")
    previous: list[str] = []

    def step(name: str, index: int, args: Row, action: Callable[[], str]) -> str:
        with tracer.start_as_current_span(
            name,
            attributes={
                "verdikt.stage": ("map", "reason", "deliver")[index],
                "verdikt.step_index": index,
                "gen_ai.operation.name": "execute_tool",
                "gen_ai.tool.name": name,
                "gen_ai.tool.call.arguments": json.dumps(args, sort_keys=True),
            },
        ) as s:
            if previous:
                s.set_attribute("verdikt.depends_on", previous)
            output = action()
            s.set_attribute("gen_ai.tool.call.result", output)
            s.set_status(StatusCode.OK)
            previous[:] = [f"{s.get_span_context().span_id:016x}"]
            return output

    try:
        with tracer.start_as_current_span(
            t.workflow,
            attributes={
                "verdikt.task": t.instruction,
                "verdikt.task_id": t.task_id,
                "verdikt.agent_version": row["version"],
                "verdikt.dataset_version": DATASET,
                "verdikt.check_id": CHECK,
            },
        ) as root:
            if t.workflow == MODULE:
                data = source(t)

                def scan() -> str:
                    hits = re.findall(rb"(?m)^([ \t]*)(?:async[ \t]+)?def[ \t]+", data)
                    return json.dumps(
                        {
                            "flush_left": hits.count(b""),
                            "indented": len(hits) - hits.count(b""),
                        }
                    )

                initial = step("scan", 0, {"module": t.item}, scan)

                def count() -> str:
                    if row["version"] == "v1":
                        return str(sum(json.loads(initial).values()))
                    return str(
                        sum(
                            isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                            for node in ast.parse(data).body
                        )
                    )

                choice = step("count", 1, json.loads(initial), count)
            else:
                day = date.fromisoformat(t.item)
                approx = step(
                    "week", 0, {"date": t.item}, lambda: day.strftime("%Y-W%W-%u")
                )

                def convert() -> str:
                    if row["version"] == "v1":
                        return approx
                    thursday = day + timedelta(days=3 - day.weekday())
                    week = (thursday - date(thursday.year, 1, 1)).days // 7 + 1
                    return f"{thursday.year:04}-W{week:02}-{day.weekday() + 1}"

                choice = step(
                    "convert", 1, {"date": t.item, "calendar_week": approx}, convert
                )
            answer = step("submit", 2, {"value": choice}, lambda: choice)
            root.set_status(StatusCode.OK)
        return answer, sink.get_finished_spans()
    finally:
        provider.shutdown()


def collect(folder: Path, exporter: OTLPSpanExporter) -> Row:
    inventory = tasks()
    doc = freeze(inventory, folder)
    count = 0
    for row in doc["rows"]:
        key = row["trace_id"]
        task = inventory[row["task_id"]]
        stamp = folder / f"execution-{key}.sha256"
        with db.engine.connect() as c:
            stored = db.snapshot(c, key, 1)
        if not stored:
            _, spans = execute(task, row)
            proposed, bad = ingest.decode(
                encode_spans(spans).SerializeToString(), ingest.PROTO, True
            )
            if bad or len(proposed) != 4:
                raise ValueError("Invalid SDK batch")
            stamp.write_text(fingerprint(proposed))
            if exporter.export(spans) != SpanExportResult.SUCCESS:
                raise RuntimeError("OTLP export failed")
            with db.engine.connect() as c:
                stored = db.snapshot(c, key, 1)
            count += 1
        if len(stored) != 4 or fingerprint(stored) != stamp.read_text():
            raise ValueError("Unexpected stored execution")
        answer = next(s["output"] for s in stored if s["name"] == "submit")
        status, evidence = verify(task, answer)
        receipts.record(key, 1, CHECK, status, evidence)
    print(len(doc["rows"]), "development runs,", count, "new exports", flush=True)
    return doc


def main() -> None:
    from app import reports

    folder = Path(".local")
    folder.mkdir(exist_ok=True, mode=0o700)
    exporter = OTLPSpanExporter(
        endpoint="http://127.0.0.1:8010/v1/traces",
        headers={
            "Authorization": "Bearer " + os.environ["INGEST_TOKEN"],
            "X-Verdikt-Capture": "local",
        },
    )
    try:
        doc = collect(folder, exporter)
    finally:
        exporter.shutdown()
    ids = [r["trace_id"] for r in doc["rows"]]
    for _ in range(240):
        with db.engine.connect() as c:
            done = db.sql(
                c,
                "SELECT count(*) FROM jobs JOIN runs USING(trace_id,revision) WHERE trace_id=ANY(:ids) AND state='done' AND evaluator_id=:e",
                ids=ids,
                e=db.EID,
            ).scalar()
        if done == len(ids):
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("Extended jobs incomplete")
    reports.register(folder / "extended.json")
    report = reports.get_report(
        reports.generate(reports.Request(manifest="extended"))["id"]
    )
    (folder / "extended-report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True)
    )
    (folder / "extended-report.md").write_text(report["markdown"])
    print(report["markdown"])
    for group in report["drift"]["groups"]:
        print(group["service"], group["runs"], group["windows"])


if __name__ == "__main__":
    main()
