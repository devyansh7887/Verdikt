"""Real PostgreSQL transaction boundaries and OTLP normalization regressions."""

from __future__ import annotations

import asyncio
import gzip
import json
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from secrets import token_hex
from threading import Barrier
from typing import Any

import pytest
from app.db import engine, merge, snapshot, sql
from app.ingest import JSON, LIMIT, TooLarge, body, decode

Row = dict[str, Any]
START = 1800000000000000123


def wire(t: str, i: str, **extra: Any) -> Row:
    return {
        "traceId": t,
        "spanId": i,
        "name": "read",
        "startTimeUnixNano": str(START),
        "endTimeUnixNano": str(START + 1),
        **extra,
    }


def envelope(*spans: Row) -> bytes:
    return json.dumps({"resourceSpans": [{"scopeSpans": [{"spans": spans}]}]}).encode()


def normalized(*spans: Row) -> list[Row]:
    rows, bad = decode(envelope(*spans), JSON)
    assert bad == 0
    return rows


def attr(key: str, text: str) -> Row:
    return {"key": key, "value": {"stringValue": text}}


def test_reject_bad_spans_only() -> None:
    t, i = token_hex(16), token_hex(8)
    invalid = [
        wire("0" * 32, i),
        wire(t, "0" * 16),
        wire(t, i[:15]),
        wire("g" * 32, i),
        wire(t, i, parentSpanId=i),
        wire(t, i, endTimeUnixNano=str(START - 1)),
        wire(t, i, kind="SPAN_KIND_SERVER"),
        wire(t, i, kind=123),
        wire(t, i, status={"code": 3}),
        wire(t, i, attributes=[attr("verdikt.depends_on", json.dumps([i]))]),
        wire(t, i, attributes=[attr("verdikt.dataset_version", "historical")]),
        wire(t, i, attributes=[attr("verdikt.outcome", "maybe")]),
    ]
    rows, bad = decode(envelope(*invalid, wire(t, i, extensionField=True)), JSON)
    assert bad == len(invalid)
    assert len(rows) == 1 and rows[0]["start_ns"] == START


def test_envelope_and_batch_limit() -> None:
    for payload in (
        b"[]",
        b'{"resourceSpans":{}}',
        b'{"resourceSpans":[{"scopeSpans":{}}]}',
    ):
        with pytest.raises(ValueError):
            decode(payload, JSON)
    with pytest.raises(TooLarge):
        decode(envelope(*([{}] * 513)), JSON)


class GzipBody:
    def __init__(self, data: bytes):
        self.data = data
        self.headers = {"content-encoding": "gzip"}

    async def stream(self) -> AsyncIterator[bytes]:
        for offset in range(0, len(self.data), 17):
            yield self.data[offset : offset + 17]


def test_streamed_gzip_limit() -> None:
    data = gzip.compress(b"A" * LIMIT)
    assert len(asyncio.run(body(GzipBody(data)))) == LIMIT
    with pytest.raises(TooLarge):
        asyncio.run(body(GzipBody(gzip.compress(b"A" * (LIMIT + 1)))))
    with pytest.raises(ValueError):
        asyncio.run(body(GzipBody(data[:-1])))
    with pytest.raises(ValueError):
        asyncio.run(body(GzipBody(data + data)))


def test_resource_scope_links_and_anyvalue() -> None:
    t, other = token_hex(16), token_hex(16)
    i, j = token_hex(8), token_hex(8)
    data = {
        "resourceSpans": [
            {
                "resource": {"attributes": [attr("service.name", "one")]},
                "scopeSpans": [
                    {"scope": {"name": "scope-a"}, "spans": [wire(t, i)]},
                    {
                        "scope": {"name": "scope-b"},
                        "spans": [
                            wire(
                                t,
                                j,
                                links=[
                                    {"traceId": t, "spanId": i},
                                    {"traceId": other, "spanId": j},
                                ],
                                attributes=[
                                    {
                                        "key": "verdikt.attempt",
                                        "value": {"intValue": "2"},
                                    },
                                    {
                                        "key": "gen_ai.tool.call.arguments",
                                        "value": {
                                            "kvlistValue": {
                                                "values": [
                                                    attr("path", "a.py"),
                                                    attr("authorization", "CANARY"),
                                                ]
                                            }
                                        },
                                    },
                                ],
                            )
                        ],
                    },
                ],
            },
            {
                "resource": {"attributes": [attr("service.name", "two")]},
                "scopeSpans": [{"spans": [wire(other, j)]}],
            },
        ]
    }
    rows, bad = decode(json.dumps(data).encode(), JSON, capture=True)
    assert bad == 0 and [s["service"] for s in rows] == ["one", "one", "two"]
    assert rows[1]["scope"] == "scope-b" and rows[1]["attempt"] == 2
    assert rows[1]["depends_on"] == [i] and len(rows[1]["links"]) == 2
    assert json.loads(rows[1]["input"]) == {"path": "a.py"}


