"""Local-only diagnostic comparison on one OTLP trace. Never echo span content."""

import argparse
import json
import sys
from graphlib import TopologicalSorter
from pathlib import Path

from google.protobuf.json_format import ParseError
from google.protobuf.message import DecodeError

from .contracts import assess
from .ingest import JSON, LIMIT, PROTO, decode
from .rules import Span, _graph
from .transfer import predict, visible


def checked(spans: list[Span]) -> dict[str, str | None]:
    view = visible(spans)
    nodes = {s["span_id"]: s for s in view}
    if (
        len({s["trace_id"] for s in spans}) != 1
        or len(nodes) != len(view)
        or len({s["span_id"] for s in spans}) != len(spans)
        or sum(not s.get("parent_id") for s in view) != 1
    ):
        raise ValueError("Expected one trace with a unique root")
    parents = {
        k: {s["parent_id"]} if s.get("parent_id") else set() for k, s in nodes.items()
    }
    for graph in (parents, _graph(nodes)):
        if any(not edges <= nodes.keys() for edges in graph.values()):
            raise ValueError("Missing reference")
        TopologicalSorter(graph).prepare()
    return predict(spans)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="verdikt diagnose", description=__doc__)
    parser.add_argument("path", type=Path, help="One local OTLP JSON file")
    parser.add_argument(
        "--protobuf", action="store_true", help="Read binary OTLP instead of JSON"
    )
    parser.add_argument(
        "--synthetic",
        action="store_true",
        help="Include arguments and results for safe synthetic examples",
    )
    args = parser.parse_args(argv)
    try:
        with args.path.open("rb") as stream:
            data = stream.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError("Oversize trace")
        spans, rejected = decode(
            data, PROTO if args.protobuf else JSON, capture=args.synthetic
        )
        if rejected:
            raise ValueError("Incomplete trace")
        candidates = checked(spans)
    except (
        OSError,
        TypeError,
        ValueError,
        KeyError,
        AttributeError,
        RecursionError,
        DecodeError,
        ParseError,
    ):
        print(
            "Cannot read a single complete OTLP trace (4 MiB maximum).", file=sys.stderr
        )
        return 2
    print(
        json.dumps(
            {
                "experimental": True,
                "capture": "synthetic" if args.synthetic else "metadata",
                "candidate_span_ids": candidates,
                "contract_check": assess(spans),
                "warning": "Hypotheses only. A transformed field can be legitimate. Null means abstention.",
            },
            indent=2,
        )
    )
    return 0
