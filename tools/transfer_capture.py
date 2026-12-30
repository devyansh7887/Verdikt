"""Supplementary paired capture experiment using uncompressed OTLP protobuf."""

import json
from pathlib import Path
from time import perf_counter_ns

from app.diagnose import checked
from app.ingest import PROTO, Request, decode
from app.rules import Span
from app.transfer import FAMILIES, SEED, dependency, predict, visible

from sdk_examples.holdout import cases
from tools.transfer_eval import Row, distribution, grouped, verify_inputs

FIELDS = {
    "tool": "gen_ai.tool.name",
    "input": "gen_ai.tool.call.arguments",
    "output": "gen_ai.tool.call.result",
    "task": "verdikt.task",
    "error_type": "error.type",
    "retry_group": "verdikt.retry_group",
    "attempt": "verdikt.attempt",
    "max_attempts": "verdikt.max_attempts",
}


def encode(spans: list[Span]) -> bytes:
    request = Request()
    group = request.resource_spans.add().scope_spans.add()
    for s in spans:
        wire = group.spans.add(
            trace_id=bytes.fromhex(s["trace_id"]),
            span_id=bytes.fromhex(s["span_id"]),
            parent_span_id=bytes.fromhex(s["parent_id"] or ""),
            start_time_unix_nano=s["start_ns"],
            end_time_unix_nano=s["end_ns"],
            name=s["name"],
            kind=s["kind"],
        )
        wire.status.code = {"ok": 1, "error": 2}[s["status"]]
        for field, key in FIELDS.items():
            if field in s:
                value = wire.attributes.add(key=key).value
                if field in ("attempt", "max_attempts"):
                    value.int_value = s[field]
                else:
                    value.string_value = s[field]
        for sid in s["depends_on"]:
            wire.links.add(trace_id=wire.trace_id, span_id=bytes.fromhex(sid))
    return request.SerializeToString()


def experiment() -> Row:
    batch = list(cases(SEED, FAMILIES))
    result: Row = {"manifest_sha256": verify_inputs(batch)}
    wires = [encode(c.spans) for c in batch]
    result["wire_bytes"] = sum(map(len, wires))
    for capture in (False, True):
        timings = []
        samples = []
        for case, raw in zip(batch, wires, strict=True):
            start = perf_counter_ns()
            spans, rejected = decode(raw, PROTO, capture=capture)
            selected = dependency(visible(spans))
            timings.append(perf_counter_ns() - start)
            if rejected or len(spans) != len(case.spans):
                raise ValueError("OTLP data loss")
            if not capture and any(
                {"input", "output", "task"} & s.keys() for s in spans
            ):
                raise ValueError("Unexpected capture")
            candidates = checked(spans)
            if selected != candidates["dependency"] or (
                capture and candidates != predict(case.spans)
            ):
                raise ValueError("Prediction changed during full round trip")
            samples.append((case, candidates))
        result["synthetic" if capture else "metadata"] = {
            "overall": grouped(samples),
            "decode_and_dependency": distribution(timings),
        }
    return result


if __name__ == "__main__":
    folder = Path(".local/transfer")
    folder.mkdir(parents=True, exist_ok=True)
    report = experiment()
    (folder / "capture.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    for mode in ("metadata", "synthetic"):
        row = report[mode]["overall"]["dependency"]
        print(
            mode,
            row["correct"],
            "/",
            row["failures"],
            "exact,",
            row["run"]["fp"],
            "false alarms",
            report[mode]["decode_and_dependency"],
        )
