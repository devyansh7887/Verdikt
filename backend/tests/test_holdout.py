import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from random import Random

import pytest

from sdk_examples.holdout import Execution, _invoice, _route, _target, cases


def test_frozen_families_and_blind_inputs() -> None:
    rows = list(cases(77, 12))
    assert rows == list(cases(77, 12))
    assert rows != list(cases(78, 12))
    assert len(rows) == 120
    assert len({row.spans[0]["trace_id"] for row in rows}) == 120
    assert len({row.family for row in rows}) == 24
    assert set(Counter(row.family for row in rows).values()) == {5}
    assert Counter((row.workflow, row.passed) for row in rows) == {
        (flow, passed): count
        for flow in ("transfer", "billing")
        for passed, count in ((True, 24), (False, 36))
    }
    ids: set[str] = set()
    for row in rows:
        root, *actions = row.spans
        assert re.fullmatch("[a-f0-9]{32}", root["trace_id"])
        assert actions[-1]["tool"] == "submit"
        seen: set[str] = set()
        for span in row.spans:
            assert span["trace_id"] == root["trace_id"]
            assert re.fullmatch("[a-f0-9]{16}", span["span_id"])
            assert span["span_id"] not in ids
            ids.add(span["span_id"])
            assert set(span["depends_on"]) <= seen
            seen.add(span["span_id"])
            assert (
                not {
                    "family",
                    "target",
                    "outcome",
                    "passed",
                    "check",
                    "check_id",
                    "variant",
                    "fault",
                    "labels",
                    "task_id",
                }
                & span.keys()
            )
            if span is not root:
                assert span["parent_id"] == root["span_id"]
                for key in ("input", "output"):
                    assert isinstance(json.loads(span[key]), dict)
        assert row.passed == (row.target is None)
        if row.target:
            assert row.target in seen - {root["span_id"]}


def test_every_failure_has_matching_control_and_verified_first_divergence() -> None:
    rows = list(cases(86, 18))
    noise: Counter[tuple[str, bool, tuple[tuple[str, int | None], ...]]] = Counter()
    statuses = set()
    for case in rows:
        pattern = tuple((s["tool"], s.get("attempt")) for s in case.spans[1:])
        noise[(case.workflow, case.passed, pattern)] += 1
        if case.passed:
            continue
        (control,) = [
            x
            for x in rows
            if x.family == case.family
            and x.passed
            and tuple((s["tool"], s.get("attempt")) for s in x.spans[1:]) == pattern
        ]
        observable = ("input", "output", "status", "error_type")
        first = next(
            s
            for s, t in zip(case.spans, control.spans, strict=True)
            if any(s.get(key) != t.get(key) for key in observable)
        )
        assert first["span_id"] == case.target
        statuses.add(first["status"])
        if first["status"] == "error":
            assert case.spans[-1]["status"] == "error"
    assert statuses == {"ok", "error"}
    assert all(
        3 * n == 2 * noise[(workflow, False, pattern)]
        for (workflow, passed, pattern), n in noise.items()
        if passed
    )


@pytest.mark.parametrize(
    "execute,variant,site",
    [(_route, "choose", "choose_hub"), (_invoice, "tax", "add_tax")],
)
def test_twin_checks_reject_invalid_evidence(
    execute: Callable[[Random, int, str], Execution], variant: str, site: str
) -> None:
    clean = execute(Random(12), 3, "")
    mutated = execute(Random(12), 3, variant)
    with pytest.raises(ValueError, match="Clean execution"):
        _target(mutated, clean, site)
    with pytest.raises(ValueError, match="Ineffective"):
        _target(clean, clean, site)
    with pytest.raises(ValueError, match="First difference"):
        _target(clean, mutated, "submit")
    detached = replace(
        mutated,
        actions=[*mutated.actions[:-1], replace(mutated.actions[-1], parents=())],
    )
    with pytest.raises(ValueError, match="disconnected"):
        _target(clean, detached, site)
    with pytest.raises(ValueError, match="Control diverged"):
        _target(clean, mutated, None)


def test_empty_holdout_rejected() -> None:
    with pytest.raises(ValueError, match="Positive"):
        list(cases(1, 0))
