"""Keep paired evidence local and expose only integer counts to CI."""

import json
import re
from pathlib import Path

gate = json.loads(Path(".local/gate.json").read_text())
fields = (
    "exit_code",
    "known",
    "unknown",
    "unmatched",
    "fixes",
    "regressions",
    "must_pass_failures",
)
summary = ["## Deterministic pilot gate", ""]
for key in fields:
    value = gate.get(key)
    if type(value) is int:
        summary.append(f"- {key.replace('_', ' ')} — {value}")
print("\n".join(summary))
summary.extend(["", "### Local evidence", ""])
for number, pair in enumerate(gate.get("pairs", []), 1):
    links = []
    for side in ("base", "candidate"):
        trace = pair.get(side + "_trace", "")
        revision = pair.get(side + "_revision")
        if (
            isinstance(trace, str)
            and re.fullmatch("[a-f0-9]{32}", trace)
            and type(revision) is int
        ):
            links.append(
                f"[{side}](http://127.0.0.1:5173/#run/{trace}?revision={revision})"
            )
    summary.append(f"{number}. " + " · ".join(links))
Path(".local/gate-evidence.md").write_text("\n".join(summary) + "\n")
