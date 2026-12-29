"""Join frozen, versioned inputs. Only verified receipts count towards agent efficacy."""

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Connection

from . import db, metrics, receipts, semantic
from .accounting import usage
from .db import digest, sql

router = APIRouter(tags=["Evaluation"])
PRIVATE = Path(".local")


def read_doc(path: Path) -> dict:
    doc = json.loads(path.read_bytes())
    if (
        not isinstance(doc, dict)
        or not isinstance(doc.get("rows"), list)
        or not doc["rows"]
    ):
        raise ValueError("empty manifest")
    return doc


def enrich(c: Connection, doc: dict) -> list[dict]:
    rows = []
    groups: dict[str, str] = {}
    if len({e["trace_id"] for e in doc["rows"]}) != len(doc["rows"]):
        raise ValueError("duplicate trace")
    for entry in doc["rows"]:
        t, r = entry["trace_id"], entry["revision"]
        if entry.get("provenance") != "collected" or entry["split"] not in (
            "development",
            "calibration",
            "locked",
        ):
            raise ValueError("ineligible cohort")
        for group in (
            "family:" + entry["family"].strip().casefold(),
            "task:" + entry["task_id"].casefold(),
            "trace:" + t,
        ):
            if groups.setdefault(group, entry["split"]) != entry["split"]:
                raise ValueError("split leakage")
        row = sql(
            c,
            """SELECT s.meta,x.result,x.latency_ms,run.last_received
            FROM snapshots s JOIN runs run USING(trace_id,revision)
            JOIN jobs j USING(trace_id,revision) JOIN run_results x USING(trace_id,revision,evaluator_id)
            WHERE s.trace_id=:t AND s.revision=:r AND j.evaluator_id=:e AND j.state='done'
            AND NOT EXISTS(SELECT FROM reviews v WHERE v.trace_id=:t AND v.closed_at IS NULL)
            FOR SHARE OF run""",
            t=t,
            r=r,
            e=db.EID,
        ).first()
        if not row:
            raise ValueError("missing, pending, stale or sealed input")
        if any(
            row.meta.get(field) != entry[k]
            for field, k in [
                ("task_id", "task_id"),
                ("agent_version", "version"),
                ("dataset_version", "dataset_version"),
            ]
        ):
            raise ValueError("identity mismatch")
        receipt = receipts.verify(c, t, r)
        if receipt and receipt["check_id"] != entry["check_version"]:
            raise ValueError("check mismatch")
        labels = []
        for rec in sql(
            c,
            """SELECT DISTINCT ON (reviewer_id) id,reviewer_id,attribution_state,candidate_id,round
            FROM reviews WHERE trace_id=:t AND revision=:r AND state='submitted' AND closed_at IS NOT NULL
            AND NOT training AND rubric_version='v1' AND round=(SELECT max(round) FROM reviews WHERE trace_id=:t AND revision=:r AND closed_at IS NOT NULL)
            ORDER BY reviewer_id,round DESC""",
            t=t,
            r=r,
        ):
            steps = sql(
                c,
                "SELECT span_id,status,category,recovery,relevance FROM step_labels WHERE review_id=:id ORDER BY span_id",
                id=rec.id,
            )
            labels.append(
                {**rec._mapping, "step_labels": [dict(x) for x in steps.mappings()]}
            )
        disagreement = False
        resolution = None
        support = {}
        if len(labels) >= 2:
            rnd = labels[0]["round"]
            disagreement = bool(
                sql(
                    c,
                    "SELECT 1 FROM disagreements WHERE round=:n AND trace_id=:t AND revision=:r",
                    n=rnd,
                    t=t,
                    r=r,
                ).first()
            )
            for post in sql(
                c,
                "SELECT kind,item,decision FROM post_reviews WHERE round=:n AND trace_id=:t AND revision=:r",
                n=rnd,
                t=t,
                r=r,
            ):
                if post.kind == "resolve":
                    resolution = post.decision
                else:
                    support[post.item] = post.decision["supported"]
        result = row.result
        extra = sql(
            c,
            """SELECT result->'judge' FROM run_results JOIN jobs USING(trace_id,revision,evaluator_id)
            WHERE trace_id=:t AND revision=:r AND result ? 'judge' ORDER BY id DESC LIMIT 1""",
            t=t,
            r=r,
        ).scalar()
        if extra:
            result = {**result, "judge": extra}
        rows.append(
            {
                **entry,
                "outcome": receipt.get("status", "unknown"),
                "evaluator_id": db.EID,
                "service": row.meta["service"],
                "finished_at": row.last_received.isoformat(),
                "spans": db.snapshot(c, t, r),
                "result": result,
                "labels": labels,
                "disagreement": disagreement,
                "resolution": resolution,
                "support": support,
                **usage(c, t, r, extra["evaluator_id"] if extra else None),
                "latency_ms": row.latency_ms,
            }
        )
    if (
        len(
            {
                r["result"]["judge"]["evaluator_id"]
                for r in rows
                if r["result"].get("judge")
            }
        )
        > 1
    ):
        raise ValueError("mixed judge evaluators")
    return rows


def load_manifest(path: str) -> list[dict]:
    doc = read_doc(Path(path))
    with db.engine.begin() as c:
        frozen = sql(
            c, "SELECT fingerprint FROM cohorts WHERE name=:n", n=Path(path).stem
        ).scalar()
        if digest(doc) != frozen:
            raise ValueError("manifest changed")
        return enrich(c, doc)


