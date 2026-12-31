"""Opt-in diagnostics for known examples. Never part of the blind benchmark."""

import argparse
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.contracts import _unique, assess
from app.rules import TERMINALS, Span
from app.transfer import FAMILIES, SEED, visible

from sdk_examples import alfred, holdout

SCHEMAS = {
    ("transfer", "synthetic"): "choose_hub",
    ("billing", "synthetic"): "add_tax",
    ("alfred-desktop", "verdikt.alfred"): "reservations",
}


def _calendar(raw: str) -> dict:
    """Parse only the UTC-second Instant list emitted by the paired Java bridge."""
    if not raw.startswith("[") or not raw.endswith("]"):
        raise ValueError("Expected an Instant list")
    items = raw[1:-1].split(", ") if raw != "[]" else []
    for item in items:
        if not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", item
        ):
            raise ValueError("Expected an Instant")
        datetime.strptime(item, "%Y-%m-%dT%H:%M:%SZ")
    return {"items": items}


def _convert(tool: str, raw: str, output: str) -> tuple[str, dict, dict] | None:
    if tool == "reservations":
        return "retain", _calendar(raw), _calendar(output)
    args = json.loads(raw, object_pairs_hook=_unique)
    result = json.loads(output, object_pairs_hook=_unique)
    if not isinstance(args, dict) or not isinstance(result, dict):
        return None
    if tool == "choose_hub" and args.keys() == {"minutes"} and result.keys() == {"hub"}:
        costs = args["minutes"]
        hub = result["hub"]
        if not isinstance(costs, dict) or not 3 <= len(costs) <= 7:
            return None
        if type(hub) is not int or str(hub) not in costs:
            return None
        if not all(
            re.fullmatch(r"[1-9][0-9]{2}", k) and type(v) is int and v > 0
            for k, v in costs.items()
        ):
            return None
        options = [{"id": k, "value": v} for k, v in costs.items()]
        return "select_min", {"options": options}, {"id": str(hub)}
    if (
        tool == "add_tax"
        and args.keys() == {"net", "tax_percent"}
        and result.keys() == {"cents"}
    ) and all(
        type(v) is int and 0 <= v <= 10**18 for v in (*args.values(), result["cents"])
    ):
        scale = {
            "value": args["net"],
            "numerator": 100 + args["tax_percent"],
            "denominator": 100,
        }
        return "scale", scale, {"value": result["cents"]}
    return None


def adapt(spans: list[Span]) -> list[Span]:
    """Translate decoded spans in one known namespace without mutating the source."""
    if not spans:
        return []
    pair = spans[0].get("service"), spans[0].get("scope")
    tool = SCHEMAS.get(pair)
    if not tool or any((s.get("service"), s.get("scope")) != pair for s in spans):
        return []
    if tool == "reservations" and any(
        s.get("service_version") != alfred.REVISION
        or (
            not s.get("parent_id") and s.get("dataset_version") != "alfred-synthetic-v1"
        )
        for s in spans
    ):
        return []
    view = visible(spans)
    for row in view:
        row.pop("outcome", None)
        if row.get("tool") in TERMINALS:
            continue
        original = row.pop("tool", None)
        if original != tool or row.get("name") != tool or row.get("truncated"):
            continue
        raw, output = row.get("input"), row.get("output")
        if (
            not isinstance(raw, str)
            or not isinstance(output, str)
            or max(len(raw), len(output)) > 16384
        ):
            continue
        try:
            translated = _convert(tool, raw, output)
        except (ValueError, RecursionError):
            continue
        if translated:
            name, args, result = translated
            row.update(tool=name, input=json.dumps(args), output=json.dumps(result))
    return view


def report() -> dict[str, dict[str, int]]:
    counts: dict[str, dict[str, int]] = {}
    for case in holdout.cases(SEED, FAMILIES):
        result = assess(adapt(case.spans))
        hit = result["candidate_id"]
        group = "controls" if case.passed else case.variant
        tally = counts.setdefault(
            group, {"runs": 0, "checked": 0, "alarms": 0, "exact": 0}
        )
        tally["runs"] += 1
        tally["checked"] += int(result["checked"] > 0)
        tally["alarms"] += int(hit is not None)
        tally["exact"] += int(hit is not None and hit == case.target)
    return counts


def alfred_report() -> list[dict[str, Any]]:
    from app.ingest import PROTO, decode

    rows = []
    for packet in alfred.collect(
        Path(os.environ["ALFRED_REPO"]), Path(os.environ["JAVA_HOME"])
    ):
        spans, rejected = decode(packet, PROTO, capture=True)
        if rejected:
            raise ValueError("Alfred replay rejected")
        result = assess(adapt(spans))
        tools = {s["span_id"]: s.get("tool") for s in spans}
        rows.append(
            {
                "checked": result["checked"],
                "candidate": tools.get(result["candidate_id"]),
            }
        )
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alfred", action="store_true")
    args = parser.parse_args()
    print(json.dumps(report(), indent=2))
    if args.alfred:
        print(json.dumps(alfred_report(), indent=2))
