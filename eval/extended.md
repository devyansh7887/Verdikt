# Extended development experiments

## Frozen protocol and acceptance criteria

Run 165 public CPython package modules and 165 year boundaries through two deterministic revisions, giving 660 executions. Every family and both revisions belong exclusively to development. Select inputs by hash before computing outcomes. Keep the existing pilot, study and lock intact. Do not run imported source, capture file contents or judge with a provider.

1. Count direct module function declarations on package files, including async functions. Compare a line scan with AST refinement, independently checked by token indentation.
2. Convert a boundary date to an ISO week date. Compare calendar-year Monday numbering with Thursday-based refinement, independently checked by the standard library.
3. Freeze the exact inputs, environment, code revision, version pairings, three-action budget and trace identities. Sign only checks bound to matching snapshots. A repeat must export zero new traces.
4. Verify 330 runs per service and two drift windows per service. The final five arrivals in each group are pending the next scheduled window. Measure paired task success separately from any claim about human diagnosis.

## Reproduce locally

After `make up`, from the repository root, run the following twice to check resume behavior.

```sh
set -a
source .env
set +a
PYTHONPATH=backend:. .venv/bin/python -m sdk_examples.extended
```

The collector uses the loopback OTLP endpoint, a local PostgreSQL instance and the existing receipt key. It makes no model calls. The first invocation writes `.local/extended.json` and its canonical digest in `.local/extended.sha256` before any task runs. The digest covers the collector file hash, dataset, pinned input hashes, IDs and execution settings. It detects accidental changes. Keep the manifest, digest and execution fingerprints together. A changed Python installation, changed collector, missing fingerprint or mismatched snapshot blocks reuse. The two checkers run after retrieval and compare only the submitted value. Verdicts are signed against the span snapshot. Reports are available as `.local/extended-report.json` and `.local/extended-report.md` and in the local reports UI.

## Limits

These are real, deterministic tool executions on deliberately narrow tasks. The module scan includes methods, conditional definitions, and nested functions. The calendar baseline follows Monday week numbering with week zero. Each has an obvious weakness, so a large paired improvement demonstrates the comparison pipeline and the value of the specific algorithm change. It says little about agent behavior outside these tasks. Package files differ across Python installations and may share similar implementations even after removing exact duplicates.

For each service, compare the first 200 arrivals with the most recent 100 at arrivals 300 and 325. Those two windows overlap by 75 runs. Both contain interleaved revisions. PSI monitors the distribution of evaluator result bins, which can stay stable even when task accuracy differs. This run exercises the window mechanics. It provides no real-time production evidence, human labels, model quality estimate or basis for a release decision.

## Observed development results

Both the existing installation and a clean database produced the same counts. A second invocation on the original installation exported zero new traces. All 660 outcomes had signed receipts, and neither workflow made a provider request.

| Workflow | Baseline | Revised | Fixes | Regressions | PSI at 300 and 325 |
| --- | --- | --- | --- | --- | --- |
| Direct module function count | 32/165 | 165/165 | 133 | 0 | 0.0083 and 0.0091 |
| ISO week conversion | 64/165 | 165/165 | 101 | 0 | 0.0112 and 0.0112 |

The two deliberately narrow revisions fixed 234 failures across 330 pairs. Treat the pooled improvement as a diagnostic of this input mix only. In particular, 68 files came from encodings and 30 from idlelib. Calendar patterns also repeat. The 330 input families do not represent 330 different kinds of problem. The stable PSI readings describe interleaved local executions. They cannot rule out future production drift.
