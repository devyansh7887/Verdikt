"""Paired offline study of silent faults. Only synthetic OTLP goes to the detector."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns

from app.contracts import FAMILIES, SEED, VERSION, assess
from app.diagnose import checked
from app.ingest import PROTO, decode
from app.metrics import bootstrap

from sdk_examples.fresh import cases
from sdk_examples.holdout import Case
from tools.transfer_capture import encode
from tools.transfer_eval import Row, Sample, checksum, distribution, grouped, score

REFERENCE = Path("eval/contract-results.json")


def validate(batch: list[Case]) -> str:
    groups: dict[tuple[str, str], list[Case]] = defaultdict(list)
    ids: set[str] = set()
    manifest = []
    for case in batch:
        groups[case.workflow, case.family].append(case)
        traces = {s["trace_id"] for s in case.spans}
        if len(traces) != 1 or ids.intersection(traces):
            raise ValueError("Duplicate or mixed trace")
        ids.update(traces)
        if case.passed != (case.target is None) or (
            not case.passed
            and not any(
                s["span_id"] == case.target
                and s.get("parent_id")
                and s["status"] == "ok"
                for s in case.spans
            )
        ):
            raise ValueError("Missing silent target")
        manifest.append(
            (
                case.workflow,
                case.family,
                case.variant,
                checksum(case.spans),
                case.target,
                case.passed,
            )
        )
    counts = Counter(w for w, _ in groups)
    if len(counts) != 3 or set(counts.values()) != {FAMILIES}:
        raise ValueError("Unexpected population")
    for rows in groups.values():
        if (
            len(rows) != 6
            or sum(c.passed for c in rows) != 2
            or len({c.variant for c in rows}) != 6
        ):
            raise ValueError("Partial family")
    return checksum(manifest)


def run() -> tuple[Row, Row]:
    for source in ("eval/transfer.sha256", "eval/contracts.sha256"):
        for line in Path(source).read_text().splitlines():
            expected, name = line.split()
            if hashlib.sha256(Path(name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"Predictor changed: {name}")
    batch = list(cases(SEED, FAMILIES))
    population = validate(batch)
    predictions = []
    elapsed = []
    for c in batch:
        wire = encode(c.spans)
        spans, bad = decode(wire, PROTO, capture=True)
        if bad or len(spans) != len(c.spans):
            raise ValueError("Incomplete round trip")
        before = perf_counter_ns()
        hit = assess(spans)
        elapsed.append(perf_counter_ns() - before)
        if hit != assess(c.spans):
            raise ValueError("Contract verdict differs after OTLP")
        meta, rejected = decode(wire, PROTO, capture=False)
        if rejected or assess(meta)["checked"]:
            raise ValueError("Unexpected payload access")
        predictions.append({**checked(spans), "contracts": hit["candidate_id"]})
    samples = list(zip(batch, predictions, strict=True))
    overall = grouped(samples)
    workflows: dict[str, list[Sample]] = defaultdict(list)
    interventions: dict[str, list[Sample]] = defaultdict(list)
    for case, guess in samples:
        workflows[case.workflow].append((case, guess))
        interventions[case.workflow + "/" + case.variant].append((case, guess))
    intervals = {}
    for method in overall:
        if method == "contracts":
            continue
        pairs = [
            (c.family, int(p["contracts"] == c.target) - int(p[method] == c.target))
            for c, p in samples
            if not c.passed
        ]
        intervals[method] = {
            "delta": sum(d for _, d in pairs) / len(pairs),
            **bootstrap([(k, d) for k, d in pairs]),
        }
    return {
        "version": VERSION,
        "seed": SEED,
        "families_per_workflow": FAMILIES,
        "manifest_sha256": population,
        "predictions_sha256": checksum(predictions),
        "generator_sha256": hashlib.sha256(
            Path("sdk_examples/fresh.py").read_bytes()
        ).hexdigest(),
        "overall": overall,
        "contracts_minus_baselines": intervals,
        "by_workflow": {k: grouped(rows) for k, rows in workflows.items()},
        "contracts_by_intervention": {
            k: score(rows, "contracts") for k, rows in interventions.items()
        },
    }, distribution(elapsed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    result, timing = run()
    if parser.parse_args().check and result != json.loads(REFERENCE.read_text()):
        raise SystemExit("Frozen scorecard changed")
    directory = Path(".local/semantic")
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "results.json").write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
    for method, m in result["overall"].items():
        print(
            method,
            m["correct"],
            "/",
            m["failures"],
            "exact,",
            m["run"]["fp"],
            "false alarms",
        )
    print("Offline contract evaluation", timing)
