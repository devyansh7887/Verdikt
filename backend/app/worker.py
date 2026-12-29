"""Run with python -m app.worker. No transaction remains open during evaluation."""

from __future__ import annotations

import logging
import secrets
import signal
from dataclasses import asdict, dataclass
from threading import Event, Thread
from time import monotonic, perf_counter
from typing import Any

from psycopg.types.json import Jsonb
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import db, provider, receipts
from app.db import sql
from app.rules import evaluate

LOG = logging.getLogger("verdikt.worker")
MAX_ATTEMPTS = 3
HEARTBEAT_SECONDS = 20


@dataclass(frozen=True)
class Lease:
    id: int
    trace_id: str
    revision: int
    evaluator_id: str
    attempts: int
    lease_token: str


def claim(judge_id: str | None = None) -> Lease | None:
    """Claim one due or abandoned job, including crashes on the final attempt."""
    with db.engine.begin() as c:
        row = (
            sql(
                c,
                """
            WITH due AS (
              SELECT id FROM jobs
              WHERE (evaluator_id=:evaluator OR evaluator_id=:judge)
                AND ((state='pending' AND next_attempt<=now())
                  OR (state='running' AND lease_until<=now()))
              ORDER BY next_attempt,id
              FOR UPDATE SKIP LOCKED LIMIT 1
            )
            UPDATE jobs AS j
            SET state=CASE WHEN attempts>=:limit THEN 'failed' ELSE 'running' END,
                error=CASE WHEN attempts>=:limit THEN 'lease_expired' END,
                attempts=least(attempts+1,:limit),
                lease_token=CASE WHEN attempts<:limit THEN :token END,
                lease_until=CASE WHEN attempts<:limit THEN clock_timestamp()+interval '60 seconds' END
            FROM due WHERE j.id=due.id
            RETURNING j.id,trace_id,revision,evaluator_id,attempts,lease_token
            """,
                evaluator=db.EID,
                judge=judge_id,
                limit=MAX_ATTEMPTS,
                token=secrets.token_hex(16),
            )
            .mappings()
            .first()
        )
        return Lease(**row) if row and row["lease_token"] else None


# A stale worker must never renew, retry or finish another worker's lease.
_OWNED = """
    WHERE id=:id AND state='running' AND lease_token=:lease_token
      AND lease_until>clock_timestamp() AND revision=:revision
      AND evaluator_id=:evaluator_id AND trace_id=:trace_id
"""


def renew(lease: Lease) -> bool:
    with db.engine.begin() as c:
        return (
            sql(
                c,
                "UPDATE jobs SET lease_until=clock_timestamp()+interval '60 seconds' "
                + _OWNED,
                **asdict(lease),
            ).rowcount
            == 1
        )


def _heartbeat(lease: Lease, stop: Event) -> None:
    while not stop.wait(HEARTBEAT_SECONDS):
        try:
            if not renew(lease):
                return
        except SQLAlchemyError:
            LOG.warning('{"event":"heartbeat_failed","job":%d}', lease.id)


def fail(lease: Lease) -> None:
    """Persist a bounded error code only. No trace data or exception text."""
    delay = 2**lease.attempts + secrets.randbelow(1000) / 1000
    with db.engine.begin() as c:
        sql(
            c,
            """
            UPDATE jobs SET state=:state,error='evaluation_failed',lease_until=NULL,lease_token=NULL,
                next_attempt=clock_timestamp()+make_interval(secs=>:delay)
            """
            + _OWNED,
            **asdict(lease),
            delay=delay,
            state="failed" if lease.attempts >= MAX_ATTEMPTS else "pending",
        )


def publish(lease: Lease, result: dict[str, Any], latency_ms: float) -> bool:
    """Fence against both new input and replacement workers in one transaction."""
    args = asdict(lease)
    with db.engine.begin() as c:
        # Same lock order as merge. A concurrent revision either wins first or supersedes us later.
        revision = sql(
            c, "SELECT revision FROM runs WHERE trace_id=:trace_id FOR UPDATE", **args
        ).scalar()
        if revision != lease.revision:
            return False
        changed = sql(
            c,
            """
            UPDATE jobs SET state='done',lease_token=NULL,lease_until=NULL,error=NULL
            """
            + _OWNED,
            **args,
        )
        if changed.rowcount != 1:
            return False
        sql(
            c,
            """
            INSERT INTO run_results
                (trace_id,revision,evaluator_id,candidate_id,attribution_state,result,latency_ms)
            VALUES (:trace_id,:revision,:evaluator_id,:candidate,:attribution,:result,:latency)
            """,
            **args,
            candidate=result["candidate_id"],
            attribution=result["attribution_state"],
            result=Jsonb(result),
            latency=latency_ms,
        )
        findings = [dict(v, source="rules") for v in result["verdicts"]]
        findings.extend(
            dict(v, source="gemini")
            for v in result.get("judge", {}).get("findings", [])
        )
        if findings:
            c.execute(
                text("""
                INSERT INTO verdicts
                  (trace_id,revision,evaluator_id,span_id,source,status,category,evidence,reason)
                VALUES (:trace_id,:revision,:evaluator_id,:span_id,:source,:status,:category,:evidence,:reason)
                """),
                [{**args, **v, "evidence": Jsonb(v["evidence"])} for v in findings],
            )
        return True


def process(lease: Lease, runtime: provider.Runtime | None = None) -> bool:
    stop = Event()
    thread = Thread(target=_heartbeat, args=(lease, stop), daemon=True)
    thread.start()
    try:
        with db.engine.connect() as c:
            spans = db.snapshot(c, lease.trace_id, lease.revision)
            receipt = receipts.verify(c, lease.trace_id, lease.revision)
        if receipt:
            spans = [
                {**s, "outcome": receipt["status"]} if not s.get("parent_id") else s
                for s in spans
            ]
        start = perf_counter()
        result = evaluate(spans)
        if lease.evaluator_id != db.EID:
            if runtime is None or runtime.eid != lease.evaluator_id:
                raise ValueError("Unexpected evaluator")
            runtime.annotate(lease, spans, result)
        return publish(lease, result, (perf_counter() - start) * 1000)
    except Exception:  # noqa: BLE001 - isolate each job and suppress private exception text.
        LOG.warning(
            '{"event":"evaluation_failed","job":%d,"attempt":%d}',
            lease.id,
            lease.attempts,
        )
        fail(lease)
        return False
    finally:
        stop.set()
        thread.join()


def main() -> None:
    shutdown = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: shutdown.set())
    runtime = provider.Runtime(provider.Settings.read())
    runtime.start()
    while not shutdown.is_set():
        try:
            if monotonic() - runtime.last_seen >= 30:
                runtime.announce()
            lease = claim(runtime.eid)
            if lease:
                process(lease, runtime)
            else:
                shutdown.wait(0.5)
        except SQLAlchemyError:
            LOG.warning('{"event":"database_unavailable"}')
            shutdown.wait(2)


if __name__ == "__main__":
    main()
