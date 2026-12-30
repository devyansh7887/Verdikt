"""Frozen-input metrics. This module never calls a provider or opens a review queue."""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from itertools import combinations
from statistics import mean
from typing import Any

from . import semantic
from .rules import _graph

Row = dict[str, Any]
CATEGORIES = ("tool_misuse", "hallucination", "retry_exhaustion", "goal_drift")
BINS = (*CATEGORIES, "other_failure", "no_failure", "unknown")
METHODS = ("first_error", "last_error", "rules", "semantic", "judge", "hybrid")
BINARY = ("pass", "fail")
SEED = 290921


def ratio(n: int, d: int, reason: str = "zero_denominator") -> Row:
    return {
        "numerator": n,
        "denominator": d,
        "value": n / d if d else None,
        "reason": None if d else reason,
    }


def localisation(targets: list[str], predictions: list[str | None]) -> Row:
    correct = sum(a == b for a, b in zip(targets, predictions, strict=True))
    predicted = sum(p is not None for p in predictions)
    return {
        "localisation": ratio(correct, len(targets), "no_unique_human_targets"),
        "coverage": ratio(predicted, len(targets), "no_unique_human_targets"),
        "conditional_accuracy": ratio(correct, predicted, "no_predictions"),
    }


def _prf(tp: int, fp: int, fn: int) -> Row:
    return {
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "support": tp + fn,
    }


def binary(tp: int, fp: int, fn: int, tn: int) -> Row:
    n = tp + fp + fn + tn
    chance = (tp + fp) * (tp + fn) + (tn + fp) * (tn + fn)
    kappa = None
    reason: str | None = "no_paired_labels" if not n else "constant_labels"
    if n and n * n != chance:
        kappa = ((tp + tn) * n - chance) / (n * n - chance)
        reason = None
    return {
        **_prf(tp, fp, fn),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "observed": ratio(tp + tn, n),
        "expected": ratio(chance, n * n),
        "kappa": kappa,
        "kappa_reason": reason,
        "prevalence": ratio(tp + fn, n),
        "prediction_prevalence": ratio(tp + fp, n),
    }


def steps(pairs: list[tuple[Row, Row, Row]]) -> Row:
    counts: Counter[str] = Counter()
    examples: dict[str, list[Row]] = {k: [] for k in ("tp", "fp", "tn", "fn")}
    cats: dict[str, Counter[str]] = {k: Counter() for k in CATEGORIES}
    for gold, pred, example in pairs:
        a, b = gold.get("status"), pred.get("status")
        if a not in BINARY:
            counts["undecidable"] += 1
            continue
        if b in BINARY:
            cell = ("t" if a == b else "f") + ("p" if b == "fail" else "n")
            counts[cell] += 1
            if example:
                examples[cell].append(example)
        else:
            counts["abstain"] += 1
            counts["missed"] += a == "fail"
        if a == "fail":
            actual = gold.get("category")
            guessed = pred.get("category") if b == "fail" else None
            if actual in cats:
                cats[actual]["tp" if actual == guessed else "fn"] += 1
            if guessed in cats and guessed != actual:
                cats[guessed]["fp"] += 1
        elif b == "fail":
            counts["unmatched"] += 1
    classes = {k: _prf(v["tp"], v["fp"], v["fn"]) for k, v in cats.items()}
    supported = [v["f1"]["value"] for v in classes.values() if v["support"]]
    result = binary(counts["tp"], counts["fp"], counts["fn"], counts["tn"])
    n = len(pairs) - counts["undecidable"]
    return {
        **result,
        "abstention": ratio(counts["abstain"], n),
        "coverage": ratio(n - counts["abstain"], n),
        "undecidable": counts["undecidable"],
        "adjusted_recall": ratio(counts["tp"], result["support"] + counts["missed"]),
        "category": classes,
        "macro_f1": mean(supported) if supported else None,
        "macro_reason": None if supported else "no_supported_classes",
        "unmatched": counts["unmatched"],
        "examples": examples,
    }


