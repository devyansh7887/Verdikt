"""Local findings and retrospective attribution over one sanitized snapshot."""

from __future__ import annotations

import json
import re
from collections import defaultdict, deque
from graphlib import CycleError, TopologicalSorter
from typing import Any

Span = dict[str, Any]
Finding = dict[str, Any]
Graph = dict[str, set[str]]
TERMINALS = {"submit", "finish"}


def _cite(span: Span, field: str, excerpt: str | None = None) -> dict[str, Any]:
    """Produce literal offsets from stored fields, never generated text."""
    value = span[field]
    text = value if isinstance(value, str) else json.dumps(value)
    quote = (excerpt or text)[:200]
    start = text.index(quote)
    return {
        "span_id": span["span_id"],
        "field": field,
        "quote": quote,
        "start": start,
        "end": start + len(quote),
    }


def _graph(nodes: dict[str, Span]) -> Graph:
    # Containment, wall time and completion order never supply causal edges.
    # The adapter promotes same-trace links to depends_on. Cross-trace links stay metadata.
    graph: Graph = {i: set(s.get("depends_on") or []) for i, s in nodes.items()}
    calls: dict[str, list[str]] = defaultdict(list)
    sequences: dict[str, dict[int, list[str]]] = defaultdict(lambda: defaultdict(list))
    for i, s in nodes.items():
        if not _missing(s.get("tool_call_id")) and s.get("operation") != "execute_tool":
            calls[s["tool_call_id"]].append(i)
        if s.get("parent_id") and type(s.get("step_index")) is int:
            sequences[s["parent_id"]][s["step_index"]].append(i)
    for i, s in nodes.items():
        producers = calls.get(s.get("tool_call_id", ""), [])
        if s.get("operation") == "execute_tool" and len(producers) == 1:
            graph[i].add(producers[0])
    for steps in sequences.values():
        for index, current in steps.items():
            previous = steps.get(index - 1, [])
            if len(previous) == len(current) == 1:
                graph[current[0]].add(previous[0])
    return graph


def _paths(graph: Graph, sinks: set[str]) -> dict[str, str | None]:
    """One shortest link to a terminal per vertex. Ties only affect display."""
    next_step: dict[str, str | None] = dict.fromkeys(sorted(sinks))
    queue = deque(next_step)
    while queue:
        step = queue.popleft()
        for before in sorted(graph.get(step, ())):
            if before not in next_step:
                next_step[before] = step
                queue.append(before)
    return next_step


def _finding(
    status: str,
    kind: str,
    reason: str,
    *refs: dict[str, Any],
    category: str | None = None,
    recovered_by: str | None = None,
) -> Finding:
    return {
        "status": status,
        "kind": kind,
        "reason": reason,
        "category": category,
        "recovered": bool(recovered_by),
        "recovered_by": recovered_by,
        "evidence": list(refs),
    }


def _missing(value: str | None) -> bool:
    return not value or bool(
        re.search(r"\[(redacted|truncated)\]|<(redacted|truncated)>", value, re.IGNORECASE)
    )


