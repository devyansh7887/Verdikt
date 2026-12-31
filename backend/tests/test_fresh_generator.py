import json
import math
import re
from collections import Counter, defaultdict

import pytest

from sdk_examples.fresh import cases
from sdk_examples.holdout import Case, Row


def test_reproducibility_and_size() -> None:
    rows = list(cases(728, 6))
    assert rows == list(cases(728, 6))
    assert rows != list(cases(729, 6))
    assert len(rows) == len({row.spans[0]["trace_id"] for row in rows}) == 108
    assert len({row.family for row in rows}) == 18
    assert Counter((r.workflow, r.passed) for r in rows) == {
        (flow, outcome): n
        for flow in ("mosaic", "radio", "race")
        for outcome, n in ((True, 12), (False, 24))
    }
    for invalid in [0, -1]:
        with pytest.raises(ValueError, match="Positive"):
            list(cases(1, invalid))


def test_normalization_and_blind_inputs() -> None:
    banned = {
        "outcome",
        "target",
        "check",
        "fault",
        "family",
        "variant",
        "passed",
        "labels",
        "task_id",
        "check_id",
    }
    ids: set[str] = set()
    for row in cases(88, 12):
        root, *leaves = row.spans
        assert root["parent_id"] is None and root["task"]
        assert re.fullmatch("[a-f0-9]{32}", root["trace_id"])
        assert leaves[-1]["tool"] == "submit" and leaves[-1]["status"] == "ok"
        assert row.passed == (row.target is None)
        prior: set[str] = set()
        end = root["start_ns"]
        for span in row.spans:
            assert not banned.intersection(span)
            assert span["trace_id"] == root["trace_id"]
            assert re.fullmatch("[a-f0-9]{16}", span["span_id"])
            assert span["span_id"] not in ids
            ids.add(span["span_id"])
            if span is root:
                continue
            assert span["parent_id"] == root["span_id"]
            assert end <= span["start_ns"] < span["end_ns"] <= root["end_ns"]
            end = span["end_ns"]
            assert set(span["depends_on"]) <= prior
            prior.add(span["span_id"])
            for key in ("input", "output"):
                obj = json.loads(span[key])
                assert isinstance(obj, dict) and not banned.intersection(obj)


def _valid_operation(span: Row) -> bool:
    tool = span["tool"]
    args, result = json.loads(span["input"]), json.loads(span["output"])
    if tool in {"select_min", "select_max"}:
        scores = {e["id"]: e["value"] for e in args["options"]}
        assert len(set(scores.values())) == len(scores) == len(args["options"])
        best = (min if tool == "select_min" else max)(scores.values())
        return bool(scores[result["id"]] == best)
    if tool == "retain":
        return Counter(args["items"]) == Counter(result["items"])
    if tool == "scale":
        q, r = divmod(args["value"] * args["numerator"], args["denominator"])
        return bool(result["value"] == q + (2 * r >= args["denominator"]))
    if tool in {"sum", "product"}:
        expected = (sum if tool == "sum" else math.prod)(args["values"])
        return bool(result["value"] == expected)
    return True


def test_matched_twin_isolation_and_submission_path() -> None:
    groups: dict[str, list[Case]] = defaultdict(list)
    for case in cases(578, 36):
        groups[case.family].append(case)
    opaque = {"glaze", "rotation", "calibrate"}
    for family in groups.values():
        assert len(family) == len({c.variant for c in family}) == 6
        assert len(opaque.intersection(c.variant for c in family)) == 1
        assert len({c.spans[0]["task"] for c in family}) == 1
        controls = {c.variant: c for c in family if c.passed}
        assert set(controls) == {"clean", "noise"}
        uses: Counter[str] = Counter()
        for case in family:
            leaves = case.spans[1:]
            errors = [s for s in leaves if s["status"] == "error"]
            twin = controls["noise" if errors else "clean"]
            mismatches = [s["span_id"] for s in leaves if not _valid_operation(s)]
            assert mismatches == (
                [] if case.passed or case.variant in opaque else [case.target]
            )
            if case.passed:
                assert case == twin
                continue
            uses[twin.variant] += 1
            pairs = list(zip(leaves, twin.spans[1:], strict=True))
            for a, b in pairs:
                for key in ("tool", "status", "attempt", "error_type"):
                    assert a.get(key) == b.get(key)
            first, original = next(
                (a, b)
                for a, b in pairs
                if a["input"] != b["input"] or a["output"] != b["output"]
            )
            assert first["input"] == original["input"]
            assert first["span_id"] == case.target and first["status"] == "ok"
            assert first["tool"] == case.variant
            assert leaves[-1]["input"] != twin.spans[-1]["input"]
            ancestors = set(leaves[-1]["depends_on"])
            for leaf in reversed(leaves[:-1]):
                if leaf["span_id"] in ancestors:
                    assert leaf["status"] == "ok"
                    ancestors.update(leaf["depends_on"])
            assert case.target in ancestors
        assert uses == {"clean": 2, "noise": 2}
