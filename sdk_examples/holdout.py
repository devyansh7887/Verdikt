"""Deterministic, synthetic counterfactuals. No detector or provider imports."""

from __future__ import annotations

import hashlib
import json
import random
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

Row = dict[str, Any]


@dataclass(frozen=True)
class Case:
    workflow: str
    family: str
    variant: str
    spans: list[Row]
    target: str | None
    passed: bool


@dataclass(frozen=True)
class Action:
    tool: str
    args: Row
    result: Row
    parents: tuple[int, ...] = ()
    error: str = ""
    attempt: int = 0


@dataclass(frozen=True)
class Execution:
    task: str
    actions: list[Action]
    passed: bool


def _begin(tool: str, args: Row, result: Row, noise: int) -> list[Action]:
    actions = []
    if noise & 1:
        actions.append(Action(tool, args, {}, error="Timeout", attempt=1))
    actions.append(Action(tool, args, result, attempt=2 if noise & 1 else 0))
    return actions


def _submit(actions: list[Action], payload: Row, noise: int) -> None:
    source = len(actions) - 1
    if noise & 2:
        actions.append(
            Action("cache_preview", {"format": "png"}, {}, (source,), "CacheFull")
        )
    if not payload:
        actions.append(Action("submit", {}, {}, (source,), "MissingPayload"))
    else:
        actions.append(Action("submit", payload, {"stored": True}, (source,)))


def _route(rng: random.Random, noise: int, fault: str) -> Execution:
    """Choose a transfer hub using the two legs of each available connection."""
    hubs = rng.sample(range(100, 999), rng.randrange(3, 8))
    # Distinct route totals guarantee the optimum is unique.
    totals = rng.sample(range(40, 221), len(hubs))
    legs = []
    for hub, total in zip(hubs, totals, strict=True):
        first = rng.randint(10, total - 10)
        legs.append((hub, first, total - first))
    args = {"origin": "A", "destination": "Z"}
    actions = _begin("timetable", args, {"connections": legs}, noise)
    costs = {h: a + b for h, a, b in legs}
    actions.append(
        Action(
            "combine_legs",
            {"connections": legs},
            {"minutes": costs},
            (len(actions) - 1,),
        )
    )
    ordered = sorted(costs, key=lambda hub: costs[hub])
    chosen = ordered[1 if fault == "choose" else 0]
    actions.append(
        Action("choose_hub", {"minutes": costs}, {"hub": chosen}, (len(actions) - 1,))
    )
    requested = (
        -1 if fault == "reserve" else ordered[1] if fault == "handoff" else chosen
    )
    reservation = (
        {"hub": requested, "duration": costs[requested]} if requested in costs else {}
    )
    actions.append(
        Action(
            "reserve",
            {"hub": requested},
            reservation,
            (len(actions) - 1,),
            "" if reservation else "UnknownHub",
        )
    )
    _submit(actions, reservation, noise)

    # Independent check directly against the network without the planner's cost table.
    final = actions[-1].args
    valid = any(
        final == {"hub": h, "duration": left + right}
        and all(left + right <= a + b for _, a, b in legs)
        for h, left, right in legs
    )
    return Execution(
        "Reserve the fastest A to Z transfer and report its hub and duration.",
        actions,
        valid,
    )


