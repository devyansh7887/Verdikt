"""Offline OTLP integration with the pinned Alfred Desktop planning policies."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from app.ingest import PROTO, decode
from app.rules import evaluate
from app.transfer import predict
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.sdk.trace.sampling import ALWAYS_ON
from opentelemetry.trace import StatusCode, set_span_in_context

REVISION = "6226b815737fbdcb54b095785671eba6c0c64145"
SOURCES = {
    "Matching": "ac8e5e28bba59b8d1288e7b09df2d717e66afb499764bb8cdc648018a878ebbf",
    "Pacing": "46eaa793b38f62937f3767774e99339930547b34cc3aac8f4482a25c8b8d17a7",
}
# Independent acceptance examples. Only role and read mode cross into Java.
# The 10:00 IST slot is occupied. Earliest legal proposal is 10:20 IST.
CASES = (
    ("Backend Engineer", "normal", "2026-04-06T04:50:00Z"),
    ("Senior Backend Engineer", "normal", "none"),
    ("Backend Engineer", "omit", "2026-04-06T04:50:00Z"),
)
STAGES = {
    "tags": "acquire",
    "match": "map",
    "reservations": "acquire",
    "schedule": "reason",
    "finish": "deliver",
}


def source(repo: Path, name: str) -> bytes:
    expected = SOURCES[name]
    data = subprocess.check_output(
        [
            "git",
            "--no-replace-objects",
            "-C",
            str(repo),
            "cat-file",
            "blob",
            f"{REVISION}:src/main/java/local/alfred/{name}.java",
        ],
        env={"PATH": os.environ["PATH"], "GIT_NO_LAZY_FETCH": "1"},
        timeout=10,
    )
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unrecognised Alfred source")
    return data


def encode(lines: str, expected: str) -> bytes:
    rows = [line.split("\t") for line in lines.splitlines()]
    names = [row[0] for row in rows]
    if names not in (list(STAGES), ["tags", "match", "finish"]) or any(
        len(row) != 5 for row in rows
    ):
        raise ValueError("Incomplete Java trace")
    if rows[1][2] != ("true" if len(rows) == 5 else "false"):
        raise ValueError("Inconsistent match branch")
    previous_end = 1
    for _, _, _, start, end in rows:
        if not previous_end <= int(start) <= int(end):
            raise ValueError("Invalid Java timing")
        previous_end = int(end)
    provider = TracerProvider(
        resource=Resource(
            {"service.name": "alfred-desktop", "service.version": REVISION}
        ),
        sampler=ALWAYS_ON,
        shutdown_on_exit=False,
    )
    sink = InMemorySpanExporter()
    provider.add_span_processor(SimpleSpanProcessor(sink))
    try:
        tracer = provider.get_tracer("verdikt.alfred")
        root = tracer.start_span(
            "plan",
            context=Context(),
            start_time=int(rows[0][3]),
            attributes={
                "verdikt.task": "Return the earliest eligible slot with 20 minutes between reservations, or none if ineligible.",
                "verdikt.dataset_version": "alfred-synthetic-v1",
                "verdikt.outcome": "pass" if rows[-1][2] == expected else "fail",
            },
        )
        previous = ""
        for name, args, result, start, end in rows:
            span = tracer.start_span(
                name,
                context=set_span_in_context(root),
                start_time=int(start),
                attributes={
                    "gen_ai.tool.name": name,
                    "gen_ai.tool.call.arguments": args,
                    "gen_ai.tool.call.result": result,
                    "verdikt.stage": STAGES[name],
                },
            )
            if previous:
                span.set_attribute("verdikt.depends_on", [previous])
            previous = f"{span.get_span_context().span_id:016x}"
            span.set_status(StatusCode.OK)
            span.end(end_time=int(end))
        root.end(end_time=int(rows[-1][4]))
        return encode_spans(sink.get_finished_spans()).SerializeToString()
    finally:
        provider.shutdown()


def collect(repo: Path, java_home: Path) -> list[bytes]:
    java_bin = java_home.resolve(strict=True) / "bin"
    with TemporaryDirectory() as scratch:
        folder = Path(scratch)

        def run(program: str, *args: str) -> str:
            return subprocess.check_output(
                [str(java_bin / program), *args],
                cwd=folder,
                env={"HOME": scratch, "PATH": "/usr/bin:/bin"},
                timeout=30,
                text=True,
            )

        if not run("javac", "-version").startswith("javac 21."):
            raise RuntimeError("Set JAVA_HOME to a JDK 21 installation")
        for name in SOURCES:
            (folder / (name + ".java")).write_bytes(source(repo, name))
        bridge = Path(__file__).with_name("AlfredBridge.java").resolve()
        run(
            "javac",
            "-proc:none",
            "--release",
            "21",
            "-d",
            ".",
            str(bridge),
            *(name + ".java" for name in SOURCES),
        )
        return [
            encode(
                run("java", "-cp", ".", "local.alfred.AlfredBridge", role, mode),
                expected,
            )
            for role, mode, expected in CASES
        ]


def report(payload: bytes) -> dict:
    spans, rejected = decode(payload, PROTO, capture=True)
    if rejected or not spans:
        raise ValueError("Rejected Alfred OTLP")
    result = evaluate(spans)
    blind = predict(spans)
    steps = {s["span_id"]: s["tool"] for s in spans if s.get("tool")}
    return {
        "spans": len(spans),
        "plan": next(s["output"] for s in spans if s.get("tool") == "finish"),
        "check": next(s["outcome"] for s in spans if not s["parent_id"]),
        "attribution": result["attribution_state"],
        "blind_candidates": {
            method: steps[target] if target is not None else None
            for method, target in blind.items()
        },
    }


if __name__ == "__main__":
    payloads = collect(Path(os.environ["ALFRED_REPO"]), Path(os.environ["JAVA_HOME"]))
    print(json.dumps([report(payload) for payload in payloads], indent=2))
