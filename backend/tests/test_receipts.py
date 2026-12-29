import secrets
from pathlib import Path

import pytest
from app import db, ingest, receipts


def test_receipt_binds_exact_spans() -> None:
    t = secrets.token_hex(16)
    spans, bad = ingest.decode(
        Path("fixtures/wrong-target.json").read_bytes(), ingest.JSON, True
    )
    assert not bad
    for s in spans:
        s.update(trace_id=t, dataset_version="local")
    with db.engine.begin() as c:
        db.merge(c, spans)
        assert not receipts.verify(c, t, 1)
    args = (t, 1, "local-v1", "pass", "a" * 64)
    receipts.record(*args)
    receipts.record(*args)
    with db.engine.begin() as c:
        data = receipts.verify(c, t, 1)
        assert data["status"] == "pass"
        assert (
            next(s for s in db.snapshot(c, t, 1) if not s["parent_id"])["outcome"]
            == "fail"
        )
    with pytest.raises(ValueError, match="signature"):
        receipts.import_signed(
            {
                "payload": dict(data, status="fail"),
                "signature": receipts.signature(data),
            }
        )
    with pytest.raises(ValueError, match="Conflicting"):
        receipts.record(t, 1, "local-v1", "fail", "b" * 64)
    with db.engine.begin() as c:
        db.merge(c, [dict(spans[0], span_id=secrets.token_hex(8))])
        assert not receipts.verify(c, t, 2)
    with pytest.raises(ValueError, match="Ineligible"):
        receipts.record(*args)


def test_no_archive_promotion() -> None:
    t = secrets.token_hex(16)
    with db.engine.begin() as c:
        db.merge(
            c,
            [
                {
                    "trace_id": t,
                    "span_id": secrets.token_hex(8),
                    "dataset_version": "historical",
                    "name": "solve",
                }
            ],
            [],
        )
    with pytest.raises(ValueError, match="Ineligible"):
        receipts.record(t, 1, "local", "pass", "a" * 64)
