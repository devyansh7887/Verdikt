"""Opt-in worker runtime. The ordinary rules path has no provider dependency."""

from __future__ import annotations

import json
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from psycopg.types.json import Jsonb
from sqlalchemy import Connection

from . import accounting, db, judge
from .db import sql

if TYPE_CHECKING:
    from .worker import Lease


@dataclass(frozen=True)
class Settings:
    mode: str = "off"
    approved: bool = False
    external: bool = False
    key: str = field(default="", repr=False)
    model: str = ""
    datasets: frozenset[str] = frozenset()
    daily: int = 0
    calls: int = 20
    input_price: str | None = None
    output_price: str | None = None

    @classmethod
    def read(cls) -> Settings:
        def limit(name: str, default: str) -> int:
            try:
                return max(0, min(int(os.getenv(name, default)), 10**12))
            except ValueError:
                return 0

        return cls(
            os.getenv("JUDGE_MODE", "off"),
            os.getenv("VERDIKT_PAID_APPROVAL") == "true",
            os.getenv("ALLOW_EXTERNAL_CONTENT") == "true",
            os.getenv("GEMINI_API_KEY", "").strip(),
            os.getenv("GEMINI_MODEL", "").strip(),
            frozenset(
                x.strip()
                for x in os.getenv("JUDGE_DATASETS", "").split(",")
                if x.strip()
            ),
            limit("DAILY_TOKEN_LIMIT", "0"),
            limit("MAX_CALLS_PER_RUN", "20"),
            accounting.rate(os.getenv("JUDGE_INPUT_USD_PER_MILLION", "")),
            accounting.rate(os.getenv("JUDGE_OUTPUT_USD_PER_MILLION", "")),
        )

    def blocked(self) -> str:
        if self.mode == "off":
            return "off"
        if self.mode != "gemini":
            return "invalid_mode"
        if not self.approved:
            return "approval_required"
        if not self.external or not self.datasets:
            return "content_disabled"
        if not self.key:
            return "missing_key"
        if not re.fullmatch(r"gemini-[a-zA-Z0-9._-]+", self.model):
            return "missing_model"
        if not self.daily or not self.calls:
            return "budget_exhausted"
        return ""

    def config(self) -> dict:
        return {
            **db.CONFIG,
            "judge": "gemini",
            "model": self.model,
            "prompt_hash": judge.PROMPT_HASH,
            "schema": judge.SCHEMA_VERSION,
            "datasets": sorted(self.datasets),
            "daily": self.daily,
            "calls": self.calls,
            "max_output_tokens": judge.MAX_OUTPUT_TOKENS,
            "profile": "local-then-retrospective-v2",
            "input_per_million": self.input_price,
            "output_per_million": self.output_price,
        }


def readiness(c: Connection) -> dict:
    row = sql(
        c,
        """SELECT evaluator_id,reason,seen_at>now()-interval '2 minutes' AS fresh
       FROM judge_runtime""",
    ).first()
    reason = Settings.read().blocked()
    if not reason:
        reason = (
            row.reason
            if row
            and row.fresh
            and row.evaluator_id == db.digest(Settings.read().config())
            else "worker_unavailable"
        )
    return {
        "judge": "off" if reason == "off" else "disabled" if reason else "gemini",
        "judge_reason": reason or "ready",
        "judge_ready": not reason,
        "judge_evaluator_id": row.evaluator_id if row and not reason else None,
    }


def charge(ctx: judge.Context) -> int:
    # Conservative reservation for UTF-8 content, schema, framing and bounded generation.
    return (
        len(json.dumps(judge.request_body(ctx), ensure_ascii=True).encode())
        + judge.MAX_OUTPUT_TOKENS
        + 512
    )


