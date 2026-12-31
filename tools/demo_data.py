"""Reconstruct authored examples from fixtures only. No DB client or credentials."""

import json
from pathlib import Path

from app.ingest import JSON, decode
from app.rules import evaluate

cases = []
for name in (
    "wrong-target",
    "missing-content",
    "parallel",
    "recovered",
    "exhaustion",
    "unknown",
):
    spans, bad = decode(Path(f"fixtures/{name}.json").read_bytes(), JSON, True)
    if bad:
        raise ValueError("Invalid fixture")
    spans.sort(key=lambda s: (s["start_ns"], s["span_id"]))
    root = next(s for s in spans if not s["parent_id"])
    if root["dataset_version"] != "synthetic-v1":
        raise ValueError("Synthetic only")
    result = evaluate(spans)
    for s in spans:
        for k in ("start_ns", "end_ns"):
            s[k] = str(s[k])
    cases.append(
        {
            **root,
            "spans": spans,
            "revision": 1,
            "completeness": "complete",
            "span_count": len(spans),
            "job_state": "done",
            "model": None,
            "result": result,
            **{k: result[k] for k in ("candidate_id", "attribution_state", "category")},
        }
    )
Path("frontend/demo-data.json").write_text(json.dumps(cases, sort_keys=True))


def examples() -> list[dict[str, str]]:
    from app.contracts import expected, violation

    samples = [
        (
            "Ranking",
            "select_min",
            "Select the rack with the shortest queue.",
            {"options": [{"id": "A", "value": 12}, {"id": "B", "value": 5}]},
            {"id": "A"},
        ),
        (
            "Rounding",
            "scale",
            "Convert 35 units at a rate of 3/2. Round a half up.",
            {"value": 35, "numerator": 3, "denominator": 2},
            {"value": 52},
        ),
        (
            "Missing item",
            "retain",
            "Preserve every scan, including repeated IDs. Order can change.",
            {"items": ["L5", "L5", "N1"]},
            {"items": ["L5", "N1"]},
        ),
    ]
    records = []
    for name, tool, description, args, result in samples:
        check = {
            "tool": tool,
            "status": "ok",
            "input": json.dumps(args),
            "output": json.dumps(result),
        }
        wanted = json.dumps(expected(tool, args))
        if (
            violation(check) is not True
            or violation({**check, "output": wanted}) is not False
        ):
            raise ValueError("Invalid contract example")
        records.append(
            {
                "name": name,
                "tool": tool,
                "description": description,
                "input": check["input"],
                "observed": check["output"],
                "expected": wanted,
            }
        )
    return records


Path("frontend/contract-examples.json").write_text(
    json.dumps(examples(), sort_keys=True)
)
