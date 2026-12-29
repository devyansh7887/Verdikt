"""Arithmetic checks and synthetic fixtures only. No study labels are accessed."""

from pathlib import Path

import pytest
from app import metrics as m
from app.ingest import JSON, decode


def test_hand_agreement() -> None:
    out = m.binary(tp=3, tn=3, fp=1, fn=1)
    assert {out[k]["value"] for k in ("precision", "recall", "f1", "observed")} == {
        0.75
    }
    assert out["expected"]["value"] == out["kappa"] == 0.5
    assert m.binary(0, 0, 0, 0)["kappa_reason"] == "no_paired_labels"
    assert m.binary(0, 0, 0, 5)["kappa_reason"] == "constant_labels"


def test_loc_abstention_is_a_miss() -> None:
    result = m.localisation(["a", "b", "c", "d"], ["a", "b", "x", None])
    assert result["localisation"]["value"] == 0.5
    assert result["coverage"]["value"] == 0.75
    assert result["conditional_accuracy"]["value"] == 2 / 3
    assert m.localisation([], [])["localisation"]["value"] is None


def test_step_abstention_and_category() -> None:
    fail = {"status": "fail", "category": "tool_misuse"}
    other = {"status": "fail", "category": "goal_drift"}
    good = {"status": "pass"}
    out = m.steps(
        [
            (fail, fail, {}),
            (fail, other, {}),
            (fail, {}, {}),
            (good, other, {}),
            ({}, good, {}),
        ]
    )
    assert out["recall"]["value"] == 1
    assert out["adjusted_recall"]["value"] == 2 / 3
    assert out["abstention"]["value"] == 0.25
    assert out["undecidable"] == out["unmatched"] == 1
    assert out["macro_f1"] == 0.5
    assert out["category"]["tool_misuse"]["support"] == 3


def test_matched_resampling_preserves_families() -> None:
    draws = m.bootstrap([("x", 1), ("x", -1), ("y", 1), ("y", -1)])
    assert draws["low"] == draws["high"] == 0
    assert draws["invalid"] == 0 and draws["replicates"] == 2000
    assert m.bootstrap([("x", None), ("y", None)])["invalid"] == 2000
    partial = m.bootstrap([("x", 1), ("y", 1), ("z", None), ("w", None)])
    assert partial["low"] is None and partial["invalid"] > 100


def test_psi_and_hysteresis() -> None:
    assert m.psi([0.5, 0.5], [0.75, 0.25]) == pytest.approx(0.274653, abs=1e-6)
    rows = [
        {
            "trace_id": f"{i:04d}",
            "result": {
                "attribution_state": "no_failure" if 200 <= i < 325 else "unknown"
            },
        }
        for i in range(450)
    ]
    assert m.drift(rows[:299])["status"] == "insufficient_history"
    warning = m.drift(rows[:325])
    assert warning["status"] == "warning"
    g = warning["groups"][0]
    assert sum(g["contributions"]) == g["psi"] > 0.2
    assert sum(g["baseline"]) == 200 and sum(g["current"]) == 100
    assert m.drift(rows[:425])["status"] == "warning"
    assert m.drift(rows)["status"] == "stable"
    assert m.psi([0.5, 0.5], [0.5, 0.5]) == 0
    # Different sample sizes produce different proportions after adding 0.5 per bin.
    assert m.drift(rows)["groups"][0]["psi"] == pytest.approx(0.009837360954990469)
    for r in rows[200:]:
        r["service"] = "different"
    assert m.drift(rows)["status"] == "insufficient_history"


def test_offline_predictors_never_see_labels_or_outcome() -> None:
    spans, bad = decode(Path("fixtures/wrong-target.json").read_bytes(), JSON, True)
    assert not bad
    row = {"spans": spans, "result": {}}
    initial = m.predictions(row)
    for s in spans:
        s.update(outcome="pass", labels=["CANARY"], check_id="CANARY")
    assert initial == m.predictions(row)
    assert initial["rules"][0] == "0000000000000003"
    assert initial["first_error"][0] == initial["last_error"][0] == "0000000000000002"
    assert initial["judge"][0] is None
    assert initial["hybrid"][0] == initial["rules"][0]


def test_aggregate_with_no_targets_or_processing() -> None:
    assert m.score([{"provenance": "synthetic"}])["runs"] == 0
    row = {
        "outcome": "fail",
        "split": "locked",
        "family": "test",
        "evaluator_id": "fake",
        "result": {},
    }
    out = m.score([row])
    assert out["unreviewed_failures"] == 1 and not out["eligible"]
    assert out["baselines"]["judge"]["localisation"]["value"] is None
    assert "Unavailable" in m.markdown({"score": out})


def test_locked_confusion_examples_withheld() -> None:
    s = {"span_id": "1234", "status": "fail", "category": "tool_misuse"}
    label = {
        "attribution_state": "candidate",
        "candidate_id": "1234",
        "step_labels": [s],
    }
    row = {
        "outcome": "fail",
        "split": "locked",
        "family": "test",
        "evaluator_id": "fake",
        "result": {"candidate_id": "1234", "verdicts": [s]},
        "labels": [label, label],
    }
    out = m.score([row])
    assert out["eligible"] == 1
    assert out["human_agreement"]["tp"] == 1
    assert out["baselines"]["rules"]["steps"]["examples"]["tp"] == []
    assert out["baselines"]["rules"]["localisation"]["value"] == 1
    assert out["baselines"]["judge"]["localisation"]["value"] == 0


def test_disabled_judge_does_not_report_false_coverage() -> None:
    row = {
        "outcome": "pass",
        "split": "development",
        "family": "fixture",
        "evaluator_id": "fake",
    }
    baselines = m.score([row])["baselines"]
    for key in ("judge", "hybrid"):
        assert baselines[key]["status"] == "judge_unavailable"
        assert baselines[key]["spurious"]["value"] is None
    assert baselines["rules"]["spurious"]["denominator"] == 1
