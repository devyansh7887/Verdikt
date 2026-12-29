"""Pinned Groundwork continuation. Read blobs only, never import the source repo."""

import hashlib
import json
import os
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

from tools.check_groundwork import BASE, REV, ROOT, inspect, require

Row = dict[str, Any]
INVENTORY = Path(__file__).resolve().parents[2] / "inventory.json"
OPTIONAL = (
    "provider",
    "model_version",
    "output_limit",
    "tokens",
    "usd",
    "tools",
    "prompt_version",
    "test_count",
    "failed",
    "patch_sha256",
)


def _events(raw: bytes, source: str, expected: str) -> list[Row]:
    require(hashlib.sha256(raw).hexdigest() == expected, "Trace digest mismatch")
    events = []
    for ordinal, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        local = row["outcome"]
        status = {
            "ok": "ok",
            "applied": "ok",
            "applicable": "ok",
            "error": "error",
            "static_rejection": "error",
            "truncated": "error",
        }.get(local, "unset")
        events.append(
            dict(
                trace_id=row["trace"],
                span_id=row["span"],
                parent_id=row["parent"],
                name=row["stage"],
                stage=row["stage"],
                status=status,
                service="Groundwork",
                agent_version=row["agent_sha"],
                agent_sha=row["agent_sha"],
                target_sha=row["target_sha"],
                run_id=row["run_id"],
                task_id=row["task_id"],
                local_outcome=local,
                retries=row["retries"],
                dataset_version="historical",
                source_revision=REV,
                source_file=BASE + source,
                ordinal=ordinal,
                duration_ms=row["ms"],
                start_ns=None,
                end_ns=None,
                dependencies=row["dependencies"],
                depends_on=[],
                **{k: row[k] for k in OPTIONAL if k in row},
            )
        )
    return events


def _check(
    root: Row, attempts: list[Row], drafts: list[Row], report: Row, runtime: list[Row]
) -> Row:
    """Cross-check independent event with recheck, assignment and report.

    No model or role can be inferred from a guest's test counters.
    """
    result: Row = {
        "source": "Groundwork archive",
        "trusted": False,
        "status": "unresolved",
    }
    if root["local_outcome"] == "no_patch":
        return {**result, "status": "no_patch"}
    model = root["model"].lower()
    matches = [
        d for d in drafts if d["case"] == root["task_id"] and d["model"] == model
    ]
    if len(matches) != 1 or not matches[0]["applies"]:
        return result
    draft = matches[0]
    digest = draft["patch"]
    indexes = [
        i for i, a in enumerate(attempts) if a["git_check"] and a["patch"] == digest
    ]
    candidate = report.get("candidates", {}).get(digest)
    if (
        len(indexes) != 1
        or not candidate
        or candidate["assignments"] != [[model + "-hybrid", indexes[0]]]
    ):
        return result
    result.update(
        patch_sha256=digest, path=draft["path"], report_status=candidate["outcome"]
    )
    for key, observation in (
        ("before", report["before"]),
        ("accepted", report["accepted"]),
        ("after", candidate["after"]),
    ):
        result[key] = {
            k: observation[k]
            for k in ("state", "vector", "flags", "input_sha256")
            if k in observation
        }
    events = [
        e
        for e in runtime
        if e["stage"] == "checks.independent"
        and e["task_id"] == root["task_id"]
        and e["target_sha"] == root["target_sha"]
        and e["patch_sha256"] == digest
    ]
    if len(events) == 1 and events[0]["local_outcome"] == candidate["outcome"]:
        event = events[0]
        result.update(
            status=event["local_outcome"],
            runtime_trace_id=event["trace_id"],
            runtime_span_id=event["span_id"],
            runtime_ordinal=event["ordinal"],
        )
    return result