def _local(s: Span, root: Span) -> Finding:
    tool, payload = s.get("tool"), s.get("input")
    status = _cite(s, "status")
    if {"input", "output", "tool"} & set(s.get("truncated", ())):
        return _finding("insufficient_data", "missing", "Captured content was truncated.", status)
    # A known synthetic tool schema. Other agents may have different contracts.
    if (
        tool in {"edit", "read"}
        and root.get("dataset_version") == "synthetic-v1"
        and isinstance(payload, str)
        and not _missing(payload)
    ):
        try:
            data = json.loads(payload)
        except (ValueError, RecursionError):
            data = None
        path = data.get("path") if isinstance(data, dict) else None
        if not isinstance(path, str) or not path.strip():
            return _finding(
                "fail",
                "tool_misuse",
                "This tool requires a nonempty string path.",
                _cite(s, "input"),
                category="tool_misuse",
            )
        if tool == "edit":
            constraint = re.fullmatch(r"Edit only (\S+)", root.get("task") or "")
            if not constraint or _missing(root["task"]) or "task" in root.get("truncated", ()):
                return _finding(
                    "insufficient_data", "missing", "No explicit allowed edit target.", status
                )
            if path != constraint[1]:
                return _finding(
                    "fail",
                    "tool_misuse",
                    "The edit targets a different file than the task permits.",
                    _cite(root, "task"),
                    _cite(s, "input", path if path in payload else None),
                    category="tool_misuse",
                )
    if s["status"] == "error":
        error = s.get("error_type") or ""
        if re.search(r"timeout|connection|transport|unavailable|network", error, re.IGNORECASE):
            return _finding(
                "unjudged",
                "infrastructure",
                "Transport failed. Agent fault is unproven.",
                status,
                _cite(s, "error_type"),
            )
        return _finding("unjudged", "action_error", "Execution failed. The cause is unknown.", status)
    if _missing(payload) or _missing(s.get("output")):
        return _finding(
            "insufficient_data", "missing", "Missing input or output prevents a semantic check.", status
        )
    if (
        s["status"] == "ok"
        and tool in {"read", "edit", *TERMINALS}
        and root.get("dataset_version") == "synthetic-v1"
    ):
        return _finding("pass", "success", "The tool completed without a rule violation.", status)
    return _finding("unjudged", "unknown", "No deterministic rule covers this action.", status)


def _recovery(s: Span, successor: Span) -> Finding:
    return _finding(
        "unjudged",
        "recovered",
        "A subsequent attempt succeeded locally.",
        _cite(s, "status"),
        _cite(successor, "status"),
        recovered_by=successor["span_id"],
    )


def _retries(leaves: dict[str, Span], findings: dict[str, Finding], graph: Graph) -> None:
    groups: dict[str, list[Span]] = defaultdict(list)
    finishes = {
        dep: s
        for i, s in leaves.items()
        if s.get("tool") == "finish" and (s.get("output") or "").lower() == "no patch after retry limit"
        for dep in graph[i]
    }
    for i, s in leaves.items():
        replacement = leaves.get(s.get("recovered_by", ""))
        if (
            replacement
            and replacement["status"] == "ok"
            and s["status"] == "error"
            and s["name"] == replacement["name"]
            and not findings[i]["category"]
        ):
            findings[i] = _recovery(s, replacement)
        if not _missing(s.get("retry_group")) and type(s.get("attempt")) is int:
            groups[s["retry_group"]].append(s)
    for group in groups.values():
        group.sort(key=lambda s: s["attempt"])
        last = group[-1]
        if (
            not last.get("tool")
            or _missing(last.get("input"))
            or any(s.get("truncated") for s in group)
            or len({(s.get("tool"), s.get("input"), s.get("parent_id")) for s in group}) != 1
            or len({s["attempt"] for s in group}) != len(group)
        ):
            continue
        successor = None
        for s in reversed(group):
            i = s["span_id"]
            if s["status"] == "ok" and not findings[i]["category"]:
                successor = s
            elif successor and s["status"] == "error" and not findings[i]["category"]:
                findings[i] = _recovery(s, successor)
        i = last["span_id"]
        if (
            i in finishes
            and len(group) == last.get("max_attempts")
            and all(
                s["attempt"] == n
                and s["status"] == "error"
                and not findings[s["span_id"]]["category"]
                and s.get("max_attempts", len(group)) == len(group)
                for n, s in enumerate(group, 1)
            )
        ):
            findings[i] = _finding(
                "fail",
                "retry_exhaustion",
                "Every declared attempt failed and the dependent finish recorded no patch.",
                _cite(last, "attempt"),
                _cite(last, "max_attempts"),
                _cite(last, "status"),
                _cite(finishes[i], "output"),
                category="retry_exhaustion",
            )


