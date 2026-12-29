"""Append-only snapshots. Each trace is merged under its own row lock."""

import hashlib
import json
import os
from collections import defaultdict
from graphlib import CycleError, TopologicalSorter
from typing import Any

from psycopg.types.json import Jsonb
from sqlalchemy import Connection, create_engine, text

engine = create_engine(
    os.environ["DATABASE_URL"], hide_parameters=True, pool_pre_ping=True
)
CONFIG = {
    "rules": "1",
    "ordering": "explicit-v1",
    "redactor": "allowlist-v1",
    "schema": "1",
    "profile": "local",
    "judge": "off",
}


def digest(data: dict) -> str:
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


EID = digest(CONFIG)


def sql(c: Connection, q: str, **kw: Any) -> Any:
    return c.execute(text(q), kw)


def snapshot(c: Connection, t: str, r: int) -> list[dict]:
    return list(
        sql(
            c,
            "SELECT data FROM spans WHERE trace_id=:t AND added_revision<=:r ORDER BY start_ns,span_id",
            t=t,
            r=r,
        ).scalars()
    )


def merge(c: Connection, rows: list[dict], runtime: list[dict] | None = None) -> dict:
    groups = defaultdict(list)
    for row in rows:
        groups[row["trace_id"]].append(row)
    accepted = duplicates = rejected = 0
    sql(
        c,
        "INSERT INTO evaluators VALUES (:e,:config) ON CONFLICT DO NOTHING",
        e=EID,
        config=Jsonb(CONFIG),
    )
    for event in runtime or []:
        sql(
            c,
            "INSERT INTO runtime_events VALUES (:t,:s,:data) ON CONFLICT DO NOTHING",
            t=event["trace_id"],
            s=event["span_id"],
            data=Jsonb(event),
        )
    for t, batch in sorted(groups.items()):
        sql(c, "INSERT INTO runs(trace_id) VALUES (:t) ON CONFLICT DO NOTHING", t=t)
        rev = sql(
            c, "SELECT revision FROM runs WHERE trace_id=:t FOR UPDATE", t=t
        ).scalar_one()
        tree = {s["span_id"]: s for s in snapshot(c, t, rev)}
        incoming: dict[str, dict] = {}
        for s in batch:
            i = s["span_id"]
            prior = tree.get(i) or incoming.get(i)
            if prior:
                if digest(prior) == digest(s):
                    duplicates += 1
                else:
                    rejected += 1
            elif (
                len(tree) + len(incoming) >= 2000
                or tree
                and (next(iter(tree.values())).get("dataset_version") == "historical")
                != (runtime is not None)
            ):
                rejected += 1
            else:
                incoming[i] = s
        while incoming:
            allrows = tree | incoming
            graph = {
                i: ([s["parent_id"]] if s.get("parent_id") else [])
                + s.get("depends_on", [])
                for i, s in allrows.items()
            }
            try:
                TopologicalSorter(graph).prepare()
            except CycleError as err:
                for i in set(err.args[1]) & incoming.keys():
                    del incoming[i]
                    rejected += 1
            else:
                break
        if not incoming:
            if not rev:
                sql(c, "DELETE FROM runs WHERE trace_id=:t", t=t)
            continue
        accepted += len(incoming)
        roots = [s for i, s in sorted(allrows.items()) if not s.get("parent_id")]
        missing = not roots or any(
            i not in allrows for edges in graph.values() for i in edges
        )
        root = roots[0] if len(roots) == 1 else {}
        complete = (
            "ambiguous" if len(roots) > 1 else "incomplete" if missing else "complete"
        )
        rev += 1
        meta = {
            k: root.get(k)
            for k in (
                "task_id",
                "task",
                "model",
                "agent_version",
                "dataset_version",
                "check",
                "check_id",
                "target_sha",
                "run_id",
            )
        }
        meta.update(
            trace_id=t,
            service=root.get("service") or batch[0].get("service"),
            agent_version=root.get("agent_version") or root.get("service_version"),
            revision=rev,
            span_count=len(allrows),
            completeness=complete,
            outcome=root.get("outcome", "unknown"),
            evaluator_id=EID,
        )
        args = {"t": t, "r": rev, "m": Jsonb(meta)}
        sql(
            c,
            "UPDATE runs SET revision=:r,meta=:m,service=:service,agent_version=:version,started=:a,ended=:b,last_received=now() WHERE trace_id=:t",
            **args,
            service=meta["service"],
            version=meta["agent_version"],
            a=root.get("start_ns"),
            b=root.get("end_ns"),
        )
        sql(c, "INSERT INTO snapshots VALUES (:t,:r,:m)", **args)
        c.execute(
            text("INSERT INTO spans VALUES (:t,:i,:p,:a,:b,:r,:h,:d)"),
            [
                {
                    "t": t,
                    "i": i,
                    "p": s.get("parent_id"),
                    "a": s.get("start_ns"),
                    "b": s.get("end_ns"),
                    "r": rev,
                    "h": digest(s),
                    "d": Jsonb(s),
                }
                for i, s in incoming.items()
            ],
        )
        sql(
            c,
            "INSERT INTO outcomes(trace_id,revision,check_id,source,status,evidence_ref) VALUES (:t,:r,:ch,:src,:o,:d)",
            t=t,
            r=rev,
            ch=meta["check_id"],
            src="archive" if runtime is not None else "reported",
            o=meta["outcome"],
            d=Jsonb(meta["check"]),
        )
        sql(
            c,
            "UPDATE jobs SET state='superseded' WHERE trace_id=:t AND state IN ('pending','running')",
            t=t,
        )
        sql(
            c,
            "INSERT INTO jobs(trace_id,revision,evaluator_id,next_attempt) VALUES (:t,:r,:e,now()+make_interval(secs=>:delay))",
            t=t,
            r=rev,
            e=EID,
            delay=120 if missing else 10,
        )
    return {
        "accepted": accepted,
        "duplicates": duplicates,
        "rejected": rejected,
        "trace_ids": sorted(groups),
    }
