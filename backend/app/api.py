import base64
import hmac
import os
import secrets
import time
import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from google.protobuf.json_format import MessageToJson
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceResponse,
)
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import contracts, groundwork, ingest, provider, reports, review
from .db import EID, engine, merge, snapshot, sql

app = FastAPI(title="Verdikt • local evaluation", version="2.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
secret = os.environ["REVIEW_TOKEN"].encode()
token = os.environ["INGEST_TOKEN"]
if not secret or not token or token.encode() == secret:
    raise RuntimeError("Separate credentials required")


def error(code: str, status: int, field: str | None = None) -> JSONResponse:
    return JSONResponse(
        {"code": code, "field": field, "request_id": uuid.uuid4().hex},
        status_code=status,
        headers={"Retry-After": "3"} if status == 503 else {},
    )


@app.exception_handler(RequestValidationError)
async def invalid(req: Request, exc: RequestValidationError) -> Response:
    return error("invalid_value", 422, str(exc.errors()[0]["loc"][-1])[:64])


@app.exception_handler(HTTPException)
async def problem(req: Request, exc: HTTPException) -> Response:
    return error(str(exc.detail), exc.status_code)


@app.exception_handler(SQLAlchemyError)
async def unavailable(req: Request, exc: SQLAlchemyError) -> Response:
    return error("storage_unavailable", 503)


def guard(req: Request) -> None:
    if req.method != "GET" and (
        req.headers.get("x-verdikt") != "1"
        or req.headers.get("origin")
        not in (
            None,
            "http://127.0.0.1:5173",
            os.getenv("VERDIKT_TEST_ORIGIN"),
            "http://localhost:5173",
            "http://127.0.0.1:8010",
        )
    ):
        raise HTTPException(403, "origin_or_csrf")


app.include_router(review.router)

# Hide every revision of an assigned trace, including from old explorer sessions.
VISIBLE = """NOT EXISTS(SELECT 1 FROM reviews rv WHERE rv.trace_id=r.trace_id
    AND rv.closed_at IS NULL AND NOT rv.training)"""


def explorer(request: Request) -> None:
    guard(request)
    if request.cookies.get("blind"):
        raise HTTPException(403, "blind_session")


def signature(exp: str) -> str:
    return hmac.digest(secret, exp.encode(), "sha256").hex()


def private(req: Request) -> None:
    explorer(req)
    exp, _, sig = req.cookies.get("review", "").partition(".")
    if (
        len(exp) > 12
        or not exp.isascii()
        or not exp.isdigit()
        or int(exp) < time.time()
        or not hmac.compare_digest(signature(exp).encode(), sig.encode())
    ):
        raise HTTPException(401, "session_required")


auth = [Depends(private)]
app.include_router(reports.router, dependencies=auth)


@app.post("/api/session")
def login(request: Request, response: Response) -> dict:
    explorer(request)
    if not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), b"Bearer " + secret
    ):
        raise HTTPException(401, "invalid_reviewer")
    exp = str(int(time.time()) + 28800)
    response.set_cookie(
        "review",
        exp + "." + signature(exp),
        max_age=28800,
        httponly=True,
        samesite="strict",
        path="/api",
    )
    return {"authenticated": True}


@app.get("/healthz")
def health() -> dict:
    return {"status": "ok"}


@app.get("/readyz")
def ready() -> dict:
    with engine.connect() as c:
        sql(c, "SELECT 1 FROM jobs LIMIT 1")
        return {"database": "ready", **provider.readiness(c)}


def save(rows: list[dict], bad: int) -> dict:
    with engine.begin() as c:
        report = merge(c, rows)
    report["rejected"] += bad
    return report


async def intake(req: Request, capture: bool) -> dict:
    mime = req.headers.get("content-type", "").split(";")[0].lower()
    if mime not in (ingest.JSON, ingest.PROTO):
        raise HTTPException(415, "unsupported_encoding")
    try:
        rows, bad = ingest.decode(await ingest.body(req), mime, capture)
    except ingest.TooLarge:
        raise HTTPException(413, "limit_exceeded") from None
    except Exception:  # noqa: BLE001 - untrusted wire parsers must never echo inputs
        raise HTTPException(400, "invalid_envelope") from None
    return await run_in_threadpool(save, rows, bad)


@app.post("/v1/traces")
async def traces(request: Request) -> Response:
    """OTLP HTTP JSON or protobuf. Bearer ingestion token. Optional gzip and X-Verdikt-Capture: synthetic."""
    if not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
    ):
        raise HTTPException(401, "invalid_ingest_token")
    report = await intake(
        request, request.headers.get("x-verdikt-capture") in ("synthetic", "local")
    )
    reply = ExportTraceServiceResponse()
    if report["rejected"]:
        reply.partial_success.rejected_spans = report["rejected"]
        reply.partial_success.error_message = (
            "Invalid, cyclic, conflicting or excess spans"
        )
    mime = request.headers["content-type"].split(";")[0].lower()
    return Response(
        MessageToJson(reply) if mime == ingest.JSON else reply.SerializeToString(),
        media_type=mime,
        headers={
            "X-Duplicates": str(report["duplicates"]),
            "X-Accepted": str(report["accepted"]),
        },
    )


