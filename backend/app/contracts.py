"""Offline contract checks. Inputs are observations, never reference labels."""

from __future__ import annotations

import json
from collections import Counter
from graphlib import CycleError, TopologicalSorter
from math import prod
from typing import Any

from .rules import TERMINALS, Span, _graph, _paths
from .transfer import visible

SEED = 713409
FAMILIES = 48
VERSION = "tool-contracts-v1"
REASONS = {
    "select_min": "The selected ID does not have the unique lowest value.",
    "select_max": "The selected ID does not have the unique highest value.",
    "sum": "The returned total differs from the sum of the inputs.",
    "product": "The returned value differs from the product of the inputs.",
    "scale": "The scaled value differs after rounding half up.",
    "retain": "The output changed item counts. Reordering alone is allowed.",
}


def _integer(n: Any) -> bool:
    return type(n) is int and abs(n) <= 10**18


def _items(values: Any) -> bool:
    return (
        isinstance(values, list)
        and len(values) <= 256
        and all(isinstance(v, str) and 0 < len(v) <= 256 for v in values)
    )


def expected(tool: str, args: dict) -> dict | None:
    """Compute only on a recognized schema. A tie is not a unique selection."""
    if tool in {"select_min", "select_max"} and args.keys() == {"options"}:
        options = args["options"]
        if not isinstance(options, list) or not 1 <= len(options) <= 256:
            return None
        scores: dict[str, int] = {}
        for item in options:
            if (
                not isinstance(item, dict)
                or item.keys() != {"id", "value"}
                or not _items([item["id"]])
                or item["id"] in scores
                or not _integer(item["value"])
            ):
                return None
            scores[item["id"]] = item["value"]
        best = (min if tool == "select_min" else max)(scores.values())
        ids = [k for k, v in scores.items() if v == best]
        return {"id": ids[0]} if len(ids) == 1 else None
    if tool == "retain" and args.keys() == {"items"} and _items(args["items"]):
        return {"items": args["items"]}
    if tool in {"sum", "product"} and args.keys() == {"values"}:
        numbers = args["values"]
        if (
            isinstance(numbers, list)
            and 1 <= len(numbers) <= 128
            and all(map(_integer, numbers))
        ):
            return {"value": (sum if tool == "sum" else prod)(numbers)}
    if (
        tool == "scale"
        and args.keys() == {"value", "numerator", "denominator"}
        and all(_integer(x) and x >= 0 for x in args.values())
        and args["denominator"]
    ):
        base = args["value"] * args["numerator"]
        divisor = args["denominator"]
        return {"value": (2 * base + divisor) // (2 * divisor)}
    return None


def _unique(pairs: list[tuple[str, Any]]) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key")
    return result


def violation(s: Span) -> bool | None:
    tool = s.get("tool")
    if tool not in REASONS or s.get("status") != "ok" or s.get("truncated"):
        return None
    parsed = []
    for key in ("input", "output"):
        raw = s.get(key)
        if not isinstance(raw, str) or len(raw) > 16384:
            return None
        try:
            obj = json.loads(raw, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            return None
        if not isinstance(obj, dict):
            return None
        parsed.append(obj)
    args, result = parsed
    wanted = expected(tool, args)
    if wanted is None or result.keys() != wanted.keys():
        return None
    if "items" in wanted:
        if not _items(result["items"]):
            return None
        return Counter(result["items"]) != Counter(wanted["items"])
    key = next(iter(wanted))
    if type(result[key]) is not type(wanted[key]):
        return None
    return result[key] != wanted[key]


def assess(spans: list[Span]) -> dict[str, Any]:
    """One minimal violation linked to a terminal, or an explicit abstention."""
    empty = {
        "version": VERSION,
        "candidate_id": None,
        "checked": 0,
        "state": "incomplete",
        "reason": None,
    }
    view = visible(spans)
    nodes = {s["span_id"]: s for s in view}
    roots = [i for i, s in nodes.items() if not s.get("parent_id")]
    sinks = {i for i, s in nodes.items() if s.get("tool") in TERMINALS}
    if (
        len({s["trace_id"] for s in view}) != 1
        or len(nodes) != len(view)
        or len(roots) != 1
        or len(sinks) != 1
    ):
        return empty
    graph = _graph(nodes)
    parents = {
        i: {s["parent_id"]} if s.get("parent_id") else set() for i, s in nodes.items()
    }
    if any(not edges <= nodes.keys() for edges in (*graph.values(), *parents.values())):
        return empty
    try:
        TopologicalSorter(parents).prepare()
        order = list(TopologicalSorter(graph).static_order())
    except CycleError:
        return empty
    path = _paths(graph, sinks)
    blocked: set[str] = set()
    checks = 0
    first = []
    for i in order:
        if i not in path or i in roots:
            continue
        finding = violation(nodes[i])
        checks += int(finding is not None)
        if blocked.intersection(graph[i]):
            blocked.add(i)
        elif finding:
            blocked.add(i)
            first.append(i)
    if len(first) != 1:
        state = "ambiguous" if first else "no_violation" if checks else "unsupported"
        return {**empty, "state": state, "checked": checks}
    step = first[0]
    return {
        **empty,
        "state": "candidate",
        "checked": checks,
        "candidate_id": step,
        "reason": REASONS[nodes[step]["tool"]],
    }
