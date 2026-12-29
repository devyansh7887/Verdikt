"""Only a local harness can attest checks. No HTTP signing endpoint."""

import hmac
import os
import re

from psycopg.types.json import Jsonb
from sqlalchemy import Connection

from .db import EID, digest, engine, sql


def signature(data: dict) -> str:
    secret = os.environ["RECEIPT_KEY"].encode()
    if len(secret) < 32:
        raise ValueError("Missing local receipt key")
    return hmac.digest(secret, digest(data).encode(), "sha256").hex()


def snapshot_hash(c: Connection, t: str, r: int) -> str:
    rows = sql(
        c,
        "SELECT span_id,content_hash FROM spans WHERE trace_id=:t AND added_revision<=:r",
        t=t,
        r=r,
    )
    return digest({a: b for a, b in rows})


def verify(c: Connection, t: str, r: int) -> dict:
    row = sql(
        c,
        "SELECT payload,signature FROM receipts WHERE trace_id=:t AND revision=:r",
        t=t,
        r=r,
    ).first()
    if not row:
        return {}
    d = row.payload
    if not hmac.compare_digest(signature(d), row.signature) or (
        d["trace_id"],
        d["revision"],
        d["snapshot"],
    ) != (t, r, snapshot_hash(c, t, r)):
        raise ValueError("Invalid receipt")
    return d


def store(c: Connection, data: dict, sig: str) -> None:
    if not hmac.compare_digest(signature(data), sig):
        raise ValueError("Invalid signature")
    t, r = data["trace_id"], data["revision"]
    run = sql(
        c, "SELECT revision,meta FROM runs WHERE trace_id=:t FOR UPDATE", t=t
    ).first()
    if (
        not run
        or run.revision != r
        or run.meta["completeness"] != "complete"
        or (run.meta.get("dataset_version") or "").startswith(
            ("historical", "synthetic")
        )
    ):
        raise ValueError("Ineligible snapshot")
    if (
        data["status"] not in ("pass", "fail", "unknown")
        or not re.fullmatch("[a-f0-9]{64}", data["evidence"])
        or not re.fullmatch("[A-Za-z0-9._-]{1,128}", data["check_id"])
    ):
        raise ValueError("Invalid check")
    if data["snapshot"] != snapshot_hash(c, t, r):
        raise ValueError("Snapshot mismatch")
    old = verify(c, t, r)
    if old:
        if old != data:
            raise ValueError("Conflicting check")
        return
    if sql(c, "SELECT 1 FROM reviews WHERE trace_id=:t", t=t).first():
        raise ValueError("Frozen review")
    sql(
        c,
        "INSERT INTO receipts(trace_id,revision,payload,signature) VALUES (:t,:r,:d,:s)",
        t=t,
        r=r,
        d=Jsonb(data),
        s=sig,
    )
    for table in ("runs", "snapshots"):
        sql(
            c,
            f"UPDATE {table} SET meta=meta || CAST(:m AS jsonb) WHERE trace_id=:t AND revision=:r",
            m=Jsonb(
                {
                    "outcome": data["status"],
                    "check_id": data["check_id"],
                    "check": {
                        "source": "Local harness",
                        "trusted": True,
                        "status": data["status"],
                        "digest": data["evidence"],
                    },
                }
            ),
            t=t,
            r=r,
        )
    # Outcome is separate from immutable received spans. Fence any in-flight rule job.
    sql(
        c,
        "DELETE FROM run_results WHERE trace_id=:t AND revision=:r AND evaluator_id=:e",
        t=t,
        r=r,
        e=EID,
    )
    sql(
        c,
        "UPDATE jobs SET state='pending',attempts=0,lease_token=NULL,lease_until=NULL,error=NULL WHERE trace_id=:t AND revision=:r AND evaluator_id=:e",
        t=t,
        r=r,
        e=EID,
    )


def record(
    trace_id: str, revision: int, check_id: str, status: str, evidence: str
) -> None:
    with engine.begin() as c:
        d = {
            "trace_id": trace_id,
            "revision": revision,
            "check_id": check_id,
            "status": status,
            "evidence": evidence,
            "snapshot": snapshot_hash(c, trace_id, revision),
        }
        store(c, d, signature(d))


def import_signed(doc: dict) -> None:
    with engine.begin() as c:
        store(c, doc["payload"], doc["signature"])
