"""Offline acceptance and counterexamples for deterministic attribution."""

import json
from pathlib import Path
from typing import Any

import pytest
from app.judge import DisabledJudge, StepContext
from app.rules import evaluate

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
EXPECTED = json.loads((FIXTURES / "expected.json").read_text())
Span = dict[str, Any]


def fixture(name: str = "wrong-target") -> dict[str, Span]:
    from app.ingest import decode

    spans, rejected = decode((FIXTURES / f"{name}.json").read_bytes(), "application/json", True)
    assert not rejected
    return {s["span_id"]: s for s in spans}


def sid(index: int) -> str:
    return f"{index:016x}"


def by_span(result: Span) -> dict[str, Span]:
    return {v["span_id"]: v for v in result["verdicts"]}


@pytest.mark.parametrize("case", EXPECTED)
def test_fixture_contract_and_literal_references(case: str) -> None:
    tree = fixture(case)
    result = evaluate(list(tree.values()))
    assert result == evaluate(list(reversed(tree.values())))
    for key, expected in EXPECTED[case].items():
        assert result[key] == expected
    assert sid(1) not in by_span(result)
    for step in result["verdicts"]:
        assert step["reason"] and step["evidence"]
        for ref in step["evidence"]:
            original = tree[ref["span_id"]][ref["field"]]
            text = original if isinstance(original, str) else json.dumps(original)
            assert text[ref["start"] : ref["end"]] == ref["quote"]
    assert result["stages"]["acquire"]["status"] == "not_applicable"
    assert result["coverage"]["eligible"] == len(tree) - 1


def test_recovery_and_wrong_target_are_separate() -> None:
    result = evaluate(list(fixture().values()))
    steps = by_span(result)
    assert steps[sid(2)]["recovered_by"] == sid(5)
    assert steps[sid(3)]["path"] == [sid(3), sid(4)]
    assert [r["quote"] for r in steps[sid(3)]["evidence"]] == ["Edit only a.py", "b.py"]
    assert result["stages"]["reason"]["recovered"] == 1


def test_unrelated_retry_does_not_establish_recovery() -> None:
    tree = fixture()
    tree[sid(5)]["input"] = '{"path":"elsewhere"}'
    error = by_span(evaluate(list(tree.values())))[sid(2)]
    assert not error["recovered"]
    assert error["kind"] == "infrastructure" and error["category"] is None


@pytest.mark.parametrize(
    "field,value", [("max_attempts", None), ("retry_group", "other"), ("attempt", 4)]
)
def test_no_exhaustion_from_timeout_alone(field: str, value: Any) -> None:
    tree = fixture("exhaustion")
    tree[sid(4)][field] = value
    assert evaluate(list(tree.values()))["attribution_state"] == "unresolved"


def test_exhaustion_needs_terminal_evidence() -> None:
    tree = fixture("exhaustion")
    tree[sid(5)]["output"] = "Patch created"
    assert evaluate(list(tree.values()))["candidate_id"] is None


def test_pass_does_not_erase_local_mistakes() -> None:
    tree = fixture()
    tree[sid(1)]["outcome"] = "pass"
    result = evaluate(list(tree.values()))
    assert result["attribution_state"] == "no_failure"
    assert by_span(result)[sid(3)]["category"] == "tool_misuse"


def test_dependency_direction_beats_span_order() -> None:
    tree = fixture("parallel")
    tree[sid(2)]["depends_on"] = [sid(3)]
    result = evaluate(list(tree.values()))
    assert result["candidate_id"] == sid(3)


def test_missing_prior_material_blocks_candidate() -> None:
    tree = fixture()
    tree.pop(sid(5))
    result = evaluate(list(tree.values()))
    assert result["candidate_id"] is None
    assert result["attribution_state"] == "insufficient_data"
    assert result["alternatives"] == [sid(3)]


def test_no_ordering_by_timestamp_or_wrapper() -> None:
    tree = fixture()
    tree[sid(4)]["depends_on"] = []
    assert evaluate(list(tree.values()))["attribution_state"] == "unresolved"
    tree[sid(4)]["links"] = [{"trace_id": "f" * 32, "span_id": sid(3)}]
    assert evaluate(list(tree.values()))["attribution_state"] == "unresolved"
    tree[sid(4)]["depends_on"] = [sid(3)]
    assert evaluate(list(tree.values()))["candidate_id"] == sid(3)


def test_invalid_schema_and_redaction() -> None:
    tree = fixture()
    tree[sid(3)]["input"] = '{"path":false}'
    assert evaluate(list(tree.values()))["category"] == "tool_misuse"
    tree[sid(3)]["input"] = '{"path":"[REDACTED]"}'
    assert evaluate(list(tree.values()))["attribution_state"] == "insufficient_data"


def test_multiple_roots_and_cross_trace_input() -> None:
    tree = fixture()
    tree[sid(6)] = dict(tree[sid(1)], span_id=sid(6))
    assert evaluate(list(tree.values()))["attribution_state"] == "ambiguous"
    tree[sid(6)]["trace_id"] = "a" * 32
    with pytest.raises(ValueError, match="one trace"):
        evaluate(list(tree.values()))


def test_no_provider_request_or_context_echo() -> None:
    result = DisabledJudge().classify(StepContext("canary", "canary", ("canary",)))
    assert result == {"status": "unjudged", "error_code": "judge_disabled"}


def test_same_trace_wire_link_becomes_dependency() -> None:
    from app.ingest import decode

    data = json.loads((FIXTURES / "wrong-target.json").read_bytes())
    terminal = data["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    terminal["attributes"] = [a for a in terminal["attributes"] if a["key"] != "verdikt.depends_on"]
    terminal["links"] = [{"traceId": terminal["traceId"], "spanId": sid(3)}]
    spans, rejected = decode(json.dumps(data).encode(), "application/json", True)
    assert not rejected
    assert evaluate(spans)["candidate_id"] == sid(3)


def test_sequence_conflict_abstains() -> None:
    tree = fixture()
    tree[sid(4)]["step_index"] = 1
    tree[sid(3)]["step_index"] = 2
    assert evaluate(list(tree.values()))["attribution_state"] == "unresolved"


def test_truncated_invalid_arguments_are_not_an_agent_error() -> None:
    tree = fixture()
    tree[sid(3)].update(input='{"path":', truncated=["input"])
    assert evaluate(list(tree.values()))["attribution_state"] == "insufficient_data"


def test_synthetic_latency_and_baselines() -> None:
    """Print with pytest -s. Timings exclude ingestion, PostgreSQL and worker polling."""
    from statistics import median, quantiles
    from time import perf_counter_ns

    durations = []
    matches = {"rules": 0, "first_error": 0, "last_error": 0}
    count = 0
    for case, expected in EXPECTED.items():
        spans = list(fixture(case).values())
        for _ in range(100):
            start = perf_counter_ns()
            result = evaluate(spans)
            durations.append((perf_counter_ns() - start) / 1000)
        target = expected["candidate_id"]
        if target:
            count += 1
            errors = sorted((s for s in spans if s["status"] == "error"), key=lambda s: s["start_ns"])
            matches["rules"] += result["candidate_id"] == target
            matches["first_error"] += bool(errors) and errors[0]["span_id"] == target
            matches["last_error"] += bool(errors) and errors[-1]["span_id"] == target
    assert count == 2 and matches == {"rules": 2, "first_error": 0, "last_error": 1}
    print(
        f"Synthetic only, unique targets={count}, matches={matches}, evaluations={len(durations)}, "
        f"p50={median(durations):.2f}us, p95={quantiles(durations, n=100)[94]:.2f}us"
    )