@app.post("/api/import", dependencies=auth)
async def upload(request: Request, capture: bool = False) -> dict:
    return await intake(request, capture)


@app.post("/api/groundwork", dependencies=auth)
def archive() -> dict:
    try:
        rows, events = groundwork.load()
    except Exception:  # noqa: BLE001 - suppress private paths and archive content
        raise HTTPException(422, "archive_missing_or_inconsistent") from None
    with engine.begin() as c:
        report = merge(c, rows, events)
        if report["rejected"]:
            raise HTTPException(409, "archive_conflict")
    return {
        "runs": len(report["trace_ids"]),
        "spans": len(rows),
        "runtime": len(events),
        "duplicates": report["duplicates"],
    }


class Run(BaseModel):
    model_config = ConfigDict(extra="allow")
    trace_id: str
    task_id: str | None
    service: str | None
    agent_version: str | None
    model: str | None
    dataset_version: str | None
    outcome: str
    revision: int
    completeness: str
    span_count: int
    attribution_state: str | None
    category: str | None
    candidate_id: str | None
    job_state: str
    review_state: str | None = None


class Page(BaseModel):
    items: list[Run]
    next_cursor: str | None


class ContractCheck(BaseModel):
    version: str
    checked: int
    state: str
    reason: str | None
    candidate_id: str | None


class Detail(Run):
    contract_check: ContractCheck
    spans: list[dict]
    result: dict | None


def item(row: Any) -> dict:
    result = row.result or {}
    return dict(
        **row.meta,
        job_state=row.state,
        **{k: result.get(k) for k in ("attribution_state", "candidate_id", "category")},
    )


JOIN = """ JOIN jobs j USING(trace_id,revision) LEFT JOIN run_results x USING(trace_id,revision,evaluator_id) """


@app.get("/api/runs", dependencies=auth)
def runs(
    limit: int = Query(25, ge=1, le=100),
    cursor: str | None = None,
    service: str | None = None,
    model: str | None = None,
    version: str | None = None,
    outcome: Literal["pass", "fail", "unknown"] | None = None,
    category: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
    review_state: Literal["unreviewed", "in_review", "reviewed"] | None = None,
) -> Page:
    q = (
        "SELECT r.meta,j.state,x.result,coalesce(r.started,-1) AS ts FROM runs r"
        + JOIN
        + " WHERE j.evaluator_id=:e"
    )
    q += " AND " + VISIBLE
    state = """CASE WHEN EXISTS(SELECT FROM reviews v WHERE v.trace_id=r.trace_id AND v.revision=r.revision AND v.closed_at IS NULL)
        THEN 'in_review' WHEN EXISTS(SELECT FROM reviews v WHERE v.trace_id=r.trace_id AND v.revision=r.revision AND v.state='submitted') THEN 'reviewed' ELSE 'unreviewed' END"""
    q = q.replace(
        "SELECT r.meta,",
        "SELECT r.meta || jsonb_build_object('review_state'," + state + ") AS meta,",
    )
    args: dict = {"e": EID, "n": limit + 1}
    if review_state:
        q += " AND (" + state + ")=:review_state"
        args["review_state"] = review_state
    if cursor:
        try:
            ts, t = base64.urlsafe_b64decode(cursor).decode().split("/")
            args.update(ts=int(ts), t=ingest.valid(t, 32))
            if not -1 <= args["ts"] < 2**63:
                raise ValueError
        except (ValueError, UnicodeError):
            raise HTTPException(422, "invalid_cursor") from None
        q += " AND (coalesce(r.started,-1),r.trace_id)<(:ts,:t)"
    for field, v in [
        ("service", service),
        ("model", model),
        ("agent_version", version),
        ("outcome", outcome),
        ("category", category),
    ]:
        if v is not None:
            q += f" AND {'x.result' if field == 'category' else 'r.meta'}->>'{field}'=:{field}"
            args[field] = v
    for key, date, op in [("since", since, ">="), ("until", until, "<=")]:
        if date:
            q += f" AND r.started{op}:{key}"
            args[key] = int(date.timestamp() * 1e9)
    with engine.connect() as c:
        rows = sql(c, q + " ORDER BY ts DESC,r.trace_id DESC LIMIT :n", **args).all()
    nxt = None
    if len(rows) > limit:
        last = rows[limit - 1]
        nxt = base64.urlsafe_b64encode(
            f"{last.ts}/{last.meta['trace_id']}".encode()
        ).decode()
    return Page(items=[Run(**item(r)) for r in rows[:limit]], next_cursor=nxt)


