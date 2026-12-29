"""Offline collection gates use real SDK protobuf, isolated PostgreSQL and the local check path."""

import json
from collections import Counter
from pathlib import Path

import pytest
from app import db, ingest, receipts
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans

from sdk_examples import collect


def test_freeze_before_running(tmp_path: Path) -> None:
    groups = collect.families()
    pilot = collect.cohort(groups, "pilot")
    study = collect.cohort(groups, "study")
    assert len(pilot) == 12 and len(study) == 60 and pilot.keys().isdisjoint(study)
    assert len({task.family for task, _ in (*pilot.values(), *study.values())}) == 72
    assert Counter(split for _, split in study.values()) == {
        "development": 30,
        "calibration": 10,
        "locked": 20,
    }
    assert len({collect.ENTITY[t.symbol] for t in groups[1]}) == 36
    assert len({t.symbol.casefold() for t in groups[1]}) == 36
    for name, tasks in [("pilot", pilot), ("study", study)]:
        doc = collect.freeze(name, tasks, tmp_path)
        assert len(doc["rows"]) == 2 * len(tasks)
        assert doc == collect.freeze(name, tasks, tmp_path)
        assert len({r["trace_id"] for r in doc["rows"]}) == 2 * len(tasks)
        for a, b in zip(doc["rows"][::2], doc["rows"][1::2], strict=True):
            assert a["version"] == "v1" and b["version"] == "v2"
            assert a == {
                **b,
                **{k: a[k] for k in ("trace_id", "version", "agent_revision")},
            }
            assert "outcome" not in a
    doc["rows"][0]["trace_id"] = "f" * 32
    (tmp_path / "study.json").write_text(json.dumps(doc))
    with pytest.raises(ValueError, match="Changed manifest"):
        collect.freeze("study", study, tmp_path)


def test_sdk_and_harness(tmp_path: Path) -> None:
    groups = collect.families()
    tasks = {g[0].task_id: (g[0], "development") for g in groups}
    manifest = collect.freeze("pilot", tasks, tmp_path)
    for row in manifest["rows"]:
        task = tasks[row["task_id"]][0]
        answer, spans = collect.execute(task, row)
        payload = encode_spans(spans).SerializeToString()
        decoded, bad = ingest.decode(payload, ingest.PROTO, True)
        assert bad == 0 and len(decoded) == 4
        assert all(s["trace_id"] == row["trace_id"] for s in decoded)
        assert all("outcome" not in s and "check" not in s for s in decoded)
        assert decoded[-1]["task"] == task.instruction
        assert decoded[-1]["agent_version"] == row["version"]
        assert all(s["parent_id"] == decoded[-1]["span_id"] for s in decoded[:3])
        assert decoded[2]["depends_on"] == [decoded[1]["span_id"]]
        assert decoded[2]["output"] == answer
        assert bytes(str(collect.LIB), "utf8") not in payload
        status, evidence = collect.verify(task, answer)
        assert collect.verify(task, "invalid answer")[0] == "fail"
        with db.engine.begin() as c:
            assert db.merge(c, decoded)["accepted"] == 4
            assert db.merge(c, decoded)["duplicates"] == 4
            assert collect.fingerprint(
                db.snapshot(c, row["trace_id"], 1)
            ) == collect.fingerprint(decoded)
        receipts.record(row["trace_id"], 1, collect.CHECK, status, evidence)
        with db.engine.connect() as c:
            proof = receipts.verify(c, row["trace_id"], 1)
            assert proof["status"] == status and proof["evidence"] == evidence
