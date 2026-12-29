# Phase 1 • local development
Developer goal — distinguish observed failure from earliest supported decision. Baseline is the first errored span. It points to a recovered read in wrong-target.
Acceptance before build
- M1 — genuine PostgreSQL migration, atomic sanitized OTLP merge, real SDK, replay, mixed rejection and late parent tests. Match pinned inventory and keep runtime separate.
- M2 — exclusive claims, expiry and stale publish tests, six exact fixture expectations and counterexamples, inspect evidence on desktop and mobile. No paid calls.
Inventory checker passed at b91ab7d8. Native tooling needed because Docker is absent.

## M1 • ingestion checkpoint
Native PostgreSQL 17.12 at 127.0.0.1:55432, Python 3.12.12, Node 22.16.0. Private .env and .local. Run make up, make migrate, make smoke and make archive. Core and v2 queue schema migrate in order. Native smoke used the independent worker from the M2 working tree.
- python3 -IB tools/check_groundwork.py → 256 + 246 generation spans, 50 solver runs, 25 pairs and 49 separate runtime events. Matches pinned hashes. Reimport returned 502 duplicates.
- make migrate → v2 (head). GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork make test-ingest → 26 passed, 1 Starlette test client deprecation warning. Exit 0.
- SDK HTTP protobuf → 2 spans at revision 2. Replayed each JSON fixture twice without revision changes.
- Independent review caught private analysis leakage, invalid kinds/envelope arrays, missing timestamps and over-redacted Git versions. Fixed and covered. Revision test originally expected old job to stay pending. Corrected it to require superseded and exact unchanged historical data.
- Local trusted single-user setup. Compose supplied but unavailable for execution. Next checkpoint verifies attribution, worker and browser.

## M2 • investigation checkpoint
M1 0a7d739. Worker polls SKIP LOCKED with 60s leases and 20s renewal. Judgment disabled, transparent rules only. Use make test-worker (9 passed), make test-rules (23 passed), make check (Ruff clean, mypy 16 files, strict Vite build) and WITH_ARCHIVE=1 make e2e (6 passed in Chrome at desktop and 390px). All exited 0. Screenshots under .local. Synthetic fixtures only, 2/2 unique targets matched vs first-error 0/2 and last-error 1/2. In-memory evaluation over 600 calls p50 18.29 µs, p95 22.04 µs. No provider calls or cost. No quality claim on real runs.
Historical outcomes 1 pass, 5 failed with insufficient data, 44 unknown. No eligible held-out runs. Next action is a clean installation and gate replay.

## Phase 1 handoff

Validated M2 commit 9c67a4a. Use `git rev-parse HEAD` for the exact current handoff commit. No remote. The final documentation checkpoint also adds make verify and manual CI wiring.

Clean local clone .local/clean used bash tools/bootstrap.sh with an empty tool directory and database, then GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork WITH_ARCHIVE=1 make up archive smoke test check e2e. Exit 0. The archive added 502 spans on first import, then 502 duplicates. SDK export delivered two spans on a new trace. 58 pytest passes, one Starlette httpx TestClient deprecation warning, six Playwright passes in 4.1s. Stopped that clone and restarted the original via make up. Clean gate log is .local/clean-gate.log.

Final original workspace checks with the same environment, `make test check e2e verify`, exit 0. 58 passed in 0.68s, 1 deprecation warning, Ruff clean, mypy 17 files, TypeScript and Vite build passed, 6 Chrome tests passed in 4.1s. 600 synthetic rule calls measured 18.50 µs median and 20.87 µs p95, excluding transport and database. $0 inference. make verify counted 50 evaluated historical runs, 25 pairs, 502 generation spans, 49 independent runtime stream records. 1 verified pass, 5 failed regressions without enough semantic evidence, 44 unknown. Reports are unsigned. Screenshots and logs are local only.

Limitations and next gate
- Trusted local Vite session exchange. No remote authentication. Redaction is heuristic. Historical importer requires a local pinned checkout. No physical mobile or Compose/remote CI execution. No automated retention or arbitrary JSONL ingestion.
- Restart with make down then make up. Run make verify. See README.md for commands and evidence links.
- Stop here. With separate Phase 2 approval, freeze the rubric, split by task family, then add M3 blind review and immutable label export before M4 offline judge contract tests. Keep inference disabled until authorized.

