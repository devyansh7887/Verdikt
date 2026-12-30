"""Offline experiments share the report calculation, never the study cohort."""

from app.metrics import drift, drift_windows

from tools.drift_study import SEEDS, category, stream, study, summarize


def test_synthetic_isolation_and_report_parity() -> None:
    rows = stream(SEEDS.start, "strong")
    assert not drift(rows)["groups"]
    assert drift_windows(rows[:299])["status"] == "insufficient_history"
    windows = drift_windows(rows)
    assert [w["end"] for w in windows["windows"]] == list(range(300, 801, 25))
    control = [{k: v for k, v in row.items() if k != "provenance"} for row in rows]
    report = drift(control[::-1])["groups"][0]
    assert all(report[k] == v for k, v in windows.items())
    assert all(not w["warning"] for w in drift(control, 100)["groups"][0]["windows"])


def test_paired_counterfactuals_and_injection_boundaries() -> None:
    baseline = stream(7, "stationary")
    for scenario in ("strong", "missing", "gradual", "mild", "transient"):
        changed = stream(7, scenario)
        assert changed[:400] == baseline[:400]
        end = 425 if scenario == "transient" else 600
        assert changed[end:] == baseline[end:]
        assert changed[400:end] != baseline[400:end]
        assert all(
            old == new or old["result"]["attribution_state"] == "no_failure"
            for old, new in zip(baseline, changed, strict=True)
        )
    assert category(0.251, "gradual", 401) == "tool_misuse"
    assert category(0.253, "gradual", 401) == "no_failure"
    assert category(0.649, "gradual", 600) == "tool_misuse"
    assert category(0.649, "missing", 600) == "insufficient_data"
    assert category(0.349, "mild", 600) == "tool_misuse"
    assert category(0.351, "mild", 600) == "no_failure"


def test_preexisting_delayed_cleared_and_censored_alerts() -> None:
    alerts = [{400, 425}, {425, 450}, {450}, set(), set(range(425, 626, 25))]
    result = summarize(alerts, "transient")
    assert result["already_active"]["value"] == 1 / 5
    assert result["onset"]["value"] == 3 / 4
    assert result["median_onset_lag"] == 25
    assert result["delayed"]["value"] == 1 / 3
    assert result["cleared"]["value"] == 1 / 2
    assert result["median_clearance_lag"] == 50
    missed = summarize([set(), {625}], "strong")
    assert missed["onset"]["value"] == 0
    assert missed["median_onset_lag"] is None
    assert missed["median_clearance_lag"] is None
    assert missed["cleared"]["value"] is None
    assert summarize([{400}], "stationary")["onset"]["value"] is None


def test_seeded_protocol_matches_reported_counts() -> None:
    results = study()
    for name, count in {
        "stationary": 6,
        "mild": 80,
        "strong": 196,
        "gradual": 195,
        "transient": 48,
        "missing": 196,
    }.items():
        result = results[name]
        assert result["already_active"]["numerator"] == 4
        assert result["onset"]["denominator"] == 196
        assert result["onset"]["numerator"] == count
    assert results["stationary"]["any_warning"]["numerator"] == 19
    assert results["strong"]["cleared"]["numerator"] == 194
    assert results["transient"]["delayed"]["numerator"] == 45
    interval = results["strong"]["paired_interval_vs_control"]
    assert interval["invalid"] == 0
    assert interval["low"] < (196 - 6) / 196 < interval["high"]