@app.get("/api/runs/{trace}", dependencies=auth)
def detail(trace: str, revision: int | None = None, evaluator: str = EID) -> Detail:
    with engine.connect() as c:
        row = sql(
            c,
            "SELECT s.meta,j.state,x.result FROM snapshots s"
            + JOIN
            + " WHERE s.trace_id=:t AND j.evaluator_id=:e AND s.revision=coalesce(:r,(SELECT revision FROM runs WHERE trace_id=:t)) AND "
            + VISIBLE.replace("r.trace_id", "s.trace_id"),
            t=trace,
            e=evaluator,
            r=revision,
        ).first()
        if not row:
            raise HTTPException(404, "snapshot_missing")
        spans = snapshot(c, trace, row.meta["revision"])
        for s in spans:
            for key in ("start_ns", "end_ns"):
                if s.get(key) != None:
                    s[key] = str(s[key])
        result = row.result
        if result and evaluator == EID:
            supplemental = sql(
                c,
                """SELECT result->'judge' FROM run_results JOIN jobs USING(trace_id,revision,evaluator_id)
                WHERE trace_id=:t AND revision=:r AND result ? 'judge' ORDER BY id DESC LIMIT 1""",
                t=trace,
                r=row.meta["revision"],
            ).scalar()
            if supplemental:
                result = {**result, "judge": supplemental}
        return Detail(
            **item(row), spans=spans, result=result,
            contract_check=ContractCheck(**contracts.assess(spans)),
        )


class Evaluation(BaseModel):
    revision: int
    evaluator_id: str = EID


@app.post("/api/runs/{trace}/evaluate", status_code=202, dependencies=auth)
def evaluate(trace: str, request: Evaluation, http: Request) -> dict:
    with engine.begin() as c:
        if request.evaluator_id != EID:
            # The loopback UI session never grants authority to spend.
            if not secrets.compare_digest(
                http.headers.get("authorization", "").encode(), b"Bearer " + secret
            ):
                raise HTTPException(403, "admin_required")
            if provider.readiness(c)["judge_evaluator_id"] != request.evaluator_id:
                raise HTTPException(409, "judge_not_ready")
            run = sql(
                c,
                "SELECT revision,meta FROM runs r WHERE trace_id=:t AND "
                + VISIBLE
                + " FOR UPDATE",
                t=trace,
            ).first()
            if not run:
                raise HTTPException(404, "snapshot_missing")
            if run.revision != request.revision:
                raise HTTPException(409, "stale_revision")
            dataset = run.meta.get("dataset_version")
            if (
                dataset == "historical"
                or dataset not in provider.Settings.read().datasets
            ):
                raise HTTPException(403, "dataset_denied")
            sql(
                c,
                """INSERT INTO jobs(trace_id,revision,evaluator_id,next_attempt)
               SELECT trace_id,revision,:e,greatest(now(),next_attempt) FROM jobs
               WHERE trace_id=:t AND revision=:r AND evaluator_id=:base ON CONFLICT DO NOTHING""",
                e=request.evaluator_id,
                t=trace,
                r=request.revision,
                base=EID,
            )
        row = sql(
            c,
            "SELECT id,revision FROM jobs JOIN runs r USING(trace_id,revision) WHERE trace_id=:t AND evaluator_id=:e AND "
            + VISIBLE,
            t=trace,
            e=request.evaluator_id,
        ).first()
        if not row:
            raise HTTPException(404, "job_missing")
        if row.revision != request.revision:
            raise HTTPException(409, "stale_revision")
        return {"job_id": row.id}


@app.get("/api/jobs/{id}", dependencies=auth)
def job(id: int) -> dict:
    with engine.connect() as c:
        row = sql(
            c,
            "SELECT id,state,attempts,error,trace_id,revision FROM jobs r WHERE id=:id AND "
            + VISIBLE,
            id=id,
        ).first()
    if not row:
        raise HTTPException(404, "job_missing")
    return dict(
        row._mapping, result_link=f"/api/runs/{row.trace_id}?revision={row.revision}"
    )


@app.delete("/api/runs/{trace}", dependencies=auth)
def purge(trace: str, confirm: str, request: Request) -> dict:
    if confirm != trace or not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), b"Bearer " + secret
    ):
        raise HTTPException(403, "admin_confirmation_required")
    with engine.begin() as c:
        sql(c, "SELECT 1 FROM runs WHERE trace_id=:t FOR UPDATE", t=trace)
        if sql(c, "SELECT 1 FROM reviews WHERE trace_id=:t LIMIT 1", t=trace).first():
            raise HTTPException(409, "frozen_round")
        if not sql(c, "DELETE FROM runs WHERE trace_id=:t", t=trace).rowcount:
            raise HTTPException(404, "missing_trace")
    return {"receipt": uuid.uuid4().hex, "trace_id": trace}
