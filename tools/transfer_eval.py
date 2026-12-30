"""Reproducible, offline fault localisation study. Emits aggregates only."""

import argparse
import hashlib
import json
import platform
import random
import tracemalloc
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from statistics import median
from time import perf_counter_ns, process_time_ns
from typing import Any

from app.metrics import binary, bootstrap, ratio
from app.rules import Span, evaluate
from app.transfer import FAMILIES, SEED, dependency, predict, visible

from sdk_examples.holdout import Case, cases

Row = dict[str, Any]
Prediction = dict[str, str | None]
Sample = tuple[Case, Prediction]
REFERENCE = Path("eval/transfer-results.json")


def checksum(data: Any) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def verify_inputs(batch: list[Case]) -> str:
    """Bind the entire ordered population, including the private-side targets, before prediction."""
    seen: set[str] = set()
    groups: dict[tuple[str, str], list[Case]] = defaultdict(list)
    manifest = []
    for case in batch:
        workflow, family = case.workflow, case.family
        groups[workflow, family].append(case)
        ids = {s["trace_id"] for s in case.spans}
        if len(ids) != 1 or seen.intersection(ids):
            raise ValueError("Mixed, empty or repeated trace")
        seen.update(ids)
        leaves = [s["span_id"] for s in case.spans if s.get("parent_id")]
        if (
            not leaves
            or len(leaves) != len(set(leaves))
            or len(leaves) + 1 != len(case.spans)
            or case.passed != (case.target is None)
            or (not case.passed and case.target not in leaves)
        ):
            raise ValueError("Invalid ground truth or trace structure")
        manifest.append(
            (
                workflow,
                family,
                case.variant,
                checksum(case.spans),
                case.target,
                case.passed,
            )
        )
    workflows = {k[0] for k in groups}
    if len(workflows) != 2 or any(
        sum(w == name for w, _ in groups) != FAMILIES for name in workflows
    ):
        raise ValueError("Unexpected holdout population")
    for group in groups.values():
        if (
            len(group) != 5
            or len({c.variant for c in group}) != 5
            or sum(c.passed for c in group) != 2
        ):
            raise ValueError("Incomplete intervention block")
    return checksum(manifest)


def confusion(tp: int, fp: int, fn: int, tn: int) -> Row:
    raw = binary(tp, fp, fn, tn)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": raw["precision"]["value"],
        "recall": raw["recall"]["value"],
        "f1": raw["f1"]["value"],
        "false_positive_rate": ratio(fp, fp + tn)["value"],
    }


def score(samples: list[Sample], method: str) -> Row:
    """A wrong ID on a failed run detects the run but misses the target and flags another step."""
    tp = fp = fn = tn = hits = steps = 0
    for case, predictions in samples:
        guess = predictions[method]
        ids = {s["span_id"] for s in case.spans if s.get("parent_id")}
        if guess is not None and guess not in ids:
            raise ValueError("Prediction outside trace")
        steps += len(ids)
        if case.passed:
            fp += int(guess is not None)
            tn += int(guess is None)
        else:
            hits += int(guess == case.target)
            tp += int(guess is not None)
            fn += int(guess is None)
    flagged_wrong = tp + fp - hits
    missed = tp + fn - hits
    return {
        "runs": len(samples),
        "failures": tp + fn,
        "correct": hits,
        "top1": ratio(hits, tp + fn)["value"],
        "failure_coverage": ratio(tp, tp + fn)["value"],
        "run": confusion(tp, fp, fn, tn),
        "step": confusion(
            hits, flagged_wrong, missed, steps - hits - flagged_wrong - missed
        ),
    }


def grouped(samples: list[Sample]) -> Row:
    return {method: score(samples, method) for method in samples[0][1]}


