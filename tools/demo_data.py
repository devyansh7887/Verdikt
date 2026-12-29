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
