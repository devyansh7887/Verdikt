"""Protocol tests use synthetic submissions only inside the isolated test schema."""

import json
import os
import secrets
from pathlib import Path

import pytest
from app import review as rv
from app.api import app
from app.db import digest, engine, merge, sql
from app.ingest import JSON, decode
from fastapi import HTTPException
from fastapi.testclient import TestClient

ROOT = "/api/reviews"
HEAD = {"X-Verdikt": "1"}


def setup_case(n: int) -> tuple:
    t = secrets.token_hex(16)
    rows, bad = decode(Path("fixtures/wrong-target.json").read_bytes(), JSON, True)
    assert not bad
    for s in rows:
        s.update(trace_id=t, task_id=t, dataset_version="test", hidden_check="CANARY")
        if s.get("name") == "read":
            s["output"] = "human_label CANARY"
    e = rv.Entry(
        trace_id=t,
        revision=1,
        family=t,
        repository="mock",
        target_sha="fixture",
        environment="test",
        check_version="v1",
        repeat=0,
        agent_revision="fixture-v1",
        model_config_id="test",
        capture_profile="mock",
        provenance="collected",
        split="locked",
    )
    m = rv.Manifest(round=n, selection="isolated simulation", reviewers=2, entries=[e])
    codes = [secrets.token_hex(32) for _ in range(2)]
    with engine.begin() as c:
        merge(c, rows)
        rv.freeze(c, m, codes)
    clients = []
    for code in codes:
        client = TestClient(app, headers=HEAD)
        assert client.post(ROOT + "/session", json={"token": code}).is_success
        clients.append(client)
    return m, rows, clients


def test_sealed_round() -> None:
    manifest, _, clients = setup_case(201)
    t = manifest.entries[0].trace_id
    admin = TestClient(
        app, headers={**HEAD, "Authorization": "Bearer " + os.environ["REVIEW_TOKEN"]}
    )
    assert admin.post("/api/session").is_success
    assert admin.get("/api/runs/" + t).status_code == 404
    assert t not in admin.get("/api/runs?limit=100").text
    assert admin.delete("/api/runs/" + t, params={"confirm": t}).status_code == 409
    seen = set()
    for i, c in enumerate(clients):
        assert c.get("/api/runs").status_code == 403
        assert c.post("/api/session", headers=admin.headers).status_code == 403
        assert c.get(ROOT + "/results").status_code == 409
        a = c.get(ROOT + "/next").json()["assignment"]
        for forbidden in [
            t,
            "CANARY",
            "outcome",
            "candidate_id",
            "prediction",
            "attribution_state",
            "task_id",
            "fixture-check",
        ]:
            assert forbidden not in json.dumps(a)
        assert not a["step_labels"]
        seen.add(a["trace_id"])
        labels = [
            {
                "span_id": s["span_id"],
                "status": "insufficient_data",
                "reason": "Test abstention",
            }
            for s in a["steps"]
        ]
        f = {
            "round": 201,
            "trace_id": a["trace_id"],
            "revision": 1,
            "rubric_version": "v1",
            "action": "draft",
            "step_labels": labels,
            "note": "Test only",
        }
        assert c.post(ROOT, json=f).is_success
        assert c.get(ROOT + "/next").json()["assignment"]["state"] == "draft"
        f["action"] = "reveal"
        if i:
            pointer = {
                "span_id": a["steps"][0]["span_id"],
                "field": "status",
                "quote": "invented",
            }
            labels[0].update(status="pass", evidence=[pointer])
            assert c.post(ROOT, json=f).json()["code"] == "invalid_quote"
            pointer["quote"] = a["steps"][0]["status"]
        assert c.post(ROOT, json=f).is_success
        assert c.get(ROOT + "/next").json()["assignment"]["outcome"] == "fail"
        f.update(
            action="submit", attribution_state=["unresolved", "insufficient_data"][i]
        )
        labels[0]["reason"] = "Edited after reveal"
        assert c.post(ROOT, json=f).status_code == 409
        labels[0]["reason"] = "Test abstention"
        assert c.post(ROOT, json=f).is_success
        assert c.post(ROOT, json=f).status_code == 409
    assert len(seen) == 2
    assert clients[0].get(ROOT + "/results").json()["items"][0]["disagreement"]
    with engine.connect() as c:
        doc, h = sql(
            c, "SELECT export,export_hash FROM review_rounds WHERE round=201"
        ).one()
        assert digest(doc) == h
        assert "attribution_state" in doc["disagreements"][0]["fields"]
        assert len(doc["reviews"]) == 2


