# Verdikt local release candidate · 29 December 2026

**Decision** — ready for local offline evaluation. The paired test answers whether a change improved these lookup tasks. It cannot establish whether a judge finds the first consequential mistake or whether a developer diagnoses it faster.

## Reproduce the decision

Follow the [native setup and test commands](README.md). The experiment source is commit 5e87c50, sdk_examples/collect.py SHA-256 `d4dbf9e6e3fc3cbfe94354a1a7e69070c1e6dae2ff1b9e1366c4edf16040e22a`. Keep .local/*.json, the corresponding digest files and RECEIPT_KEY private. The collector checks a frozen manifest before resuming. Fresh installations generate their own IDs and keys.

The comparison unit is a task family with both versions, equal budget of three actions, the same CPython 3.12.12 source and the same check. A deterministic ordering selected 36 modules and 36 HTML5 alias groups. Six of each went to the pilot. The remaining 60 families were split 30 development, 10 calibration and 20 locked. Both versions stay together. The table pools splits for task success only.

| Cohort | First match v1 | Exact lookup v2 | Fixes / regressions | Paired change and 95% family bootstrap interval |
| --- | --- | --- | --- | --- |
| Pilot, 12 pairs | 8/12 | 12/12 | 4 / 0 | +33.3 percentage points [8.3, 58.3] |
| Study, 60 pairs | 29/60 | 60/60 | 31 / 0 | +51.7 percentage points [40, 65] |

All 144 outcomes had revision-bound local checks. Zero unknown, excluded or unmatched pairs. Both workflows are deterministic. One searches Python source for a declaration, checked independently with the AST. The other resolves a named HTML entity, checked with html.unescape. A lexical mention can precede a definition and case folding can lose information. These tasks deliberately exercise exact matching. Shared templates and a single runtime limit generalization. The interval resamples observed families and cannot correct selection bias.

**Attribution evidence is sparse.** The study has 31 failed checks, zero reviewed runs and zero unique human targets. Successful tool execution can still return a wrong answer. First-error, last-error and the current rules made no candidate predictions on these tasks. No natural retry recovery was measured. No judge or hybrid evaluation was run. Localisation accuracy, inter-reviewer agreement and model latency remain unavailable. The study's mean local evaluator time was about 0.042 ms per run. Provider attempts and spend were zero. Drift history is insufficient. The archive is separate development evidence with 50 runs, 502 spans and 49 runtime events. One pass, five failures lacking enough evidence and 44 unknowns cannot supply a fresh agent benchmark.

Next, use the private review proposal in README. Record reviewer time, disagreement before reconciliation and adjudication separately. A timing study needs consenting developers, counterbalanced conditions, matched tasks and accuracy alongside time. No outreach, publication, external runner or live judge test has occurred.

## Evidence walkthrough

1. Open the standalone replay at http://127.0.0.1:5175/. In Wrong target, inspect the read timeout and successful retry. The task permits a.py and the edit targets b.py. Follow the linked submit step. The mismatch supports a candidate, without proving causation.
2. Focus the selector and press M for Missing content. The check failed but the edit arguments are absent. Trace completeness describes parent structure. It does not guarantee sufficient semantic evidence. Abstaining preserves that distinction.
3. Select Parallel failures. Timestamps cannot distinguish two independent branches. Switch to Recovered error and observe that a local error survived in a passing run. On mobile use Steps and Evidence to follow the same links.

## Performance and operations

Measured on Apple M5, macOS 27.0.1, Python 3.12.12 and PostgreSQL 17.12. One loopback client sent 100 consecutive OTLP/HTTP JSON batches of 50 synthetic spans over keepalive to a real API and one worker. Client acknowledgment latency was 3.568 ms median and 4.145 ms p95. All 5,000 spans persisted. All 100 jobs were pending at the final acknowledgment and cleared in 10.368 seconds including the ten-second quiet period. Zero dropped spans, retries or provider failures across zero calls. This run measures a local serial workload only. The benchmark deleted one disposable trace, checked dependent rows were gone and confirmed 99 neighboring runs remained. Test schemas persist locally.

- `make operations` prints aggregate health without identifiers. Queue age measures time past the scheduled attempt. Mask counts are spans containing the redaction marker, a proxy that misses dropped fields. Unresolved results count unknown, ambiguous and insufficient-data records across revisions.
- For a worker restart follow README. Inspect failed jobs and leases before retrying. On provider failure retain unavailable status and the rule result. On budget exhaustion stop paid scheduling, reconcile the UTC ledger and preserve uncertain reservations. Never increase a cap or enable a provider automatically.
- For cold backup run `make down`, then `make restore-check`, then `make up demo`. The check copies .local/pg twice into a private directory and boots only the second copy on loopback port 55439. It checks the data directory, schema, counts and orphan spans, then shuts down the copy. The verified backup contained 203 runs, 1,113 spans, 144 receipts, six reports and 12 training assignments. Keep the matching environment keys and frozen manifests securely with the backup. For recovery, restore into an empty compatible installation with PostgreSQL stopped, copy the backup to .local/pg with owner-only permissions, restore keys and manifests, run `make up operations` and verify counts and signatures with `make evaluate-offline`. Preserve the original cluster until verified.
- Retention is manual. Inventory traces by last_received, check for review freezes and obtain approval for the exact IDs before purging. Use a direct authenticated DELETE to /api/runs/{trace}?confirm={trace} with the reviewer cookie, reviewer bearer and X-Verdikt header set to 1. Require the deletion receipt and a subsequent 404. A 409 protects a frozen review. Treat runtime events, local exports, backups and logs as separate retention scopes. No scheduled deletion runs.

## Engineering interview guide

**Why acknowledge before evaluation?** The transaction durably records sanitized spans, a revision and a job. Expensive evaluation runs out of band. A lease and revision check prevents stale publication after late evidence.

**What makes an outcome trustworthy?** A local key authenticates the check against an exact snapshot. Anyone controlling that key could sign an incorrect check. Historical archive reports have weaker provenance and stay separate. A successful check says nothing about whether the diagnosis was correct.

**Why group by family?** Two versions of one task share difficulty. Splitting by run would leak related tasks and treating them as independent would distort uncertainty. The gate pairs first, blocks incomplete comparisons and tests must-pass failures separately from the net change.

**Why separate the replay?** The static build reads six allowlisted fixtures, bundles local fonts and denies network connections via CSP. Browsers can inspect every bundled byte. No private data belongs in that bundle. The live explorer remains restricted to a trusted local machine.
