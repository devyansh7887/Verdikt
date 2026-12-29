"""Exercise real PostgreSQL row locks, leases, rollback and revision fencing."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any
from uuid import uuid4

import pytest
from app import db, worker
from app.db import engine, merge, sql
from app.ingest import decode
from app.rules import evaluate
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def batch(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    # Isolate the queue from other integration tests using an independent evaluator identity.
    config = {**db.CONFIG, "test": uuid4().hex}
    monkeypatch.setattr(db, "CONFIG", config)
    monkeypatch.setattr(db, "EID", db.digest(config))
    raw = (Path(__file__).resolve().parents[2] / "fixtures/wrong-target.json").read_bytes()
    spans, rejected = decode(raw, "application/json", True)
    assert rejected == 0
    trace = uuid4().hex
    return [dict(s, trace_id=trace) for s in spans]


def due() -> None:
    with engine.begin() as c:
        sql(c, "UPDATE jobs SET next_attempt=now() WHERE evaluator_id=:e", e=db.EID)


def expire(lease: worker.Lease) -> None:
    with engine.begin() as c:
        sql(c, "UPDATE jobs SET lease_until=now()-interval '1 second' WHERE id=:id", id=lease.id)


def queued(batch: list[dict[str, Any]]) -> worker.Lease:
    with engine.begin() as c:
        assert merge(c, batch)["accepted"] == len(batch)
    due()
    lease = worker.claim()
    assert lease
    return lease


def test_concurrent_claims_and_durable_results(batch: list[dict[str, Any]]) -> None:
    with engine.begin() as c:
        merge(c, batch)
        assert sql(
            c,
            "SELECT next_attempt-now()=interval '10 seconds' FROM jobs WHERE evaluator_id=:e",
            e=db.EID,
        ).scalar_one()
    assert worker.claim() is None
    due()
    barrier = Barrier(4)

    def race() -> worker.Lease | None:
        barrier.wait(timeout=10)
        return worker.claim()

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(race) for _ in range(4)]
        leases = [lease for job in futures if (lease := job.result())]
    assert len(leases) == 1
    lease = leases[0]
    assert worker.process(lease)
    assert worker.claim() is None
    assert not worker.publish(lease, evaluate(batch), 0)
    with engine.connect() as c:
        assert sql(c, "SELECT count(*) FROM verdicts WHERE evaluator_id=:e", e=db.EID).scalar_one() == 4
        result = sql(c, "SELECT result FROM run_results WHERE evaluator_id=:e", e=db.EID).scalar_one()
        assert result == evaluate(batch)


def test_skip_locked_and_incomplete_delay(batch: list[dict[str, Any]]) -> None:
    second = uuid4().hex
    with engine.begin() as c:
        merge(c, batch)
        merge(c, [dict(batch[0], trace_id=second)])
        assert sql(
            c, "SELECT next_attempt-now()=interval '120 seconds' FROM jobs WHERE trace_id=:t", t=second
        ).scalar_one()
    due()
    with engine.begin() as c:
        sql(c, "SELECT id FROM jobs WHERE trace_id=:t FOR UPDATE", t=batch[0]["trace_id"])
        lease = worker.claim()
        assert lease and lease.trace_id == second
        assert worker.process(lease)
    assert worker.claim() is not None


def test_expired_lease_and_recovery(batch: list[dict[str, Any]]) -> None:
    first = queued(batch)
    assert worker.renew(first)
    expire(first)
    assert not worker.renew(first)
    assert not worker.publish(first, evaluate(batch), 1)
    second = worker.claim()
    assert second and second.lease_token != first.lease_token and second.attempts == 2
    worker.fail(first)
    assert not worker.renew(first)
    assert not worker.publish(first, evaluate(batch), 1)
    assert worker.process(second)


def test_late_parent_supersedes_active_worker(batch: list[dict[str, Any]]) -> None:
    old = queued([s for s in batch if s["parent_id"]])
    with engine.begin() as c:
        assert merge(c, batch)["accepted"] == 1
        assert len(db.snapshot(c, old.trace_id, old.revision)) == 4
        assert sql(c, "SELECT state FROM jobs WHERE id=:id", id=old.id).scalar_one() == "superseded"
    assert not worker.renew(old)
    assert not worker.publish(old, evaluate(batch), 1)
    due()
    new = worker.claim()
    assert new and new.revision == 2
    assert worker.process(new)


def test_rollback_between_result_and_verdict_writes(batch: list[dict[str, Any]]) -> None:
    lease = queued(batch)
    invalid = evaluate(batch)
    invalid["verdicts"][-1]["span_id"] = "f" * 16
    with pytest.raises(IntegrityError):
        worker.publish(lease, invalid, 1)
    with engine.connect() as c:
        assert sql(c, "SELECT state FROM jobs WHERE id=:id", id=lease.id).scalar_one() == "running"
        assert (
            sql(c, "SELECT count(*) FROM run_results WHERE evaluator_id=:e", e=db.EID).scalar_one() == 0
        )
    expire(lease)
    retry = worker.claim()
    assert retry and worker.process(retry)


def test_crash_on_final_attempt(batch: list[dict[str, Any]]) -> None:
    lease = queued(batch)
    for attempt in (2, 3):
        expire(lease)
        retry = worker.claim()
        assert retry and retry.attempts == attempt
        lease = retry
    expire(lease)
    assert worker.claim() is None
    with engine.connect() as c:
        assert sql(c, "SELECT state,error,attempts FROM jobs WHERE id=:id", id=lease.id).one() == (
            "failed",
            "lease_expired",
            3,
        )


def test_exception_retry_is_bounded_and_sanitized(
    batch: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken(_: Any) -> None:
        raise RuntimeError("private-canary")

    monkeypatch.setattr(worker, "evaluate", broken)
    lease = queued(batch)
    for n in range(1, 4):
        assert not worker.process(lease)
        with engine.connect() as c:
            row = sql(
                c, "SELECT state,error,next_attempt>now() FROM jobs WHERE id=:id", id=lease.id
            ).one()
            assert row == ("failed" if n == 3 else "pending", "evaluation_failed", True)
        assert worker.claim() is None
        if n < 3:
            due()
            retry = worker.claim()
            assert retry
            lease = retry
    assert "private-canary" not in caplog.text


def test_heartbeat_renews_while_evaluating(
    batch: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from threading import Event

    lease = queued(batch)
    evaluating = Event()
    renewed = Event()
    original = worker.renew

    def refresh(current: worker.Lease) -> bool:
        successful = original(current)
        if successful and evaluating.is_set():
            renewed.set()
        return successful

    def slow(spans: list[dict[str, Any]]) -> dict[str, Any]:
        evaluating.set()
        assert renewed.wait(timeout=5)
        return evaluate(spans)

    monkeypatch.setattr(worker, "HEARTBEAT_SECONDS", 0.02)
    monkeypatch.setattr(worker, "evaluate", slow)
    monkeypatch.setattr(worker, "renew", refresh)
    assert worker.process(lease)
    assert renewed.is_set()


def test_finished_revision_remains_readable_after_late_input(batch: list[dict[str, Any]]) -> None:
    old = queued(batch)
    assert worker.process(old)
    with engine.begin() as c:
        extra: dict[str, Any] = dict(
            batch[0], span_id="e" * 16, name="late", tool="inspect", depends_on=[]
        )
        assert merge(c, [extra])["accepted"] == 1
    due()
    new = worker.claim()
    assert new and new.revision == old.revision + 1
    assert worker.process(new)
    with engine.connect() as c:
        assert sql(
            c,
            "SELECT revision,result->>'span_count' FROM run_results WHERE trace_id=:t ORDER BY revision",
            t=old.trace_id,
        ).all() == [(1, "5"), (2, "6")]