def test_stale_and_split() -> None:
    m, rows, clients = setup_case(202)
    a = clients[0].get(ROOT + "/next").json()["assignment"]
    with pytest.raises(HTTPException, match="split_leakage"), engine.begin() as c:
        t = secrets.token_hex(16)
        merge(c, [dict(s, trace_id=t, task_id=t) for s in rows])
        e = m.entries[0].model_copy(update={"trace_id": t, "split": "calibration"})
        rv.freeze(
            c, m.model_copy(update={"round": 203, "entries": [e]}), ["one", "two"]
        )
    with engine.begin() as c:
        merge(c, [dict(rows[0], span_id=secrets.token_hex(8))])
    r = clients[0].post(
        ROOT,
        json={
            "trace_id": a["trace_id"],
            "revision": 1,
            "round": 202,
            "rubric_version": "v1",
            "action": "draft",
        },
    )
    assert r.status_code == 409 and r.json()["code"] == "stale_revision"
    after = clients[0].get(ROOT + "/next").json()
    assert after["closed"] and after["excluded_stale"] == 2 and not after["assignment"]
    assert clients[1].get(ROOT + "/results").is_success
    with engine.connect() as c:
        assert (
            sql(
                c,
                "SELECT count(*) FROM reviews WHERE round=202 AND state='skipped' AND note LIKE 'System exclusion%'",
            ).scalar_one()
            == 2
        )


def test_cli_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    m, _, _ = setup_case(204)
    m.round = 205
    monkeypatch.chdir(tmp_path)
    Path("manifest.json").write_text(m.model_dump_json())
    monkeypatch.setattr(sys, "argv", ["review", "import", "manifest.json"])
    rv.main()
    for index in (1, 2):
        code = Path(f".local/round-205-review-{index}.txt").read_text().strip()
        c = TestClient(app, headers=HEAD)
        assert c.post(ROOT + "/session", json={"token": code}).is_success
        a = c.get(ROOT + "/next").json()["assignment"]
        assert c.post(
            ROOT,
            json={
                "action": "skip",
                "note": "Test only",
                "trace_id": a["trace_id"],
                "revision": 1,
                "round": 205,
                "rubric_version": "v1",
            },
        ).is_success
    monkeypatch.setattr(sys, "argv", ["review", "export", "205", "export.json"])
    rv.main()
    export = json.loads(Path("export.json").read_text())
    assert digest(export["data"]) == export["sha256"]
    assert "token" not in str(export)
    with pytest.raises(FileExistsError):
        rv.main()


def test_blinded_paired_positions() -> None:
    entries = [
        rv.Entry(
            trace_id=f"{i}-{v}",
            revision=1,
            family=str(i),
            repository="local",
            target_sha="test",
            environment="test",
            check_version="v1",
            repeat=0,
            agent_revision=v,
            model_config_id="demo",
            capture_profile="tools",
            provenance="collected",
            split="locked",
        )
        for i in range(20)
        for v in ("v1", "v2")
    ]
    a, b = rv.positions(entries, 2)
    for positions in (a, b):
        assert sorted(positions.values()) == list(range(40))
        assert sum(positions[f"{i}-v1"] < 20 for i in range(20)) == 10
        assert all(
            abs(positions[f"{i}-v1"] - positions[f"{i}-v2"]) == 20 for i in range(20)
        )
    assert all(a[f"{i}-v1"] == b[f"{i}-v2"] for i in range(20))


@pytest.mark.parametrize(
    "key",
    [
        "correctAnswer",
        "expectedResult",
        "expected_output",
        "referenceAnswer",
        "goldAnswer",
        "hiddenScore",
        "testResult",
        "checkId",
        "benchmarkId",
        "candidateId",
        "taskId",
        "groundTruth",
        "expected",
        "reference",
        "actualAnswer",
        "gold",
        "correct",
        "answer",
        "passed",
    ],
)
def test_blind_fields(key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.judge import build_relevance, build_step

    rows, bad = decode(Path("fixtures/wrong-target.json").read_bytes(), JSON, True)
    assert not bad
    edit = next(s for s in rows if s.get("tool") == "edit")
    edit["output"] = json.dumps({key: "CANARY"})
    monkeypatch.setattr(rv, "snapshot", lambda *_: rows)
    with engine.connect() as c:
        view = rv.visible(c, edit["trace_id"], 1)
    assert "CANARY" not in json.dumps(view)
    for build in (build_step, build_relevance):
        context = build(rows, edit["span_id"])
        assert "CANARY" not in json.dumps(context.data)
        assert context.error == "missing_content"


def test_policy_excerpt_retains_original_offsets() -> None:
    from app.blind import excerpt

    for strategy in ("first", "exact"):
        source = json.dumps(
            {"options": [1, 2], "query": "example", "strategy": strategy}
        )
        value = excerpt({"tool": "select", "input": source}, "input")
        assert value and "example" in value and "strategy" not in value
        assert source.startswith(value)


@pytest.mark.parametrize(
    ("field", "name"),
    [("stage", "hiddenCheck"), ("tool", "checkResult"), ("name", "judgeScore")],
)
def test_hidden_span_output(
    field: str, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.judge import build_step

    rows, bad = decode(Path("fixtures/wrong-target.json").read_bytes(), JSON, True)
    assert not bad
    edit = next(s for s in rows if s.get("tool") == "edit")
    edit[field] = name
    edit["output"] = "CANARY"
    monkeypatch.setattr(rv, "snapshot", lambda *_: rows)
    with engine.connect() as c:
        view = rv.visible(c, edit["trace_id"], 1)
    assert "CANARY" not in json.dumps(view)
    assert all(s["span_id"] != edit["span_id"] for s in view["steps"])
    assert build_step(rows, edit["span_id"]).error == "missing_content"