## Phase 2 acceptance before build
Start at 4392d45. Developer goal — collect independent evidence-backed labels before revealing the recorded outcome, and reject unreliable judge responses before publication. Baseline is the unchanged M2 evaluator. Local only, no authorized paid inference.
- Baseline GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork WITH_ARCHIVE=1 make test check e2e verify exited 0. 58 pytest, six Chrome, 50 historical runs. Log .local/p2-baseline.log.
- M3 must isolate two reviewers, lock the local pass, validate exact evidence, reject stale and duplicate writes, freeze task families and export immutable disagreements. Test the full user flow on disposable synthetic records only.
- M4 must enforce opt-in and budget before every attempt, preserve provenance, validate bounded local and retrospective schemas, reject leaks, handle provider failures and keep the rule baseline intact. Test offline with explicit fakes only.

## M3 • blind review
Migration v3, grouped manifest import, independent scoped invitations, versioned rubric, drafts, literal quotes, separate outcome reveal, immutable submissions, disagreements and hashed export. The ordinary explorer hides non-practice assignments while the round is open. Public synthetic examples remain accessible outside blind sessions. Never use these for independent research.
- make test-review → 2 passed, including cross-session access, sealed outcomes, tampering, stale writes, split leakage, export integrity and disagreement. make review-e2e → 1 passed (4.4s), synthetic only, two browser contexts at desktop and 390px. Initial Vite lock fixed by running the isolated server with --bypass-lock. make check passed. Exit 0.
- Use make review-training after smoke. Invitations are private under .local. No user labels entered. Review evaluation is self-checked after subagent interruption.

## M4 • gated judge and verification
M3 checkpoint 0bb48e4. Gemini REST adapter with separate strict step and relevance contracts. Runtime requires explicit approval, credentials, model, dataset allowlist, external-content consent and budgets. Rules remain the baseline. Live probe and inference were never run. The offline tests use MockTransport and synthetic providers. Real model quality, latency, cost, model compatibility and calibration remain unmeasured.
- make test-review → 3 passed. Includes CLI manifest import, digest-checked export and no overwrite. make test-judge → 49 passed. Concurrent quota test initially lacked a registered fake evaluator, fixed by exercising registration. Independent critic reproduced stale queue blocking and compound metadata leaks. Reload now records stale exclusions, stale writes still return 409. Added four contamination cases. Both checks exited 0.
- GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork WITH_ARCHIVE=1 make up archive smoke test check e2e verify review-e2e judge-demo → exit 0 after make down. v4 head, 110 pytest passes with one existing Starlette deprecation warning. Ruff clean, mypy 25 files, strict React build. Six Phase 1 browser passes. The isolated test skips on the ordinary server and passed separately via review-e2e in 4.0s. Pinned archive replay 502 duplicates. 50 solver runs, 25 pairs, 49 runtime events. Real SDK and six fixture replays passed.
- Offline demo accepted a literal citation, rejected a fabricated quote and abstained on absent input. 300 context/validation calls on synthetic data p50 41.8 µs and p95 54.0 µs. No network requests or charges. See .local/p2-final.log.
- Main database verified 12 open practice assignments, zero step labels and zero provider attempts. Two private invitations for six synthetic cases each. No independent human results. See README for the first assignment. No Phase 3 work. Next gate requires separate authorization.

Implementation HEAD 9bc8d47. Documentation follows as a separate commit. Run git rev-parse HEAD for the current checkout. Local file ranges in .local/PHASE2-CHANGES.md.

## Remaining gates • acceptance before implementation
Baseline 6aed98d. Developer goal is a reproducible release decision on paired inputs with transparent exclusions. Keep provider off and Groundwork read-only.
- M5 — independent keyed checks verified against immutable snapshots. Run two local workflows, 12 paired pilot families and 60 distinct paired study families. Verify counts, repeatability and missingness.
- M6 — hand-check metrics, grouped uncertainty, five baselines, immutable reports, pair navigation, drift and CLI exit codes. Suppress undefined measurements.
- M7 — offline read-only synthetic walkthrough, browser and accessibility checks, 100 × 50 throughput and queue measurement, restore and fresh install. No external publication, outreach, paid calls or fabricated human labels.

## M5 • signed local experiments
Two isolated deterministic workflows search CPython symbols and the HTML5 entity catalogue. Equal three-step budgets. Real OTLP exports created 24 pilot and 120 study runs. Signed checks bind revision and span hashes to a local HMAC key. Archive results retain historical status.
- make test-collect → 4 passed. python -m sdk_examples.collect repeated → zero new exports. 144 completed jobs and 144 valid checks. All exit 0.
- Pilot 12 paired families, study 60 grouped 30/10/20. No shared families across cohorts. Shared instruction templates limit generalization. No human or language model quality inference.

