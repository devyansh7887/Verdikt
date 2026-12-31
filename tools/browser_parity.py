"""Prepare synthetic cases for the opt-in TypeScript parity check.

Acceptance: replay the frozen population, with the same hypothetical failure
for all traces including passing controls. Check the JSON round trip through
the production decoder before comparing candidate IDs. Never pass the real
outcome, target, family, or Python prediction to the browser analyzer.
"""

import json
from pathlib import Path
from typing import Any

from app.contracts import FAMILIES, SEED, assess
from app.ingest import JSON, decode

from sdk_examples.fresh import cases
from tools.contract_eval import REFERENCE, validate
from tools.transfer_capture import FIELDS

OUTPUT = Path(".local/platform/browser-parity.jsonl")


def wire(span: dict[str, Any]) -> dict[str, Any]:
    attributes = []
    for field, key in FIELDS.items():
        if field not in span:
            continue
        number = field in {"attempt", "max_attempts"}
        attributes.append(
            {
                "key": key,
                "value": {"intValue" if number else "stringValue": str(span[field])},
            }
        )
    if not span.get("parent_id"):
        attributes.append({"key": "verdikt.outcome", "value": {"stringValue": "fail"}})
    return {
        "traceId": span["trace_id"],
        "spanId": span["span_id"],
        "parentSpanId": span.get("parent_id") or "",
        "name": span["name"],
        "kind": span["kind"],
        "startTimeUnixNano": str(span["start_ns"]),
        "endTimeUnixNano": str(span["end_ns"]),
        "status": {"code": {"unset": 0, "ok": 1, "error": 2}[span["status"]]},
        "attributes": attributes,
        "links": [
            {"traceId": span["trace_id"], "spanId": sid} for sid in span["depends_on"]
        ],
    }


def main() -> None:
    batch = list(cases(SEED, FAMILIES))
    if validate(batch) != json.loads(REFERENCE.read_text())["manifest_sha256"]:
        raise ValueError("Population differs from frozen study")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", encoding="utf8") as stream:
        for case in batch:
            spans = [wire(s) for s in case.spans]
            trace = json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]})
            rows, rejected = decode(trace.encode(), JSON, capture=True)
            expected = assess(case.spans)
            if rejected or len(rows) != len(spans) or assess(rows) != expected:
                raise ValueError("Unexpected JSON round trip")
            sample = {
                "trace": trace,
                "python": expected["candidate_id"],
                "target": case.target,
            }
            print(json.dumps(sample), file=stream)
    print(len(batch), "synthetic JSON round trips ready for TypeScript parity")


if __name__ == "__main__":
    main()
