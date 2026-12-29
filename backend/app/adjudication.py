"""Private post-closure human decisions, kept separate from blind submissions."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Literal

from fastapi import HTTPException
from psycopg.types.json import Jsonb
from pydantic import Field, ValidationError
from sqlalchemy import Connection
from sqlalchemy.exc import IntegrityError

from . import db, metrics, reports, review
from .db import digest, sql
from .ingest import clean

Kind = Literal["resolve", "support"]
Row = dict[str, Any]


class Answer(review.Strict):
    reason: str = Field(min_length=1, max_length=500)
    pick: int | None = Field(default=None, ge=1)
    supported: bool | None = None
    replacement: dict | None = None


class Item(review.Strict):
    evidence: dict
    answer: Answer | None = None


class Packet(review.Strict):
    manifest: review.Text
    round: int = Field(ge=1)
    kind: Kind
    assessor: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{2,24}$")
    independent: Literal[True]
    items: list[Item] = Field(min_length=1)


def prepare(c: Connection, manifest: str, rnd: int, kind: Kind) -> Row:
    frozen = sql(
        c,
        """SELECT doc, fingerprint, export_hash, export, rubric_version
        FROM cohorts CROSS JOIN review_rounds
        WHERE name=:name AND round=:n AND closed_at IS NOT NULL""",
        name=manifest,
        n=rnd,
    ).first()
    if (
        not frozen
        or frozen.rubric_version != review.VERSION
        or digest(frozen.doc) != frozen.fingerprint
        or digest(frozen.export) != frozen.export_hash
    ):
        raise ValueError("Unavailable round")
    items: list[Row] = []
    for row in reports.enrich(c, frozen.doc):
        votes = row["labels"]
        if row.get("exclusion_reason") or len(votes) < 2 or votes[0]["round"] != rnd:
            continue
        t, r = row["trace_id"], row["revision"]
        context = {
            "trace_id": t,
            "revision": r,
            "export_hash": frozen.export_hash,
            "manifest_hash": frozen.fingerprint,
            "outcome": row["outcome"],
            "trace": review.visible(c, t, r),
        }
        if row["disagreement"] and not row["resolution"]:
            if kind == "support":
                raise ValueError("Resolve outstanding disagreements first")
            choices = []
            for v in votes:
                original = next(
                    sub for sub in frozen.export["reviews"] if sub["id"] == v["id"]
                )
                choices.append(
                    {
                        k: original[k]
                        for k in (
                            "attribution_state",
                            "candidate_id",
                            "step_labels",
                            "note",
                        )
                    }
                )
            items.append(
                {
                    "evidence": {**context, "item": "resolution", "choices": choices},
                    "answer": None,
                }
            )
        elif kind == "support":
            proposals, _ = metrics.scored_predictions(row)
            for method, (_, findings) in proposals.items():
                for sid, finding in sorted(findings.items()):
                    if (
                        not finding.get("reason")
                        or finding.get("error_code")
                        or finding.get("status") not in metrics.BINARY
                    ):
                        continue
                    key = metrics.explanation_key(row, method, sid, finding)
                    if key not in row["support"]:
                        items.append(
                            {
                                "evidence": {
                                    **context,
                                    "item": key,
                                    "method": method,
                                    "span_id": sid,
                                    "finding": finding,
                                },
                                "answer": None,
                            }
                        )
    return {
        "manifest": manifest,
        "round": rnd,
        "kind": kind,
        "assessor": None,
        "independent": False,
        "items": items,
    }


def resolution(packet: Packet, evidence: Row, answer: Answer) -> Row:
    if answer.supported is not None or (answer.replacement is None) == (
        answer.pick is None
    ):
        raise ValueError("Choose a review or supply a replacement")
    if answer.pick is not None:
        choices = evidence["choices"]
        if answer.pick > len(choices):
            raise ValueError("Choice outside the original submissions")
        selected = choices[answer.pick - 1]
        return {
            k: selected[k] for k in ("attribution_state", "candidate_id", "step_labels")
        }
    if not answer.replacement or set(answer.replacement) != {
        "attribution_state",
        "candidate_id",
        "step_labels",
    }:
        raise ValueError("Invalid replacement fields")
    submission = review.Submission.model_validate(
        {
            "action": "submit",
            "round": packet.round,
            "trace_id": evidence["trace_id"],
            "revision": evidence["revision"],
            "rubric_version": review.VERSION,
            **answer.replacement,
        }
    )
    labels = review.validate(submission, evidence["trace"])
    allowed = {
        "pass": {"no_failure"},
        "fail": {"candidate", "ambiguous", "unresolved", "insufficient_data"},
        "unknown": {"unknown"},
    }
    if submission.attribution_state not in allowed[evidence["outcome"]]:
        raise ValueError("Incompatible outcome")
    if submission.attribution_state == "candidate":
        if not any(
            l["span_id"] == submission.candidate_id
            and l["status"] == "fail"
            and l["relevance"] == "linked"
            and not l["recovery"]
            and not l["environment"]
            for l in labels
        ):
            raise ValueError("Invalid target")
    elif submission.candidate_id is not None:
        raise ValueError("Unexpected target")
    return {
        "attribution_state": submission.attribution_state,
        "candidate_id": submission.candidate_id,
        "step_labels": labels,
    }


def submit(c: Connection, raw: Row) -> int:
    """Validate the entire packet before writing any decisions."""
    packet = Packet.model_validate(raw)
    if raw.get("independent") is not True:
        raise ValueError("Independence must be attested explicitly")
    sql(c, "SELECT 1 FROM review_rounds WHERE round=:n FOR UPDATE", n=packet.round)
    current = prepare(c, packet.manifest, packet.round, packet.kind)
    expected = [i["evidence"] for i in current["items"]]
    if digest({"items": expected}) != digest(
        {"items": [i.evidence for i in packet.items]}
    ):
        raise ValueError("Changed or stale packet")
    assessor = digest({"round": packet.round, "alias": packet.assessor.casefold()})
    records = []
    for i in packet.items:
        answer = i.answer
        if answer is None:
            continue
        if not answer.reason.strip():
            raise ValueError("Missing explanation")
        if packet.kind == "resolve":
            decision = resolution(packet, i.evidence, answer)
        elif (
            answer.pick is not None
            or answer.replacement is not None
            or answer.supported is None
        ):
            raise ValueError("Support requires an explicit binary vote")
        else:
            if answer.supported and any(
                not metrics._valid(
                    p,
                    metrics._by_span(
                        db.snapshot(c, i.evidence["trace_id"], i.evidence["revision"])
                    ),
                )
                for p in i.evidence["finding"].get("evidence", [])
            ):
                raise ValueError("Invalid evidence pointer")
            decision = {"supported": answer.supported}
        records.append((i.evidence, decision, clean(answer.reason)))
    if not records:
        raise ValueError("No human decisions")
    for evidence, decision, note in records:
        sql(
            c,
            """INSERT INTO post_reviews (round, trace_id, revision, kind, item,
            packet_hash, assessor_hash, decision, note)
            VALUES (:n,:t,:r,:k,:i,:h,:a,:d,:note)""",
            n=packet.round,
            t=evidence["trace_id"],
            r=evidence["revision"],
            k=packet.kind,
            i=evidence["item"],
            h=digest(evidence),
            a=assessor,
            d=Jsonb(decision),
            note=note,
        )
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    start = sub.add_parser("prepare")
    start.add_argument("manifest")
    start.add_argument("round", type=int)
    start.add_argument("kind", choices=("resolve", "support"))
    start.add_argument("path", type=Path)
    sub.add_parser("submit").add_argument("path", type=Path)
    args = parser.parse_args()
    if not args.path.resolve().is_relative_to(Path(".local").resolve()):
        parser.error("Keep review packets under .local")
    try:
        with db.engine.begin() as c:
            if args.command == "prepare":
                doc = prepare(c, args.manifest, args.round, args.kind)
                if doc["items"]:
                    review.output(args.path, json.dumps(doc, indent=2, sort_keys=True))
                print(len(doc["items"]), "pending decisions")
            else:
                count = submit(c, json.loads(args.path.read_bytes()))
                print(count, "decisions recorded")
    except (ValidationError, HTTPException, ValueError, IntegrityError, OSError):
        parser.error(
            "Check the closed round, packet, choices, reasons and private file permissions. Use a fresh packet after each submission."
        )


if __name__ == "__main__":
    main()