def _annotate(
    tree: list[Row],
    solver: Row,
    task: Row,
    drafts: list[Row],
    report: Row,
    runtime: list[Row],
) -> None:
    root = next(s for s in tree if s["parent_id"] is None)
    for span in tree:
        require(
            all(
                span[k] == root[k]
                for k in ("task_id", "run_id", "target_sha", "agent_sha", "model")
            ),
            "Inconsistent generation identifiers",
        )
    require(
        root["task_id"] == task["case"] == solver["case"]
        and root["target_sha"] == task["sha"] == solver["sha"]
        and root["local_outcome"] == solver["status"]
        and root["model"].lower() == solver["model"],
        "Assignment mismatch",
    )
    calls = [s for s in tree if s["stage"] == "model"]
    attempts = solver["attempts"]
    require(
        len(calls) == len(attempts)
        and sum(c["tokens"] for c in calls) == solver["tokens"]
        and all(
            c["model_version"] == f"qwen2.5-coder-{solver['model']}-q4_k_m"
            for c in calls
        ),
        "Model provenance mismatch",
    )
    check = _check(root, attempts, drafts, report, runtime)
    root.update(
        issue_url=task["issue"],
        check=check,
        check_id="checks.independent" if "runtime_trace_id" in check else None,
        outcome={"verified": "pass", "regression_failed": "fail"}.get(
            check["status"], "unknown"
        ),
        solver_file=BASE + f"data/solver-{solver['model']}-hybrid.jsonl",
    )
    # Match unique failed and successful edits to the recorded correction protocol.
    # JSONL completion order alone cannot establish this.
    edits = [s for s in tree if s["stage"] == "tool.edit"]
    if (
        len(edits) == 2
        and {s["status"] for s in edits} == {"ok", "error"}
        and [(a["action"], a["reason"]) for a in attempts]
        == [("edit", "static_rejection"), ("edit", "applicable")]
        and any(
            s["stage"] == "checks.apply" and s["local_outcome"] == "applied"
            for s in tree
        )
    ):
        failed = next(s for s in edits if s["status"] == "error")
        fixed = next(s for s in edits if s["status"] == "ok")
        failed.update(
            recovered_by=fixed["span_id"],
            recovery_source=root["solver_file"],
            recovery_attempts=["static_rejection", "applicable"],
        )


def load(repo: str | Path | None = None) -> tuple[list[Row], list[Row]]:
    """Return normalized solver spans and a disjoint collection of runtime events."""
    repo = Path(repo or os.getenv("GROUNDWORK_REPO", ROOT))
    inventory = json.loads(INVENTORY.read_text())
    require(inspect(repo) == inventory, "Groundwork inventory mismatch")

    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "-C", str(repo), "show", f"{REV}:docs/phase2/{path}"]
        )

    def events(path: str) -> list[Row]:
        return _events(
            read("continuation/" + path), path, inventory["sources"][path]["sha256"]
        )

    tasks = {x["case"]: x for x in json.loads(read("heldout.json"))["tasks"]}
    drafts = json.loads(read("continuation/rechecked.json"))
    reports = json.loads(read("runtime-continuation.json"))["cases"]
    runtime = events("runtime.trace.jsonl")
    for e in runtime:
        require(
            tasks[e["task_id"]]["sha"] == e["target_sha"], "Runtime target mismatch"
        )
    traces = {e["trace_id"] for e in runtime}
    runs = {e["run_id"] for e in runtime}
    all_spans = []
    for model in ("1.5b", "7b"):
        rows = events(f"data/{model}.trace.jsonl")
        generation = read(f"continuation/data/solver-{model}-hybrid.jsonl")
        assignments = [json.loads(line) for line in generation.splitlines()]
        by_task = {r["case"]: r for r in assignments}
        require(len(by_task) == len(assignments) == 25, "Ambiguous solver assignments")
        trees: dict[str, list[Row]] = defaultdict(list)
        for s in rows:
            s["model"] = model.upper()
            trees[s["trace_id"]].append(s)
        for trace, tree in trees.items():
            task = tree[0]["task_id"]
            run = tree[0]["run_id"]
            require(trace not in traces and run not in runs, "Reused solver identifier")
            traces.add(trace)
            runs.add(run)
            _annotate(
                tree, by_task[task], tasks[task], drafts, reports.get(task, {}), runtime
            )
        all_spans.extend(rows)
    return all_spans, runtime
