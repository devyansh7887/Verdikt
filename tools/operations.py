"""Aggregate local health without printing any trace identifiers or text."""

import json

from app.db import engine, sql

with engine.connect() as connection:
    row = (
        sql(
            connection,
            """
    SELECT count(*) FILTER (WHERE state IN ('pending','running')) AS outstanding,
      max(greatest(0,extract(epoch FROM now()-next_attempt)))
        FILTER (WHERE state='pending')::float AS oldest_due_seconds,
      coalesce(sum(greatest(attempts-1,0)),0) AS retries,
      count(*) FILTER (WHERE state='failed') AS failed,
      (SELECT count(*) FROM spans WHERE strpos(data::text,'[redacted]')>0) AS spans_with_mask,
      (SELECT count(*) FROM run_results WHERE attribution_state IN
        ('unknown','ambiguous','insufficient_data')) AS unresolved_results,
      (SELECT avg(latency_ms) FROM run_results) AS mean_evaluation_ms,
      (SELECT count(*) FROM judge_attempts) AS provider_attempts
    FROM jobs
    """,
        )
        .mappings()
        .one()
    )
    print(json.dumps(dict(row), indent=2))