def bootstrap(values: list[tuple[str, int | None]], seed: int = SEED) -> Row:
    """Resample entire families, including missing rows, with replacement."""
    groups: dict[str, list[int]] = defaultdict(list)
    for family, value in values:
        group = groups[family]
        if value is not None:
            group.append(value)
    totals = [(sum(g), len(g)) for _, g in sorted(groups.items())]
    rng = random.Random(seed)
    samples = []
    if totals and any(n for _, n in totals):
        for _ in range(2000):
            num = den = 0
            for a, b in rng.choices(totals, k=len(totals)):
                num += a
                den += b
            if den:
                samples.append(num / den)
    samples.sort()

    def percentile(q: float) -> float:
        p = q * (len(samples) - 1)
        i = int(p)
        return samples[i] + (p - i) * (samples[math.ceil(p)] - samples[i])

    reason = None
    if sum(n > 0 for _, n in totals) < 2:
        reason = "fewer_than_two_eligible_families"
    elif len(samples) < 1900:
        reason = "over_five_percent_invalid"
    return {
        "low": None if reason else percentile(0.025),
        "high": None if reason else percentile(0.975),
        "invalid": 2000 - len(samples),
        "replicates": 2000,
        "seed": seed,
        "reason": reason,
    }


def psi(base: list[float], latest: list[float]) -> float:
    return sum((q - p) * math.log(q / p) for p, q in zip(base, latest, strict=True))


def _bin(r: Row) -> str:
    result = r.get("result") or {}
    state = result.get("attribution_state")
    if state == "candidate":
        category = result.get("category")
        return category if category in CATEGORIES else "other_failure"
    return "no_failure" if state == "no_failure" else "unknown"


def drift_windows(ordered: list[Row], threshold: float = 0.2) -> Row:
    """Compute PSI on one ordered stream. Only drift() selects report cohorts."""
    bins = [_bin(r) for r in ordered]
    base = [bins[:200].count(k) for k in BINS]
    current: list[int] = []
    contributions: list[float] = []
    warning = False
    high = low = 0
    history = []
    for end in range(300, len(bins) + 1, 25):
        current = [bins[end - 100 : end].count(k) for k in BINS]
        a = [(n + 0.5) / (200 + len(BINS) * 0.5) for n in base]
        b = [(n + 0.5) / (100 + len(BINS) * 0.5) for n in current]
        contributions = [
            (q - p) * math.log(q / p) for p, q in zip(a, b, strict=True)
        ]
        index = sum(contributions)
        high = high + 1 if index > threshold else 0
        low = low + 1 if index <= threshold else 0
        if high >= 2:
            warning = True
        if low >= 2:
            warning = False
        history.append({"end": end, "psi": index, "warning": warning})
    return {
        "runs": len(bins),
        "bins": list(BINS),
        "baseline": base if len(bins) >= 200 else [],
        "current": current,
        "contributions": contributions,
        "windows": history,
        "psi": sum(contributions) if contributions else None,
        "status": "insufficient_history"
        if not history
        else "warning"
        if warning
        else "stable",
    }


def drift(rows: list[Row], threshold: float = 0.2) -> Row:
    by_group: dict[tuple, list[Row]] = defaultdict(list)
    for r in rows:
        if (
            r.get("exclusion_reason")
            or r.get("provenance") == "synthetic"
            or not r.get("result")
        ):
            continue
        key = (
            r.get("service"),
            r.get("stratum") or r.get("repository"),
            r.get("capture_profile"),
            r.get("evaluator_id"),
        )
        by_group[key].append(r)
    groups = []
    for (service, stratum, profile, evaluator), group in by_group.items():
        ordered = sorted(
            group, key=lambda r: (r.get("finished_at") or "", r["trace_id"])
        )
        groups.append(
            {
                "service": service,
                "stratum": stratum,
                "capture_profile": profile,
                "evaluator_id": evaluator,
                **drift_windows(ordered, threshold),
            }
        )
    statuses = {g["status"] for g in groups}
    return {
        "groups": groups,
        "threshold": threshold,
        "status": "warning"
        if "warning" in statuses
        else "stable"
        if statuses == {"stable"}
        else "insufficient_history",
    }


def _eligible(rows: list[Row]) -> list[Row]:
    return [
        r
        for r in rows
        if not r.get("exclusion_reason") and r.get("provenance") != "synthetic"
    ]


