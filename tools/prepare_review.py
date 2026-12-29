"""Prepare a private assignment proposal without creating any sessions or labels."""

import argparse
from pathlib import Path

from app.reports import load_manifest, read_doc
from app.review import Entry, Manifest

parser = argparse.ArgumentParser()
parser.add_argument("--round", type=int, required=True)
args = parser.parse_args()
path = Path(".local/study.json")
doc = read_doc(path)
load_manifest(str(path))
entries = [
    Entry.model_validate({k: v for k, v in row.items() if k in Entry.model_fields})
    for row in doc["rows"]
    if row["split"] == "locked"
]
if len(entries) != 40 or len({e.family for e in entries}) != 20:
    raise ValueError("Expected 20 locked study families and 40 runs")
proposal = Manifest(
    round=args.round,
    reviewers=2,
    entries=entries,
    selection="All 20 locked families from the frozen CPython study, both versions, two independent reviewers.",
)
out = Path(f".local/study-review-{args.round}.json")
with out.open("x") as file:
    out.chmod(0o600)
    file.write(proposal.model_dump_json(indent=2))
print(out, len(entries), "assignments per reviewer, no invitations created")
