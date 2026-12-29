"""Local protocol and in-memory OTLP tests. No external receiver or database."""

from contextlib import nullcontext
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from app import db, ingest
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans

from sdk_examples import extended as study


def test_frozen_inventory(tmp_path: Path) -> None:
    inventory = study.tasks()
    assert len(inventory) == len({t.family for t in inventory.values()}) == 330
    modules = [t for t in inventory.values() if t.workflow == study.MODULE]
    assert len(modules) == len({t.target for t in modules}) == 165
    assert all(len(Path(t.item).parts) == 2 for t in modules)
    assert sum(t.workflow == study.CALENDAR for t in inventory.values()) == 165
    doc = study.freeze(inventory, tmp_path)
    assert study.freeze(study.tasks(), tmp_path) == doc
    rows = doc["rows"]
    assert len(rows) == len({r["trace_id"] for r in rows}) == 660
    assert {r["split"] for r in rows} == {"development"}
    assert {(r["task_id"], r["version"]) for r in rows} == {
        (key, version) for key in inventory for version in ("v1", "v2")
    }
    stamp = tmp_path / "extended.sha256"
    assert stamp.read_text().strip() == db.digest(doc)
    with pytest.raises(ValueError, match="changed"):
        study.freeze(dict(list(inventory.items())[1:]), tmp_path)
    stamp.write_text("changed")
    with pytest.raises(ValueError, match="changed"):
        study.freeze(inventory, tmp_path)


def roundtrip(task: study.Task, version: str, expected: str, outcome: str) -> None:
    answer, spans = study.execute(task, {"trace_id": "d" * 32, "version": version})
    assert answer == expected
    stream = encode_spans(spans).SerializeToString()
    assert b"hidden_symbol" not in stream
    decoded, rejected = ingest.decode(stream, ingest.PROTO, True)
    assert not rejected and len(decoded) == 4
    assert all("outcome" not in s and "reference" not in s for s in decoded)
    root = next(s for s in decoded if s["name"] == task.workflow)
    assert root["task_id"] == task.task_id
    assert root["dataset_version"] == study.DATASET
    stored = next(s["output"] for s in decoded if s["name"] == "submit")
    assert stored == answer
    status, evidence = study.verify(task, stored)
    assert status == outcome and len(evidence) == 64
    assert study.verify(task, "wrong")[1] != evidence


def test_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(study, "LIB", tmp_path)
    data = b"""async def outer():
    def hidden_symbol(): pass
class Example:
    def method(self): pass
if True:
    def conditional(): pass
def other(): pass
"""
    module = tmp_path / "json/example.py"
    module.parent.mkdir()
    module.write_bytes(data)
    task = study.Task(study.MODULE, "json/example.py", study.sha(data))
    roundtrip(task, "v1", "5", "fail")
    roundtrip(task, "v2", "2", "pass")
    module.write_bytes(data + b"\n")
    with pytest.raises(ValueError, match="Changed"):
        study.verify(task, "2")
    with pytest.raises(ValueError, match="Invalid"):
        study.source(study.Task(study.MODULE, "../example.py", task.target))


@pytest.mark.parametrize(
    ("item", "simple", "iso"),
    [
        ("2016-01-01", "2016-W00-5", "2015-W53-5"),
        ("2018-12-31", "2018-W53-1", "2019-W01-1"),
        ("2024-01-01", "2024-W01-1", "2024-W01-1"),
    ],
)
def test_calendar(item: str, simple: str, iso: str) -> None:
    task = study.Task(study.CALENDAR, item, study.sha(item.encode()))
    roundtrip(task, "v1", simple, "pass" if simple == iso else "fail")
    roundtrip(task, "v2", iso, "pass")


def test_resume_only_checks_bound_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    day = "2024-01-01"
    task = study.Task(study.CALENDAR, day, study.sha(day.encode()))
    inventory = {task.task_id: task}
    doc = study.freeze(inventory, tmp_path)
    snapshots = {}
    for row in doc["rows"]:
        key = row["trace_id"]
        _, spans = study.execute(task, row)
        payload = encode_spans(spans).SerializeToString()
        decoded, _ = ingest.decode(payload, ingest.PROTO, True)
        snapshots[key] = decoded
        (tmp_path / f"execution-{key}.sha256").write_text(study.fingerprint(decoded))
    engine = MagicMock()
    engine.connect.side_effect = nullcontext
    record, exporter = MagicMock(), MagicMock()
    monkeypatch.setattr(study, "tasks", lambda: inventory)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr(db, "snapshot", lambda c, key, revision: snapshots[key])
    monkeypatch.setattr(study.receipts, "record", record)
    assert study.collect(tmp_path, exporter) == doc
    assert record.call_count == 2
    for call, entry in zip(record.call_args_list, doc["rows"], strict=True):
        assert call.args[:4] == (entry["trace_id"], 1, study.CHECK, "pass")
    record.reset_mock()
    snapshots[doc["rows"][0]["trace_id"]][0]["name"] = "changed"
    with pytest.raises(ValueError, match="Unexpected stored execution"):
        study.collect(tmp_path, exporter)
    record.assert_not_called()
    exporter.export.assert_not_called()