def compare(rows: list[Row], base: str, candidate: str) -> Row:
    """Apply the gate only after validating all rows, including incomplete pairs."""
    selected = _eligible(rows)
    errors: set[str] = set()
    groups: dict[tuple, dict[str, Row]] = defaultdict(dict)
    key_fields = (
        "repository",
        "task_id",
        "target_sha",
        "environment",
        "check_version",
        "repeat",
        "dataset_version",
    )
    configs = (
        "budget",
        "capture_profile",
        "evaluator_id",
        "family",
        "split",
        "provenance",
    )
    seen = set()
    if not selected:
        errors.add("empty_manifest")
    if not base or not candidate or base == candidate:
        errors.add("invalid_versions")
    for row in selected:
        version = row.get("version")
        if version not in (base, candidate):
            errors.add("unexpected_version")
            continue
        if (
            any(
                row.get(k) in ("", None)
                for k in (*key_fields, *configs, "trace_id", "revision")
            )
            or type(row.get("must_pass")) is not bool
        ):
            errors.add("missing_configuration")
            continue
        key = tuple(row[k] for k in key_fields)
        if version in groups[key] or row["trace_id"] in seen:
            errors.add("duplicate")
            continue
        seen.add(row["trace_id"])
        groups[key][version] = row
    if len({r.get("evaluator_id") for r in selected}) > 1:
        errors.add("evaluator_mismatch")
    counts: Counter[str] = Counter()
    pairs = []
    observations = []
    for key, versions in sorted(groups.items(), key=lambda x: str(x[0])):
        a, b = versions.get(base, {}), versions.get(candidate, {})
        sample = a or b
        old = a.get("outcome", "unknown")
        new = b.get("outcome", "unknown")
        must = bool(a.get("must_pass") or b.get("must_pass"))
        diff = None
        if not a or not b:
            change = "unmatched"
            errors.add("incomplete_pair")
        elif any(a[k] != b[k] for k in configs):
            change = "invalid"
            errors.add("configuration_mismatch")
        elif old not in BINARY or new not in BINARY:
            change = "unknown"
            errors.add("unknown_outcome")
        else:
            diff = int(new == "pass") - int(old == "pass")
            change = {1: "fix", -1: "regression", 0: "unchanged_" + new}[diff]
            if must and new == "fail":
                counts["must_fail"] += 1
        observations.append((sample["family"], diff))
        counts[change] += 1
        pairs.append(
            {
                "family": sample["family"],
                "task_id": sample["task_id"],
                "base_trace": a.get("trace_id"),
                "base_revision": a.get("revision"),
                "candidate_trace": b.get("trace_id"),
                "candidate_revision": b.get("revision"),
                "base_outcome": old,
                "candidate_outcome": new,
                "must_pass": must,
                "change": change,
            }
        )
    fixes = counts["fix"]
    regressions = counts["regression"]
    passed = counts["unchanged_pass"]
    known = fixes + regressions + passed + counts["unchanged_fail"]
    if not known:
        errors.add("no_known_pairs")
    return {
        "base": base,
        "candidate": candidate,
        "known": known,
        "fixes": fixes,
        "regressions": regressions,
        "unchanged_pass": passed,
        "unchanged_fail": counts["unchanged_fail"],
        "must_pass_failures": counts["must_fail"],
        "unknown": counts["unknown"],
        "unmatched": counts["unmatched"],
        "invalid": counts["invalid"],
        "excluded": len(rows) - len(selected),
        "errors": sorted(errors),
        "pairs": pairs,
        "base_rate": ratio(passed + regressions, known),
        "candidate_rate": ratio(passed + fixes, known),
        "delta": ratio(fixes - regressions, known),
        "interval": bootstrap(observations),
        "exit_code": 2
        if errors
        else int(bool(counts["must_fail"]) or fixes < regressions),
    }


def _target(ids: set[str], graph: dict[str, set[str]]) -> str | None:
    """Find a unique minimal linked candidate. Never use presentation order."""
    minimal = ids.copy()
    for i in ids:
        pending = list(graph.get(i, ()))
        seen = set()
        while pending:
            j = pending.pop()
            if j in seen:
                continue
            if j in ids:
                minimal.discard(i)
                break
            seen.add(j)
            pending.extend(graph.get(j, ()))
    return next(iter(minimal)) if len(minimal) == 1 else None


def _by_span(values: list[Row]) -> dict[str, Row]:
    return {s["span_id"]: s for s in values}