## M6 • scorecards and comparisons
M5 5e87c50. Synchronous local report snapshots use a frozen cohort hash, evaluator, label digest and metric revision. Source deletion invalidates dependent reports. The initial development report counted worker attempts as provider calls. Corrected in v2, then v3 bound judge identity and accounting to the configuration. Use current generated reports only.
- make evaluate-offline test-metrics test-gate exited 0. 10 metrics/report tests, 13 gate tests, pilot CLI exit 0. WITH_REPORTS=1 Playwright report tests passed at 1440px and 390px. make check passed. Initially missing reviewer labels and disabled judge remain explicitly unavailable.
- Pilot 8/12 to 12/12, study 29/60 to 60/60, 31 fixes, no regressions. Matched family bootstrap 95% interval +40 to +65 percentage points. This measures two scripted lookup policies on selected CPython tasks. No general AI quality claims. Drift minimum not met.

## M7 • local release candidate — 29 December 2026

M6 a3c93d7. M7 implementation 0867d83. This checkpoint supersedes earlier phase handoffs. Local-only. Reproduction and operator instructions are in README.md and RELEASE.md. The private logs below reside in .local. The synthetic replay excludes all archive and study records.

- `make down && make demo-test` → 2 passed with API, worker and PostgreSQL stopped. Both 1440px and 390px cases exercised keyboard selection, six walkthroughs, evidence highlights, overflow and unexpected requests. The initial selector test stayed on case one. Keyboard type-ahead now selects Missing content. Corrected the last two guides and asserted both. No full assistive-technology or WCAG audit.
- Clean local clone of 0867d83 in .local/rc-clean with no .env or prior data, then `make up`, `make smoke collect-local evaluate-offline test check test-gate benchmark operations prepare-review`, `WITH_REPORTS=1 make e2e review-e2e demo-test` and `make down` → exit 0. See clean-rc.log. 136 passed, optional Groundwork test skipped. Browser counts 5 + 1 + 2 using Chrome. Fresh 24 + 120 exports reproduced both comparisons. Both installations used the same host and dependency caches were available.
- `make benchmark` → exit 0. 5,000/5,000 persisted, p50 3.568 ms and p95 4.145 ms. Backlog cleared after 10.368 s. Deletion isolated to one disposable run. Fresh-clone repeat 3.560 ms, 4.418 ms and 10.476 s. Both zero drops and zero provider calls.
- Cold restoration with `make down`, environment loaded and `python tools/restore_check.py` → exit 0, schema v6, 203 runs and 144 receipts. Verified separate data directory. See restore-check.log. Backup retained privately.
- Main checkout `make up` then `GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork WITH_ARCHIVE=1 WITH_REPORTS=1 make archive smoke collect-local evaluate-offline test check test-gate e2e review-e2e demo-test verify operations` → exit 0, release-gate.log. 137 backend passes with one Starlette TestClient deprecation warning. 8 browser passes plus 3 isolated cases skipped in the main browser command and passed separately (1 review + 2 replay). No new exports on repeat. Archive retained 50 runs, 502 spans and 49 events. No failed or outstanding jobs.
- Final CI summary change `make test-gate check` → exit 0, summary-check.log. 13 gate tests, 12/12 must-pass candidates, Ruff clean, mypy 43 files and TypeScript production build passed. Only integer counts go to the manual CI job summary. Paired evidence links stay in .local/gate-evidence.md because the local explorer and private identifiers cannot be published. No remote CI or Docker run.
- `make prepare-review ROUND=2` → exit 0. Private proposal for 20 locked families × 2 versions. Tested the import in a rolled-back transaction on the disposable clone with 80 assignments and three visible steps per run, zero retained. No invitations sent. Main database contains 144 receipts, zero step labels, zero submissions and zero provider attempts. Judge off.
- Next gate requires independent people to perform blinded review and a timed developer study. Model quality is unmeasured. Keep paid inference, publishing, outreach, deployment and changes to Groundwork pending explicit authorization. No application dependency on those activities.

## Post-release validation • acceptance before changes

- Reviewers should get a blind, balanced queue with paired versions spaced apart. Keep real assignments, labels and manifests unchanged. Verify against synthetic attacks and a rollback-only study import.
- Offline judge and review must exclude answer-key aliases, model messages on tool spans and lookup policy identifiers. Prove no provider attempts. No paid or live judge validation.
- Exercise the developer study protocol and accessibility with automated fixtures only. Count no simulated participant results.
- Validate Compose with isolated credentials, loopback ports and provider disabled. Run the manual workflow's checks locally with Chromium, validate workflow syntax, preserve operational evidence. No remote, publication, deployment or outreach.
