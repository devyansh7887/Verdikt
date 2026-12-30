"""Pinned Java integration. A fresh PostgreSQL test schema is supplied by conftest."""

import os
from itertools import pairwise
from pathlib import Path
from uuid import uuid4

import pytest
from app import db, worker
from app.api import app
from app.ingest import PROTO, decode
from fastapi.testclient import TestClient

from sdk_examples import alfred


def test_bridge_rejects_partial_trace() -> None:
    with pytest.raises(ValueError, match="Incomplete Java trace"):
        alfred.encode("finish\tplan\tnone\t1\t2", "none")


def test_bridge_rejects_clock_regression() -> None:
    with pytest.raises(ValueError, match="Invalid Java timing"):
        alfred.encode(
            "tags\tin\tout\t1\t4\nmatch\tin\tfalse\t3\t5\nfinish\tnone\tnone\t6\t9",
            "none",
        )


def test_bridge_rejects_unpinned_code(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(alfred.subprocess, "check_output", lambda *a, **kw: b"changed")
    with pytest.raises(ValueError, match="Unrecognised Alfred source"):
        alfred.source(Path("."), "Pacing")


@pytest.mark.skipif(
    not os.getenv("ALFRED_REPO"), reason="Optional Alfred Desktop checkout"
)
def test_alfred_api_and_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    payloads = alfred.collect(
        Path(os.environ["ALFRED_REPO"]), Path(os.environ["JAVA_HOME"])
    )
    assert [alfred.report(payload)["plan"] for payload in payloads] == [
        "2026-04-06T04:50:00Z",
        "none",
        "2026-04-06T04:30:00Z",
    ]
    config = {**db.CONFIG, "test": uuid4().hex}
    monkeypatch.setattr(db, "CONFIG", config)
    monkeypatch.setattr(db, "EID", db.digest(config))
    ingest = {
        "Content-Type": PROTO,
        "Authorization": "Bearer " + os.environ["INGEST_TOKEN"],
        "X-Verdikt-Capture": "synthetic",
    }
    reviewer = {
        "Authorization": "Bearer " + os.environ["REVIEW_TOKEN"],
        "X-Verdikt": "1",
    }
    with TestClient(app) as client:
        assert client.get("/readyz").json()["judge"] == "off"
        assert client.post("/api/session", headers=reviewer).status_code == 200
        for payload, expected in zip(payloads, ["pass", "pass", "fail"], strict=True):
            rows, rejected = decode(payload, PROTO, capture=True)
            assert not rejected
            trace = rows[0]["trace_id"]
            response = client.post("/v1/traces", headers=ingest, content=payload)
            assert response.status_code == 200 and int(
                response.headers["x-accepted"]
            ) == len(rows)
            duplicate = client.post("/v1/traces", headers=ingest, content=payload)
            assert int(duplicate.headers["x-duplicates"]) == len(rows)
            with db.engine.begin() as c:
                db.sql(
                    c,
                    "UPDATE jobs SET next_attempt=now() WHERE evaluator_id=:e",
                    e=db.EID,
                )
            lease = worker.claim()
            assert lease and lease.trace_id == trace and worker.process(lease)
            result = client.get(
                "/api/runs/" + trace, params={"evaluator": db.EID}
            ).json()
            assert result["service"] == "alfred-desktop"
            assert result["agent_version"] == alfred.REVISION
            assert result["revision"] == 1 and result["completeness"] == "complete"
            assert result["outcome"] == expected
            assert result["result"] == alfred.evaluate(rows)
            assert result["attribution_state"] == (
                "no_failure" if expected == "pass" else "unresolved"
            )
            candidates = alfred.report(payload)["blind_candidates"]
            assert candidates.pop("predecessor") == (
                "schedule" if len(rows) == 6 else "match"
            )
            assert not any(candidates.values())
            steps = sorted(
                (s for s in result["spans"] if s["parent_id"]),
                key=lambda s: int(s["start_ns"]),
            )
            assert [s["tool"] for s in steps] == (
                list(alfred.STAGES) if len(rows) == 6 else ["tags", "match", "finish"]
            )
            for parent, child in pairwise(steps):
                assert child["depends_on"] == [parent["span_id"]]
                assert int(parent["end_ns"]) <= int(child["start_ns"])
            if expected == "fail":
                assert steps[2]["input"] == "[2026-04-06T04:30:00Z]"
                assert steps[2]["output"] == "[]"