class Runtime:
    def __init__(self, cfg: Settings, transport: Callable | None = None) -> None:
        self.cfg = cfg
        self.config = cfg.config()
        self.eid = db.digest(self.config)
        self.reason = cfg.blocked()
        self.transport = transport
        self.last_seen = 0.0

    def announce(self) -> None:
        with db.engine.begin() as c:
            sql(
                c,
                "INSERT INTO evaluators VALUES (:e,:d) ON CONFLICT DO NOTHING",
                e=self.eid,
                d=Jsonb(self.config),
            )
            sql(
                c,
                """INSERT INTO judge_runtime(evaluator_id,reason) VALUES (:e,:r)
            ON CONFLICT(singleton) DO UPDATE SET evaluator_id=:e,reason=:r,seen_at=now()""",
                e=self.eid,
                r=self.reason,
            )
        self.last_seen = time.monotonic()

    def start(self) -> None:
        if self.reason:
            self.announce()
            return
        self.reason = "probing"
        self.announce()
        try:
            if self.transport is None:
                self.transport = judge.Gemini(
                    self.cfg.key, self.cfg.model, approved=self.cfg.approved
                )
            ctx = judge.build_probe()
            raw = self.invoke(ctx, None)
            self.reason = (
                "" if judge.validate(ctx, raw)["status"] == "pass" else "probe_failed"
            )
        except judge.JudgeError as err:
            self.reason = "probe_" + err.code
        except Exception:  # noqa: BLE001 - safe status only, never expose credentials
            self.reason = "probe_failed"
        self.announce()

    def reserve(self, ctx: judge.Context, key: str, lease: Lease | None) -> int:
        amount = charge(ctx)
        with db.engine.begin() as c:
            if lease:
                row = sql(
                    c,
                    """SELECT r.revision,r.meta FROM runs r JOIN jobs j USING(trace_id,revision)
                    WHERE r.trace_id=:t AND j.id=:id AND j.state='running' AND j.lease_token=:token
                    AND j.evaluator_id=:e AND j.lease_until>clock_timestamp()
                    AND NOT EXISTS(SELECT FROM reviews v WHERE v.trace_id=r.trace_id AND v.closed_at IS NULL AND NOT v.training)
                    FOR UPDATE OF r""",
                    t=lease.trace_id,
                    id=lease.id,
                    token=lease.lease_token,
                    e=self.eid,
                ).first()
                if not row or row.revision != lease.revision:
                    raise judge.JudgeError("stale_job")
                if (
                    row.meta.get("dataset_version") not in self.cfg.datasets
                    or row.meta.get("dataset_version") == "historical"
                ):
                    raise judge.JudgeError("dataset_denied")
                if (
                    sql(
                        c,
                        "SELECT count(*) FROM judge_attempts WHERE trace_id=:t",
                        t=lease.trace_id,
                    ).scalar_one()
                    >= self.cfg.calls
                ):
                    raise judge.JudgeError("call_limit")
            day = sql(
                c, "SELECT (clock_timestamp() AT TIME ZONE 'UTC')::date"
            ).scalar_one()
            sql(c, "INSERT INTO judge_days VALUES (:d,0) ON CONFLICT DO NOTHING", d=day)
            if not sql(
                c,
                "UPDATE judge_days SET charged=charged+:n WHERE day=:d AND charged+:n<=:cap",
                n=amount,
                d=day,
                cap=self.cfg.daily,
            ).rowcount:
                raise judge.JudgeError("budget_exhausted")
            return int(
                sql(
                    c,
                    """INSERT INTO judge_attempts(evaluator_id,trace_id,revision,job_id,span_id,kind,input_hash,state,day,reserved)
                VALUES (:e,:t,:r,:job,:s,:kind,:h,'reserved',:d,:n) RETURNING id""",
                    e=self.eid,
                    t=lease.trace_id if lease else None,
                    r=lease.revision if lease else None,
                    job=lease.id if lease else None,
                    s=ctx.target,
                    kind=ctx.kind if lease else "probe",
                    h=key,
                    d=day,
                    n=amount,
                ).scalar_one()
            )

    def invoke(self, ctx: judge.Context, lease: Lease | None) -> dict:
        if self.cfg.blocked() or self.transport is None or (lease and self.reason):
            raise judge.JudgeError(self.reason or "disabled")
        if not lease and (self.reason != "probing" or ctx != judge.build_probe()):
            raise judge.JudgeError("disabled")
        key = db.digest(judge.request_body(ctx))
        args = {
            "e": self.eid,
            "t": lease.trace_id if lease else None,
            "r": lease.revision if lease else None,
            "h": key,
        }
        if lease:
            with db.engine.connect() as c:
                cached = sql(
                    c,
                    "SELECT response FROM judge_cache WHERE trace_id=:t AND revision=:r AND evaluator_id=:e AND input_hash=:h",
                    **args,
                ).scalar()
            if cached is not None:
                judge.validate(ctx, cached)
                return cached
        attempt = self.reserve(ctx, key, lease)
        start = time.monotonic()
        state = "provider_error"
        try:
            raw = self.transport(ctx)
            judge.validate(ctx, raw)
            state = "validated"
        except judge.JudgeError as err:
            state = err.code
            raise
        except Exception:  # noqa: BLE001 - no private provider exceptions cross boundary
            raise judge.JudgeError("provider_error") from None
        finally:
            latency = (time.monotonic() - start) * 1000
            usage = getattr(self.transport, "last_usage", {}) or {}
            used = usage.get("totalTokenCount")
            if type(used) != int or not 0 < used < 2**63:
                used = None
            with db.engine.begin() as c:
                record = sql(
                    c,
                    """UPDATE judge_attempts SET state=:state,latency_ms=:ms,used_tokens=:used,billing=:billing
                    WHERE id=:id RETURNING reserved,day""",
                    id=attempt,
                    state=state,
                    ms=latency,
                    billing=Jsonb(
                        accounting.bill(
                            usage, self.cfg.input_price, self.cfg.output_price
                        )
                    ),
                    used=used,
                ).first()
                if record and used:
                    sql(
                        c,
                        "UPDATE judge_days SET charged=charged+:delta WHERE day=:d",
                        delta=used - record.reserved,
                        d=record.day,
                    )
                if record and lease and state == "validated":
                    sql(
                        c,
                        "INSERT INTO judge_cache VALUES (:t,:r,:e,:h,:response) ON CONFLICT DO NOTHING",
                        **args,
                        response=Jsonb(raw),
                    )
        return raw

    def annotate(self, lease: Lease, spans: list[dict], rules: dict) -> None:
        findings = []

        def assess(ctx: judge.Context) -> dict:
            result = judge.run(ctx, lambda context: self.invoke(context, lease))
            result["omitted"] = ctx.omitted
            return result

        for local in rules["verdicts"]:
            sid = local["span_id"]
            result = assess(judge.build_step(spans, sid))
            result["needs_review"] = bool(result.get("needs_review")) or (
                result["status"] in ("pass", "fail")
                and local["status"] in ("pass", "fail")
                and (result["status"], result.get("category"))
                != (local["status"], local.get("category"))
            )
            if result["status"] == "fail":
                result["relevance"] = assess(judge.build_relevance(spans, sid))
            findings.append(result)
        rules["judge"] = {
            "model": self.cfg.model,
            "evaluator_id": self.eid,
            "findings": findings,
            "config": self.config,
            "review_required": any(f["needs_review"] for f in findings),
        }
