"""Offline paired sensitivity experiment. No access to production cohorts."""

import json
from math import sqrt

from app.metrics import Row, bootstrap, drift_windows, ratio

from tools.drift_study import (
    ONSET,
    SCENARIOS,
    Scenario,
    first_warning,
    stream,
    summarize,
)

SEEDS = range(735041, 735541)
REFERENCE = 200
WINDOW = 150
THRESHOLD = 2.30


def increase(reference: int, current: int) -> float:
    pooled = (reference + current) / (REFERENCE + WINDOW)
    variance = pooled * (1 - pooled) * (1 / REFERENCE + 1 / WINDOW)
    if variance == 0:
        return 0.0
    return (current / WINDOW - reference / REFERENCE) / sqrt(variance)


def targeted(rows: list[Row]) -> set[int]:
    """Return warning window ends for one complete, time-ordered synthetic stream."""
    hits = [
        r["result"].get("attribution_state") == "candidate"
        and r["result"].get("category") == "tool_misuse"
        for r in rows
    ]
    reference = sum(hits[:REFERENCE])
    alerts: set[int] = set()
    warning = False
    previous: bool | None = None
    for end in range(REFERENCE + WINDOW, len(hits) + 1, 25):
        high = increase(reference, sum(hits[end - WINDOW : end])) > THRESHOLD
        if high == previous:
            warning = high
        previous = high
        if warning:
            alerts.add(end)
    return alerts


def compare(pairs: dict[int, tuple[set[int], set[int]]], scenario: Scenario) -> Row:
    """Exclude the same pre-existing alerts across methods. Keep full-horizon counts."""
    eligible = {
        seed: pair
        for seed, pair in pairs.items()
        if all(ONSET not in alerts for alerts in pair)
    }
    psi = [p for p, _ in pairs.values()]
    direct = [t for _, t in pairs.values()]
    union = [p | t for p, t in pairs.values()]
    result: Row = {"excluded": len(pairs) - len(eligible)}
    for method, all_alerts in (("psi", psi), ("targeted", direct), ("union", union)):
        matched = [
            a for seed, a in zip(pairs, all_alerts, strict=True) if seed in eligible
        ]
        summary = summarize(matched, scenario)
        # Report exclusions jointly and the complete horizon on the full sample.
        del summary["already_active"]
        summary["any_warning"] = ratio(sum(map(bool, all_alerts)), len(all_alerts))
        result[method] = summary
    if scenario in ("mild", "stationary"):
        onset = [
            (
                str(seed),
                int(first_warning(t) is not None) - int(first_warning(p) is not None),
            )
            for seed, (p, t) in eligible.items()
        ]
        result["targeted_minus_psi_onset"] = bootstrap(onset)
    if scenario == "stationary":
        result["targeted_minus_psi_any"] = bootstrap(
            [(str(seed), int(bool(t)) - int(bool(p))) for seed, (p, t) in pairs.items()]
        )
    return result


def study(seeds: range = SEEDS) -> Row:
    report: Row = {}
    for scenario in SCENARIOS:
        pairs = {}
        for seed in seeds:
            rows = stream(seed, scenario)
            psi = {w["end"] for w in drift_windows(rows)["windows"] if w["warning"]}
            pairs[seed] = psi, targeted(rows)
        report[scenario] = compare(pairs, scenario)
    return report


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, allow_nan=False))
