"""Regression tests for the frozen detector and public CLI evidence boundary."""

import json
from pathlib import Path

import pytest
from app.contracts import assess, expected, violation
from app.diagnose import main
from app.ingest import JSON, decode

EXAMPLE = Path("sdk_examples/silent-scale.json")


def trace() -> list[dict]:
    spans, bad = decode(EXAMPLE.read_bytes(), JSON, True)
    assert not bad
    return sorted(spans, key=lambda s: s["span_id"])


def test_cli_capture_is_explicit(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([str(EXAMPLE)]) == 0
    assert (
        json.loads(capsys.readouterr().out)["contract_check"]["state"] == "unsupported"
    )
    assert main([str(EXAMPLE), "--synthetic"]) == 0
    output = capsys.readouterr().out
    assert "numerator" not in output
    check = json.loads(output)["contract_check"]
    assert check["candidate_id"] == "0000000000000002"
    assert check["reason"] == "The scaled value differs after rounding half up."


def test_unique_choices_and_arithmetic() -> None:
    options = [{"id": "a", "value": 2}, {"id": "b", "value": 2}]
    assert expected("select_min", {"options": options}) is None
    options[1]["value"] = 3
    assert expected("select_max", {"options": options}) == {"id": "b"}
    options[1]["id"] = "a"
    assert expected("select_min", {"options": options}) is None
    assert expected("sum", {"values": [True, 1]}) is None
    assert expected("sum", {"values": [-2, 3]}) == {"value": 1}
    assert expected("product", {"values": [-2, 3]}) == {"value": -6}
    assert expected("scale", {"value": 35, "numerator": 3, "denominator": 2}) == {
        "value": 53
    }
    assert expected("scale", {"value": 35, "numerator": 3, "denominator": 0}) is None


def test_counts_not_order() -> None:
    base = {"tool": "retain", "status": "ok", "input": '{"items":["a","a","b"]}'}
    assert violation({**base, "output": '{"items":["b","a","a"]}'}) is False
    assert violation({**base, "output": '{"items":["b","a"]}'}) is True


@pytest.mark.parametrize(
    "change",
    [
        {"input": "[redacted]"},
        {"truncated": ["output"]},
        {"status": "error"},
        {"output": '{"value":true}'},
        {"output": '{"value":52,"value":53}'},
        {"output": '{"value":52,"confidence":0.99}'},
        {"input": None},
    ],
)
def test_abstain_on_unsafe_evidence(change: dict) -> None:
    root, step, final = trace()
    assert assess([root, step | change, final])["state"] == "unsupported"


def test_dependencies_override_time_labels_and_order() -> None:
    root, step, final = trace()
    candidate = step["span_id"]
    assert assess(
        [final, step | {"target": "other"}, root | {"outcome": "pass"}]
    ) == assess(trace())
    assert assess([root, step, final | {"depends_on": []}])["state"] == "unsupported"
    for deps in (["missing"], [final["span_id"]]):
        assert (
            assess([root, step, final | {"depends_on": deps}])["state"] == "incomplete"
        )
    second = step | {"span_id": "0000000000000004"}
    final["depends_on"] = [candidate, second["span_id"]]
    both = [root, step, second, final]
    assert assess(both)["state"] == "ambiguous"
    second["depends_on"] = [candidate]
    assert assess(both)["candidate_id"] == candidate
    assert assess(both)["checked"] == 2


@pytest.mark.parametrize("a,b", [(52, 53), (53, 52)])
@pytest.mark.parametrize("encoding", ["json", "map", "attributes", "normalised"])
def test_ambiguous_output_never_becomes_a_valid_check(
    a: int, b: int, encoding: str
) -> None:
    doc = json.loads(EXAMPLE.read_bytes())
    attrs = doc["resourceSpans"][0]["scopeSpans"][0]["spans"][1]["attributes"]
    key = "gen_ai.tool.call.result"
    result = next(x for x in attrs if x["key"] == key)
    if encoding in {"json", "normalised"}:
        second = "value" if encoding == "json" else r"val\u0000ue"
        result["value"] = {"stringValue": f'{{"value":{a},"{second}":{b}}}'}
    elif encoding == "attributes":
        result["value"] = {"stringValue": json.dumps({"value": a})}
        attrs.append({"key": key, "value": {"stringValue": json.dumps({"value": b})}})
    else:
        result["value"] = {
            "kvlistValue": {
                "values": [
                    {"key": "value", "value": {"intValue": str(n)}} for n in (a, b)
                ]
            }
        }
    rows, bad = decode(json.dumps(doc).encode(), JSON, True)
    assert not bad
    assert rows[1]["output"] == "[redacted]"
    assert assess(rows)["state"] == "unsupported"


def test_ambiguous_envelope_is_rejected() -> None:
    with pytest.raises(ValueError):
        decode(b'{"resourceSpans":[],"resourceSpans":[]}', JSON, True)