def predictions(row: Row) -> dict[str, tuple[str | None, dict[str, Row]]]:
    """Predict before joining outcome receipts or human references."""
    from .rules import evaluate

    spans = row.get("spans", [])
    nodes = _by_span(spans)
    result = row.get("result") or {}
    # A constant hypothetical failure requests attribution irrespective of actual outcome.
    # The local classifier only uses action fields. No recorded check enters evaluation.
    masked = [
        {
            k: v
            for k, v in s.items()
            if k
            not in ("outcome", "check", "check_id", "task_id", "labels", "reviewer")
        }
        for s in spans
    ]
    for s in masked:
        if not s.get("parent_id"):
            s["outcome"] = "fail"
    rules = evaluate(masked) if masked else result
    findings = _by_span(rules.get("verdicts", []))
    errors = [
        nodes[k] for k in findings if k in nodes and nodes[k]["status"] == "error"
    ]
    timed = all(s.get("start_ns") is not None for s in errors)

    def extreme(first: bool) -> str | None:
        if not errors or (len(errors) > 1 and not timed):
            return None
        if len(errors) == 1:
            return errors[0]["span_id"]
        times = [int(s["start_ns"]) for s in errors]
        t = (min if first else max)(times)
        return errors[times.index(t)]["span_id"] if times.count(t) == 1 else None

    def selected(target: str | None) -> tuple[str | None, dict[str, Row]]:
        return target, {
            k: {"status": "fail" if k == target else "pass" if target else "unjudged"}
            for k in findings
        }

    judge = _by_span((result.get("judge") or {}).get("findings", []))
    linked = {
        k
        for k, v in judge.items()
        if v.get("status") == "fail"
        and (v.get("relevance") or {}).get("relevance") == "linked"
    }
    hybrid: dict[str, Row] = {}
    targets = linked.copy()
    rule_id = rules.get("candidate_id")
    if rule_id:
        targets.add(rule_id)
    conflicts = False
    for k in findings.keys() | judge.keys():
        j = judge.get(k, {})
        r = findings.get(k, {})
        if j.get("needs_review"):
            hybrid[k] = {}
            conflicts = True
        else:
            hybrid[k] = j if j.get("status") in BINARY else r
    graph = _graph(nodes)
    return {
        "semantic": semantic.predict(masked),
        "first_error": selected(extreme(True)),
        "last_error": selected(extreme(False)),
        "rules": (rule_id, findings),
        "judge": (_target(linked, graph), judge),
        "hybrid": (None if conflicts else _target(targets, graph), hybrid),
    }


def scored_predictions(
    row: Row,
) -> tuple[dict[str, tuple[str | None, dict[str, Row]]], bool]:
    """Apply identical availability rules to the scorecard and human review queue."""
    proposals = predictions(row)
    available = any(
        not finding.get("error_code")
        and finding.get("status") in (*BINARY, "insufficient_data")
        for finding in proposals["judge"][1].values()
    )
    if not available:
        # A rules fallback alone cannot count as a combined prediction.
        proposals["hybrid"] = (None, {})
    return proposals, available


def _valid(pointer: Row, nodes: dict[str, Row]) -> bool:
    import json

    value = nodes.get(pointer.get("span_id", ""), {}).get(pointer.get("field", ""))
    if value is None:
        return False
    text = value if isinstance(value, str) else json.dumps(value)
    a, b = pointer.get("start"), pointer.get("end")
    return (
        type(a) == type(b) == int
        and 0 <= a < b <= len(text)
        and text[a:b] == pointer.get("quote")
    )