def _summary(leaves: dict[str, Span], findings: dict[str, Finding]) -> dict[str, Any]:
    names = {"acquire", "map", "reason", "verify", "deliver"}
    names.update(s.get("stage") or "other" for s in leaves.values())
    stages = {
        name: {"pass": 0, "fail": 0, "unjudged": 0, "insufficient_data": 0, "recovered": 0}
        for name in sorted(names)
    }
    for i, s in leaves.items():
        stage = stages[s.get("stage") or "other"]
        stage[findings[i]["status"]] += 1
        stage["recovered"] += int(findings[i]["recovered"])
    return {
        name: dict(
            counts,
            status="failed"
            if counts["fail"]
            else "partial"
            if counts["unjudged"] or counts["insufficient_data"]
            else "passed"
            if counts["pass"]
            else "not_applicable",
        )
        for name, counts in stages.items()
    }


def evaluate(spans: list[Span]) -> dict[str, Any]:
    if len({s["trace_id"] for s in spans}) != 1:
        raise ValueError("expected one trace")
    nodes = {s["span_id"]: s for s in sorted(spans, key=lambda s: s["span_id"])}
    if len(nodes) != len(spans):
        raise ValueError("duplicate span")
    roots = [s for s in spans if not s.get("parent_id")]
    root = roots[0] if len(roots) == 1 else {}
    parents = {s["parent_id"] for s in spans if s.get("parent_id")}
    leaves = {i: s for i, s in nodes.items() if i not in parents and s.get("parent_id")}
    graph = _graph(nodes)
    sinks = {i for i, s in leaves.items() if s.get("tool") in TERMINALS}
    links = _paths(graph, sinks)
    findings = {i: _local(s, root) for i, s in leaves.items()}
    _retries(leaves, findings, graph)

    # A candidate is minimal iff no upstream dependency is another candidate.
    upstream: set[str] = set()
    leads = []
    try:
        ordering = list(TopologicalSorter(graph).static_order())
    except CycleError:
        # Inferred sequence edges can conflict with otherwise valid explicit links.
        ordering = []
    for i in ordering:
        if i not in links:
            continue
        if upstream.intersection(graph.get(i, ())):
            upstream.add(i)
        elif i in findings and findings[i]["category"] and not findings[i]["recovered"]:
            leads.append(i)
            upstream.add(i)
    leads.sort()
    for i, finding in findings.items():
        path = []
        if i in leads:
            step: str | None = i
            while step is not None:
                path.append(step)
                step = links[step]
        finding.update(span_id=i, path=path)

    outcome = root.get("outcome")
    gaps = (parents | set(links)) - nodes.keys()
    missing = any(
        v["status"] == "insufficient_data" for i, v in findings.items() if not sinks or i in links
    )
    candidate = None
    if len(roots) > 1:
        state, reason = "ambiguous", "Multiple roots prevent a unique run interpretation."
    elif outcome == "pass":
        state, reason = "no_failure", "The recorded check passed. Local issues remain visible."
    elif outcome != "fail":
        state, reason = "unknown", "No conclusive run outcome was recorded."
    elif not ordering:
        state, reason = "unresolved", "Conflicting dependency and sequence information."
    elif gaps or missing or not leaves:
        state, reason = (
            "insufficient_data",
            "Missing spans or action content prevent reliable attribution.",
        )
    elif len(leads) > 1:
        state, reason = (
            "ambiguous",
            "Independent violations reach the output with no ordering between them.",
        )
    elif leads:
        candidate = leads[0]
        state, reason = (
            "candidate",
            "Earliest evidenced violation linked to the output. Causality is unconfirmed.",
        )
    else:
        state, reason = "unresolved", "No evidenced agent mistake could be linked to the failed check."
    return {
        "trace_id": spans[0]["trace_id"],
        "span_count": len(spans),
        "candidate_id": candidate,
        "category": findings[candidate]["category"] if candidate else None,
        "attribution_state": state,
        "reason": reason,
        "alternatives": leads if state in {"ambiguous", "insufficient_data"} else [],
        "stages": _summary(leaves, findings),
        "verdicts": list(findings.values()),
        "coverage": {
            "eligible": len(leaves),
            "decided": sum(v["status"] in {"pass", "fail"} for v in findings.values()),
        },
    }
