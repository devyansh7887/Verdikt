"""Outcome-blind transfer experiment. No fitted parameters or application-specific keys."""

import json
from graphlib import CycleError, TopologicalSorter
from typing import Any

from .blind import excerpt, restricted_span
from .rules import TERMINALS, Span, _graph, _paths, evaluate
from .semantic import predict as lookup

SEED = 47192
FAMILIES = 40
ALLOWED = frozenset(
    [
        "trace_id",
        "span_id",
        "parent_id",
        "start_ns",
        "name",
        "tool",
        "operation",
        "status",
        "error_type",
        "attempt",
        "max_attempts",
        "retry_group",
        "depends_on",
        "input",
        "output",
        "truncated",
        "task",
        "stage",
        "step_index",
        "dataset_version",
        "tool_call_id",
    ]
)


def visible(spans: list[Span]) -> list[Span]:
    """Drop metadata, checks and hidden labels before any predictor sees the trace."""
    view = []
    for s in spans:
        if restricted_span(s):
            continue
        row = {k: v for k, v in s.items() if k in ALLOWED}
        for key in ("input", "output", "task"):
            if key in row:
                row[key] = excerpt(s, key)
        if not row.get("parent_id"):
            # Same hypothetical failure on every run, including successes.
            row["outcome"] = "fail"
        view.append(row)
    return view


def extreme(errors: list[Span], last: bool = False) -> str | None:
    if not errors:
        return None
    if len(errors) == 1:
        return str(errors[0]["span_id"])
    if any(s.get("start_ns") is None for s in errors):
        return None
    time = (max if last else min)(int(s["start_ns"]) for s in errors)
    hits = [str(s["span_id"]) for s in errors if int(s["start_ns"]) == time]
    return hits[0] if len(hits) == 1 else None


def _fields(value: Any) -> dict[str, Any]:
    if not isinstance(value, str) or len(value) > 16384:
        return {}
    try:
        obj = json.loads(value)
    except (ValueError, RecursionError):
        return {}
    if not isinstance(obj, dict):
        return {}
    return {k: v for k, v in obj.items() if type(v) in (int, float, str, bool)}


def _mismatch(s: Span, parents: list[Span]) -> bool:
    # Only flag when the immediate producers unanimously disagree with a
    # same-name scalar consumed by this action. Transformations can be valid.
    args = _fields(s.get("input"))
    sources = [_fields(p.get("output")) for p in parents if p["status"] == "ok"]
    for key, value in args.items():
        observed = [source[key] for source in sources if key in source]
        if (
            observed
            and all(v == observed[0] for v in observed)
            and value != observed[0]
        ):
            return True
    return False


def dependency(spans: list[Span]) -> str | None:
    """Experimental top-1 only. Return no target for conflicting branches or gaps."""
    nodes = {s["span_id"]: s for s in spans}
    graph = _graph(nodes)
    sinks = {i for i, s in nodes.items() if s.get("tool") in TERMINALS}
    if len(sinks) != 1 or len(nodes) != len(spans):
        return None
    path = _paths(graph, sinks)
    if not path.keys() <= nodes.keys():
        return None
    result = evaluate(spans)
    recovered = {r["span_id"] for r in result["verdicts"] if r["recovered"]}
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError:
        return None
    downstream: set[str] = set()
    first = []
    for i in order:
        if i not in path:
            continue
        if downstream.intersection(graph[i]):
            downstream.add(i)
            continue
        s = nodes[i]
        if i in recovered or not s.get("parent_id"):
            continue
        if (
            s["status"] == "error"
            or i == result["candidate_id"]
            or _mismatch(s, [nodes[p] for p in graph[i]])
        ):
            downstream.add(i)
            first.append(i)
    return first[0] if len(first) == 1 else None


def predict(spans: list[Span]) -> dict[str, str | None]:
    """All methods consume the same view. Never pass a case or oracle here."""
    view = visible(spans)
    rules = evaluate(view)
    recovered = {v["span_id"] for v in rules["verdicts"] if v["recovered"]}
    leaves = {v["span_id"] for v in rules["verdicts"]}
    errors = [s for s in view if s["span_id"] in leaves and s["status"] == "error"]
    terminals = [s for s in view if s.get("tool") in TERMINALS]
    deps = terminals[0].get("depends_on", []) if len(terminals) == 1 else []
    return {
        "first_error": extreme(errors),
        "last_error": extreme(errors, last=True),
        "unrecovered": extreme([s for s in errors if s["span_id"] not in recovered]),
        "predecessor": deps[0] if len(deps) == 1 and deps[0] in leaves else None,
        "rules": rules["candidate_id"],
        "lookup": lookup(view)[0],
        "dependency": dependency(view),
    }
