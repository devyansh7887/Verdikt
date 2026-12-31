"""Offline scripted workflows. Only Case.spans may cross the predictor boundary."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from decimal import ROUND_HALF_UP, Decimal
from itertools import groupby
from random import Random

from sdk_examples.holdout import (
    Action,
    Case,
    Execution,
    _begin,
    _id,
    _spans,
    _submit,
    _target,
)


def _nearest(n: int, d: int) -> int:
    """Reference arithmetic for the outcome checks."""
    return int((Decimal(n) / d).to_integral_value(rounding=ROUND_HALF_UP))


def _scale(
    value: int, numerator: int, denominator: int, fault: str, parent: int
) -> Action:
    raw = value * numerator
    result = (2 * raw + denominator) // (2 * denominator)
    if fault == "scale":
        # Use the other rounding direction, even at a half.
        result += 1 if result * denominator <= raw else -1
    return Action(
        "scale",
        {"value": value, "numerator": numerator, "denominator": denominator},
        {"value": result},
        (parent,),
    )


def _select(scores: dict[str, int], maximize: bool, fault: str, parent: int) -> Action:
    tool = "select_max" if maximize else "select_min"
    ranked = sorted(scores, key=scores.__getitem__, reverse=maximize)
    return Action(
        tool,
        {"options": [{"id": k, "value": v} for k, v in scores.items()]},
        {"id": ranked[int(fault == tool)]},
        (parent,),
    )


def _mosaic(rng: Random, noise: int, fault: str) -> Execution:
    """Stock a tiled mural using the supplier's private finish register."""
    palette = [f"T{i}" for i in rng.sample(range(100, 999), rng.randint(3, 7))]
    scores = dict(zip(palette, rng.sample(range(10, 100), len(palette)), strict=True))
    finishes = {k: rng.choice(["matte", "gloss"]) for k in palette}
    width, height = rng.randint(7, 47), rng.randint(5, 29)
    extra = rng.choice([5, 8, 10, 12, 15])
    actions = _begin("swatches", {"surface": "wall"}, {"contrast": scores}, noise)
    choice = _select(scores, True, fault, len(actions) - 1)
    actions.append(choice)
    tile = choice.result["id"]
    finish = finishes[tile]
    if fault == "glaze":
        finish = "matte" if finish == "gloss" else "gloss"
    actions.append(
        Action("glaze", {"tile": tile}, {"finish": finish}, (len(actions) - 1,))
    )
    spec = len(actions) - 1
    count = width * (height - int(fault == "product"))
    actions.append(Action("product", {"values": [width, height]}, {"value": count}))
    stock = _scale(count, 100 + extra, 100, fault, len(actions) - 1)
    actions.append(stock)
    actions.append(
        Action(
            "pack",
            {"sku": tile, "surface": finish, "units": stock.result["value"]},
            {"order": [tile, finish, stock.result["value"]]},
            (spec, len(actions) - 1),
        )
    )
    _submit(actions, {"request": actions[-1].result["order"]}, noise)
    best = max(palette, key=scores.__getitem__)
    area = sum(width for _ in range(height))
    expected = [best, finishes[best], area + _nearest(area * extra, 100)]
    task = f"Pack the highest contrast tile with its registered finish for a {width} by {height} mural. Include {extra}% extra rounded half up."
    return Execution(task, actions, actions[-1].args == {"request": expected})


