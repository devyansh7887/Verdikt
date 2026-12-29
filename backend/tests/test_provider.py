"""Offline accounting against real Postgres. No HTTP transport is constructed."""

import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import pytest
from app import accounting, db, judge, provider, worker
from app.api import app
from app.ingest import JSON, decode
from fastapi.testclient import TestClient

CFG = provider.Settings(
    "gemini",
    True,
    True,
    "offline-test",
    "gemini-test",
    frozenset({"synthetic-v1"}),
    1000000,
    20,
)


class Fake:
    def __init__(self) -> None:
        self.last_usage = {
            "totalTokenCount": 27,
            "promptTokenCount": 20,
            "candidatesTokenCount": 7,
        }
        self.calls: list[judge.Context] = []

    def __call__(self, ctx: judge.Context) -> dict:
        self.calls.append(ctx)
        return {
            "span_id": ctx.target,
            "status": "pass",
            "category": None,
            "evidence": [],
            "reason": "Fixture call completed.",
        }


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"mode": "off"}, "off"),
        ({"approved": False}, "approval_required"),
        ({"key": ""}, "missing_key"),
        ({"external": False}, "content_disabled"),
        ({"daily": 0}, "budget_exhausted"),
        ({"daily": 1}, "probe_budget_exhausted"),
    ],
)
def test_no_provider(change: dict, error: str) -> None:
    fake = Fake()
    rt = provider.Runtime(replace(CFG, **change), fake)
    rt.start()
    assert rt.reason == error and not fake.calls


def test_probe_failure() -> None:
    def fail(ctx: judge.Context) -> dict:
        raise judge.JudgeError("timeout")

    runtime = provider.Runtime(CFG, fail)
    runtime.start()
    assert runtime.reason == "probe_timeout"


def test_budget_reservation_is_atomic() -> None:
    ctx = judge.build_probe()
    with db.engine.connect() as c:
        used = db.sql(c, "SELECT coalesce(sum(charged),0) FROM judge_days").scalar_one()
    cfg = replace(CFG, daily=int(used) + provider.charge(ctx))
    provider.Runtime(cfg, Fake()).announce()

    def reserve(_: int) -> str:
        try:
            provider.Runtime(cfg, Fake()).reserve(ctx, "probe", None)
            return "reserved"
        except judge.JudgeError as e:
            return e.code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(reserve, range(2))) == ["budget_exhausted", "reserved"]


def test_end_to_end_supplement(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = replace(CFG, calls=2, input_price="1", output_price="2")
    fake = Fake()
    rt = provider.Runtime(cfg, fake)
    rt.start()
    assert not rt.reason and len(fake.calls) == 1
    monkeypatch.setattr(provider.Settings, "read", staticmethod(lambda: cfg))
    t = secrets.token_hex(16)
    spans, bad = decode(Path("fixtures/wrong-target.json").read_bytes(), JSON, True)
    assert not bad
    for s in spans:
        s.update(trace_id=t, reviewer="CANARY", hidden_check="CANARY")
    with db.engine.begin() as c:
        db.merge(c, spans)
        db.sql(c, "UPDATE jobs SET next_attempt=now() WHERE trace_id=:t", t=t)
    client = TestClient(app, headers={"X-Verdikt": "1"})
    h = {"Authorization": "Bearer " + os.environ["REVIEW_TOKEN"]}
    assert client.post("/api/session", headers=h).is_success
    path = "/api/runs/" + t
    data = {"revision": 1, "evaluator_id": rt.eid}
    assert client.post(path + "/evaluate", json=data).status_code == 403
    job = client.post(path + "/evaluate", json=data, headers=h)
    assert job.status_code == 202, job.text
    assert client.post(path + "/evaluate", json=data, headers=h).json() == job.json()
    # Avoid picking up other tests' rule jobs.
    monkeypatch.setattr(db, "EID", "only-judge")
    lease = worker.claim(rt.eid)
    assert lease and lease.trace_id == t
    ctx = judge.build_step(spans, "0000000000000003")
    assert rt.invoke(ctx, lease) == rt.invoke(ctx, lease)
    assert len(fake.calls) == 2
    assert worker.process(lease, rt)
    result = client.get(path + "?evaluator=" + rt.eid).json()["result"]
    assert result["judge"]["review_required"]
    assert result["attribution_state"] == "candidate"
    assert len(fake.calls) == 3 and "CANARY" not in str(fake.calls)
    assert any(v.get("error_code") == "call_limit" for v in result["judge"]["findings"])
    with db.engine.connect() as c:
        assert (
            db.sql(
                c,
                "SELECT count(*) FROM judge_attempts WHERE trace_id=:t AND used_tokens=27 AND state='validated'",
                t=t,
            ).scalar_one()
            == 2
        )
        assert (
            db.sql(
                c,
                "SELECT count(*) FROM verdicts WHERE trace_id=:t AND source='gemini'",
                t=t,
            ).scalar_one()
            == 4
        )
        report = accounting.usage(c, t, 1)
        assert accounting.usage(c, t, 1, rt.eid) == report
        assert accounting.usage(c, t, 1, "different-evaluator")["attempts"] == 0
        assert report["provider_timed_attempts"] == report["attempts"] == 2
        assert report["provider_tokens"] == 54
        assert report["cost_usd"] == pytest.approx(0.000068)
        assert "offline-test" not in str(
            db.sql(
                c, "SELECT config FROM evaluators WHERE id=:e", e=rt.eid
            ).scalar_one()
        )
