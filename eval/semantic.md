# Lookup consistency evaluator

## Acceptance criteria

- Leave the original rule evaluator unchanged. Use a distinct version and method name.
- Attribute a selection only when the task, observation and actual choice establish a contradiction and an explicit dependency carries the same choice to submission.
- Reject incomplete, ambiguous, contradictory, redacted and truncated evidence. Recover a bad choice when the submitter corrects it. Require verbatim snapshot offsets.
- Do not use version strings, policy names, test outcomes, source files, answer keys, human labels or external calls to classify steps.
- Benchmark only the frozen development subset. Compare the same traces with first error, last error and the original rules. Record timing, cost, prediction yield among failed checks and candidate rate on passes. Never call this human localisation accuracy.

## Method

The independent detector `lookup-consistency-v1` recognizes only the collector’s two task formats. A Python symbol task must have exactly one recorded declaration. A named HTML entity task must have exactly one observed option matching the exact spelling. A selection can fail this check only when the observed query matches the task, the same options reached the selector, and the selector returned an observed but conflicting value. Two aliases returning the same value do not conflict.

The selector finding cites literal offsets in the instruction, the upstream option and the choice. A separate check links the selected value to a dependent submission with matching input and output. A corrected submission marks the earlier finding recovered. An unverifiable link leaves the local finding without a run-level prediction. No hidden reference files or execution status labels decide the semantic match. The detector assumes a faithful observation and cannot diagnose an incorrect catalogue, an incorrect declaration marker or missing truth in search results. A proposed span is a diagnostic hypothesis.

## Reproduce

From the repository root, after `make up`, `make collect-local` and `make evaluate-offline`:

```sh
set -a
source .env
set +a
export PYTHONPATH=backend:.
.venv/bin/pytest --noconftest -q backend/tests/test_semantic.py
.venv/bin/python tools/semantic_eval.py
```

The benchmark checks the frozen manifest, reads only development snapshots and joins signed outcomes after prediction in a PostgreSQL read-only transaction. It prints aggregates and hashes. Do not use locked cases to tune the method.

## Development results

Frozen detector SHA-256 `ff9f75439335fba443957b24f00df248f39982aac71feab40f051b4775758c3e`. On the recorded Apple M5 development run, 60 traces across 30 paired families included 13 failures and 47 passes. No selection lacked a finding.

| Method | Candidates on failed checks | Candidates on passed checks |
| --- | --- | --- |
| First error | 0/13 | 0/47 |
| Last error | 0/13 | 0/47 |
| Original rules | 0/13 | 0/47 |
| Lookup consistency | 13/13 | 0/47 |

Median detector time was 0.0853 ms and p95 was 0.1472 ms across 60 individual predictions excluding database access. No model calls or provider charges occurred. Timing will vary by system. The 25 authored tests also exercised abstention, correction, hidden metadata and invalid observations. These are in-domain development measurements. Candidate yield does not establish the earliest human-confirmed mistake or transfer to coding agents.
