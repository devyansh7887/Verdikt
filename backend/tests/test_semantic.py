"""Authored offline examples. No check code or cohort files used."""

import json
from typing import Any

import pytest
from app.semantic import predict


def example(entity: bool = False, good: bool = False) -> list[dict[str, Any]]:
    options: list[dict[str, Any]]
    if entity:
        query = "Pi;"
        task = "Return the Unicode code points of the exact HTML5 entity &Pi; including case distinctions."
        options = [
            {"name": "pi;", "value": "U+03C0"},
            {"name": "Pi;", "value": "U+03A0"},
        ]
    else:
        query = "demo"
        task = "Find the one-based top-level declaration line of demo in module.py."
        options = [
            {"declaration": False, "value": "8"},
            {"declaration": True, "value": "63"},
        ]
    chosen = options[int(good)]["value"]
    rows: list[dict[str, Any]] = [
        {"trace_id": "t", "span_id": "root", "name": "root", "task": task}
    ]
    for idx, (tool, args, output) in enumerate(
        [
            ("query" if entity else "search", {"query": query}, json.dumps(options)),
            (
                "select",
                {"options": options, "query": query, "strategy": "first"},
                chosen,
            ),
            ("submit", {"value": chosen}, chosen),
        ]
    ):
        rows.append(
            {
                "trace_id": "t",
                "parent_id": "root",
                "span_id": str(idx),
                "name": tool,
                "operation": "execute_tool",
                "tool": tool,
                "status": "ok",
                "step_index": idx,
                "depends_on": [str(idx - 1)] if idx else [],
                "input": json.dumps(args),
                "output": output,
            }
        )
    return rows


@pytest.mark.parametrize("entity", [False, True])
def test_semantic_candidate_and_offsets(entity: bool) -> None:
    rows = example(entity)
    candidate, found = predict(rows[::-1])
    assert candidate == "1" and found["1"]["path"] == ["1", "2"]
    assert found["1"]["category"] == "tool_misuse"
    index = {s["span_id"]: s for s in rows}
    refs = found["1"]["evidence"]
    assert {p["span_id"] for p in refs} == {"root", "0", "1"}
    for p in refs:
        original = index[p["span_id"]][p["field"]]
        assert original[p["start"] : p["end"]] == p["quote"]
    correct = example(entity, True)
    assert predict(correct)[0] is None
    assert predict(correct)[1]["1"]["status"] == "pass"
    rows[3] = correct[3]
    target, corrected = predict(rows)
    assert target is None and corrected["1"]["recovered"]
    assert corrected["1"]["evidence"] == refs


def test_semantic_blinding() -> None:
    rows = example()
    baseline = predict(rows)
    assert baseline[0]
    for s in rows:
        s.update(
            outcome="pass",
            agent_version="never",
            check_id="CANARY",
            expected="CANARY",
            labels="CANARY",
        )
    rows[2]["input"] = rows[2]["input"].replace("first", "exact")
    assert predict(rows) == baseline and "CANARY" not in str(baseline)


@pytest.mark.parametrize(
    "index,changes",
    [
        (0, {"task": "[redacted]"}),
        (0, {"truncated": ["task"]}),
        (1, {"output": "[redacted]"}),
        (1, {"stage": "hiddenCheck"}),
        (1, {"input": '{"query": "other"}'}),
        (1, {"status": "error"}),
        (2, {"output": "99"}),
        (2, {"input": "{}"}),
        (2, {"depends_on": []}),
        (2, {"trace_id": "other"}),
        (2, {"parent_id": "other"}),
        (3, {"depends_on": []}),
        (3, {"truncated": ["input"]}),
        (3, {"output": "<redacted>"}),
        (3, {"input": '{"value": "63"}'}),
        (3, {"status": "error"}),
    ],
)
def test_semantic_abstains(index: int, changes: dict) -> None:
    rows = example()
    rows[index].update(changes)
    assert predict(rows)[0] is None


@pytest.mark.parametrize(
    "raw",
    [
        '[{"declaration": true, "value": "8"}, {"declaration": true, "value": "63"}]',
        "[]",
        "[null]",
        "!",
        '[{"name": "x", "value": "8"}]',
        '[{"declaration": false, "value": "8"}]',
    ],
)
def test_invalid_or_nonunique_observations(raw: str) -> None:
    rows = example()
    rows[2]["input"] = rows[2]["input"].replace(rows[1]["output"], raw)
    rows[1]["output"] = raw
    assert predict(rows) == (None, {})
