"""Scripted protocol checks in temporary storage. No human observations."""

import json
from collections import Counter
from pathlib import Path
from unittest.mock import Mock

import pytest

from tools import developer_pilot as pilot


def test_balanced_blocks() -> None:
    orders = [pilot.order(i) for i in range(1, 5)]
    for sequence in orders:
        assert {case for case, _ in sequence} == set(pilot.CASES)
        assert {condition for _, condition in sequence} == set(pilot.CONDITIONS)
    for pos in (0, 1):
        assert len(Counter(s[pos] for s in orders)) == 4
    with pytest.raises(ValueError):
        pilot.order(0)


def test_no_key_in_trace_or_url() -> None:
    for case in pilot.CASES:
        plain = pilot.display(case, "plain")
        assert len(plain.splitlines()) == 5
        assert case not in plain and "candidate_id" not in plain
        link = pilot.display(case, "verdikt")
        assert (
            link
            == "http://127.0.0.1:5175/?trial="
            + json.loads(Path("fixtures/expected.json").read_text())[case]["trace_id"]
        )


def test_trial_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("builtins.input", lambda _: "")
    clock = Mock(side_effect=[10, 609.99, 10, 610])
    monkeypatch.setattr(pilot.time, "monotonic", clock)
    prompt = Mock(side_effect=["bad", "0003", "test", "0003", "test"])
    monkeypatch.setattr(pilot, "ask", prompt)
    assert pilot.trial(pilot.CASES[0], "plain")["span"] == "0003"
    assert pilot.trial(pilot.CASES[0], "plain") == {"seconds": 600}
    assert all(call.kwargs["deadline"] == 610 for call in prompt.call_args_list)
    monkeypatch.undo()
    monkeypatch.setattr(pilot.select, "select", lambda *_: ([], [], []))
    with pytest.raises(TimeoutError):
        pilot.ask("test", deadline=pilot.time.monotonic() + 600)


def test_frozen_run_and_grading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pilot, "ROOT", tmp_path)
    monkeypatch.setattr(pilot, "fingerprint", lambda: "a")
    pilot.freeze()
    with pytest.raises(FileExistsError):
        pilot.freeze()
    pilot.verify()
    monkeypatch.setattr(pilot, "fingerprint", lambda: "b")
    with pytest.raises(ValueError, match="changed"):
        pilot.verify()
    monkeypatch.setattr(
        pilot,
        "trial",
        Mock(
            side_effect=[
                {"seconds": 30, "span": "0000000000000003", "reason": "test"},
                {"seconds": 25, "span": "0004", "reason": "test"},
                {"seconds": 600},
                {"seconds": 10, "span": "0001", "reason": "test"},
            ]
        ),
    )
    replies = Mock(
        side_effect=["3", "none", "4", "none", "y", "n", "1", "none", "2", "none"]
    )
    monkeypatch.setattr(pilot, "ask", replies)
    pilot.run(1)
    with pytest.raises(FileExistsError):
        pilot.run(1)
    assert pilot.summary()["plain"]["ungraded"] == 1
    pilot.grade(1)
    pilot.run(2)
    pilot.grade(2)
    (tmp_path / "3").mkdir()
    scores = pilot.summary()
    assert scores["plain"]["median_correct_seconds"] == 30
    assert scores["plain"]["mean_capped_seconds"] == 315
    assert scores["plain"]["wrong"] == 1
    assert scores["plain"]["confidence_n"] == 2
    assert scores["verdikt"]["median_correct_seconds"] is None
    assert scores["verdikt"]["wrong"] == scores["verdikt"]["timeouts"] == 1
    assert scores["verdikt"]["mean_capped_seconds"] == 600
    assert scores["verdikt"]["missing"] == 1
    assert (tmp_path / "1/plain.json").stat().st_mode & 0o777 == 0o600
    assert "test" not in json.dumps(scores)


def test_freeze_detects_key_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in (
        "backend/app/ingest.py",
        "fixtures/expected.json",
        "fixtures/wrong-target.json",
        "fixtures/exhaustion.json",
        ".local/demo/index.html",
    ):
        path = Path(name)
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text("{}")
    pilot.freeze()
    pilot.verify()
    Path("fixtures/expected.json").write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        pilot.verify()
