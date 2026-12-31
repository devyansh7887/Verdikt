"""Counterexamples and controlled checks for the optional category warning."""

from app.metrics import Row

from tools.drift_followup import SEEDS, THRESHOLD, compare, increase, study, targeted
from tools.drift_study import SEEDS as ORIGINAL


def test_direction_and_threshold() -> None:
    assert increase(0, 0) == increase(200, 150) == increase(20, 15) == 0
    assert increase(20, 14) < 0
    assert increase(20, 27) < THRESHOLD < increase(20, 28)


def test_first_warning_and_clearance() -> None:
    low: Row = {"result": {"attribution_state": "unknown", "category": "tool_misuse"}}
    high: Row = {
        "result": {"attribution_state": "candidate", "category": "tool_misuse"}
    }
    assert not targeted([high] * 200 + [low] * 300)
    assert not targeted([low] * 200 + [high] * 174)
    assert targeted([low] * 200 + [high] * 175) == {375}
    # With no reference hits, 25 residual hits still exceed threshold at 500.
    # First low at 525, second at 550.
    assert targeted([low] * 200 + [high] * 175 + [low] * 225) == set(
        range(375, 550, 25)
    )


def test_paired_exclusion_and_complete_horizon() -> None:
    rows = {
        1: ({400, 425}, set()),
        2: (set(), {400}),
        3: (set(), {550, 575, 600}),
        4: ({425, 450}, {475, 500}),
    }
    result = compare(rows, "strong")
    assert result["excluded"] == 2
    for method in ("psi", "targeted", "union"):
        assert result[method]["onset"]["denominator"] == 2
        assert result[method]["any_warning"]["denominator"] == 4
    assert result["union"]["any_warning"]["numerator"] == 4
    assert result["psi"]["onset"]["numerator"] == 1
    assert result["targeted"]["median_clearance_lag"] == 25
    assert result["union"]["median_onset_lag"] == 87.5


def test_pairing_and_negative_control() -> None:
    assert set(ORIGINAL).isdisjoint(SEEDS)
    data = study(range(5))
    assert (
        data["missing"]["targeted"]["onset"] == data["stationary"]["targeted"]["onset"]
    )
    assert len({record["excluded"] for record in data.values()}) == 1


def test_frozen_followup_reproduces_counts() -> None:
    results = study()
    for scenario, counts in {
        "stationary": (21, 6, 24),
        "mild": (182, 302, 314),
        "strong": (485, 485, 485),
        "gradual": (473, 479, 480),
        "transient": (147, 198, 225),
        "missing": (485, 6, 485),
    }.items():
        row = results[scenario]
        assert row["excluded"] == 15
        for name, count in zip(("psi", "targeted", "union"), counts, strict=True):
            assert row[name]["onset"]["numerator"] == count
            assert row[name]["onset"]["denominator"] == 485
    for name, count in zip(("psi", "targeted", "union"), (55, 21, 69), strict=True):
        assert results["stationary"][name]["any_warning"]["numerator"] == count
    assert results["transient"]["targeted"]["delayed"]["numerator"] == 196
    interval = results["mild"]["targeted_minus_psi_onset"]
    assert interval["invalid"] == 0
    assert 0 < interval["low"] < (302 - 182) / 485 < interval["high"]
    assert results["stationary"]["targeted_minus_psi_any"]["high"] < 0
