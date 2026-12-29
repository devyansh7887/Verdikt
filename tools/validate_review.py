"""Exercise the study queue and both evidence views in a rollback-only transaction."""

import json
from collections import defaultdict
from secrets import token_hex

from app import judge, receipts, review
from app.db import engine, snapshot, sql
from app.reports import load_manifest


def main() -> None:
    rows = load_manifest(".local/study.json")
    entries = [
        review.Entry.model_validate(
            {k: v for k, v in row.items() if k in review.Entry.model_fields}
        )
        for row in rows
        if row["split"] == "locked"
    ]
    assert len(entries) == 40 and len({e.family for e in entries}) == 20
    by_id = {e.trace_id: e for e in entries}
    with engine.connect() as c:
        rnd = sql(c, "SELECT coalesce(max(round),0)+1 FROM review_rounds").scalar_one()
        proposal = review.Manifest(
            round=rnd,
            reviewers=2,
            entries=entries,
            selection="Rollback-only validation",
        )
        review.freeze(c, proposal, [token_hex(32), token_hex(32)])
        order: dict[str, dict[str, int]] = defaultdict(dict)
        for r in sql(
            c, "SELECT trace_id,position,reviewer_id FROM reviews WHERE round=:n", n=rnd
        ):
            order[r.reviewer_id][r.trace_id] = r.position
        a, b = order.values()
        assert len(a) == len(b) == 40 and all(abs(a[t] - b[t]) == 20 for t in by_id)
        for positions in (a, b):
            assert len({by_id[t].family for t in positions if positions[t] < 20}) == 20
            assert (
                sum(
                    by_id[t].agent_revision == "v1"
                    for t in positions
                    if positions[t] < 20
                )
                == 10
            )
        count = missing = 0
        for t, e in by_id.items():
            assert receipts.verify(c, t, e.revision)
            view = review.visible(c, t, e.revision)
            assert len(view["steps"]) == 3 and "strategy" not in json.dumps(view)
            spans = snapshot(c, t, e.revision)
            root = next(s for s in spans if not s.get("parent_id"))
            redacted = "[redacted]" in root["task"]
            assert bool(view["task"]) == (not redacted)
            for step in view["steps"]:
                ctx = judge.build_step(spans, step["span_id"])
                if redacted:
                    assert ctx.error == "missing_content" and not ctx.data
                    missing += 1
                    continue
                assert step.get("input") and step.get("output")
                assert not ctx.error and "strategy" not in json.dumps(ctx.data)
                count += 1
        assert (count, missing) == (114, 6), (
            "Unexpected change in study capture coverage"
        )
        c.rollback()
        assert not sql(
            c, "SELECT count(*) FROM reviews WHERE round=:n", n=rnd
        ).scalar_one()
    print(
        f"40 signed snapshots, 80 balanced assignments, {count} complete contexts, {missing} required abstentions. Rolled back."
    )


if __name__ == "__main__":
    main()
