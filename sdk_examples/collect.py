"""Execute paired deterministic agents on pinned, local CPython data.

Selection is independent of the agents' predictions. Only structured metadata,
symbols, line numbers and Unicode code points are exported. No source bodies.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import html
import html.entities
import json
import os
import platform
import re
import secrets
import sysconfig
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app import db, ingest
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExportResult
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace import StatusCode, Tracer

Row = dict[str, Any]
LIB = Path(sysconfig.get_path("stdlib"))
ENTITY = html.entities.html5
CHECK = "cpython-exact-v1"
SEED = "verdikt-cpython-1"
SELECTION = (
    "CPython sorted SHA256 verdikt-cpython-1, first 36 distinct modules and 36 disjoint "
    "HTML5 alias groups. First six of each pilot. Next 15/5/10 development/calibration/locked. "
    "One task per family, both v1/v2, three tools each. No outcome selection."
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rank(value: str) -> str:
    return sha((SEED + value).encode())


@dataclass(frozen=True)
class Task:
    workflow: str
    family: str
    symbol: str
    target: str

    @property
    def task_id(self) -> str:
        return "lookup-" + rank(self.family + self.symbol)[:16]

    @property
    def instruction(self) -> str:
        if self.workflow == "symbol-search":
            return f"Find the one-based top-level declaration line of {self.symbol} in {self.family}.py."
        return f"Return the Unicode code points of the exact HTML5 entity &{self.symbol} including case distinctions."


def definitions(source: bytes) -> dict[str, int]:
    return {
        node.name: node.lineno
        for node in ast.parse(source).body
        if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.name.startswith("_")
    }


def families() -> tuple[list[Task], list[Task]]:
    modules = []
    chosen: set[str] = set()
    for path in sorted(LIB.glob("*.py"), key=lambda p: rank(p.name)):
        if path.name.startswith("_"):
            continue
        source = path.read_bytes()
        names = sorted(set(definitions(source)) - chosen, key=rank)
        if not names:
            continue
        chosen.add(names[0])
        modules.append(Task("symbol-search", path.stem, names[0], sha(source)))
        if len(modules) == 36:
            break
    # Collapse transitive aliases by decoded value AND casefolded name.
    by_value: dict[str, set[str]] = {}
    by_name: dict[str, set[str]] = {}
    for name, value in ENTITY.items():
        if name.endswith(";"):
            by_value.setdefault(value, set()).add(name)
            by_name.setdefault(name.casefold(), set()).add(name)
    catalogue = []
    visited: set[str] = set()
    target = sha(json.dumps(ENTITY, sort_keys=True).encode())
    for name in sorted((n for n in ENTITY if n.endswith(";")), key=rank):
        if name in visited:
            continue
        pending = [name]
        while pending:
            item = pending.pop()
            if item in visited:
                continue
            visited.add(item)
            pending.extend(by_value[ENTITY[item]] | by_name[item.casefold()])
        catalogue.append(
            Task("entity-catalogue", "entity-" + rank(name)[:16], name, target)
        )
        if len(catalogue) == 36:
            break
    if len(modules) != 36 or len(catalogue) != 36:
        raise RuntimeError("Unexpected CPython inventory")
    return modules, catalogue


def cohort(
    groups: tuple[list[Task], list[Task]], name: str
) -> dict[str, tuple[Task, str]]:
    selected = {}
    for group in groups:
        for i, t in enumerate(group):
            if (i < 6) != (name == "pilot"):
                continue
            selected[t.task_id] = (
                t,
                "development" if i < 21 else "calibration" if i < 26 else "locked",
            )
    return selected


def manifest(
    name: str, tasks: dict[str, tuple[Task, str]], ids: dict[tuple[str, str], str]
) -> Row:
    rows = []
    for key, (task, split) in tasks.items():
        for v in ("v1", "v2"):
            rows.append(
                {
                    "trace_id": ids[(key, v)],
                    "revision": 1,
                    "family": task.family,
                    "task_id": key,
                    "version": v,
                    "target_sha": task.target,
                    "environment": f"CPython-{platform.python_version()}",
                    "check_version": CHECK,
                    "repeat": 0,
                    "dataset_version": "cpython-" + name + "-1",
                    "budget": 3,
                    "must_pass": False,
                    "split": split,
                    "repository": "cpython/" + task.workflow,
                    "agent_revision": v,
                    "model_config_id": "deterministic-" + task.workflow,
                    "capture_profile": "metadata-and-tools",
                    "provenance": "collected",
                }
            )
    return {"selection": SELECTION, "rows": rows}


def freeze(name: str, tasks: dict[str, tuple[Task, str]], folder: Path) -> Row:
    path = folder / f"{name}.json"
    if not path.exists():
        ids = {(key, v): secrets.token_hex(16) for key in tasks for v in ("v1", "v2")}
        doc = manifest(name, tasks, ids)
        with path.open("x") as f:
            json.dump(doc, f, indent=2)
    doc = json.loads(path.read_text())
    ids = {(row["task_id"], row["version"]): row["trace_id"] for row in doc["rows"]}
    if doc != manifest(name, tasks, ids) or len(set(ids.values())) != len(ids):
        raise ValueError("Frozen manifest differs from pinned environment")
    fingerprint = db.digest(doc)
    stamp = path.with_suffix(".sha256")
    if not stamp.exists():
        with stamp.open("x") as f:
            f.write(fingerprint + "\n")
    if stamp.read_text().strip() != fingerprint:
        raise ValueError("Changed manifest")
    return doc


def points(text: str) -> str:
    return " ".join(f"U+{ord(ch):04X}" for ch in text)


def source_for(task: Task) -> bytes:
    src = (LIB / f"{task.family}.py").read_bytes()
    if sha(src) != task.target:
        raise ValueError("Changed target")
    return src


def verify(task: Task, answer: str) -> tuple[str, str]:
    """Independent exact checker. The checker never runs within an agent span."""
    if task.workflow == "symbol-search":
        reference = str(definitions(source_for(task))[task.symbol])
    else:
        reference = " ".join(
            f"U+{ord(ch):04X}" for ch in html.unescape("&" + task.symbol)
        )
    return (
        "pass" if reference == answer else "fail",
        db.digest(
            {
                "target": task.target,
                "input": task.symbol,
                "observed": answer,
                "reference": reference,
            }
        ),
    )


class PinnedId(RandomIdGenerator):
    def __init__(self, key: str) -> None:
        self.key = key

    def generate_trace_id(self) -> int:
        return int(self.key, 16)


def find(task: Task) -> list[Row]:
    if task.workflow == "symbol-search":
        token = re.compile(r"\b" + re.escape(task.symbol) + r"\b")
        declaration = re.compile(
            r"^(?:class|(?:async )?def) " + re.escape(task.symbol) + r"\b"
        )
        return [
            {"value": str(i), "declaration": bool(declaration.match(line))}
            for i, line in enumerate(source_for(task).decode().splitlines(), 1)
            if token.search(line)
        ]
    return [
        {"value": points(value), "name": key}
        for key, value in ENTITY.items()
        if key.casefold() == task.symbol.casefold()
    ]


def select(task: Task, version: str, matches: list[Row]) -> str:
    if version == "v1":
        return str(matches[0]["value"])
    hits = [
        candidate
        for candidate in matches
        if candidate.get("declaration") or candidate.get("name") == task.symbol
    ]
    return str(hits[-1]["value"]) if hits else "unavailable"


def run(tracer: Tracer, task: Task, row: Row) -> str:
    version = row["version"]
    with tracer.start_as_current_span(
        task.workflow,
        attributes={
            "verdikt.task": task.instruction,
            "verdikt.task_id": task.task_id,
            "verdikt.agent_version": version,
            "verdikt.dataset_version": row["dataset_version"],
            "verdikt.check_id": CHECK,
        },
    ) as root:
        last: list[str] = []

        def step(name: str, index: int, args: Row, execute: Callable[[], Any]) -> Any:
            with tracer.start_as_current_span(
                name,
                attributes={
                    "verdikt.stage": ("map", "reason", "deliver")[index],
                    "verdikt.step_index": index,
                    "gen_ai.operation.name": "execute_tool",
                    "gen_ai.tool.name": name,
                    "gen_ai.tool.call.arguments": json.dumps(args, sort_keys=True),
                },
            ) as span:
                if last:
                    span.set_attribute("verdikt.depends_on", last)
                value = execute()
                span.set_attribute(
                    "gen_ai.tool.call.result",
                    json.dumps(value) if isinstance(value, list) else value,
                )
                span.set_status(StatusCode.OK)
                last[:] = [f"{span.get_span_context().span_id:016x}"]
                return value

        hits = step(
            "search" if task.workflow == "symbol-search" else "query",
            0,
            {"query": task.symbol},
            lambda: find(task),
        )
        choice = step(
            "select",
            1,
            {
                "query": task.symbol,
                "strategy": "first" if version == "v1" else "exact",
                "options": hits,
            },
            lambda: select(task, version, hits),
        )
        answer = step("submit", 2, {"value": choice}, lambda: choice)
        root.set_status(StatusCode.OK)
        return str(answer)


def execute(task: Task, row: Row) -> tuple[str, tuple]:
    sink = InMemorySpanExporter()
    provider = TracerProvider(
        resource=Resource(
            {"service.name": task.workflow, "service.version": row["version"]}
        ),
        id_generator=PinnedId(row["trace_id"]),
        shutdown_on_exit=False,
    )
    provider.add_span_processor(SimpleSpanProcessor(sink))
    try:
        answer = run(provider.get_tracer("verdikt.collect"), task, row)
        return answer, sink.get_finished_spans()
    finally:
        provider.shutdown()


def fingerprint(spans: list[Row]) -> str:
    return db.digest({s["span_id"]: s for s in spans})


def collect(
    name: str,
    tasks: dict[str, tuple[Task, str]],
    folder: Path,
    exporter: OTLPSpanExporter,
) -> None:
    from app.receipts import record

    doc = freeze(name, tasks, folder)
    count = 0
    for row in doc["rows"]:
        t = row["trace_id"]
        task = tasks[row["task_id"]][0]
        stamp = folder / f"execution-{t}.sha256"
        with db.engine.connect() as c:
            stored = db.snapshot(c, t, 1)
        if not stored:
            answer, spans = execute(task, row)
            raw = encode_spans(spans).SerializeToString()
            proposed, bad = ingest.decode(raw, ingest.PROTO, True)
            if bad or len(proposed) != 4:
                raise ValueError("Invalid SDK batch")
            stamp.write_text(fingerprint(proposed))
            if exporter.export(spans) != SpanExportResult.SUCCESS:
                raise RuntimeError("OTLP export failed")
            with db.engine.connect() as c:
                stored = db.snapshot(c, t, 1)
            count += 1
        if len(stored) != 4 or fingerprint(stored) != stamp.read_text():
            raise ValueError("Receipt refused for unmatched trace")
        answer = next(s["output"] for s in stored if s["name"] == "submit")
        status, evidence = verify(task, answer)
        record(t, 1, CHECK, status, evidence)
    print(
        name, len(doc["rows"]), "runs,", count, "new exports, manifest", db.digest(doc)
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--pilot", action="store_true")
    modes.add_argument("--study", action="store_true")
    args = parser.parse_args()
    folder = Path(".local")
    folder.mkdir(exist_ok=True, mode=0o700)
    inventory = families()
    exporter = OTLPSpanExporter(
        endpoint="http://127.0.0.1:8010/v1/traces",
        headers={
            "Authorization": "Bearer " + os.environ["INGEST_TOKEN"],
            "X-Verdikt-Capture": "local",
        },
    )
    try:
        for name in (
            ["pilot"] if args.pilot else ["study"] if args.study else ["pilot", "study"]
        ):
            collect(name, cohort(inventory, name), folder, exporter)
    finally:
        exporter.shutdown()


if __name__ == "__main__":
    main()
