"""Offline monitor stress test. Never insert these synthetic rows into a cohort."""

import json
import random
from statistics import median
from typing import Literal

from app.metrics import Row, bootstrap, drift_windows, ratio

Scenario = Literal["stationary", "mild", "strong", "gradual", "transient", "missing"]
SCENARIOS: tuple[Scenario, ...] = (
    "stationary",
    "mild",
    "strong",
    "gradual",
    "transient",
    "missing",
)
SEEDS = range(290921, 291121)
ONSET = 400
END = 600


def category(draw: float, scenario: Scenario, arrival: int) -> str:
    # Keep all other categories fixed, replacing only no_failure draws.
    for upper, name in (
        (0.10, "tool_misuse"),
        (0.15, "insufficient_data"),
        (0.18, "hallucination"),
        (0.21, "retry_exhaustion"),
        (0.23, "goal_drift"),
        (0.25, "other_failure"),
    ):
        if draw < upper:
            return name
    offset = arrival - ONSET
    if 0 < offset <= END - ONSET:
        shift = {
            "stationary": 0.0,
            "mild": 0.10,
            "strong": 0.40,
            "gradual": 0.40 * offset / (END - ONSET),
            "transient": 0.40 if offset <= 25 else 0.0,
            "missing": 0.40,
        }[scenario]
        if draw < 0.25 + shift:
            return "insufficient_data" if scenario == "missing" else "tool_misuse"
    return "no_failure"


def stream(seed: int, scenario: Scenario) -> list[Row]:
    rng = random.Random(seed)
    rows = []
    for arrival in range(1, 801):
        name = category(rng.random(), scenario, arrival)
        result = (
            {"attribution_state": name}
            if name in ("no_failure", "insufficient_data")
            else {"attribution_state": "candidate", "category": name}
        )
        rows.append(
            {
                "trace_id": f"{arrival:04d}",
                "provenance": "synthetic",
                "result": result,
            }
        )
    return rows


def first_warning(active: set[int]) -> int | None:
    return min((t for t in active if ONSET < t <= END), default=None)


def summarize(alerts: list[set[int]], scenario: Scenario) -> Row:
    """Entries are the window end indices for which a warning was active."""
    eligible = [a for a in alerts if ONSET not in a]
    first = [t for a in eligible if (t := first_warning(a)) is not None]
    summary: Row = {
        "any_warning": ratio(sum(bool(a) for a in alerts), len(alerts)),
        "already_active": ratio(len(alerts) - len(eligible), len(alerts)),
        "onset": ratio(len(first), len(eligible)),
        "median_onset_lag": median(t - ONSET for t in first) if first else None,
    }
    if scenario != "stationary":
        revert = ONSET + 25 if scenario == "transient" else END
        active = [a for a in eligible if revert in a]
        cleared = []
        for windows in active:
            for end in range(revert + 25, revert + 201, 25):
                if end not in windows:
                    cleared.append(end - revert)
                    break
        summary.update(
            delayed=ratio(sum(t > revert for t in first), len(first)),
            cleared=ratio(len(cleared), len(active)),
            median_clearance_lag=median(cleared) if cleared else None,
        )
    return summary


def study(seeds: range = SEEDS) -> Row:
    report: Row = {}
    control: dict[int, int] = {}
    for scenario in SCENARIOS:
        alerts = []
        for seed in seeds:
            windows = drift_windows(stream(seed, scenario))["windows"]
            alerts.append({w["end"] for w in windows if w["warning"]})
        report[scenario] = summarize(alerts, scenario)
        onset = {
            seed: int(first_warning(active) is not None)
            for seed, active in zip(seeds, alerts, strict=True)
            if ONSET not in active
        }
        if scenario == "stationary":
            control = onset
        else:
            if onset.keys() != control.keys():
                raise ValueError("Different pre-injection histories")
            differences = [(str(k), v - control[k]) for k, v in onset.items()]
            report[scenario]["paired_interval_vs_control"] = bootstrap(differences)
    return report


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, allow_nan=False))
