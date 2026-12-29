"""Synthetic reviewer protocol in pytest's isolated schema. No study data."""

import json
from copy import deepcopy
from pathlib import Path
from secrets import token_hex

import pytest
from app import adjudication as post
from app import db, ingest, metrics, receipts, reports, review, worker
from app.api import app
from fastapi.testclient import TestClient
from sqlalchemy.exc import DBAPIError

ROUND = 9081
SID = "0000000000000004"


def test_accounting_and_single_reference() -> None:
    vote = {
        "attribution_state": "candidate",
        "candidate_id": SID,
        "step_labels": [{"span_id": SID, "status": "fail"}],
    }
    row = {
        "evaluator_id": "test",
        "split": "locked",
        "family": "synthetic-test",
        "labels": [vote],
        "outcome": "fail",
        "latency_ms": 0.5,
        "provider_latency_ms": 100,
        "provider_timed_attempts": 1,
        "provider_tokens": 20,
        "cost_usd": 0.25,
    }
    score = metrics.score(
        [row, dict(row, provider_timed_attempts=3, provider_latency_ms=200)]
    )
    assert (
        score["single_reviewed"] == score["single_review_failures"] == 2
        and score["eligible"] == 0
    )
    assert score["provider_latency_ms"] == 175 and score["latency_ms"] == 0.5
    assert score["provider_tokens"] == 40 and score["cost_usd"] == 0.5
    assert score["baselines"]["rules"]["steps"]["support"] == 0
    assert metrics.score([row, dict(row, cost_usd=None)])["cost_usd"] is None
    assert "Mean provider ms 175" in metrics.markdown({"score": score})


def test_explanation_votes_do_not_follow_changed_findings() -> None:
    finding = {"span_id": SID, "status": "fail", "reason": "fixture"}
    row = {
        "family": "synthetic-test",
        "evaluator_id": "one",
        "result": {"verdicts": [finding]},
        "labels": [{"attribution_state": "ambiguous"}] * 2,
        "split": "locked",
        "outcome": "fail",
    }
    key = metrics.explanation_key(row, "rules", SID, finding)
    row["support"] = {key: False}
    score = metrics.score([row])
    assert score["ambiguous"] == 1 and score["disputed_failures"] == 0
    assert score["baselines"]["rules"]["confirmed_support"] == metrics.ratio(0, 1)
    for change in (
        {"evaluator_id": "two"},
        {"result": {"verdicts": [dict(finding, reason="changed")]}},
    ):
        updated = metrics.score([{**row, **change}])
        assert updated["baselines"]["rules"]["confirmed_support"]["value"] is None


