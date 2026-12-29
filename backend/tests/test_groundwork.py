"""Offline join checks and opt-in tests against the pinned Git objects."""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from typing import Any

import pytest
from app.groundwork import _check, _events, load


def test_projection_and_digest() -> None:
    row: dict[str, Any] = {
        "stage": "sample",
        "trace": "a" * 32,
        "span": "b" * 16,
        "parent": None,
        "ms": 1.2,
        "run_id": "run",
        "agent_sha": "1" * 40,
        "target_sha": "2" * 40,
        "task_id": "case",
        "outcome": "ok",
        "retries": 0,
        "dependencies": [],
        "private_text": "CANARY",
    }
    raw = json.dumps(row).encode()
    digest = hashlib.sha256(raw).hexdigest()
    with pytest.raises(ValueError, match="digest"):
        _events(raw + b" ", "test", digest)
    (event,) = _events(raw, "test", digest)
    assert "CANARY" not in json.dumps(event)
    assert event["duration_ms"] == 1.2
    assert event["start_ns"] is event["end_ns"] is None


@pytest.mark.parametrize(
    "fault",
    [
        "guest",
        "revision",
        "conflict",
        "duplicate",
        "assignment",
        "patch",
        "draft",
        "none",
    ],
)
def test_only_unique_corroborated_checks(fault: str) -> None:
    root = {
        "local_outcome": "pending",
        "model": "7B",
        "task_id": "case",
        "target_sha": "target",
    }
    attempts: list[dict[str, Any]] = [{"patch": "patch", "git_check": True}]
    drafts: list[dict[str, Any]] = [
        {
            "case": "case",
            "model": "7b",
            "patch": "patch",
            "applies": True,
            "path": "a.py",
        }
    ]
    observation = {"state": "complete", "vector": "P"}
    candidate: dict[str, Any] = {
        "assignments": [["7b-hybrid", 0]],
        "outcome": "verified",
        "after": observation,
    }
    report = {
        "before": observation,
        "accepted": observation,
        "candidates": {"patch": candidate},
    }
    event: dict[str, Any] = {
        "stage": "checks.independent",
        "task_id": "case",
        "target_sha": "target",
        "local_outcome": "verified",
        "patch_sha256": "patch",
        "trace_id": "trace",
        "span_id": "span",
        "ordinal": 1,
    }
    if fault == "guest":
        event["stage"] = "guest"
    elif fault == "revision":
        event["target_sha"] = "other"
    elif fault == "conflict":
        event["local_outcome"] = "regression_failed"
    elif fault == "assignment":
        candidate["assignments"] = [["1.5b-hybrid", 0]]
    elif fault == "patch":
        event["patch_sha256"] = "other"
    elif fault == "draft":
        drafts *= 2
    check = _check(
        root, attempts, drafts, report, [event] * (2 if fault == "duplicate" else 1)
    )
    assert check["trusted"] is False
    assert check["status"] == ("verified" if fault == "none" else "unresolved")
    assert ("runtime_span_id" in check) == (fault == "none")


@pytest.mark.skipif(
    not os.getenv("GROUNDWORK_REPO"), reason="Pinned checkout not enabled"
)
def test_pinned_generation_and_runtime() -> None:
    spans, runtime = load()
    assert (spans, runtime) == load()
    assert Counter(s["model"] for s in spans) == {"1.5B": 256, "7B": 246}
    assert Counter(e["stage"] for e in runtime) == {
        "guest": 36,
        "checks.independent": 13,
    }
    assert not {s["trace_id"] for s in spans}.intersection(
        e["trace_id"] for e in runtime
    )
    assert all(s["start_ns"] is s["end_ns"] is None for s in spans)
    roots = {(s["task_id"], s["model"]): s for s in spans if s["parent_id"] is None}
    assert len(roots) == 50
    assert len({(r["task_id"], r["target_sha"]) for r in roots.values()}) == 25
    assert Counter(r["outcome"] for r in roots.values()) == {
        "pass": 1,
        "fail": 5,
        "unknown": 44,
    }
    assert all(r["check"]["trusted"] is False for r in roots.values())
    assert sum(r["check_id"] == "checks.independent" for r in roots.values()) == 13
    sphinx = roots["sphinx-doc__sphinx-8459", "7B"]
    assert sphinx["issue_url"].endswith("/issues/8452")
    assert sphinx["outcome"] == "fail"
    assert sphinx["check"]["after"]["vector"] == "F" + "P" * 17
    sympy = roots["sympy__sympy-12096", "7B"]
    assert sympy["outcome"] == "pass"
    assert sympy["check"]["after"]["vector"] == "P" * 44
    (recovered,) = [s for s in spans if "recovered_by" in s]
    assert recovered["task_id"] == "sphinx-doc__sphinx-8269"
    assert roots[recovered["task_id"], "1.5B"]["check"]["status"] == "preflight_failed"
    assert any(
        s["trace_id"] == recovered["trace_id"]
        and s["span_id"] == recovered["recovered_by"]
        and s["status"] == "ok"
        for s in spans
    )
    interrupted = roots["pytest-dev__pytest-7521", "7B"]
    assert interrupted["check_id"] is None and interrupted["outcome"] == "unknown"
    assert interrupted["check"]["before"]["state"] == "invalid_test_ids"