def test_capture_policy_and_persisted_redaction(
    caplog: pytest.LogCaptureFixture,
) -> None:
    t, i = token_hex(16), token_hex(8)
    secret = "CANARY"
    nested = {
        "safe": "ok",
        "password": secret,
        "messages": [
            {"role": "analysis", "content": secret},
            {"type": "thinking", "text": secret},
        ],
        "analysis": secret,
        "embedded": json.dumps({"api_key": secret}),
        "headers": {"authorization": secret},
        "mail": "CANARY@example.org",
        "home": "/Users/CANARY/proj",
        "credential": "Bearer CANARY",
    }
    raw = envelope(
        wire(
            t,
            i,
            attributes=[
                attr("gen_ai.tool.call.arguments", json.dumps(nested)),
                attr("gen_ai.tool.call.result", "猫 " * 5000),
                attr("verdikt.task", "synthetic task"),
                attr("custom.private", secret),
            ],
        )
    )
    default, bad = decode(raw, JSON)
    assert not bad and not ({"input", "output", "task"} & default[0].keys())
    rows, bad = decode(raw, JSON, capture=True)
    assert not bad and json.loads(rows[0]["input"])["safe"] == "ok"
    assert "output" in rows[0]["truncated"] and len(rows[0]["output"].encode()) <= 16384
    with engine.begin() as c:
        result = merge(c, rows)
        stored = snapshot(c, t, 1)
        assert stored == rows
        assert secret not in json.dumps([result, stored]) + caplog.text


def test_late_parent_and_snapshot_isolation() -> None:
    t, p, i, j = token_hex(16), token_hex(8), token_hex(8), token_hex(8)
    child = normalized(wire(t, i, parentSpanId=p))
    later = normalized(wire(t, p), wire(t, j, parentSpanId=p))
    with engine.begin() as c:
        assert merge(c, child)["accepted"] == 1
        assert merge(c, later)["accepted"] == 2
        assert snapshot(c, t, 1) == child and len(snapshot(c, t, 2)) == 3
        meta = (
            sql(
                c, "SELECT meta FROM snapshots WHERE trace_id=:t ORDER BY revision", t=t
            )
            .scalars()
            .all()
        )
        assert [m["completeness"] for m in meta] == ["incomplete", "complete"]
        jobs = sql(
            c,
            "SELECT state,next_attempt-now() FROM jobs WHERE trace_id=:t ORDER BY revision",
            t=t,
        ).all()
        assert [(s, d.total_seconds()) for s, d in jobs] == [
            ("superseded", 120),
            ("pending", 10),
        ]
        assert merge(c, child + later)["duplicates"] == 3
        assert merge(c, [{**child[0], "name": "mutated"}])["rejected"] == 1
        assert (
            sql(c, "SELECT revision FROM runs WHERE trace_id=:t", t=t).scalar_one() == 2
        )
        assert snapshot(c, t, 1) == child


@pytest.mark.parametrize("dependency", [True, False])
def test_cycles_with_valid_peer_and_late_cycle(dependency: bool) -> None:
    t, i, j, p = token_hex(16), token_hex(8), token_hex(8), token_hex(8)

    def edge(a: str, b: str) -> Row:
        if dependency:
            return wire(
                t,
                a,
                parentSpanId=p,
                attributes=[attr("verdikt.depends_on", json.dumps([b]))],
            )
        return wire(t, a, parentSpanId=b)

    left, right, root = normalized(edge(i, j), edge(j, i), wire(t, p))
    with engine.begin() as c:
        result = merge(c, [left, right, root])
        assert result["rejected"] == 2 and snapshot(c, t, 1) == [root]
        assert merge(c, [left])["accepted"] == 1
        assert merge(c, [right])["rejected"] == 1
        assert {s["span_id"] for s in snapshot(c, t, 2)} == {i, p}