def test_resolution_and_support(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = {**db.CONFIG, "test": token_hex(12)}
    monkeypatch.setattr(db, "EID", db.digest(config))
    monkeypatch.setattr(db, "CONFIG", config)
    t = token_hex(16)
    spans, bad = ingest.decode(
        Path("fixtures/exhaustion.json").read_bytes(), ingest.JSON, True
    )
    assert not bad
    for span in spans:
        span.update(
            trace_id=t, task_id=t, agent_version="v1", dataset_version="test-only"
        )
    with db.engine.begin() as c:
        db.merge(c, spans)
        db.sql(c, "UPDATE jobs SET next_attempt=now() WHERE trace_id=:t", t=t)
    receipts.record(t, 1, "test", "fail", "b" * 64)
    lease = worker.claim()
    assert lease and worker.process(lease)
    entry = review.Entry(
        trace_id=t,
        revision=1,
        family=t,
        repository="demo",
        target_sha="fixed",
        environment="test",
        check_version="test",
        repeat=0,
        agent_revision="v1",
        model_config_id="test",
        capture_profile="tools",
        provenance="collected",
        split="locked",
    )
    path = tmp_path / "ztest.json"
    path.write_text(
        json.dumps(
            {
                "rows": [
                    dict(
                        entry.model_dump(),
                        version="v1",
                        task_id=t,
                        dataset_version="test-only",
                        budget=3,
                        must_pass=False,
                    )
                ]
            }
        )
    )
    reports.register(path)
    codes = [token_hex(16), token_hex(16)]
    with db.engine.begin() as c:
        review.freeze(
            c,
            review.Manifest(
                round=ROUND, reviewers=2, selection="simulation only", entries=[entry]
            ),
            codes,
        )
        with pytest.raises(ValueError, match="Unavailable round"):
            post.prepare(c, path.stem, ROUND, "resolve")
    for i, token in enumerate(codes):
        client = TestClient(app, headers={"X-Verdikt": "1"})
        assert client.post("/api/reviews/session", json={"token": token}).is_success
        a = client.get("/api/reviews/next").json()["assignment"]
        labels = []
        for step in a["steps"]:
            label: dict = {
                "span_id": step["span_id"],
                "status": "insufficient_data",
                "reason": "fixture",
            }
            if step["span_id"] == SID:
                label.update(
                    status="pass" if i else "fail",
                    relevance="linked",
                    evidence=[
                        {"span_id": SID, "field": "status", "quote": step["status"]}
                    ],
                )
            labels.append(label)
        data = {
            "round": ROUND,
            "trace_id": a["trace_id"],
            "revision": 1,
            "rubric_version": "v1",
            "action": "reveal",
            "step_labels": labels,
            "note": "PRIVATE",
        }
        assert client.post("/api/reviews", json=data).is_success
        data.update(
            action="submit",
            attribution_state="ambiguous" if i else "candidate",
            candidate_id=None if i else SID,
        )
        assert client.post("/api/reviews", json=data).is_success

    def snapshot() -> dict:
        return reports.get_report(
            reports.generate(reports.Request(manifest=path.stem, evaluator=db.EID))[
                "id"
            ]
        )

    before = snapshot()
    assert before["score"]["disputed_failures"] == 1
    assert before["score"]["eligible"] == before["score"]["ambiguous"] == 0
    with db.engine.begin() as c:
        with pytest.raises(ValueError, match="Resolve outstanding"):
            post.prepare(c, path.stem, ROUND, "support")
        doc = post.prepare(c, path.stem, ROUND, "resolve")
        assert len(doc["items"]) == 1 and "finding" not in doc["items"][0]["evidence"]
        doc.update(assessor="referee", independent=True)
        item = doc["items"][0]
        choices = item["evidence"]["choices"]
        pick = next(i for i, v in enumerate(choices, 1) if v["candidate_id"] == SID)
        item["answer"] = {"pick": pick, "reason": "PRIVATE"}
        with pytest.raises(ValueError):
            post.submit(c, dict(doc, independent=False))
        modified = deepcopy(doc)
        modified["items"][0]["evidence"]["outcome"] = "pass"
        with pytest.raises(ValueError, match="stale"):
            post.submit(c, modified)
        replacement = deepcopy(choices[pick - 1])
        del replacement["note"]
        for step in replacement["step_labels"]:
            for pointer in step["evidence"]:
                del pointer["start"], pointer["end"]
        packet = post.Packet.model_validate(doc)
        selected = post.resolution(
            packet,
            item["evidence"],
            post.Answer(replacement=replacement, reason="fixture"),
        )
        assert selected["candidate_id"] == SID
        replacement["candidate_id"] = "not-a-step"
        with pytest.raises(ValueError, match="Invalid target"):
            post.resolution(
                packet,
                item["evidence"],
                post.Answer(replacement=replacement, reason="fixture"),
            )
        assert post.submit(c, doc) == 1
        with pytest.raises(ValueError, match="stale"):
            post.submit(c, doc)
    result = snapshot()
    assert before["id"] != result["id"]
    assert (
        result["score"]["eligible"]
        == result["score"]["adjudicated"]
        == result["score"]["disagreements"]
        == 1
    )
    assert result["score"]["human_agreement"] == before["score"]["human_agreement"]
    assert reports.get_report(before["id"]) == before
    with db.engine.begin() as c:
        # Even a populated judge object is unavailable when every call failed.
        rows = reports.enrich(c, json.loads(path.read_bytes()))
        rows[0]["result"]["judge"] = {
            "evaluator_id": "fixture",
            "findings": [
                {"span_id": SID, "status": "insufficient_data", "error_code": "timeout"}
            ],
        }
        with monkeypatch.context() as patch:
            patch.setattr(reports, "enrich", lambda connection, doc: rows)
            failed = post.prepare(c, path.stem, ROUND, "support")
            assert [item["evidence"]["method"] for item in failed["items"]] == ["rules"]
            scored = metrics.score(rows)
            assert scored["baselines"]["hybrid"]["status"] == "judge_unavailable"
            assert scored["judge_runs"] == 0
            # A genuine abstention is a judge response, so a rules fallback counts.
            del rows[0]["result"]["judge"]["findings"][0]["error_code"]
            abstained = post.prepare(c, path.stem, ROUND, "support")
            assert {item["evidence"]["method"] for item in abstained["items"]} == {
                "rules",
                "hybrid",
            }
            assert metrics.score(rows)["judge_runs"] == 1
        support = post.prepare(c, path.stem, ROUND, "support")
        support.update(assessor="evidence", independent=True)
        assert len(support["items"]) == 1
        support["items"][0]["answer"] = {"supported": True, "reason": "PRIVATE"}
        assert post.submit(c, support) == 1
    final = snapshot()
    assert final["id"] != result["id"]
    assert final["score"]["baselines"]["rules"]["confirmed_support"] == metrics.ratio(
        1, 1
    )
    assert "PRIVATE" not in json.dumps(final)
    assert "Human-confirmed support" in final["markdown"]
    with pytest.raises(DBAPIError), db.engine.begin() as c:
        db.sql(c, "UPDATE post_reviews SET note='changed' WHERE round=:n", n=ROUND)