def _radio(rng: Random, noise: int, fault: str) -> Execution:
    """Reorder station clips while preserving repeat plays."""
    library = {
        f"C{i}": rng.randint(10, 180)
        for i in rng.sample(range(10, 99), rng.randint(3, 8))
    }
    playlist = list(library) + rng.choices(list(library), k=rng.randint(1, 4))
    rng.shuffle(playlist)
    blocks = rng.randint(2, 6)
    station = f"FM{rng.randint(100, 999)}"
    actions = _begin(
        "rundown", {"channel": station}, {"queue": playlist, "seconds": library}, noise
    )
    source = len(actions) - 1
    clips = sorted(set(playlist) if fault == "retain" else playlist)
    actions.append(Action("retain", {"items": playlist}, {"items": clips}, (source,)))
    lengths = [library[c] for c in clips]
    elapsed = sum(lengths[:-1] if fault == "sum" else lengths)
    actions.append(
        Action("sum", {"values": lengths}, {"value": elapsed}, (source, source + 1))
    )
    repeats = 2 + (blocks - 1) % 5 if fault == "rotation" else blocks
    actions.append(
        Action("rotation", {"station": station}, {"cycles": repeats}, (source,))
    )
    duration = elapsed * (repeats - int(fault == "product"))
    actions.append(
        Action(
            "product",
            {"values": [elapsed, repeats]},
            {"value": duration},
            (source + 2, source + 3),
        )
    )
    _submit(actions, {"sequence": clips, "airtime": duration}, noise)
    reference = sum(n * library[c] for c, n in Counter(playlist).items()) * blocks
    final = actions[-1].args
    valid = (
        Counter(final["sequence"]) == Counter(playlist)
        and sum(1 for _ in groupby(final["sequence"])) == len(library)
        and final["airtime"] == reference
    )
    return Execution(
        "Group identical clips without dropping repeats. Report one block and total airtime under the station's rotation policy.",
        actions,
        valid,
    )


def _race(rng: Random, noise: int, fault: str) -> Execution:
    """Insert a new qualifying run into an existing scoreboard."""
    laps = [rng.randint(500, 1500) for _ in range(rng.randint(2, 6))]
    rate = rng.choice([24, 30, 60, 120])
    # The timing device calibration is in the official's private register.
    offset = rng.choice([-1, 1]) * rng.randint(1, 12)
    official = _nearest((sum(laps) + offset) * 1000, rate)
    # Leave >1s on either side for calibration shifts and <4s for doubled laps.
    competitors = {
        f"R{k}": official + rng.choice([-1, 1]) * delta
        for k, delta in enumerate(rng.sample(range(1100, 4001), rng.randint(2, 7)))
    }
    actions = _begin(
        "read_gate",
        {"lane": 7},
        {"splits": laps, "hz": rate, "board": competitors},
        noise,
    )
    source = len(actions) - 1
    ticks = sum(laps) + (laps[-1] if fault == "sum" else 0)
    actions.append(Action("sum", {"values": laps}, {"value": ticks}, (source,)))
    adjusted = ticks - offset if fault == "calibrate" else ticks + offset
    actions.append(
        Action(
            "calibrate",
            {"gate": 7, "ticks": ticks},
            {"corrected": adjusted},
            (source + 1,),
        )
    )
    clock = _scale(adjusted, 1000, rate, fault, source + 2)
    actions.append(clock)
    measured = clock.result["value"]
    entries = list(competitors.items()) + [("guest", measured)]
    rng.shuffle(entries)
    winner = _select(dict(entries), False, fault, source + 3)
    actions.append(winner)
    _submit(actions, {"qualifier": winner.result["id"], "guest_ms": measured}, noise)
    best = min([(v, k) for k, v in competitors.items()] + [(official, "guest")])[1]
    task = "Total the guest's splits. Apply the gate calibration, convert ticks to milliseconds rounded half up, and report the guest time and fastest qualifier."
    return Execution(
        task, actions, actions[-1].args == {"qualifier": best, "guest_ms": official}
    )


def cases(seed: int, families: int) -> Iterator[Case]:
    """Generate six matched executions per family per workflow."""
    if families < 1:
        raise ValueError("Positive family count required")
    workflows = (
        ("mosaic", _mosaic, ("select_max", "glaze", "product", "scale")),
        ("radio", _radio, ("retain", "sum", "rotation", "product")),
        ("race", _race, ("sum", "calibrate", "scale", "select_min")),
    )
    for name, execute, sites in workflows:
        for index in range(families):
            family = _id(f"fresh/{seed}/{name}/{index}")
            nuisance = 1 + index % 3
            order = ["clean", "noise", *sites]
            Random(family + "/order").shuffle(order)
            for j, variant in enumerate(order):
                site = variant if variant in sites else None
                noisy = variant == "noise" or (
                    site is not None and (sites.index(site) + index) % 2 == 1
                )
                noise = nuisance if noisy else 0
                twin = execute(Random(family), noise, "")
                run = execute(Random(family), noise, variant)
                hit = _target(twin, run, site)
                trace = _id(f"{family}/run/{j}")
                spans = _spans(run, trace, name)
                target = None if hit is None else spans[hit + 1]["span_id"]
                yield Case(name, family, variant, spans, target, run.passed)
