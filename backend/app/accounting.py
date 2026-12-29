"""Record attempt-time USD estimates. Missing, cached or complex usage stays unknown."""

import re
from decimal import Decimal

from sqlalchemy import Connection

from .db import sql


def rate(value: str) -> str | None:
    if not re.fullmatch(r"(?:0|[1-9]\d{0,5})(?:\.\d{1,8})?", value):
        return None
    return value


def bill(usage: dict, incoming: str | None, outgoing: str | None) -> dict:
    """Flat uncached text rates, USD per million tokens. Reject unreconciled totals."""
    counts = {
        key: value
        for key, value in usage.items()
        if key
        in {
            "promptTokenCount",
            "candidatesTokenCount",
            "thoughtsTokenCount",
            "totalTokenCount",
            "cachedContentTokenCount",
            "toolUsePromptTokenCount",
        }
        and type(value) is int
        and 0 <= value < 2**63
    }
    record: dict = {
        "usage": counts,
        "input_per_million": incoming,
        "output_per_million": outgoing,
        "estimated_usd": None,
    }
    prompt = counts.get("promptTokenCount")
    answer = counts.get("candidatesTokenCount")
    if (
        prompt is None
        or answer is None
        or not incoming
        or not outgoing
        or counts.get("cachedContentTokenCount")
        or counts.get("toolUsePromptTokenCount")
        or len(counts) != len(usage)
    ):
        return record
    output = answer + counts.get("thoughtsTokenCount", 0)
    if prompt + output == counts.get("totalTokenCount") and prompt + output > 0:
        record["estimated_usd"] = str(
            (Decimal(incoming) * prompt + Decimal(outgoing) * output) / 1_000_000
        )
    return record


def usage(c: Connection, t: str, r: int, evaluator: str | None = None) -> dict:
    """Scope a scored result to its evaluator. Retain unscored failed attempts."""
    row = sql(
        c,
        """
        SELECT count(*) AS attempts, count(latency_ms) AS timed,
               avg(latency_ms) AS mean,
               CASE WHEN count(used_tokens)=count(*) THEN coalesce(sum(used_tokens),0) END AS tokens,
               CASE WHEN count(billing->>'estimated_usd')=count(*) THEN
                 coalesce(sum((billing->>'estimated_usd')::numeric),0) END AS usd
        FROM judge_attempts WHERE trace_id=:t AND revision=:r
          AND (CAST(:e AS text) IS NULL OR evaluator_id=:e)
    """,
        e=evaluator,
        t=t,
        r=r,
    ).one()
    return {
        "attempts": row.attempts,
        "provider_latency_ms": row.mean,
        "provider_timed_attempts": row.timed,
        "provider_tokens": None if row.tokens is None else int(row.tokens),
        "cost_usd": None if row.usd is None else float(row.usd),
    }