def _invoice(rng: random.Random, noise: int, fault: str) -> Execution:
    """Itemise, discount, and tax an order in integer cents."""
    rows = [
        (rng.randint(100, 9000), rng.randint(1, 6)) for _ in range(rng.randint(2, 7))
    ]
    discount = rng.choice([5, 10, 15, 20])
    tax = rng.choice([3, 6, 8, 11])
    actions = _begin("basket", {"currency": "USD"}, {"items": rows}, noise)
    subtotal = sum(unit * count for unit, count in rows)
    actions.append(
        Action("itemise", {"items": rows}, {"subtotal": subtotal}, (len(actions) - 1,))
    )
    amount = subtotal + 100 if fault == "handoff" else subtotal
    coupon = 110 if fault == "coupon" else discount
    discounted = (
        {"net": (amount * (100 - coupon) + 50) // 100} if 0 <= coupon <= 100 else {}
    )
    actions.append(
        Action(
            "apply_coupon",
            {"subtotal": amount, "percent": coupon},
            discounted,
            (len(actions) - 1,),
            "" if discounted else "InvalidDiscount",
        )
    )
    total = {}
    if discounted:
        raw = discounted["net"] * (100 + tax)
        total = {"cents": (raw + 50) // (1000 if fault == "tax" else 100)}
    actions.append(
        Action(
            "add_tax",
            {**discounted, "tax_percent": tax},
            total,
            (len(actions) - 1,),
            "" if total else "MissingNet",
        )
    )
    _submit(actions, total, noise)

    # Independent decimal arithmetic in dollars, rounding half up after each operation.
    def rounded(value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    gross = sum(
        (Decimal(price) / 100 for price, n in rows for _ in range(n)), Decimal(0)
    )
    net = rounded(gross - gross * discount / 100)
    due = rounded(net + net * tax / 100)
    valid = actions[-1].args == {"cents": int(due * 100)}
    task = f"Apply {discount}% off the basket then {tax}% tax. Round half up to cents after each step."
    return Execution(task, actions, valid)


def _target(twin: Execution, run: Execution, site: str | None) -> int | None:
    if not twin.passed or twin.task != run.task:
        raise ValueError("Clean execution or task mismatch")
    if site is None:
        if twin != run:
            raise ValueError("Control diverged")
        return None
    if run.passed:
        raise ValueError("Ineffective intervention")
    changed = [
        i
        for i, (a, b) in enumerate(zip(twin.actions, run.actions, strict=True))
        if a != b
    ]
    if not changed or run.actions[changed[0]].tool != site:
        raise ValueError("First difference does not match intervention")
    path = {len(run.actions) - 1}
    for i in reversed(range(len(run.actions))):
        if i in path:
            path.update(run.actions[i].parents)
    if changed[0] not in path:
        raise ValueError("Intervention disconnected from submission")
    return changed[0]


def _id(value: str, width: int = 32) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:width]


def _spans(run: Execution, trace: str, service: str) -> list[Row]:
    origin = 1_700_000_000_000_000_000
    tick = 1_000_000
    ids = [_id(f"{trace}/{i}", 16) for i in range(len(run.actions))]
    root = _id(trace + "/root", 16)
    length = len(ids) + 1
    base: Row = {
        "trace_id": trace,
        "service": service,
        "scope": "synthetic",
        "links": [],
        "kind": 1,
    }
    spans: list[Row] = [
        dict(
            base,
            name="agent",
            span_id=root,
            parent_id=None,
            depends_on=[],
            status="ok",
            start_ns=origin,
            end_ns=origin + length * tick,
            duration_ms=float(length),
            task=run.task,
        )
    ]
    for i, action in enumerate(run.actions):
        start = origin + (i + 1) * tick
        span = dict(
            base,
            name=action.tool,
            tool=action.tool,
            span_id=ids[i],
            parent_id=root,
            start_ns=start,
            end_ns=start + tick,
            duration_ms=1.0,
            input=json.dumps(action.args, sort_keys=True),
            output=json.dumps(action.result, sort_keys=True),
            status="error" if action.error else "ok",
            depends_on=[ids[j] for j in action.parents],
        )
        if action.attempt:
            span.update(attempt=action.attempt, retry_group="acquire", max_attempts=2)
        if action.error:
            span.update(error_type=action.error)
        spans.append(span)
    return spans


def cases(seed: int, families: int) -> Iterator[Case]:
    """Emit whole task families. Only Case.spans is predictor input."""
    if families < 1:
        raise ValueError("Positive family count required")
    workflows = (
        (
            "transfer",
            _route,
            {"reserve": "reserve", "handoff": "reserve", "choose": "choose_hub"},
        ),
        (
            "billing",
            _invoice,
            {"coupon": "apply_coupon", "handoff": "apply_coupon", "tax": "add_tax"},
        ),
    )
    for name, execute, sites in workflows:
        for index in range(families):
            family = _id(f"{seed}/{name}/{index}")
            # Every intervention shares an exact nuisance pattern with a passing control.
            # Alternate noisy interventions to balance exposure in each six-family block.
            nuisance = 1 + index % 3
            for j, variant in enumerate(("clean", "noise", *sites)):
                trace = _id(f"{family}/run/{j}")
                noisy = variant == "noise" or (
                    variant in sites and (index + j) % 2 == 1
                )
                noise = nuisance if noisy else 0
                twin = execute(random.Random(family), noise, "")
                run = execute(random.Random(family), noise, variant)
                hit = _target(twin, run, sites.get(variant))
                spans = _spans(run, trace, name)
                target = None if hit is None else spans[hit + 1]["span_id"]
                yield Case(name, family, variant, spans, target, run.passed)
