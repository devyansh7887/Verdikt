import json
import os
import sys
import time
from pathlib import Path

import httpx

from sdk_examples.lookup import send

c = httpx.Client(base_url="http://127.0.0.1:8010", timeout=15)
c.post(
    "/api/session",
    headers={"Authorization": "Bearer " + os.environ["REVIEW_TOKEN"], "X-Verdikt": "1"},
).raise_for_status()
if "archive" in sys.argv:
    for _ in range(2):
        r = (
            c.post("/api/groundwork", headers={"X-Verdikt": "1"})
            .raise_for_status()
            .json()
        )
        print(r)
        assert (r["runs"], r["spans"], r["runtime"]) == (50, 502, 49)
    assert r["duplicates"] == 502
else:
    expected = json.loads(Path("fixtures/expected.json").read_bytes())
    for case, spec in expected.items():
        for _ in range(2):
            response = c.post(
                "/v1/traces",
                content=Path(f"fixtures/{case}.json").read_bytes(),
                headers={
                    "Authorization": "Bearer " + os.environ["INGEST_TOKEN"],
                    "Content-Type": "application/json",
                    "X-Verdikt-Capture": "synthetic",
                },
            ).raise_for_status()
            assert not response.json()
        assert int(response.headers["X-Duplicates"]) == spec["span_count"]
    trace = send()
    row = c.get("/api/runs/" + trace).raise_for_status().json()
    assert (
        row["span_count"] == 2
        and row["revision"] == 2
        and row["completeness"] == "complete"
    )
    print("Real SDK protobuf • 2 spans • late root • revision 2", trace)
    for case, spec in expected.items():
        for _ in range(30):
            result = (
                c.get("/api/runs/" + spec["trace_id"])
                .raise_for_status()
                .json()["result"]
            )
            if result:
                break
            time.sleep(0.5)
        assert result and all(result[k] == v for k, v in spec.items()), case
        print(case, result["attribution_state"], result["category"], "replay OK")
