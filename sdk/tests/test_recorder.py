"""Run with PYTHONPATH=sdk/src:backend:. .venv/bin/pytest -q sdk/tests."""

import asyncio
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from app.contracts import assess
from app.ingest import JSON, decode
from verdikt import trace_agent, trace_tool


def read(file: Path, *, synthetic: bool = False) -> list[dict]:
    wire = file.read_bytes()
    rows, rejected = decode(wire, JSON, capture=synthetic)
    assert rows and not rejected
    assert len(wire) <= 4 * 1024**2
    return rows


def test_starter_exports_valid_otlp(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "sdk/src"),
        "GITHUB_ACTIONS": "true",
        "GITHUB_REPOSITORY": "owner/demo",
    }
    subprocess.run(
        [sys.executable, str(root / "sdk/starter.py")],
        cwd=tmp_path,
        env=env,
        check=True,
    )
    file = tmp_path / "verdikt-trace.json"
    agent, submit, lookup = read(file)
    assert agent["outcome"] == "fail"
    assert agent["depends_on"] == [submit["span_id"]]
    assert lookup["parent_id"] == submit["span_id"]
    assert submit["depends_on"] == [lookup["span_id"]]
    assert lookup["error_type"] == "LookupError"
    wire = file.read_text()
    assert "https://github.com/owner/demo" in wire
    assert "maple" not in wire and "Missing catalogue entry" not in wire
    assert str(root) not in wire and "code.file.path" not in wire
    assert stat.S_IMODE(file.stat().st_mode) == 0o600


def test_source_and_revision(tmp_path: Path) -> None:
    target = tmp_path / "trace.json"

    @trace_agent(
        project="source",
        repository="https://github.com/example/demo",
        revision="d" * 40,
        output=target,
    )
    def agent() -> None:
        raise ValueError("do not export")

    with pytest.raises(ValueError, match="do not export"):
        agent()
    attrs = json.loads(target.read_text())["resourceSpans"][0]["scopeSpans"][0][
        "spans"
    ][0]["attributes"]
    values = {a["key"]: next(iter(a["value"].values())) for a in attrs}
    assert values["code.file.path"] == "sdk/tests/test_recorder.py"
    assert (
        "raise ValueError"
        in Path(__file__).read_text().splitlines()[int(values["code.line.number"]) - 1]
    )
    assert values["vcs.ref.head.revision"] == "d" * 40
    assert values["vcs.repository.url.full"] == "https://github.com/example/demo"


def test_recovery_not_a_dependency(tmp_path: Path) -> None:
    error = RuntimeError("never-record-this")

    @trace_tool(name="lookup")
    def lookup(secret: str) -> str:
        if secret:
            raise error
        return "never-record-this"

    @trace_tool(name="submit")
    def submit() -> str:
        try:
            lookup("never-record-this")
        except RuntimeError as exc:
            assert exc is error
        return lookup("")

    target = tmp_path / "recovery.json"
    agent = trace_agent(project="retry", output=target, synthetic=True)(submit)
    assert agent() == "never-record-this"
    root, end, failed, success = read(target, synthetic=True)
    assert "never-record-this" not in target.read_text()
    assert not end["depends_on"] and root["outcome"] == "unknown"
    assert failed["status"] == "error" and success["status"] == "ok"
    assert lookup("") == "never-record-this"


def test_async_isolation(tmp_path: Path) -> None:
    @trace_tool(name="work")
    async def work(i: int) -> int:
        await asyncio.sleep(0)
        return i + 1

    @trace_agent(project="async-agent", output=tmp_path / "{trace_id}.json")
    async def job(i: int) -> list[int]:
        return list(await asyncio.gather(work(i), work(i + 1)))

    async def run() -> None:
        assert await asyncio.gather(job(1), job(3)) == [[2, 3], [4, 5]]

    asyncio.run(run())
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 2
    for file in files:
        root, a, b = read(file)
        assert root["span_id"] == a["parent_id"] == b["parent_id"]
        assert file.stem == root["trace_id"] == a["trace_id"] == b["trace_id"]
        assert not a["depends_on"] and not b["depends_on"]