def test_multiple_roots_flagged() -> None:
    t = token_hex(16)
    with engine.begin() as c:
        merge(c, normalized(wire(t, token_hex(8)), wire(t, token_hex(8))))
        assert (
            sql(c, "SELECT meta FROM runs WHERE trace_id=:t", t=t).scalar_one()[
                "completeness"
            ]
            == "ambiguous"
        )


def test_atomic_rollback() -> None:
    t = token_hex(16)
    rows = normalized(wire(t, token_hex(8)))
    with pytest.raises(RuntimeError, match="interrupt"), engine.begin() as c:
        assert merge(c, rows)["accepted"] == 1
        raise RuntimeError("interrupt")
    with engine.begin() as c:
        for table in ("runs", "spans", "snapshots", "outcomes", "jobs"):
            assert (
                sql(
                    c, f"SELECT count(*) FROM {table} WHERE trace_id=:t", t=t
                ).scalar_one()
                == 0
            )
        assert merge(c, rows)["accepted"] == 1


def test_concurrent_duplicate_writers() -> None:
    t = token_hex(16)
    rows = normalized(wire(t, token_hex(8)))
    barrier = Barrier(4)

    def writer(_: int) -> Row:
        barrier.wait(timeout=10)
        with engine.begin() as c:
            return merge(c, rows)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(writer, range(4)))
    assert sum(r["accepted"] for r in results) == 1
    assert sum(r["duplicates"] for r in results) == 3
    with engine.begin() as c:
        assert snapshot(c, t, 1) == rows
        assert (
            sql(c, "SELECT count(*) FROM jobs WHERE trace_id=:t", t=t).scalar_one() == 1
        )


def test_trace_limit_keeps_earlier_revisions() -> None:
    t, root = token_hex(16), token_hex(8)
    with engine.connect() as c:
        first = normalized(wire(t, root))
        assert merge(c, first)["accepted"] == 1
        for n in range(4):
            batch = normalized(
                *(wire(t, token_hex(8), parentSpanId=root) for _ in range(500))
            )
            report = merge(c, batch)
            assert report["accepted"] == (499 if n == 3 else 500)
            assert report["rejected"] == (1 if n == 3 else 0)
        assert merge(c, first)["duplicates"] == 1
        assert snapshot(c, t, 1) == first
        assert len(snapshot(c, t, 5)) == 2000


def test_distinct_late_writers_do_not_overwrite_each_other() -> None:
    t, p = token_hex(16), token_hex(8)
    with engine.begin() as c:
        merge(c, normalized(wire(t, p)))
    barrier = Barrier(3)
    children = normalized(*(wire(t, token_hex(8), parentSpanId=p) for _ in range(3)))

    def write(child: Row) -> int:
        barrier.wait(timeout=10)
        with engine.begin() as c:
            return int(merge(c, [child])["accepted"])

    with ThreadPoolExecutor(max_workers=3) as pool:
        assert list(pool.map(write, children)) == [1, 1, 1]
    with engine.connect() as c:
        assert [len(snapshot(c, t, r)) for r in range(1, 5)] == [1, 2, 3, 4]
        assert {s["span_id"] for s in snapshot(c, t, 4)} == {
            p,
            *(s["span_id"] for s in children),
        }


@pytest.mark.parametrize("reverse", [True, False])
def test_tool_cannot_inherit_model_messages(reverse: bool) -> None:
    attrs = [
        attr("gen_ai.input.messages", "CANARY"),
        attr("gen_ai.output.messages", "CANARY"),
        attr("gen_ai.operation.name", "execute_tool"),
        attr("gen_ai.tool.name", "read"),
        attr("gen_ai.tool.call.arguments", "requested file"),
    ]
    rows, bad = decode(
        envelope(
            wire(
                token_hex(16),
                token_hex(8),
                attributes=attrs[::-1] if reverse else attrs,
            )
        ),
        JSON,
        True,
    )
    assert not bad and rows[0]["input"] == "requested file"
    assert "output" not in rows[0] and "CANARY" not in str(rows)
