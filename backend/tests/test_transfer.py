"""Adversarial, arithmetic and operational checks on frozen transfer methods."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from app import cli
from app.diagnose import checked
from app.ingest import LIMIT
from app.transfer import FAMILIES, SEED, dependency, predict, visible

from sdk_examples.holdout import cases
from tools.transfer_capture import encode, experiment
from tools.transfer_eval import REFERENCE, score, study, verify_inputs


def test_frozen_population_and_invariance() -> None:
    batch = list(cases(SEED, FAMILIES))
    assert study(batch) == json.loads(REFERENCE.read_text())
    for case in batch:
        altered = [
            dict(
                s,
                outcome="pass" if not case.passed else "fail",
                check_id="private",
                target=case.target,
                variant=case.variant,
                labels=["fail"],
            )
            for s in reversed(case.spans)
        ]
        assert checked(altered) == predict(case.spans)
        assert visible(altered) == list(reversed(visible(case.spans)))


def test_population_rejects_incomplete_repeated_and_bad_labels() -> None:
    batch = list(cases(SEED, FAMILIES))
    with pytest.raises(ValueError, match="Incomplete"):
        verify_inputs(batch[:-1])
    with pytest.raises(ValueError, match="repeated"):
        verify_inputs(batch + [batch[0]])
    with pytest.raises(ValueError, match="ground truth"):
        verify_inputs([replace(batch[0], passed=False), *batch[1:]])


def test_wrong_id_is_run_hit_and_step_miss() -> None:
    clean, noise, one, two, three = list(cases(9, 1))[:5]
    wrong = two.spans[-1]["span_id"]
    assert wrong != two.target
    samples = [
        (one, {"m": one.target}),
        (two, {"m": wrong}),
        (three, {"m": None}),
        (clean, {"m": clean.spans[-1]["span_id"]}),
        (noise, {"m": None}),
    ]
    row = score(samples, "m")
    assert row["top1"] == 1 / 3
    assert row["failure_coverage"] == 2 / 3
    assert row["run"]["precision"] == row["run"]["recall"] == 2 / 3
    assert row["run"]["false_positive_rate"] == 0.5
    assert row["step"]["fp"] == row["step"]["fn"] == 2
    assert row["step"]["f1"] == 1 / 3
    assert score([(one, {"m": None})], "m")["step"]["precision"] is None
    with pytest.raises(ValueError, match="outside"):
        score([(one, {"m": "absent"})], "m")


def test_ambiguous_or_incomplete_dependencies() -> None:
    spans = next(cases(4, 1)).spans
    left, right, submit = spans[1], spans[2], spans[-1]
    left.update(status="error")
    right.update(status="error", depends_on=[])
    submit["depends_on"] = [left["span_id"], right["span_id"]]
    assert checked(spans)["dependency"] is None
    submit["depends_on"] = ["missing"]
    assert dependency(visible(spans)) is None
    with pytest.raises(ValueError, match="Missing"):
        checked(spans)
    submit["depends_on"] = [right["span_id"]]
    left["parent_id"] = "missing"
    with pytest.raises(ValueError, match="Missing"):
        checked(spans)
    left["parent_id"] = spans[0]["span_id"]
    right["depends_on"] = [submit["span_id"]]
    with pytest.raises(ValueError, match="cycle"):
        checked(spans)


def test_legitimate_transformation_is_known_false_alarm() -> None:
    # For a valid units conversion the names match and scalar values differ.
    # This negative control is deliberately separate from the frozen holdout.
    root, source, consume, *_, submit = next(cases(4, 1)).spans
    root["task"] = "Convert a distance from km to metres before delivery."
    source.update(name="measure", tool="measure", output='{"distance":2,"unit":"km"}')
    consume.update(
        name="deliver",
        tool="deliver",
        input='{"distance":2000,"unit":"m"}',
        output="{}",
    )
    submit.update(depends_on=[consume["span_id"]], input="{}")
    assert checked([root, source, consume, submit])["dependency"] == consume["span_id"]


def test_offline_cli_synthetic_only(capsys: pytest.CaptureFixture[str]) -> None:
    args = ["diagnose", "fixtures/wrong-target.json"]
    assert cli.main(args) == 0
    assert (
        json.loads(capsys.readouterr().out)["candidate_span_ids"]["dependency"] is None
    )
    assert cli.main([*args, "--synthetic"]) == 0
    text = capsys.readouterr().out
    assert "a.py" not in text and "b.py" not in text
    assert json.loads(text)["candidate_span_ids"]["dependency"] == "0000000000000003"


@pytest.mark.parametrize(
    "body",
    [
        b"{}",
        b"private bad data",
        b"x" * (LIMIT + 1),
        b'{"resourceSpans":[{"resource":{"attributes":"private"}}]}',
    ],
    ids=["empty", "invalid", "large", "protobuf-field"],
)
def test_cli_rejects_bad_files_without_echo(
    tmp_path: Path, body: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "trace"
    file.write_bytes(body)
    assert cli.main(["diagnose", str(file)]) == 2
    captured = capsys.readouterr()
    assert not captured.out and "private" not in captured.err


def test_real_decoder_retains_predictions_and_quantifies_capture_loss() -> None:
    observed = experiment()
    ref = json.loads(Path("eval/transfer-capture.json").read_text())
    assert observed["manifest_sha256"] == ref["manifest_sha256"]
    for mode in ("synthetic", "metadata"):
        assert observed[mode]["overall"] == ref[mode]["overall"]
    assert (
        observed["synthetic"]["overall"] == json.loads(REFERENCE.read_text())["overall"]
    )


def test_cli_protobuf(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    event = next(c for c in cases(441, 1) if c.variant == "handoff")
    path = tmp_path / "sample.pb"
    path.write_bytes(encode(event.spans))
    assert cli.main(["diagnose", str(path), "--protobuf", "--synthetic"]) == 0
    assert (
        json.loads(capsys.readouterr().out)["candidate_span_ids"]["dependency"]
        == event.target
    )