@pytest.mark.parametrize("capture", [True, False])
def test_silent_scale_contract(tmp_path: Path, capture: bool) -> None:
    target = tmp_path / "silent.json"

    @trace_tool(name="scale")
    def scale(value: int, numerator: int, denominator: int) -> int:
        return round(value * numerator / denominator)

    @trace_tool(name="finish", depends_on=("scale",))
    def finish(amount: int) -> int:
        return amount

    @trace_agent(project="rounding", output=target, synthetic=capture)
    def job() -> int:
        return finish(scale(35, 3, 2))

    assert job() == 52
    rows = read(target, synthetic=True)
    assert rows[2]["depends_on"] == [rows[1]["span_id"]]
    assert assess(rows)["candidate_id"] == (rows[1]["span_id"] if capture else None)
    assert assess(read(target))["checked"] == 0
    assert ("numerator" in target.read_text()) == capture


def test_write_failure_preserves_exception(tmp_path: Path) -> None:
    error = RuntimeError("never record this")

    @trace_agent(project="failed", output=tmp_path / "missing" / "run.json")
    def task() -> None:
        raise error

    with (
        pytest.warns(RuntimeWarning, match="could not record"),
        pytest.raises(RuntimeError) as original,
    ):
        task()
    assert original.value is error


def test_oversized_does_not_replace_previous_trace(tmp_path: Path) -> None:
    target = tmp_path / "prior.json"
    target.write_text("original")

    @trace_tool(name="tick")
    def tick() -> int:
        return 1

    @trace_agent(project="bounded", output=target)
    def task() -> int:
        return sum(tick() for _ in range(512))

    with pytest.warns(RuntimeWarning, match="could not record"):
        assert task() == 512
    assert target.read_text() == "original"


def test_unsafe_config_rejected() -> None:
    with pytest.raises(ValueError):
        trace_agent(project="test", repository="https://token@github.com/a/b")
    with pytest.raises(ValueError):
        trace_agent(project="../../unsafe")
    with pytest.raises(ValueError):
        trace_agent(project="test", revision="main")
    with pytest.raises(ValueError):
        trace_tool(name="api_key")


@pytest.mark.parametrize(
    "slug",
    [
        "ghp_short",
        "github_pat_short",
        "AKIAexample",
        "AIzaexample",
        "credential",
        "authorization",
    ],
)
def test_sensitive_metadata(
    slug: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(ValueError):
        trace_agent(project="example", repository="https://github.com/org/" + slug)
    with pytest.raises(ValueError):
        trace_tool(name=slug)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/" + slug)
    file = tmp_path / "run.json"

    @trace_agent(project="test", output=file)
    def job() -> None:
        pass

    job()
    assert "vcs.repository.url.full" not in file.read_text()


def test_auto_revision_only_for_identical_sources(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    env = {
        **os.environ,
        "PYTHONPATH": str(root / "sdk/src"),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }

    def git(*args: str) -> None:
        subprocess.run(
            ["git", *args], cwd=tmp_path, env=env, capture_output=True, check=True
        )

    git("init")
    script = tmp_path / "starter.py"
    script.write_bytes((root / "sdk/starter.py").read_bytes())

    def record() -> str:
        subprocess.run([sys.executable, str(script)], cwd=tmp_path, env=env, check=True)
        return (tmp_path / "verdikt-trace.json").read_text()

    assert "vcs.ref.head.revision" not in record()
    git("add", "starter.py")
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-m",
        "Fixture",
    )
    assert "vcs.ref.head.revision" in record()
    script.write_text("# New location\n" + script.read_text())
    assert "vcs.ref.head.revision" not in record()
    git("add", "starter.py")
    assert "vcs.ref.head.revision" not in record()
    script = tmp_path / "untracked.py"
    script.write_bytes((root / "sdk/starter.py").read_bytes())
    assert "vcs.ref.head.revision" not in record()
