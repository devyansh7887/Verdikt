"""Known-schema regressions only. These runs are excluded from fresh validation."""

import os
from copy import deepcopy

import pytest
from app.contracts import assess
from app.rules import Span
from app.transfer import SEED

from sdk_examples import alfred, holdout
from sdk_examples.contract_adapters import adapt, alfred_report, report


def _fixture(variant: str) -> list[Span]:
    return next(
        case.spans for case in holdout.cases(SEED, 1) if case.variant == variant
    )


def test_all_known_regressions() -> None:
    counts = report()
    assert (
        counts["choose"]
        == counts["tax"]
        == {"runs": 40, "checked": 40, "alarms": 40, "exact": 40}
    )
    assert counts["controls"] == {"runs": 160, "checked": 160, "alarms": 0, "exact": 0}
    assert sum(group["runs"] for group in counts.values()) == 400
    assert sum(group["alarms"] for group in counts.values()) == 80


@pytest.mark.parametrize("variant", ["choose", "tax"])
def test_opt_in_only(variant: str) -> None:
    spans = _fixture(variant)
    spans[0].update(outcome="pass", target="wrong")
    original = deepcopy(spans)
    view = adapt(spans)
    assert spans == original
    assert all("outcome" not in row and "target" not in row for row in view)
    assert assess(spans)["checked"] == 0
    assert assess(view)["state"] == "candidate"
    spans[0]["scope"] = "foreign"
    assert not adapt(spans)


@pytest.mark.parametrize(
    "patch",
    [
        {"input": '{"minutes":{"123":1,"124":1,"125":2}}', "output": '{"hub":125}'},
        {"input": '{"minutes":{"123":1,"124":true,"125":2}}', "output": '{"hub":125}'},
        {"output": '{"hub":false}'},
        {"output": '{"hub":125,"hub":126}'},
        {"input": []},
        {"status": "error"},
        {"truncated": ["output"]},
        {"tool": "sum", "input": '{"values":[1,2]}', "output": '{"value":4}'},
    ],
)
def test_unsupported_hub(patch: dict) -> None:
    spans = _fixture("choose")
    next(s for s in spans if s.get("tool") == "choose_hub").update(patch)
    assert assess(adapt(spans))["checked"] == 0


def test_tax_precision_and_schema() -> None:
    spans = _fixture("tax")
    tax = next(s for s in spans if s.get("tool") == "add_tax")
    tax.update(input='{"net":5,"tax_percent":10}', output='{"cents":6}')
    assert assess(adapt(spans))["state"] == "no_violation"
    tax.update(output='{"cents":5}')
    assert assess(adapt(spans))["candidate_id"] == tax["span_id"]
    for raw in (
        '{"net":5,"net":7,"tax_percent":10}',
        '{"net":5,"tax_percent":true}',
        '{"net":5,"tax_percent":10,"extra":0}',
        '{"net":-5,"tax_percent":10}',
    ):
        tax.update(input=raw)
        assert assess(adapt(spans))["checked"] == 0


def test_calendar_pinned_and_multiplicity_preserved() -> None:
    spans = _fixture("choose")
    for row in spans:
        row.update(
            service="alfred-desktop",
            scope="verdikt.alfred",
            service_version=alfred.REVISION,
        )
    spans[0]["dataset_version"] = "alfred-synthetic-v1"
    slot = "2026-04-06T04:30:00Z"
    step = next(s for s in spans if s.get("tool") == "choose_hub")
    step.update(
        name="reservations",
        tool="reservations",
        input=f"[{slot}, {slot}]",
        output=f"[{slot}]",
    )
    assert assess(adapt(spans))["candidate_id"] == step["span_id"]
    for malformed in (
        "[2026-04-31T04:30:00Z]",
        "[invalid]",
        "[] trailing",
        "[2026-4-6T04:30:00Z]",
    ):
        step["output"] = malformed
        assert assess(adapt(spans))["checked"] == 0
    step.update(output="[]", service_version="unapproved")
    assert not adapt(spans)


@pytest.mark.skipif(
    not os.environ.get("ALFRED_REPO"), reason="Optional local Alfred checkout"
)
def test_alfred_bridge() -> None:
    assert alfred_report() == [
        {"checked": 1, "candidate": None},
        {"checked": 0, "candidate": None},
        {"checked": 1, "candidate": "reservations"},
    ]
