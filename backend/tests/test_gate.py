"""Deterministic hand cases for release decisions."""

import json
import subprocess
from typing import Any

import pytest
from app import cli, metrics, reports


def suite() -> list[dict[str, Any]]:
    return [
        {
            "task_id": str(i),
            "family": str(i),
            "target_sha": "test",
            "repository": "sample",
            "capture_profile": "test",
            "repeat": 0,
            "check_version": "1",
            "dataset_version": "1",
            "version": v,
            "evaluator_id": "v1",
            "trace_id": str(i) + v,
            "revision": 1,
            "must_pass": False,
            "budget": 1,
            "provenance": "collected",
            "environment": "offline",
            "split": "development",
            "outcome": "fail"
            if (v == "A" and i < 3) or (v == "B" and i == 3)
            else "pass",
        }
        for i in range(10)
        for v in ("A", "B")
    ]


def test_gate_hand_comparison() -> None:
    rows = suite()
    p = metrics.compare(rows, "A", "B")
    assert p["fixes"] == 3 and p["regressions"] == 1 and p["known"] == 10
    assert p["delta"]["value"] == 0.2 and p["exit_code"] == 0
    assert p["base_rate"]["value"] == 0.7 and p["candidate_rate"]["value"] == 0.9
    assert metrics.compare(rows, "B", "A")["exit_code"] == 1
    rows[7]["must_pass"] = True
    assert metrics.compare(rows, "A", "B")["exit_code"] == 1
    assert metrics.compare(rows[:-1], "A", "B")["exit_code"] == 2


@pytest.mark.parametrize(
    "key",
    [
        "check_version",
        "dataset_version",
        "budget",
        "evaluator_id",
        "environment",
        "target_sha",
        "repeat",
        "split",
        "capture_profile",
    ],
)
def test_mismatch_inconclusive(key: str) -> None:
    rows = suite()
    rows[0][key] = 9
    assert metrics.compare(rows, "A", "B")["exit_code"] == 2


def test_gate_unknown_and_duplicate() -> None:
    rows = suite()
    for values in [[], rows + [rows[0]], rows[:-1]]:
        assert metrics.compare(values, "A", "B")["exit_code"] == 2
    rows[0]["outcome"] = "unknown"
    p = metrics.compare(rows, "A", "B")
    assert p["exit_code"] == 2 and p["unknown"] == 1 and p["known"] == 9


def test_cli_formats(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = suite()
    monkeypatch.setattr(reports, "load_manifest", lambda _: rows)
    args = ["compare", "--base", "A", "--candidate", "B", "--manifest", "sample"]
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out)["exit_code"] == 0
    assert cli.main(args + ["--require-all"]) == 1
    assert json.loads(capsys.readouterr().out)["must_pass_failures"] > 0
    rows[7]["must_pass"] = True
    assert cli.main(args + ["--format", "markdown"]) == 1
    assert "3 fixes" in capsys.readouterr().out
    rows.pop()
    assert cli.main(args) == 2


def test_cli_error_does_not_leak_filename() -> None:
    proc = subprocess.run(
        ["bin/verdikt", "compare", "--manifest", "CANARY-missing.json"],
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 2 and json.loads(proc.stdout)["exit_code"] == 2
    assert "CANARY" not in proc.stdout + proc.stderr