def explanation_key(row: Row, method: str, sid: str, finding: Row) -> str:
    """Invalidate human confirmation if either the model or its exact finding changes."""
    source = (row.get("result") or {}).get("judge") or {}
    identity = {
        "evaluator": row["evaluator_id"],
        "method": method,
        "semantic": semantic.VERSION if method == "semantic" else None,
        "judge": source.get("evaluator_id") if method in ("judge", "hybrid") else None,
        "span": sid,
        "finding": finding,
    }
    return hashlib.sha256(
        json.dumps(identity, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def score(rows: list[Row]) -> Row:
    selected = _eligible(rows)
    checked = [r for r in selected if r.get("outcome") in BINARY]
    methods: dict[str, list[str | None]] = {k: [] for k in METHODS}
    observations: dict[str, list[tuple[str, int | None]]] = {k: [] for k in METHODS}
    decisions: dict[str, list[tuple[Row, Row, Row]]] = {k: [] for k in METHODS}
    pointers: dict[str, list[bool]] = {k: [] for k in METHODS}
    support: dict[str, list[bool]] = {k: [] for k in METHODS}
    passes: Counter[str] = Counter()
    denominators: Counter[str] = Counter()
    counts: Counter[str] = Counter()
    targets = []
    human: list[tuple[Row, Row, Row]] = []
    for r in selected:
        proposals, available = scored_predictions(r)
        nodes = _by_span(r.get("spans", []))
        refs = [
            v
            for v in (r.get("labels") or [])
            if v.get("state", "submitted") == "submitted"
        ]
        counts["reviewed"] += bool(refs)
        counts["double_reviewed"] += len(refs) >= 2
        counts["single_reviewed"] += len(refs) == 1
        choices = {(v.get("attribution_state"), v.get("candidate_id")) for v in refs}
        disagreement = bool(r.get("disagreement")) or len(choices) > 1
        counts["disagreements"] += disagreement
        resolution = r.get("resolution") if disagreement and len(refs) >= 2 else None
        counts["adjudicated"] += bool(resolution)
        reference = resolution or (
            refs[0] if len(refs) >= 2 and len(choices) == 1 else None
        )
        counts["steps"] += len(proposals["rules"][1])
        counts["judge_runs"] += available
        target = None
        if r.get("split") == "locked" and r.get("outcome") == "fail":
            if not refs:
                counts["unreviewed_failures"] += 1
            elif len(refs) == 1:
                counts["single_review_failures"] += 1
            elif not reference:
                counts["disputed_failures"] += 1
            elif reference.get("attribution_state") == "ambiguous":
                counts["ambiguous"] += 1
            elif reference.get("attribution_state") == "candidate" and reference.get(
                "candidate_id"
            ):
                target = reference["candidate_id"]
                targets.append(target)
            else:
                counts["unlocalisable"] += 1
        for name, (pred, findings) in proposals.items():
            if r.get("outcome") == "pass" and (
                name not in ("judge", "hybrid") or available
            ):
                denominators[name] += 1
                passes[name] += pred is not None
            if target is not None:
                methods[name].append(pred)
            if r.get("split") == "locked":
                observations[name].append(
                    (r["family"], int(pred == target) if target else None)
                )
            if r.get("support") and len(refs) >= 2:
                for sid, finding in findings.items():
                    vote = r["support"].get(explanation_key(r, name, sid, finding))
                    if type(vote) is bool:
                        support[name].append(vote)
            pointers[name].extend(
                _valid(p, nodes)
                for v in findings.values()
                for p in v.get("evidence", [])
            )
        reviewers = [_by_span(ref.get("step_labels", [])) for ref in refs]
        for a, b in combinations(reviewers, 2):
            human.extend((a[k], b[k], {}) for k in a.keys() & b.keys())
        if len(refs) < 2:
            continue
        # Agreement always uses the original independent votes, never the resolution.
        resolved = _by_span(resolution["step_labels"]) if resolution else {}
        for sid in sorted({k for reviewer in reviewers for k in reviewer}):
            step_choices = {
                (v.get(sid, {}).get("status"), v.get(sid, {}).get("category"))
                for v in reviewers
            }
            gold = resolved.get(sid) or (
                reviewers[0][sid] if len(step_choices) == 1 else {}
            )
            example = (
                {}
                if r["split"] == "locked"
                else {
                    "trace_id": r["trace_id"],
                    "revision": r["revision"],
                    "span_id": sid,
                }
            )
            for name, (_, findings) in proposals.items():
                decisions[name].append((gold, findings.get(sid, {}), example))
    baselines = {}
    successes = sum(r["outcome"] == "pass" for r in checked)
    for name in METHODS:
        obs = observations[name]
        diff = [
            (f, a - b if a is not None and b is not None else None)
            for (f, a), (_, b) in zip(obs, observations["rules"], strict=True)
        ]
        dependent = name in ("judge", "hybrid")
        measured = counts["judge_runs"] if dependent else len(selected)
        baselines[name] = {
            "available_runs": measured,
            "status": "judge_unavailable"
            if dependent and not measured
            else "partial_judge"
            if measured < len(selected)
            else "available",
            **localisation(targets, methods[name]),
            "spurious": ratio(passes[name], denominators[name], "no_evaluated_passes"),
            "steps": steps(decisions[name]),
            "interval": bootstrap(obs),
            "vs_rules": bootstrap(diff),
            "valid_pointers": ratio(sum(pointers[name]), len(pointers[name])),
            "confirmed_support": ratio(
                sum(support[name]), len(support[name]), "no_explanation_reviews"
            ),
        }
    latencies = [r["latency_ms"] for r in selected if r.get("latency_ms") is not None]

    def total(key: str) -> float | None:
        return (
            sum(r[key] for r in selected)
            if selected and all(r.get(key) is not None for r in selected)
            else None
        )

    timed = [
        r
        for r in selected
        if r.get("provider_latency_ms") is not None and r.get("provider_timed_attempts")
    ]
    timed_count = sum(r["provider_timed_attempts"] for r in timed)
    return {
        "provider_timed_attempts": timed_count,
        "provider_latency_ms": sum(
            r["provider_latency_ms"] * r["provider_timed_attempts"] for r in timed
        )
        / timed_count
        if timed_count
        else None,
        "provider_tokens": total("provider_tokens"),
        "runs": len(selected),
        "excluded": len(rows) - len(selected),
        "unknown": len(selected) - len(checked),
        "eligible": len(targets),
        "efficacy": ratio(successes, len(checked)),
        "baselines": baselines,
        "human_agreement": steps(human),
        "latency_ms": mean(latencies) if latencies else None,
        "attempts": total("attempts"),
        "cost_usd": total("cost_usd"),
        "evaluator_ids": sorted({r["evaluator_id"] for r in selected}),
        **{
            k: counts[k]
            for k in (
                "steps",
                "reviewed",
                "judge_runs",
                "single_reviewed",
                "double_reviewed",
                "disagreements",
                "adjudicated",
                "disputed_failures",
                "single_review_failures",
                "unreviewed_failures",
                "ambiguous",
                "unlocalisable",
            )
        },
    }


def markdown(report: Row) -> str:
    """Summary without individual labels, trace contents or private filenames."""

    def metric(m: Row) -> str:
        if m["value"] is None:
            return f"Unavailable ({m['reason']})"
        return f"{m['numerator']}/{m['denominator']} ({m['value']:.1%})"

    def bounds(i: Row) -> str:
        if i["reason"]:
            return f"Unavailable ({i['reason']}, {i['invalid']} invalid)"
        return f"{i['low']:.1%} to {i['high']:.1%} ({i['invalid']} invalid)"

    lines = ["# Verdikt evaluation", ""]
    if report.get("score"):
        s = report["score"]
        lines.extend(
            [
                f"{s['runs']} runs · {s['unknown']} unknown · {s['excluded']} excluded · {s['reviewed']} reviewed",
                f"Independent success {metric(s['efficacy'])}. Unique locked failure targets {s['eligible']}.",
                f"Double reviewed {s['double_reviewed']} · Single reviewed {s['single_reviewed']} · Disagreements {s['disagreements']} · Adjudicated {s['adjudicated']}",
                f"Locked failures pending review {s['unreviewed_failures']} · Single review {s['single_review_failures']} · Disputed {s['disputed_failures']} · Ambiguous {s['ambiguous']} · Unlocalisable {s['unlocalisable']}",
                f"Provider attempts {s['attempts']} · Cost USD {s['cost_usd'] if s['cost_usd'] is not None else 'unavailable'} · Tokens {s['provider_tokens'] if s['provider_tokens'] is not None else 'unavailable'}",
                f"Mean local evaluation ms {s['latency_ms'] if s['latency_ms'] is not None else 'unavailable'} · Mean provider ms {s['provider_latency_ms'] if s['provider_latency_ms'] is not None else 'unavailable'} ({s['provider_timed_attempts']} timed attempts)",
                "",
                "| Method | Localisation | 95% interval | Coverage | Conditional accuracy | Spurious on passes | Step F1 | Human-confirmed support |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for name, m in s["baselines"].items():
            lines.append(
                f"| {name} ({m['status']}) | {metric(m['localisation'])} | {bounds(m['interval'])} | {metric(m['coverage'])} | {metric(m['conditional_accuracy'])} | {metric(m['spurious'])} | {metric(m['steps']['f1'])} | {metric(m['confirmed_support'])} |"
            )
    if report.get("comparison"):
        p = report["comparison"]
        lines.extend(
            [
                "",
                "## Release comparison",
                "",
                f"Base {metric(p['base_rate'])} · Candidate {metric(p['candidate_rate'])} · Change {metric(p['delta'])}",
                f"95% paired family interval {bounds(p['interval'])}.",
                f"{p['fixes']} fixes · {p['regressions']} regressions · {p['known']} known · {p['unknown']} unknown · {p['unmatched']} unmatched",
                f"Exit {p['exit_code']} · {p['must_pass_failures']} must-pass failures · {', '.join(p['errors']) or 'complete pairs'}",
            ]
        )
    if report.get("drift"):
        lines.extend(
            ["", f"Drift {report['drift']['status']}. Drift warnings are advisory."]
        )
    return "\n".join(lines) + "\n"
