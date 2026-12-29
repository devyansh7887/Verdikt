"""A narrow semantic check over trace evidence, independent of outcome and version."""

import json
import re
from typing import Any

from .blind import excerpt, restricted_span
from .rules import _cite, _finding, _missing

VERSION = "lookup-consistency-v1"
Span = dict[str, Any]
Prediction = tuple[str | None, dict[str, Span]]
_TASK = {
    "search": re.compile(
        r"Find the one-based top-level declaration line of (\w+) in [\w.]+\.py\."
    ),
    "query": re.compile(
        r"Return the Unicode code points of the exact HTML5 entity &([A-Za-z0-9]+;?) including case distinctions\."
    ),
}


def _observed(tool: str, symbol: str, raw: str, choice: str) -> Span | None:
    """Return a single supported option. Validate the capture format before citing it."""
    try:
        options = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(options, list):
        return None
    valid = []
    for option in options:
        if not isinstance(option, dict) or not isinstance(option.get("value"), str):
            return None
        if tool == "search":
            if (
                option.keys() != {"declaration", "value"}
                or type(option["declaration"]) is not bool
                or not re.fullmatch(r"[1-9][0-9]{0,8}", option["value"])
            ):
                return None
            match = option["declaration"]
        else:
            if (
                option.keys() != {"name", "value"}
                or not isinstance(option["name"], str)
                or option["name"].casefold() != symbol.casefold()
                or not re.fullmatch(
                    r"U\+[0-9A-F]{4,6}(?: U\+[0-9A-F]{4,6})?", option["value"]
                )
            ):
                return None
            match = option["name"] == symbol
        if match:
            valid.append(option)
    if (
        len(valid) != 1
        or json.dumps(options, sort_keys=True) != raw
        or not any(o["value"] == choice for o in options)
    ):
        return None
    expected = valid[0]
    if tool == "search" and any(
        o["value"] == expected["value"] and not o["declaration"] for o in options
    ):
        return None
    return expected


def _selection(root: Span, lookup: Span, select: Span) -> tuple[Span, str] | None:
    """The local decision has no access to subsequent submissions."""
    task = excerpt(root, "task")
    query = excerpt(lookup, "input")
    observation = excerpt(lookup, "output")
    arguments = excerpt(select, "input")
    choice = excerpt(select, "output")
    if not task or not query or not observation or not arguments or not choice:
        return None
    tool = lookup["tool"]
    match = _TASK[tool].fullmatch(task)
    if not match:
        return None
    symbol = match[1]
    if query != json.dumps({"query": symbol}):
        return None
    # The blind projection may end before the policy field. Match the literal
    # option array and query without using any policy value to decide validity.
    prefix = '{"options": ' + observation + ', "query": ' + json.dumps(symbol)
    if arguments not in (prefix, prefix + "}"):
        return None
    option = _observed(tool, symbol, observation, choice)
    if option is None:
        return None
    consistent = choice == option["value"]
    if consistent:
        reason = "The selected value matches the uniquely supported option."
    elif tool == "search":
        reason = "The selected line is a mention. A different observed line is marked as the declaration."
    else:
        reason = "The selected code points conflict with the option whose spelling matches the requested entity exactly."
    finding = _finding(
        "pass" if consistent else "fail",
        "lookup_consistency",
        reason,
        _cite(root, "task"),
        _cite(lookup, "output", json.dumps(option, sort_keys=True)),
        _cite(select, "output"),
        category=None if consistent else "tool_misuse",
    )
    finding.update(span_id=select["span_id"], path=[])
    return finding, option["value"]


def predict(spans: list[Span]) -> Prediction:
    """Return a proposal even for unchecked runs. Eligibility is scored separately."""
    if (
        len(spans) != 4
        or len({s.get("trace_id") for s in spans}) != 1
        or len({s.get("span_id") for s in spans}) != 4
        or any(
            not s.get("trace_id") or not s.get("span_id") or restricted_span(s)
            for s in spans
        )
    ):
        return None, {}
    roots = [s for s in spans if not s.get("parent_id")]
    if (
        len(roots) != 1
        or roots[0].get("depends_on")
        or any(
            type(s.get("step_index")) is not int for s in spans if s.get("parent_id")
        )
    ):
        return None, {}
    root = roots[0]
    actions = {s.get("step_index"): s for s in spans if s.get("parent_id")}
    if actions.keys() != {0, 1, 2}:
        return None, {}
    lookup, select, submit = (actions[i] for i in range(3))
    if (
        lookup.get("tool") not in _TASK
        or select.get("tool") != "select"
        or submit.get("tool") != "submit"
        or any(
            s.get("parent_id") != root["span_id"]
            or s.get("operation") != "execute_tool"
            or "tool" in s.get("truncated", ())
            for s in actions.values()
        )
        or lookup.get("depends_on")
        or select.get("depends_on") != [lookup["span_id"]]
        or lookup.get("status") != "ok"
        or select.get("status") != "ok"
    ):
        return None, {}
    evaluation = _selection(root, lookup, select)
    if not evaluation:
        return None, {}
    finding, supported = evaluation
    sid = select["span_id"]
    findings = {sid: finding}
    # Retrospective link. A local discrepancy is insufficient without propagation.
    submitted = excerpt(submit, "output")
    if (
        finding["status"] == "pass"
        or not submitted
        or _missing(submitted)
        or submit.get("status") != "ok"
        or submit.get("depends_on") != [sid]
        or excerpt(submit, "input") != json.dumps({"value": submitted})
    ):
        return None, findings
    if submitted == supported:
        finding.update(recovered=True, recovered_by=submit["span_id"])
    elif submitted == select["output"]:
        finding["path"] = [sid, submit["span_id"]]
        return sid, findings
    return None, findings