def study(batch: list[Case]) -> Row:
    digest = verify_inputs(batch)
    # Complete prediction for every trace before joining any reference.
    guesses = [predict(c.spans) for c in batch]
    if verify_inputs(batch) != digest:
        raise ValueError("Predictor mutated an input")
    samples = list(zip(batch, guesses, strict=True))
    workflows: dict[str, list[Sample]] = defaultdict(list)
    variants: dict[str, list[Sample]] = defaultdict(list)
    for c, guess in samples:
        workflows[c.workflow].append((c, guess))
        variants[c.workflow + "/" + c.variant].append((c, guess))
    overall = grouped(samples)
    comparisons = {}
    for name in overall:
        if name == "dependency":
            continue
        differences = [
            (
                json.dumps([case.workflow, case.family]),
                int(pred["dependency"] == case.target) - int(pred[name] == case.target),
            )
            for case, pred in samples
            if not case.passed
        ]
        comparisons[name] = {
            "difference": sum(d for _, d in differences) / len(differences),
            **bootstrap([(key, d) for key, d in differences]),
        }
    return {
        "seed": SEED,
        "families_per_workflow": FAMILIES,
        "manifest_sha256": digest,
        "prediction_sha256": checksum(guesses),
        "generator_sha256": hashlib.sha256(
            Path("sdk_examples/holdout.py").read_bytes()
        ).hexdigest(),
        "overall": overall,
        "dependency_minus_baseline_top1": comparisons,
        "workflow": {k: grouped(v) for k, v in workflows.items()},
        "intervention": {k: grouped(v) for k, v in variants.items()},
    }


def distribution(ns: list[int]) -> Row:
    ordered = sorted(ns)
    return {
        "calls": len(ns),
        "median_us": median(ns) / 1000,
        "p95_us": ordered[(len(ns) * 95 - 1) // 100] / 1000,
        "p99_us": ordered[(len(ns) * 99 - 1) // 100] / 1000,
    }


def latency(batch: list[Case]) -> Row:
    """Interleave warmed paths. Measure traced memory separately from uninstrumented timing."""
    paths: dict[str, Callable[[list[Span]], object]] = {
        "view_only": visible,
        "rules": lambda s: evaluate(visible(s)),
        "dependency": lambda s: dependency(visible(s)),
    }
    wall: dict[str, list[int]] = defaultdict(list)
    cpu: dict[str, list[int]] = defaultdict(list)
    peaks: dict[str, list[int]] = defaultdict(list)
    rng = random.Random(SEED)
    schedule = list(paths)
    for c in batch:
        for fn in paths.values():
            fn(c.spans)
    for _ in range(5):
        for c in batch:
            rng.shuffle(schedule)
            for name in schedule:
                start_cpu = process_time_ns()
                start = perf_counter_ns()
                paths[name](c.spans)
                elapsed = perf_counter_ns() - start
                used = process_time_ns() - start_cpu
                wall[name].append(elapsed)
                cpu[name].append(used)
    for c in batch:
        for name, fn in paths.items():
            tracemalloc.start()
            try:
                fn(c.spans)
                peaks[name].append(tracemalloc.get_traced_memory()[1])
            finally:
                tracemalloc.stop()
    return {
        "environment": [
            platform.python_version(),
            platform.system(),
            platform.machine(),
        ],
        "traces": len(batch),
        "span_range": [
            min(len(c.spans) for c in batch),
            max(len(c.spans) for c in batch),
        ],
        "paths": {
            k: {
                "wall": distribution(wall[k]),
                "cpu": distribution(cpu[k]),
                "median_peak_python_bytes": median(peaks[k]),
                "max_peak_python_bytes": max(peaks[k]),
            }
            for k in paths
        },
        "paired_extra_wall_us_vs_rules": median(
            a - b for a, b in zip(wall["dependency"], wall["rules"], strict=True)
        )
        / 1000,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Require exact reproduction of frozen aggregates",
    )
    parser.add_argument(
        "--timing", action="store_true", help="Measure timing separately from quality"
    )
    args = parser.parse_args()
    for line in Path("eval/transfer.sha256").read_text().splitlines():
        expected, source = line.split()
        if hashlib.sha256(Path(source).read_bytes()).hexdigest() != expected:
            raise SystemExit(
                f"Frozen source changed: {source}. Retire this holdout before tuning."
            )
    batch = list(cases(SEED, FAMILIES))
    result = study(batch)
    if args.check and json.loads(REFERENCE.read_text()) != result:
        raise SystemExit("Frozen transfer results changed")
    folder = Path(".local/transfer")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
    for method, row in result["overall"].items():
        print(
            method,
            row["correct"],
            "/",
            row["failures"],
            "exact,",
            row["run"]["fp"],
            "false alarms",
        )
    if args.timing:
        times = latency(batch)
        (folder / "latency.json").write_text(
            json.dumps(times, indent=2, allow_nan=False) + "\n"
        )
        print(json.dumps(times, indent=2))


if __name__ == "__main__":
    main()
