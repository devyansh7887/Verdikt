"""Network, receipt and invalidation contracts against an isolated PostgreSQL schema."""

import json
import os
import secrets
from pathlib import Path

import pytest
from app import db, ingest, receipts, reports, worker
from app.api import app
from fastapi.testclient import TestClient


def test_verified_pairs_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = {**db.CONFIG, "test": secrets.token_hex(10)}
    evaluator = db.digest(config)
    monkeypatch.setattr(db, "EID", evaluator)
    monkeypatch.setattr(db, "CONFIG", config)
    entries = []
    for version in ("v1", "v2"):
        t = secrets.token_hex(16)
        rows, bad = ingest.decode(
            Path("fixtures/wrong-target.json").read_bytes(), ingest.JSON, True
        )
        assert not bad
        for s in rows:
            s.update(
                trace_id=t,
                task_id="report-test",
                agent_version=version,
                dataset_version="local",
            )
        with db.engine.begin() as c:
            db.merge(c, rows)
            db.sql(c, "UPDATE jobs SET next_attempt=now() WHERE trace_id=:t", t=t)
        if version == "v2":
            receipts.record(t, 1, "spec", "pass", "b" * 64)
        lease = worker.claim()
        assert lease and worker.process(lease)
        entries.append(
            {
                "trace_id": t,
                "revision": 1,
                "task_id": "report-test",
                "family": "report-test",
                "target_sha": "fixed",
                "dataset_version": "local",
                "environment": "unittest",
                "repository": "test",
                "repeat": 0,
                "version": version,
                "check_version": "spec",
                "budget": 1,
                "split": "development",
                "capture_profile": "demo",
                "provenance": "collected",
                "must_pass": True,
            }
        )
    path = tmp_path / "sample.json"
    path.write_text(json.dumps({"rows": entries}))
    reports.register(path)
    assert [x["outcome"] for x in reports.load_manifest(str(path))] == [
        "unknown",
        "pass",
    ]
    path.write_text(json.dumps({"rows": entries[:1]}))
    with pytest.raises(ValueError):
        reports.load_manifest(str(path))
    client = TestClient(
        app,
        headers={
            "X-Verdikt": "1",
            "Authorization": "Bearer " + os.environ["REVIEW_TOKEN"],
        },
    )
    assert client.get("/api/manifests").status_code == 401
    assert client.post("/api/session").is_success
    assert client.get("/api/manifests").json()["items"][0]["count"] == 2
    data = {"manifest": "sample", "evaluator": evaluator}
    response = client.post("/api/reports", json=data)
    assert response.status_code == 201
    assert client.post("/api/compare", json=data).json() == response.json()
    url = "/api/reports/" + response.json()["id"]
    doc = client.get(url).json()
    assert doc["comparison"]["exit_code"] == 2 and doc["score"]["unknown"] == 1
    assert doc["score"]["attempts"] == 0 and doc["score"]["eligible"] == 0
    assert client.delete("/api/runs/" + t, params={"confirm": t}).is_success
    assert client.get(url).status_code == 404