def register(path: Path) -> str:
    if not re.fullmatch("[A-Za-z0-9_-]+", path.stem):
        raise ValueError("invalid name")
    doc = read_doc(path)
    h = digest(doc)
    with db.engine.begin() as c:
        enrich(c, doc)
        for row in doc["rows"]:
            for key in (
                "family:" + row["family"].strip().casefold(),
                "task:" + row["task_id"].casefold(),
                "trace:" + row["trace_id"],
            ):
                sql(
                    c,
                    "INSERT INTO split_groups VALUES (:k,:v) ON CONFLICT DO NOTHING",
                    k=key,
                    v=row["split"],
                )
                if (
                    sql(
                        c, "SELECT split FROM split_groups WHERE family=:k", k=key
                    ).scalar_one()
                    != row["split"]
                ):
                    raise ValueError("split leakage")
        sql(
            c,
            "INSERT INTO cohorts VALUES (:n,:h,:d) ON CONFLICT DO NOTHING",
            n=path.stem,
            h=h,
            d=Jsonb(doc),
        )
        if (
            sql(
                c, "SELECT fingerprint FROM cohorts WHERE name=:n", n=path.stem
            ).scalar()
            != h
        ):
            raise ValueError("manifest changed")
    return h


@router.get("/api/manifests")
def manifests() -> dict:
    with db.engine.connect() as c:
        return {
            "items": [
                {
                    "name": r.name,
                    "hash": r.fingerprint,
                    "count": len(r.doc["rows"]),
                    "versions": sorted({x["version"] for x in r.doc["rows"]}),
                }
                for r in sql(c, "SELECT * FROM cohorts ORDER BY name")
            ]
        }


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")
    manifest: str
    base: str = "v1"
    candidate: str = "v2"
    evaluator: str = db.EID
    rubric: str = "v1"
    cohort: str = "all"
    check_version: str | None = None


@router.post("/api/reports", status_code=201)
@router.post("/api/compare", status_code=201)
def generate(body: Request) -> dict:
    if (
        body.evaluator != db.EID
        or body.rubric != "v1"
        or body.cohort not in ("all", "development", "calibration", "locked")
        or body.base == body.candidate
    ):
        raise HTTPException(422, "invalid_configuration")
    with db.engine.begin() as c:
        record = sql(
            c, "SELECT doc,fingerprint FROM cohorts WHERE name=:n", n=body.manifest
        ).first()
        if not record:
            raise HTTPException(404, "manifest_missing")
        try:
            rows = enrich(c, record.doc)
        except ValueError:
            raise HTTPException(409, "inputs_unavailable") from None
        if body.cohort != "all":
            rows = [r for r in rows if r["split"] == body.cohort]
        if not rows or (
            body.check_version
            and any(r["check_version"] != body.check_version for r in rows)
        ):
            raise HTTPException(422, "cohort_mismatch")
        labels = digest(
            {
                "reviews": [
                    (r["labels"], r["disagreement"], r["resolution"], r["support"])
                    for r in rows
                ]
            }
        )
        config = {
            **body.model_dump(),
            "metrics_version": "v4",
            "semantic_version": semantic.VERSION,
            "judge_evaluator": next(
                (
                    r["result"]["judge"]["evaluator_id"]
                    for r in rows
                    if r["result"].get("judge")
                ),
                None,
            ),
            "manifest_hash": record.fingerprint,
            "label_snapshot": labels,
            "inputs": digest(
                {
                    "results": [
                        (
                            r["outcome"],
                            r["result"],
                            r["attempts"],
                            r["latency_ms"],
                            r["provider_latency_ms"],
                            r["provider_timed_attempts"],
                            r["provider_tokens"],
                            r["cost_usd"],
                        )
                        for r in rows
                    ]
                }
            ),
        }
        identifier = digest(config)
        if not sql(c, "SELECT 1 FROM reports WHERE id=:i", i=identifier).first():
            report: dict[str, Any] = {
                "manifest": body.manifest,
                "score": metrics.score(rows),
                "comparison": metrics.compare(rows, body.base, body.candidate),
                "drift": metrics.drift(rows),
                "config": config,
            }
            report["markdown"] = metrics.markdown(report)
            sql(
                c,
                "INSERT INTO reports(id,manifest_hash,evaluator_id,label_snapshot,config,aggregate) VALUES (:i,:h,:e,:l,:cfg,:a) ON CONFLICT DO NOTHING",
                i=identifier,
                h=record.fingerprint,
                e=db.EID,
                l=labels,
                cfg=Jsonb(config),
                a=Jsonb(report),
            )
            for row in rows:
                sql(
                    c,
                    "INSERT INTO report_inputs VALUES (:i,:t,:r) ON CONFLICT DO NOTHING",
                    i=identifier,
                    t=row["trace_id"],
                    r=row["revision"],
                )
        return {"id": identifier}


@router.get("/api/reports/{identifier}")
def get_report(identifier: str) -> dict:
    with db.engine.connect() as c:
        r = sql(
            c,
            """SELECT aggregate,created_at FROM reports WHERE id=:i AND NOT EXISTS
          (SELECT FROM report_inputs i JOIN reviews v USING(trace_id) WHERE i.report_id=:i AND v.closed_at IS NULL)""",
            i=identifier,
        ).first()
        if not r:
            raise HTTPException(404, "report_missing")
        return {**r.aggregate, "id": identifier, "created_at": r.created_at.isoformat()}
