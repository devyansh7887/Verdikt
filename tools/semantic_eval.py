"""Read-only development comparison. Never open held-out traces or review labels."""

import hashlib
import json
from collections import Counter
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from app import db, metrics, receipts, semantic


def main() -> None:
    doc = json.loads(Path(".local/study.json").read_text())
    rows = [r for r in doc["rows"] if r["split"] == "development"]
    if len(rows) != 60 or len({r["family"] for r in rows}) != 30:
        raise ValueError("Expected the frozen development cohort")
    methods = ["first_error", "last_error", "rules", "semantic"]
    counts: Counter[tuple[str, str]] = Counter()
    timings = []
    with db.engine.connect() as c:
        db.sql(c, "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        frozen = db.sql(
            c, "SELECT fingerprint FROM cohorts WHERE name='study'"
        ).scalar_one()
        if frozen != db.digest(doc):
            raise ValueError("Manifest differs from registered study")
        for r in rows:
            t, rev = r["trace_id"], r["revision"]
            ready = db.sql(
                c,
                """SELECT 1 FROM runs WHERE trace_id=:t AND revision=:r
                AND NOT EXISTS(SELECT 1 FROM reviews WHERE trace_id=:t AND closed_at IS NULL)""",
                t=t,
                r=rev,
            ).scalar()
            if not ready:
                raise ValueError("Missing, stale or sealed development snapshot")
            spans = db.snapshot(c, t, rev)
            start = perf_counter_ns()
            candidate, findings = semantic.predict(spans)
            timings.append((perf_counter_ns() - start) / 1e6)
            predictions = metrics.predictions({"spans": spans})
            if predictions["semantic"] != (candidate, findings):
                raise ValueError("Scorecard and standalone detector disagree")
            check = receipts.verify(c, t, rev)
            if (
                check.get("status") not in ("pass", "fail")
                or check.get("check_id") != r["check_version"]
            ):
                raise ValueError("Missing independent outcome")
            status = check["status"]
            counts["runs", status] += 1
            for method in methods:
                counts[method, status] += int(predictions[method][0] is not None)
            if not findings:
                counts["abstained", status] += 1
    print(
        json.dumps(
            {
                "scope": "development only",
                "method": semantic.VERSION,
                "source_sha256": hashlib.sha256(
                    Path(semantic.__file__).read_bytes()
                ).hexdigest(),
                "study_sha256": frozen,
                "runs": len(rows),
                "failed": counts["runs", "fail"],
                "passed": counts["runs", "pass"],
                "no_semantic_finding": sum(
                    counts["abstained", k] for k in ("pass", "fail")
                ),
                "methods": {
                    m: {
                        "candidates_on_failures": counts[m, "fail"],
                        "candidates_on_passes": counts[m, "pass"],
                    }
                    for m in methods
                },
                "semantic_latency_ms": {
                    "median": round(median(timings), 4),
                    "p95": round(quantiles(timings, n=100, method="inclusive")[94], 4),
                },
                "provider_cost_usd": 0,
                "human_localisation_accuracy": None,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
