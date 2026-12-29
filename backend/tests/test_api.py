import gzip
import json
import os
from pathlib import Path
from secrets import token_hex

from app.api import app
from app.db import EID
from app.ingest import JSON, LIMIT, decode
from fastapi.testclient import TestClient

I = {"Authorization": "Bearer " + os.environ["INGEST_TOKEN"], "Content-Type": JSON}
A = {"Authorization": "Bearer " + os.environ["REVIEW_TOKEN"], "X-Verdikt": "1"}


def client() -> TestClient:
    c = TestClient(app)
    assert c.post("/api/session", headers=A).status_code == 200
    return c


def test_auth_errors() -> None:
    c = TestClient(app)
    assert c.get("/readyz").json()["judge"] == "off"
    assert c.get("/api/runs", headers=I).status_code == 401
    assert (
        c.post(
            "/api/session", headers=A | {"Origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert c.post("/v1/traces").status_code == 401
    assert c.post("/v1/traces", headers=A).status_code == 401
    assert (
        c.post("/v1/traces", headers=I | {"Content-Type": "text/plain"}).status_code
        == 415
    )
    r = c.post("/v1/traces", headers=I, content=b"CANARY")
    assert r.status_code == 400 and "CANARY" not in r.text and r.json()["request_id"]
    assert (
        c.post(
            "/v1/traces",
            headers=I | {"Content-Encoding": "gzip"},
            content=gzip.compress(b"x" * (LIMIT + 1)),
        ).status_code
        == 413
    )
    assert client().get("/api/runs?limit=101").status_code == 422


def test_revision_api() -> None:
    c = client()
    data = json.loads(Path("fixtures/wrong-target.json").read_bytes())
    group = data["resourceSpans"][0]["scopeSpans"][0]
    trace = token_hex(16)
    for span in group["spans"]:
        span["traceId"] = trace
    root = group["spans"].pop()
    group["spans"].append({})
    response = c.post(
        "/v1/traces",
        headers=I | {"Content-Encoding": "gzip"},
        content=gzip.compress(json.dumps(data).encode()),
    )
    assert response.json()["partialSuccess"]["rejectedSpans"] == "1"
    path = "/api/runs/" + trace
    first = c.get(path).json()
    assert first["completeness"] == "incomplete" and all(
        "input" not in s for s in first["spans"]
    )
    group["spans"] = [root]
    assert c.post("/api/import", json=data).status_code == 403
    assert c.post("/api/import", headers=A, json=data).json()["accepted"] == 1
    assert first["job_state"] == "pending"
    assert c.get(path + "?revision=1").json() == {**first, "job_state": "superseded"}
    assert c.get(path).json()["completeness"] == "complete"
    assert (
        c.post(path + "/evaluate", headers=A, json={"revision": 1}).status_code == 409
    )
    ids = [
        c.post(
            path + "/evaluate", headers=A, json={"revision": 2, "evaluator_id": EID}
        ).json()["job_id"]
        for _ in range(2)
    ]
    assert ids[0] == ids[1] and c.get("/api/jobs/" + str(ids[0])).status_code == 200
    assert c.delete(path, headers=A, params={"confirm": trace}).status_code == 200
    assert (
        c.get(path).status_code == 404
        and c.get("/api/jobs/" + str(ids[0])).status_code == 404
    )


def test_versions_and_dates() -> None:
    data = json.loads(Path("fixtures/parallel.json").read_bytes())
    root = data["resourceSpans"][0]["scopeSpans"][0]["spans"][-1]
    sha = token_hex(20)
    root["attributes"].append(
        {"key": "verdikt.agent_version", "value": {"stringValue": sha}}
    )
    assert decode(json.dumps(data).encode(), JSON)[0][-1]["agent_version"] == sha
    del root["startTimeUnixNano"]
    assert decode(json.dumps(data).encode(), JSON)[1] == 1
