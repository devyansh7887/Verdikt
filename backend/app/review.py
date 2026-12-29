"""Blind review. The only prediction read is the closed-round results endpoint."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import defaultdict
from pathlib import Path
from secrets import token_hex
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection

from .blind import excerpt, safe
from .db import EID, digest, engine, snapshot, sql
from .ingest import clean

RUBRIC = [
    "Label each action independently. Pass needs visible support. Fail requires a wrong action. Abstain with insufficient data when essentials are missing.",
    "Cite exact text from this action, its upstream observations or the task. Explain your decision in one sentence. Mark environment faults separately.",
    "Use tool misuse for invalid arguments or target, hallucination for a contradicted claim, retry exhaustion for an exhausted declared limit, goal drift for an incompatible objective. Leave category empty if none fits.",
    "After reveal, mark recovered errors and links to the checked output. Choose the earliest linked, unrecovered mistake. Parallel rivals are ambiguous. Unclear causality is unresolved. Missing context warrants insufficient data.",
    "A passed check means no failure. An inconclusive check means unknown. Preserve local mistakes in both cases.",
]
VERSION = "v1"
Row = dict[str, Any]
Text = Annotated[str, Field(min_length=1, max_length=256)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=False)


class Entry(Strict):
    trace_id: Text
    revision: int = Field(ge=1)
    family: Text
    repository: Text
    target_sha: Text
    environment: Text
    check_version: Text
    repeat: int = Field(ge=0)
    agent_revision: Text
    model_config_id: Text
    capture_profile: Text
    provenance: Literal["historical", "synthetic", "collected"]
    split: Literal["development", "calibration", "locked"]
    exclusion_reason: Text | None = None


class Manifest(Strict):
    round: int = Field(ge=1)
    selection: Text
    reviewers: int = Field(ge=1, le=100)
    entries: list[Entry] = Field(min_length=1)


class Citation(Strict):
    span_id: Text
    field: Literal["task", "input", "output", "status", "error_type", "name"]
    quote: str = Field(min_length=1, max_length=500)


class Label(Strict):
    span_id: Text
    status: Literal["pass", "fail", "insufficient_data"]
    category: (
        Literal["tool_misuse", "hallucination", "retry_exhaustion", "goal_drift"] | None
    ) = None
    reason: str = Field(default="", max_length=300)
    evidence: list[Citation] = Field(default_factory=list, max_length=4)
    recovery: bool = False
    relevance: Literal["linked", "unrelated", "unclear"] = "unclear"
    environment: bool = False


class Submission(Strict):
    trace_id: Text  # Opaque assignment ID, never an external trace
    revision: int
    round: int
    rubric_version: Text
    action: Literal["draft", "skip", "reveal", "submit"]
    step_labels: list[Label] = Field(default_factory=list, max_length=2000)
    note: str = Field(default="", max_length=1000)
    attribution_state: (
        Literal[
            "candidate",
            "ambiguous",
            "unresolved",
            "insufficient_data",
            "unknown",
            "no_failure",
        ]
        | None
    ) = None
    candidate_id: str | None = None


class Access(Strict):
    token: Text


def key(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def require(ok: Any, code: str, status: int = 422) -> None:
    if not ok:
        raise HTTPException(status, code)


def visible(c: Connection, t: str, r: int) -> Row:
    """Explicit whitelist. Model responses and test machinery are never displayed."""
    rows = snapshot(c, t, r)
    roots = [s for s in rows if not s.get("parent_id")]
    require(len(roots) == 1, "missing_unique_root")
    parents = {s.get("parent_id") for s in rows}
    steps = []
    for s in rows:
        if s["span_id"] in parents or not s.get("parent_id"):
            continue
        if any(
            re.match(
                r"(?i)^(?:checks?|hidden|benchmark|evaluator|judge)(?:[. _-]|$)",
                s.get(k, ""),
            )
            for k in ("name", "tool", "stage")
        ) or s.get("name") in (
            "guest",
            "checks.independent",
        ):
            continue
        step = {
            k: s[k]
            for k in ("span_id", "name", "status", "error_type", "depends_on")
            if k in s
        }
        if not safe(step["name"]):
            step["name"] = "Action"
        if not safe(step.get("error_type", "")):
            step.pop("error_type", None)
        if s.get("operation") == "execute_tool" and s.get("tool"):
            for k in ("input", "output"):
                if (val := excerpt(s, k)) is not None:
                    step[k] = val
        steps.append(step)
    require(steps, "no_reviewable_steps")
    task = roots[0].get("task") or ""
    return {
        "task": ""
        if not safe(task) or "task" in roots[0].get("truncated", [])
        else task,
        "root_id": roots[0]["span_id"],
        "steps": steps,
    }


def positions(entries: list[Entry], reviewers: int) -> list[dict[str, int]]:
    """Space repeated families across blocks and counterbalance paired revisions."""
    groups: dict[str, list[Entry]] = defaultdict(list)
    for item in entries:
        if not item.exclusion_reason:
            groups[item.family.strip().casefold()].append(item)
    schedules = []
    for reviewer in range(reviewers):
        blocks: dict[int, list[str]] = defaultdict(list)
        for index, family in enumerate(groups.values()):
            if len(family) == 2:
                family = sorted(family, key=lambda e: e.agent_revision)
                if (index + reviewer) % 2:
                    family.reverse()
            for block, entry in enumerate(family):
                blocks[block].append(entry.trace_id)
        order = [t for block in blocks.values() for t in block]
        schedules.append({t: i for i, t in enumerate(order)})
    return schedules


def freeze(
    c: Connection, manifest: Manifest, tokens: list[str], training: bool = False
) -> str:
    """Lock task family, source identity and trace across all future imports."""
    require(len(tokens) == len(set(tokens)) == manifest.reviewers, "reviewer_count")
    require(
        len({e.trace_id for e in manifest.entries}) == len(manifest.entries),
        "duplicate_trace",
    )
    doc = {
        **manifest.model_dump(),
        "rubric": RUBRIC,
        "rubric_version": VERSION,
        "training": training,
        "evaluator_id": EID,
    }
    fingerprint = digest(doc)
    rnd = manifest.round
    sql(c, "SELECT pg_advisory_xact_lock(290921)")
    require(
        not sql(c, "SELECT 1 FROM review_rounds WHERE round=:n", n=rnd).first(),
        "round_frozen",
        409,
    )
    sql(
        c,
        "INSERT INTO review_rounds(round,rubric_version,manifest_hash,manifest) VALUES(:n,:v,:h,:m)",
        n=rnd,
        v=VERSION,
        h=fingerprint,
        m=Jsonb(doc),
    )
    people = []
    for token in tokens:
        reviewer = token_hex(16)
        sql(
            c,
            "INSERT INTO reviewers VALUES (:i,:n,:h)",
            i=reviewer,
            n=rnd,
            h=key(token),
        )
        people.append(reviewer)
    included = 0
    schedules = positions(manifest.entries, len(people))
    for e in manifest.entries:
        row = sql(
            c,
            "SELECT revision,meta FROM runs WHERE trace_id=:t FOR UPDATE",
            t=e.trace_id,
        ).first()
        require(row and row.revision == e.revision, "stale_revision", 409)
        meta = row.meta
        dataset = meta.get("dataset_version") or ""
        source = (
            "historical"
            if dataset == "historical"
            else "synthetic"
            if dataset.startswith("synthetic")
            else "collected"
        )
        require(
            source == e.provenance and (not training or source == "synthetic"),
            "invalid_provenance",
        )
        require(source == "collected" or e.split == "development", "development_only")
        require(
            (not meta.get("target_sha") or meta["target_sha"] == e.target_sha)
            and (
                not meta.get("agent_version")
                or meta["agent_version"] == e.agent_revision
            ),
            "revision_mismatch",
        )
        require(e.family.strip(), "empty_family")
        groups = ["family:" + e.family.strip().casefold(), "trace:" + e.trace_id]
        if meta.get("task_id"):
            groups.append("task:" + meta["task_id"].casefold())
        for group in groups:
            sql(
                c,
                "INSERT INTO split_groups VALUES (:g,:s) ON CONFLICT DO NOTHING",
                g=group,
                s=e.split,
            )
            require(
                sql(
                    c, "SELECT split FROM split_groups WHERE family=:g", g=group
                ).scalar_one()
                == e.split,
                "split_leakage",
            )
        if e.exclusion_reason:
            continue
        visible(c, e.trace_id, e.revision)
        included += 1
        for who, schedule in zip(people, schedules, strict=True):
            sql(
                c,
                """INSERT INTO reviews(id,round,reviewer_id,rubric_version,trace_id,revision,training,position)
            VALUES(:id,:n,:who,:v,:t,:r,:training,:p)""",
                id=token_hex(16),
                n=rnd,
                who=who,
                v=VERSION,
                t=e.trace_id,
                r=e.revision,
                training=training,
                p=schedule[e.trace_id],
            )
    require(included, "empty_selection")
    return fingerprint


def guard(request: Request, response: Response) -> None:
    from .api import guard as check

    check(request)
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/reviews", dependencies=[Depends(guard)], tags=["Blind review"]
)


@router.post("/session")
def login(data: Access, response: Response) -> dict:
    token = token_hex(32)
    with engine.begin() as c:
        result = sql(
            c,
            """INSERT INTO review_sessions SELECT :i,reviewer_id,now()+interval '8 hours'
                     FROM reviewers WHERE token_hash=:h""",
            i=key(token),
            h=key(data.token),
        )
        require(result.rowcount, "invalid_invitation", 401)
    response.delete_cookie("review", path="/api")
    response.set_cookie(
        "blind", token, path="/api", httponly=True, samesite="strict", max_age=28800
    )
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    with engine.begin() as c:
        sql(
            c,
            "DELETE FROM review_sessions WHERE id=:i",
            i=key(request.cookies.get("blind", "")),
        )
    response.delete_cookie("blind", path="/api")
    return {"ok": True}


def identity(c: Connection, request: Request) -> Any:
    row = sql(
        c,
        """SELECT reviewer_id,round,closed_at,rubric_version,manifest FROM review_sessions
    JOIN reviewers USING(reviewer_id) JOIN review_rounds USING(round)
    WHERE id=:h AND expires>now() FOR UPDATE OF review_rounds""",
        h=key(request.cookies.get("blind", "")),
    ).first()
    require(row, "invitation_required", 401)
    return row


def current(c: Connection, who: str) -> Any:
    row = sql(
        c,
        "SELECT * FROM reviews WHERE reviewer_id=:w AND submitted_at IS NULL ORDER BY position LIMIT 1",
        w=who,
    ).first()
    if row:
        require(
            sql(
                c,
                "SELECT revision FROM runs WHERE trace_id=:t FOR UPDATE",
                t=row.trace_id,
            ).scalar()
            == row.revision,
            "stale_revision",
            409,
        )
    return row


def labels(c: Connection, i: str) -> list[Row]:
    return [
        dict(l)
        for l in sql(
            c,
            """SELECT span_id,status,category,reason,evidence,recovery,relevance,environment FROM step_labels
       WHERE review_id=:i ORDER BY span_id""",
            i=i,
        ).mappings()
    ]


def check(c: Connection, row: Any) -> Row:
    from .receipts import verify

    receipt = verify(c, row.trace_id, row.revision)
    if receipt:
        return {"outcome": receipt["status"], "check_source": "signed local harness"}
    o = sql(
        c,
        "SELECT status,source FROM outcomes WHERE trace_id=:t AND revision=:r",
        t=row.trace_id,
        r=row.revision,
    ).one()
    return {"outcome": o.status, "check_source": o.source}


@router.get("/next")
def next_review(request: Request) -> dict:
    with engine.begin() as c:
        person = identity(c, request)
        # A stale write is a conflict. On reload, exclude changed snapshots
        # for every remaining reviewer under the existing round lock.
        excluded = sql(
            c,
            """UPDATE reviews v SET state='skipped', submitted_at=now(),
            candidate_id=NULL, attribution_state=NULL, note='System exclusion: stale revision'
            FROM runs r WHERE r.trace_id=v.trace_id AND r.revision<>v.revision
            AND v.round=:rnd AND v.submitted_at IS NULL""",
            rnd=person.round,
        ).rowcount
        if excluded:
            close_if_ready(c, person.round)
            person = identity(c, request)
        row = current(c, person.reviewer_id)
        count = sql(
            c,
            "SELECT count(*),count(*) FILTER(WHERE submitted_at IS NULL) FROM reviews WHERE reviewer_id=:i",
            i=person.reviewer_id,
        ).one()
        assignment = None
        if row:
            sql(
                c,
                "UPDATE reviews SET started_at=coalesce(started_at,now()) WHERE id=:i",
                i=row.id,
            )
            assignment = {
                **visible(c, row.trace_id, row.revision),
                "trace_id": row.id,
                "revision": row.revision,
                "state": row.state,
                "note": row.note,
                "step_labels": [
                    {
                        **l,
                        "evidence": [
                            {k: v for k, v in p.items() if k in Citation.model_fields}
                            for p in l["evidence"]
                        ],
                    }
                    for l in labels(c, row.id)
                ],
            }
            if row.state == "revealed":
                assignment.update(
                    **check(c, row),
                    attribution_state=row.attribution_state,
                    candidate_id=row.candidate_id,
                )
        return {
            "round": person.round,
            "rubric_version": person.rubric_version,
            "rubric": person.manifest["rubric"],
            "training": person.manifest["training"],
            "excluded_stale": excluded,
            "remaining": count[1],
            "total": count[0],
            "closed": bool(person.closed_at),
            "assignment": assignment,
        }


def validate(form: Submission, view: Row) -> list[Row]:
    steps = {s["span_id"]: s for s in view["steps"]}
    ids = {l.span_id for l in form.step_labels}
    require(len(ids) == len(form.step_labels) and ids <= steps.keys(), "invalid_step")
    full = form.action in ("reveal", "submit")
    if full:
        require(ids == steps.keys(), "missing_steps")
    checked = []
    for label in sorted(form.step_labels, key=lambda l: l.span_id):
        if full:
            require(label.reason.strip(), "missing_reason")
            require(
                label.status == "insufficient_data" or label.evidence, "missing_quote"
            )
            require(label.status == "fail" or not label.category, "invalid_category")
        reachable = set()
        pending = [label.span_id]
        while pending:
            i = pending.pop()
            if i in steps and i not in reachable:
                reachable.add(i)
                pending.extend(steps[i]["depends_on"])
        data = label.model_dump()
        data["reason"] = clean(label.reason)
        for pointer in data["evidence"]:
            span, field, quote = pointer["span_id"], pointer["field"], pointer["quote"]
            if span == view["root_id"] and field == "task":
                source = view["task"]
            else:
                require(span in reachable, "invalid_evidence_span")
                source = steps[span].get(field) or ""
            offset = source.find(quote)
            require(quote.strip() and offset >= 0, "invalid_quote")
            pointer.update(start=offset, end=offset + len(quote))
        checked.append(data)
    return checked


def close_if_ready(c: Connection, rnd: int) -> None:
    if sql(
        c,
        "SELECT 1 FROM reviews WHERE round=:n AND submitted_at IS NULL LIMIT 1",
        n=rnd,
    ).first():
        return
    by_trace = defaultdict(list)
    records = []
    for row in sql(
        c,
        """SELECT id,reviewer_id,trace_id,revision,state,candidate_id,attribution_state,note,
        extract(epoch FROM submitted_at-started_at)::float8 AS seconds
        FROM reviews WHERE round=:n ORDER BY trace_id,reviewer_id""",
        n=rnd,
    ):
        record = {**row._mapping, "step_labels": labels(c, row.id)}
        records.append(record)
        if row.state == "submitted":
            by_trace[(row.trace_id, row.revision)].append(record)
    conflicts = []
    for (trace, rev), group in by_trace.items():
        fields = []
        for k in ("candidate_id", "attribution_state"):
            if len({r[k] for r in group}) > 1:
                fields.append(k)
        for steps in zip(*(r["step_labels"] for r in group), strict=True):
            for k in ("status", "category", "environment", "recovery", "relevance"):
                if len({s[k] for s in steps}) > 1:
                    fields.append(steps[0]["span_id"] + "." + k)
        if fields:
            sql(
                c,
                "INSERT INTO disagreements VALUES (:n,:t,:r,:f)",
                n=rnd,
                t=trace,
                r=rev,
                f=Jsonb(fields),
            )
            conflicts.append({"trace_id": trace, "revision": rev, "fields": fields})
    selected = sql(
        c, "SELECT manifest,manifest_hash FROM review_rounds WHERE round=:n", n=rnd
    ).one()
    data = {**selected._mapping, "reviews": records, "disagreements": conflicts}
    sql(c, "UPDATE reviews SET closed_at=now() WHERE round=:n", n=rnd)
    sql(
        c,
        "UPDATE review_rounds SET closed_at=now(),export=:d,export_hash=:h WHERE round=:n",
        d=Jsonb(data),
        h=digest(data),
        n=rnd,
    )


@router.post("")
def record(request: Request, form: Submission) -> dict:
    with engine.begin() as c:
        person = identity(c, request)
        row = current(c, person.reviewer_id)
        require(
            row and row.id == form.trace_id and row.started_at,
            "assignment_unavailable",
            409,
        )
        require(
            (row.round, row.rubric_version, row.revision)
            == (form.round, form.rubric_version, form.revision),
            "stale_assignment",
            409,
        )
        revealed = row.state == "revealed"
        final = form.action in ("submit", "skip")
        if final:
            require(form.note.strip(), "note_required")
        require(form.action != "reveal" or not revealed, "already_revealed", 409)
        require(form.action != "submit" or revealed, "reveal_required", 409)
        fields = {"a": form.attribution_state, "k": form.candidate_id}
        if form.action == "skip":
            state = "skipped"
            fields = {"a": None, "k": None}
        else:
            require(
                revealed or (not form.candidate_id and not form.attribution_state),
                "premature_attribution",
            )
            values = validate(form, visible(c, row.trace_id, row.revision))
            if revealed:
                old = labels(c, row.id)
                require(
                    len(old) == len(values)
                    and all(
                        all(
                            a[k] == b[k]
                            for k in (
                                "span_id",
                                "status",
                                "category",
                                "reason",
                                "evidence",
                                "environment",
                            )
                        )
                        for a, b in zip(old, values, strict=True)
                    ),
                    "local_labels_frozen",
                    409,
                )
            if form.candidate_id is not None:
                require(
                    any(v["span_id"] == form.candidate_id for v in values),
                    "invalid_candidate",
                )
            if final:
                outcome = check(c, row)["outcome"]
                allowed = {
                    "pass": ["no_failure"],
                    "unknown": ["unknown"],
                    "fail": [
                        "candidate",
                        "ambiguous",
                        "unresolved",
                        "insufficient_data",
                    ],
                }
                require(
                    form.attribution_state in allowed[outcome], "invalid_attribution"
                )
                if form.attribution_state == "candidate":
                    require(
                        any(
                            v["span_id"] == form.candidate_id
                            and v["status"] == "fail"
                            and not v["recovery"]
                            and v["relevance"] == "linked"
                            and not v["environment"]
                            for v in values
                        ),
                        "invalid_candidate",
                    )
                else:
                    require(form.candidate_id is None, "unexpected_candidate")
            state = (
                "submitted"
                if final
                else "revealed"
                if revealed or form.action == "reveal"
                else "draft"
            )
            sql(c, "DELETE FROM step_labels WHERE review_id=:i", i=row.id)
            for label in values:
                label["evidence"] = Jsonb(label["evidence"])
                sql(
                    c,
                    """INSERT INTO step_labels VALUES (:i,:t,:span_id,:status,:category,:reason,:evidence,:recovery,:relevance,:environment)""",
                    i=row.id,
                    t=row.trace_id,
                    **label,
                )
        sql(
            c,
            """UPDATE reviews SET state=:s,attribution_state=:a,candidate_id=:k,note=:note,
                submitted_at=CASE WHEN :final THEN now() END WHERE id=:i""",
            s=state,
            final=final,
            note=clean(form.note),
            i=row.id,
            **fields,
        )
        if final:
            close_if_ready(c, row.round)
    return {"ok": True}


@router.get("/results")
def results(request: Request) -> dict:
    with engine.begin() as c:
        person = identity(c, request)
        require(person.closed_at, "round_open", 409)
        items = sql(
            c,
            """SELECT v.id AS trace_id,v.attribution_state AS own_attribution_state,v.candidate_id AS own_candidate_id,
            x.attribution_state,x.candidate_id,d.fields IS NOT NULL AS disagreement FROM reviews v
            LEFT JOIN disagreements d USING(round,trace_id,revision)
            LEFT JOIN run_results x ON x.trace_id=v.trace_id AND x.revision=v.revision AND x.evaluator_id=:e
            WHERE v.reviewer_id=:w ORDER BY v.position""",
            w=person.reviewer_id,
            e=person.manifest["evaluator_id"],
        )
        return {"items": [dict(row) for row in items.mappings()]}


def training_manifest(c: Connection, single: bool) -> Manifest:
    entries = []
    for i in range(1, 2 if single else 7):
        trace = f"{i:032x}"
        row = sql(
            c, "SELECT revision,meta FROM runs WHERE trace_id=:t", t=trace
        ).first()
        require(
            row
            and row.meta["task_id"] == f"synthetic-{i}"
            and row.meta["dataset_version"] == "synthetic-v1",
            "run_make_smoke_first",
        )
        entries.append(
            Entry(
                trace_id=trace,
                revision=row.revision,
                family="edit-only",
                repository="fixture",
                target_sha="na",
                environment="local",
                check_version="fixture-check",
                repeat=i,
                agent_revision=row.meta["agent_version"],
                model_config_id="none",
                capture_profile="synthetic",
                provenance="synthetic",
                split="development",
            )
        )
    return Manifest(
        round=1, selection="Synthetic practice only", reviewers=2, entries=entries
    )


def output(path: Path, content: str) -> None:
    with os.fdopen(
        os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
    ) as handle:
        handle.write(content + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("training").add_argument("--single", action="store_true")
    sub.add_parser("import").add_argument("manifest", type=Path)
    export = sub.add_parser("export")
    export.add_argument("round", type=int)
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    with engine.begin() as c:
        if args.command == "export":
            row = sql(
                c,
                "SELECT export,export_hash FROM review_rounds WHERE round=:n",
                n=args.round,
            ).first()
            require(
                row and row.export and digest(row.export) == row.export_hash,
                "unavailable_export",
            )
            output(
                args.output,
                json.dumps(
                    {"sha256": row.export_hash, "data": row.export}, sort_keys=True
                ),
            )
            print("Immutable export", row.export_hash)
            return
        training = args.command == "training"
        manifest = (
            training_manifest(c, args.single)
            if training
            else Manifest.model_validate_json(args.manifest.read_bytes())
        )
        folder = Path(".local")
        folder.mkdir(exist_ok=True, mode=0o700)
        prefix = "review-" if training else f"round-{manifest.round}-review-"
        paths = [folder / f"{prefix}{i + 1}.txt" for i in range(manifest.reviewers)]
        if (
            training
            and all(p.exists() for p in paths)
            and sql(c, "SELECT 1 FROM review_rounds WHERE round=1").first()
        ):
            print("Practice round already frozen")
            return
        tokens = [token_hex(32) for _ in paths]
        fingerprint = freeze(c, manifest, tokens, training)
        for p, token in zip(paths, tokens, strict=True):
            output(p, token)
        print(
            "Frozen round",
            manifest.round,
            fingerprint,
            "invitations",
            *(str(p) for p in paths),
        )


if __name__ == "__main__":
    try:
        main()
    except HTTPException as exc:
        raise SystemExit(exc.detail) from None
