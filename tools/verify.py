"""Verify the pinned cohort on the running local database without changing it."""

from collections import Counter

from app.db import engine, sql

with engine.connect() as c:
    rows = sql(
        c,
        """SELECT r.meta,x.result,j.state FROM runs r JOIN jobs j USING(trace_id,revision)
      LEFT JOIN run_results x USING(trace_id,revision,evaluator_id)
      WHERE r.meta->>'dataset_version'='historical'""",
    ).all()
    runtime = sql(c, "SELECT count(*) FROM runtime_events").scalar_one()
    spans = sql(
        c, "SELECT count(*) FROM spans WHERE data->>'dataset_version'='historical'"
    ).scalar_one()
    assert len(rows) == 50 and runtime == 49 and spans == 502
    assert all(row.state == "done" for row in rows)
    pairs = Counter((r.meta["task_id"], r.meta["target_sha"]) for r in rows)
    assert len(pairs) == 25 and set(pairs.values()) == {2}
    print(
        len(rows),
        "runs,",
        spans,
        "spans,",
        runtime,
        "runtime events,",
        len(pairs),
        "pairs",
    )
    states = Counter(r.result["attribution_state"] for r in rows)
    assert states == {"no_failure": 1, "insufficient_data": 5, "unknown": 44}
    print(states)
    for r in rows:
        if r.meta["outcome"] != "unknown" or any(
            v["recovered"] for v in r.result["verdicts"]
        ):
            print(
                r.meta["task_id"],
                r.meta["model"],
                r.meta["check"]["status"],
                r.result["attribution_state"],
                r.meta["trace_id"],
            )
