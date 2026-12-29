"""Freeze manifests, then materialize both reports with signed outcomes."""

import json
import time
from pathlib import Path

from app import reports
from app.db import engine, sql


def main() -> None:
    for name in ["pilot", "study"]:
        path = Path(f".local/{name}.json")
        data = reports.read_doc(path)
        ids = [r["trace_id"] for r in data["rows"]]
        for _ in range(60):
            with engine.connect() as c:
                n = sql(
                    c,
                    "SELECT count(*) FROM jobs JOIN runs USING(trace_id,revision) WHERE trace_id=ANY(:ids) AND state='done' AND evaluator_id=:e",
                    ids=ids,
                    e=reports.db.EID,
                ).scalar()
            if n == len(ids):
                break
            time.sleep(0.5)
        fingerprint = reports.register(path)
        report = reports.get_report(
            reports.generate(reports.Request(manifest=name))["id"]
        )
        Path(f".local/{name}-report.json").write_text(
            json.dumps(report, indent=2, sort_keys=True)
        )
        Path(f".local/{name}-report.md").write_text(report["markdown"])
        print(
            name,
            fingerprint,
            report["score"]["runs"],
            "runs,",
            report["comparison"]["known"],
            "pairs,",
            report["comparison"]["fixes"],
            "fixes,",
            report["comparison"]["regressions"],
            "regressions,",
            report["score"]["attempts"],
            "provider attempts",
        )


if __name__ == "__main__":
    main()
