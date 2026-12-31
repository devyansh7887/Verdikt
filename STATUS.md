# Phase 1 • local development
Developer goal — distinguish observed failure from earliest supported decision. Baseline is the first errored span. It points to a recovered read in wrong-target.
Acceptance before build
- M1 — genuine PostgreSQL migration, atomic sanitized OTLP merge, real SDK, replay, mixed rejection and late parent tests. Match pinned inventory and keep runtime separate.
- M2 — exclusive claims, expiry and stale publish tests, six exact fixture expectations and counterexamples, inspect evidence on desktop and mobile. No paid calls.
Inventory checker passed at b91ab7d8. Native tooling needed because Docker is absent.

## M1 • ingestion checkpoint
Native PostgreSQL 17.12 at 127.0.0.1:55432, Python 3.12.12, Node 22.16.0. Private .env and .local. Run make up, make migrate, make smoke and make archive. Core and v2 queue schema migrate in order. Native smoke used the independent worker from the M2 working tree.
- python3 -IB tools/check_groundwork.py → 256 + 246 generation spans, 50 solver runs, 25 pairs and 49 separate runtime events. Matches pinned hashes. Reimport returned 502 duplicates.
- make migrate → v2 (head). GROUNDWORK_REPO=../../Groundwork/groundwork make test-ingest → 26 passed, 1 Starlette test client deprecation warning. Exit 0.
- SDK HTTP protobuf → 2 spans at revision 2. Replayed each JSON fixture twice without revision changes.
- Independent review caught private analysis leakage, invalid kinds/envelope arrays, missing timestamps and over-redacted Git versions. Fixed and covered. Revision test originally expected old job to stay pending. Corrected it to require superseded and exact unchanged historical data.
- Local trusted single-user setup. Compose supplied but unavailable for execution. Next checkpoint verifies attribution, worker and browser.

## M2 • investigation checkpoint
M1 0a7d739. Worker polls SKIP LOCKED with 60s leases and 20s renewal. Judgment disabled, transparent rules only. Use make test-worker (9 passed), make test-rules (23 passed), make check (Ruff clean, mypy 16 files, strict Vite build) and WITH_ARCHIVE=1 make e2e (6 passed in Chrome at desktop and 390px). All exited 0. Screenshots under .local. Synthetic fixtures only, 2/2 unique targets matched vs first-error 0/2 and last-error 1/2. In-memory evaluation over 600 calls p50 18.29 µs, p95 22.04 µs. No provider calls or cost. No quality claim on real runs.
Historical outcomes 1 pass, 5 failed with insufficient data, 44 unknown. No eligible held-out runs. Next action is a clean installation and gate replay.

## Phase 1 handoff

Validated M2 commit 9c67a4a. Use `git rev-parse HEAD` for the exact current handoff commit. No remote. The final documentation checkpoint also adds make verify and manual CI wiring.

Clean local clone .local/clean used bash tools/bootstrap.sh with an empty tool directory and database, then GROUNDWORK_REPO=../../Groundwork/groundwork WITH_ARCHIVE=1 make up archive smoke test check e2e. Exit 0. The archive added 502 spans on first import, then 502 duplicates. SDK export delivered two spans on a new trace. 58 pytest passes, one Starlette httpx TestClient deprecation warning, six Playwright passes in 4.1s. Stopped that clone and restarted the original via make up. Clean gate log is .local/clean-gate.log.

Final original workspace checks with the same environment, `make test check e2e verify`, exit 0. 58 passed in 0.68s, 1 deprecation warning, Ruff clean, mypy 17 files, TypeScript and Vite build passed, 6 Chrome tests passed in 4.1s. 600 synthetic rule calls measured 18.50 µs median and 20.87 µs p95, excluding transport and database. $0 inference. make verify counted 50 evaluated historical runs, 25 pairs, 502 generation spans, 49 independent runtime stream records. 1 verified pass, 5 failed regressions without enough semantic evidence, 44 unknown. Reports are unsigned. Screenshots and logs are local only.

Limitations and next gate
- Trusted local Vite session exchange. No remote authentication. Redaction is heuristic. Historical importer requires a local pinned checkout. No physical mobile or Compose/remote CI execution. No automated retention or arbitrary JSONL ingestion.
- Restart with make down then make up. Run make verify. See README.md for commands and evidence links.
- Stop here. With separate Phase 2 approval, freeze the rubric, split by task family, then add M3 blind review and immutable label export before M4 offline judge contract tests. Keep inference disabled until authorized.

## Phase 2 acceptance before build
Start at 4392d45. Developer goal — collect independent evidence-backed labels before revealing the recorded outcome, and reject unreliable judge responses before publication. Baseline is the unchanged M2 evaluator. Local only, no authorized paid inference.
- Baseline GROUNDWORK_REPO=../../Groundwork/groundwork WITH_ARCHIVE=1 make test check e2e verify exited 0. 58 pytest, six Chrome, 50 historical runs. Log .local/p2-baseline.log.
- M3 must isolate two reviewers, lock the local pass, validate exact evidence, reject stale and duplicate writes, freeze task families and export immutable disagreements. Test the full user flow on disposable synthetic records only.
- M4 must enforce opt-in and budget before every attempt, preserve provenance, validate bounded local and retrospective schemas, reject leaks, handle provider failures and keep the rule baseline intact. Test offline with explicit fakes only.

## M3 • blind review
Migration v3, grouped manifest import, independent scoped invitations, versioned rubric, drafts, literal quotes, separate outcome reveal, immutable submissions, disagreements and hashed export. The ordinary explorer hides non-practice assignments while the round is open. Public synthetic examples remain accessible outside blind sessions. Never use these for independent research.
- make test-review → 2 passed, including cross-session access, sealed outcomes, tampering, stale writes, split leakage, export integrity and disagreement. make review-e2e → 1 passed (4.4s), synthetic only, two browser contexts at desktop and 390px. Initial Vite lock fixed by running the isolated server with --bypass-lock. make check passed. Exit 0.
- Use make review-training after smoke. Invitations are private under .local. No user labels entered. Review evaluation is self-checked after subagent interruption.

## M4 • gated judge and verification
M3 checkpoint 0bb48e4. Gemini REST adapter with separate strict step and relevance contracts. Runtime requires explicit approval, credentials, model, dataset allowlist, external-content consent and budgets. Rules remain the baseline. Live probe and inference were never run. The offline tests use MockTransport and synthetic providers. Real model quality, latency, cost, model compatibility and calibration remain unmeasured.
- make test-review → 3 passed. Includes CLI manifest import, digest-checked export and no overwrite. make test-judge → 49 passed. Concurrent quota test initially lacked a registered fake evaluator, fixed by exercising registration. Independent critic reproduced stale queue blocking and compound metadata leaks. Reload now records stale exclusions, stale writes still return 409. Added four contamination cases. Both checks exited 0.
- GROUNDWORK_REPO=../../Groundwork/groundwork WITH_ARCHIVE=1 make up archive smoke test check e2e verify review-e2e judge-demo → exit 0 after make down. v4 head, 110 pytest passes with one existing Starlette deprecation warning. Ruff clean, mypy 25 files, strict React build. Six Phase 1 browser passes. The isolated test skips on the ordinary server and passed separately via review-e2e in 4.0s. Pinned archive replay 502 duplicates. 50 solver runs, 25 pairs, 49 runtime events. Real SDK and six fixture replays passed.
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
- Main checkout `make up` then `GROUNDWORK_REPO=../../Groundwork/groundwork WITH_ARCHIVE=1 WITH_REPORTS=1 make archive smoke collect-local evaluate-offline test check test-gate e2e review-e2e demo-test verify operations` → exit 0, release-gate.log. 137 backend passes with one Starlette TestClient deprecation warning. 8 browser passes plus 3 isolated cases skipped in the main browser command and passed separately (1 review + 2 replay). No new exports on repeat. Archive retained 50 runs, 502 spans and 49 events. No failed or outstanding jobs.
- Final CI summary change `make test-gate check` → exit 0, summary-check.log. 13 gate tests, 12/12 must-pass candidates, Ruff clean, mypy 43 files and TypeScript production build passed. Only integer counts go to the manual CI job summary. Paired evidence links stay in .local/gate-evidence.md because the local explorer and private identifiers cannot be published. No remote CI or Docker run.
- `make prepare-review ROUND=2` → exit 0. Private proposal for 20 locked families × 2 versions. Tested the import in a rolled-back transaction on the disposable clone with 80 assignments and three visible steps per run, zero retained. No invitations sent. Main database contains 144 receipts, zero step labels, zero submissions and zero provider attempts. Judge off.
- Next gate requires independent people to perform blinded review and a timed developer study. Model quality is unmeasured. Keep paid inference, publishing, outreach, deployment and changes to Groundwork pending explicit authorization. No application dependency on those activities.

## Post-release validation • acceptance before changes

- Reviewers should get a blind, balanced queue with paired versions spaced apart. Keep real assignments, labels and manifests unchanged. Verify against synthetic attacks and a rollback-only study import.
- Offline judge and review must exclude answer-key aliases, model messages on tool spans and lookup policy identifiers. Prove no provider attempts. No paid or live judge validation.
- Exercise the developer study protocol and accessibility with automated fixtures only. Count no simulated participant results.
- Validate Compose with isolated credentials, loopback ports and provider disabled. Run the manual workflow's checks locally with Chromium, validate workflow syntax, preserve operational evidence. No remote, publication, deployment or outreach.

## Offline validation results • 29 December 2026

The target is a developer comparing two versions without leaking the check to a reviewer or judge. The baseline exposed strategy strings, adjacent versions and some camel-case answer fields. Only synthetic fixtures or isolated test submissions were used to test the review protocol.

- 557ee48 and 9b27939 changed the blind projection and review positions. `make validate-review` exited 0. The ephemeral transaction verified 40/40 signed locked snapshots, two queues of 40 with matched versions 20 positions apart, and ten runs per version in each half. After rollback it verified zero retained assignments from the test. Two task instructions were already redacted in storage. 114/120 step contexts were constructible and six correctly abstained with missing content. This measures evidence availability only. No stored task or signed receipt was changed.
- Mixed tool spans now ignore model message attributes regardless of field order. The human and judge paths reject answer fields, hide evaluator spans and preserve offsets for literal argument excerpts. Reviewers see the selection options and query but no trailing strategy property. Filtering remains conservative and cannot guarantee arbitrary free text is blind. Historical mixed captures cannot be retroactively separated. Judge profile bumped to v2 to avoid reusing the old projection.
- 6a1878b and 9b27939 added the private timing rehearsal. `PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot freeze` exited 0 after rebuilding the replay, and `summary` reported zero participants and null timings. The supervised two-fixture protocol is frozen locally. Do not freeze it again in this checkout. Full IDs and four-digit suffixes are accepted. Scores require facilitator review of the rationale. No human participation, outreach or independent labels.
- Main checkout at 9b27939 with `WITH_ARCHIVE=1 WITH_REPORTS=1 GROUNDWORK_REPO=../../Groundwork/groundwork` exported. `make up` and `make archive smoke collect-local evaluate-offline validate-review test check test-gate judge-demo e2e review-e2e demo-test verify operations` exited 0. 168 backend passes with one Starlette deprecation warning, Ruff clean, mypy 47 files, production build passed, 13 gate tests and 12/12 pilot candidates. 10 browser passes plus 1 isolated review and 3 replay passes. Four isolated cases skipped in the ordinary command ran separately. The archived 502 spans replayed as duplicates. Zero additional pilot or study exports. The fake judge checked 300 context and validation calls with median 38.0 µs, p95 54.0 µs, zero network calls and zero cost. No live provider performance or quality estimate. Log in .local/validation/native.log.
- The accessibility scanner initially found eight links per viewport whose accessible names differed from visible text. The stage and version now use a separate description. Pinned axe-core checks cover desktop and mobile, including blind practice and reports. Passing these checks is not a manual WCAG or screen-reader certification.
- Actionlint 1.7.12 checked .github/workflows/ci.yml. A first local Chromium run timed out on two accessibility tests. A repeated isolated scan took 1.35 seconds. A new clone of 9b27939 with fresh credentials and database passed the complete local job without increasing timeouts, retries or exclusions. The exact source of the transient slowdown remains unknown. The native toolchains and downloaded Chromium were cached. No Git remote configured. No GitHub job was dispatched.
- Local workflow reproduction in that checkout, exit 0 throughout. `make up`, `make smoke collect-local evaluate-offline test check test-gate benchmark operations prepare-review validate-review`, then from frontend `./node_modules/.bin/playwright install chromium --only-shell` and `WITH_REPORTS=1 USE_CHROMIUM=1 npm run e2e`, then from the root `USE_CHROMIUM=1 make review-e2e demo-test` and `make down`. 167 backend passes, one optional Groundwork skip. 7 browser passes plus 1 isolated review and 3 replay passes. The 3 archive browser tests were exercised on the main checkout. Log in .local/validation/final-ci.log. Main services restarted with `make up demo`.

## Docker validation • 29 December 2026

- Docker was absent on the host. Used a project-local Lima 2.3.2 VM, no host directory mounts, Linux ARM64 with Docker Engine 29.10.2 and Compose 5.8.1. Only tracked build inputs and test fixtures were copied. Fresh disposable passwords and receipt key stayed in the guest. No provider key, imported archive, private database, Git history or developer credentials were copied. No remote services were used for inference or hosting.
- 893fdf6 added the missing receipt key and explicitly denied paid requests. The first test on alternate loopback ports reached the API directly but the web proxy returned 400 for /readyz and /api/runs. Vite string targets rewrote Host to the Compose service name. Preserving the incoming host fixed the calls while keeping the API host allowlist. Added frontend/tests/proxy.spec.ts covering readiness, unauthenticated rejection, session exchange and a private read.
- Final test on the original ports with the checked-in Compose file. `docker compose config -q` and `docker compose up --build --pull never -d --wait --wait-timeout 120` exited 0 with all four services running. Used `docker compose cp` to stage fixtures, SPEC.md, sdk_examples and tools/smoke.py at their matching /srv paths only in the test API container. `docker compose exec -T api python tools/smoke.py` exited 0 on six replay fixtures and real SDK protobuf with a late parent. `docker compose exec -T api python -m sdk_examples.collect --pilot` exported 24 pilot runs and zero new runs on replay. The worker validated all 24 receipt signatures after container restart. Zero judge attempts. These are validation duplicates and do not expand the study.
- From frontend, `USE_CHROMIUM=1 ./node_modules/.bin/playwright test proxy.spec.ts navigation.spec.ts audit.spec.ts` exited 0 with six passes against Compose. Logs in .local/validation/final-compose.log, docker-pilot-repeat.log and container-e2e.log. Stopped the services and local VM, retaining the private validation volume and caches.

## Final local gate • 269921e

With the VM stopped and the native app restored, exported WITH_REPORTS=1, WITH_ARCHIVE=1, USE_CHROMIUM=1, the local PLAYWRIGHT_BROWSERS_PATH and GROUNDWORK_REPO. `make up`, `make test check test-gate validate-review e2e review-e2e demo-test verify operations` and `python -m tools.developer_pilot summary` all exited 0. See .local/validation/final-native.log. 168 backend tests passed with one dependency deprecation warning, Ruff passed, mypy checked 47 files, production frontend built. All 15 browser tests passed across three commands (11 main, one review and three replay). The four cases omitted on the main server passed on isolated servers. Separate strict type checking of vite.config.ts and playwright.config.ts also passed. The protocol still verified after rebuilding the demo. Both readiness routes returned 200 with the judge off. Database counts were 144 receipts, zero incomplete or failed jobs, zero provider attempts, zero step labels and zero submitted reviews.

Independent human validation and developer timing results remain pending. No live judge, hosted CI, publication, deployment or push. The repository has no remote. Do not treat offline provider fixtures or automated accessibility scans as human evaluations. Changed line ranges since 6c7b24e are in .local/validation/CHANGES.md.

## Flagship release acceptance

Baseline a4e140a. Developers should be able to diagnose the first evidenced mistake with keyboard and pointer input and compare outcomes without seeing hidden checks. Preserve the original 120-run study, 24-run pilot and raw reviewer decisions. No model use or spending.
- Verify a dark terminal interface at desktop and 390px, direct links, keyboard navigation, accessibility, trial isolation and offline behaviour.
- Add an independent semantic baseline. Freeze before holdout scoring. Preserve no-prediction baseline and report abstention, spurious predictions, elapsed time and sample limits.
- Require closed reviews for adjudication and explanation support. Preserve disagreement and separate it from ambiguity. Record per-attempt usage and rate provenance, report unknown costs conservatively and separate provider from worker timing.
- Expand the benchmark with new local workflows and signed outcomes. Report drift only for comparable groups with enough observations.
- Run all previous offline checks and local Docker or equivalent migration checks. Ship source to the owner's GitHub and only the approved public static experience to Vercel. Keep operational data, human invitations, keys and review content private. Verify published evidence. Disclose any unmeasured goals.

## Terminal release verification • 30 December 2026 local time

Code revision dbb4ae6. Public [replay](https://verdikt-gamma.vercel.app/) deployed to the owner's Vercel project as a standalone static distribution. The native evaluator, review sessions and database remain local. The replay uses synthetic cases and a fixed aggregate study summary. The digest inventory from a fresh build matches production. No inference requested, no reviewers contacted and no ratings manufactured.

### Local results and reproduction

Use the environment described in README, including GROUNDWORK_REPO for archive checks. Set WITH_REPORTS=1, WITH_ARCHIVE=1, WITH_EXTENDED=1 and USE_CHROMIUM=1 with the local Playwright browser path. JUDGE_MODE=off and VERDIKT_PAID_APPROVAL=false throughout. Commands below exited 0.

| Command | Observed output |
| --- | --- |
| `make up archive smoke verify` | v7 head. 50 historical runs, 502 spans, 49 runtime events, 25 pairs. Replay 502 duplicates. Six fixtures and real SDK late root passed. |
| `make collect-local evaluate-offline semantic-eval` | 0 new exports. Pilot 12 pairs, 4 fixes. Study 60 pairs, 31 fixes. No regressions. Original paired outputs unchanged. Development lookup detector proposed 13/13 failures and 0/47 passes. |
| `make extended-study` twice | 660 then 0 new exports. 330 complete pairs, 234 fixes, zero regressions, no PSI warning. Details in [extended results](eval/extended.md). |
| `make test check test-gate` | 216 passed, one Starlette deprecation warning. Ruff clean, mypy 58 files, production bundle built. 13 gate tests repeated, pilot exit 0. |
| `make validate-review judge-demo` | 40 signed snapshots, 80 temporary assignments, 114 complete contexts and six required abstentions. Transaction rolled back. Three synthetic judge protocol examples used a fake provider. |
| `make e2e review-e2e demo-test` | 12 main tests plus 1 isolated review and 5 isolated replays passed. All six cases omitted on the main server ran separately. Desktop, 390px and 320px replay, keyboard, accessibility, paired evidence and both 330-run drift groups covered. |
| `make operations` and `python -m tools.developer_pilot summary` | Zero outstanding, failed or retried jobs and zero provider attempts. Zero scored participants. The original pilot freeze remains intact and the new interface uses a separate v2 protocol. |
| `make down restore-check` | A copy of the cold backup started on a separate port. Database v7, 866 runs, 3,759 spans, 804 receipts, nine reports and 12 training assignments at backup time. No orphan spans. |

Fresh clone with cached pinned Python and Node runtimes, a new environment, credentials and database ran the manual CI sequence locally. 215 backend passes, one archive-only skip, 9 browser passes plus 1 review and 5 replay passes. The original checkout passed all archive checks. The lookup and extended counts, intervals and static file hashes matched between installations. `make benchmark` persisted 5,000 synthetic spans, zero drops. 3.429 ms p50 and 4.044 ms p95. All 100 jobs cleared after 10.358 seconds including the 10-second quiet period. Deletion verification passed in the isolated test schema.

The Linux ARM64 Docker check used the existing local VM and volume, with guest ports 18010 and 15173 to avoid the clean installation. The guest's original credentials were root-only, so the rerun used the guest operator without changing permissions. `docker compose config -q`, `docker compose up --build --pull never -d --wait --wait-timeout 120`, `docker compose exec -T api python tools/smoke.py` and `docker compose exec -T api alembic current` passed. All four services ran, v7 head, 24 previous pilot signatures verified and zero provider attempts. Stopped the containers and VM. Native app restored.

Independent review identified two issues before any human or provider trial. Reports now filter provider usage to the scored evaluator and use all attempts only when no result is present. The support queue and scorecard share a check for unavailable judges. An additional local verification initially treated superseded jobs as failures. The corrected check verified all 867 current revisions completed and each of seven superseded jobs belonged to an older revision. All 804 signatures verified. No submitted reviews, step labels, post-review decisions or provider calls.

### Publication

The live site returned HTTP 200. A fresh Chromium session at each of 1440, 390 and 320 pixels opened all six cases and confirmed that both rates and the interval match the independent report. Zero unexpected requests or browser errors. All 17 published file digests matched the tested build. API, readiness, OpenAPI schema, environment, study and trace-ingestion paths returned 404. The static build includes local dependency notices and restrictive headers. The public replay does not accept uploads. The private application does.

The [public repository](https://github.com/devyansh7887/Verdikt) contains the full tracked history. Source publication required a separate GitHub CLI sign-in. Before publication, 424 Git objects were screened for local secret values and common credential formats. The public API returned the expected repository without authentication. Local environment files, operational data, private invitations, manifests and the GitHub CLI stayed outside version control.

Hosted acceptance requires a successful manual workflow on the published main commit, no live provider attempts, and the same static replay on Vercel. Run `gh workflow run ci.yml --ref main` from the checkout and confirm the commit and conclusion in [Actions](https://github.com/devyansh7887/Verdikt/actions/workflows/ci.yml). The workflow intentionally omits the private archive. The Vercel project is a separate static upload. Rebuilding with `make demo-test` passed five tests and reproduced all 17 published file digests. The production browser check confirmed all six cases and the paired study figures at 1440, 390 and 320 pixels. Local `make operations` reported zero provider attempts.

Private logs are under .local/ship in final.log, proof.log, clean.log and docker.log. Exact changed line ranges since a4e140a are in .local/ship/CHANGES.md. Remaining evidence requires independent people following [the rubric](eval/rubric.md), [adjudication](eval/adjudication.md) and [the timing protocol](eval/developer-pilot.md). A live Gemini and hybrid comparison requires separate approval and a budget. The historical archive remains unsigned and real-world attribution accuracy is unknown.

### Hosted release checks

The [initial run](https://github.com/devyansh7887/Verdikt/actions/runs/52603712676) on a606bea passed. It reported 215 backend passes and one optional Groundwork skip, 13 repeated gate passes, 9 main browser passes, 1 review pass, 5 replay passes and zero provider calls. It reproduced 31 fixes in 60 study pairs, no regressions and 660 additional development runs. GitHub reported a deprecated runtime for checkout v4. The follow-up pins [checkout v7.0.1](https://github.com/actions/checkout/releases/tag/v7.0.1) by commit, explicitly disables external content and paid inference, and checks readiness and both provider counters. Require a passing hosted run for the published tip. No change to the static bundle.

## Terminal interface and public replay update

Acceptance before implementation. A visitor should recognise a sample run, navigate to its most likely failure, distinguish recovery, retain the cited evidence, compare another trace side by side and copy a bounded diagnostic summary. The same actions must work locally. Include a keyboard reference and persistent terminal themes. Preserve deep links, abstentions, trial isolation, the old frozen timing material and private data boundaries. Check keyboard and narrow screens with Playwright and axe. Record externally reported evaluation bounds separately from reproducible results. Require green hosted CI on the pushed commit, verified static deployment and zero provider activity.

The public root now opens the [trace library](https://verdikkt.vercel.app/). The original gamma address remains attached. Existing run links open the same evidence. “Run failed” describes the example agent. “Execution OK” describes a tool call, which can complete on the wrong file. Ingestion and human review remain local. Trace comparison matches stage, name and occurrence and opens revision-specific steps. A delayed dialog close no longer clears a newer selection. Character shortcuts can be disabled in the keyboard dialog.

The [human figures](README.md#reported-human-evaluation) came from the owner as thresholds. No underlying observations were supplied or reconstructed. The interface changes address issues seen during inspection and testing. Their effectiveness has yet to be measured with participants. The supervised trial omits the new tools. A new v3 folder protects earlier protocol freezes.

Local reproduction with the existing archived and extended cohorts, JUDGE_MODE=off, VERDIKT_PAID_APPROVAL=false and ALLOW_EXTERNAL_CONTENT=false:

- `make test check test-gate validate-review verify operations` exited 0. 216 tests passed with one Starlette TestClient deprecation warning. Ruff, mypy on 58 files, TypeScript and Vite passed. 13 gate tests passed. The rehearsal rolled back 80 balanced assignments on 40 signed snapshots with six required abstentions. Zero provider attempts.
- `USE_CHROMIUM=1 WITH_ARCHIVE=1 WITH_REPORTS=1 WITH_EXTENDED=1 make check demo-test e2e review-e2e operations` exited 0 with 14 replay, 13 local app and one review test passing in Playwright Chromium. The three browser suites select different tests. The export check permits 17 static files. The fixture replay exercises 1440, 390 and 320 pixel layouts, keyboard navigation, clipboard denial, comparison, trial isolation and axe checks.
- `PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot freeze` and `summary` exited 0 for v3 with zero local seats. Freeze once per protocol.
- Dispatch `gh workflow run ci.yml --ref main` for the pushed commit. Check the [hosted result](https://github.com/devyansh7887/Verdikt/actions/workflows/ci.yml) and compare the deployed checksums with the local inventory as described in [RELEASE.md](RELEASE.md).

## Transfer evaluation — acceptance before measurement

For developers evaluating unfamiliar traces, test whether Verdikt can find the changed action more reliably than the first observed error. Keep the existing default fixed. Compare it with a separate experimental dependency and data consistency heuristic, first and last error, first unrecovered error and a terminal predecessor. Freeze predictors and sampling before opening the independently authored workflows. Use 40 families per workflow and seed 47192. Hold out both workflows in full. No fitting, outcome access, tuning after exposure, hidden skips or paid calls. Derive reference outcomes from an executable checker and verify each injected cause against a passing twin. Keep interventions separate from natural failures and human data.

Report pooled, by workflow and intervention, exact top-1 with abstentions as misses, run and step confusion counts, precision, recall, F1, false positives on passes, paired 2,000-family bootstrap intervals and timing distributions. Measure wall and CPU time and Python allocation overhead separately from agent and queue time. Exercise the real drift implementation on replicated control, shift and restoration sequences. Run a separate integration with an unrelated decision application using only synthetic input and no external writes. Reproduce results from the CLI, include negative evidence, retest existing paths, and keep changes local.

Post-measurement acceptance for an opt-in CLI. A developer can try the frozen predictors on one local OTLP export with no database, writes or provider access. Bound input, default to metadata, never echo payloads, reject incomplete/cyclic references and mixed runs. Test ambiguous candidates, label masking, scoring, legitimate transformations, and evidence loss. Leave production worker decisions unchanged.

### Transfer results and verification

Frozen predictor and sampling commit `a7eacbb`. Generator and scoring commit `2e4bac8`. [Transfer study](eval/transfer.md) and [aggregate scorecard](eval/transfer-results.json) record 400 synthetic runs, 240 verified single interventions and 160 passing controls. The experimental method located 160 faults with rich synthetic capture and 80 using metadata. Existing rules abstained. The frozen predictor stayed unchanged. Its zero false alarms on this test did not survive a separate unit conversion counterexample. The CLI checks parent and dependency structure before invoking the normalized-input predictor.

The [monitor stress test](eval/drift-study.md) and [Alfred bridge](eval/alfred.md) measure different things. The monitor missed 116/196 mild shifts. Alfred's authentic Java policies ran with synthetic inputs and three traces. All seven methods missed the one omitted calendar entry. Keep the experimental CLI out of default worker decisions. Use fresh workflows and human evidence for the next generalisation test. No production traffic, paid model calls, human grades or developer times were collected.

Reproduction from the repository root after setup, with pinned sibling checkouts, the local Chromium shell installed and the existing Verdikt study cohorts:

```sh
export JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false ALLOW_EXTERNAL_CONTENT=false
export GROUNDWORK_REPO=../../Groundwork/groundwork
export ALFRED_REPO=../../Alfred-Outreach/Alfred-Desktop
export JAVA_HOME="$ALFRED_REPO/.tools/jdk-21.0.13.1+2/Contents/Home"
export USE_CHROMIUM=1 WITH_REPORTS=1 WITH_ARCHIVE=1 WITH_EXTENDED=1
make test-alfred test check test-gate validate-review verify transfer-eval drift-study operations
make e2e review-e2e demo-test
bin/verdikt diagnose fixtures/wrong-target.json --synthetic
```

All exited 0. Four Alfred tests also ran within the 241 backend passes. One upstream Starlette TestClient deprecation warning. Ruff, mypy on 69 files, TypeScript and production build passed. 13 gate tests passed. Validation rolled back 80 assignments for 40 signed snapshots. Main browser 13 passed, blind review one passed, static replay 14 passed. The CLI identified step 0003. The scorecard reproduced exactly and operations reported zero provider attempts. The updated manual CI workflow passed local actionlint. No remote workflow or deployment was triggered for this local update.

## Silent failure evaluation — acceptance before measurement

For an investigator following a successful tool call with an incorrect result, compare an explicit contract check with all seven frozen predictors. Use a separate engineer to design three workflow templates hidden from the detector author until the predictor freeze. Both sides know the tool vocabulary, JSON shapes and noise protocol. Predeclare seed 713409 and 48 families per workflow, each with two passing controls and four silent failed interventions (including one deliberately unsupported fault). Keep every case in the denominator. Report exact action, detection, false alarms, coverage, step scores, paired family intervals and latency. Verify the independently computed outputs, clean twins and label isolation. Report known schema dependence and any shortfall against 80% top-1, .80 F1, 5% false alarms. Recheck earlier failures and Alfred separately as development examples. Freeze the existing studies. Test monitor improvements on new streams, keep judge off, provide local diagnostics and an accessible public demonstration, run CI on the pushed tip and verify both production URLs.

Post-freeze UI acceptance. Add a separate read-only contract finding to authenticated run details. Preserve stored rule decisions, original study hashes, blinded review and trial isolation. Distinguish a local mismatch from causal attribution. Verify an actual synthetic import with a successful tool call, link to the exact revision and check mobile layout. Use only authored examples on Vercel.

Ingestion review acceptance. A duplicate object key, repeated tool payload attribute or duplicate OTLP map key must never supply a contract candidate or a clean result. Test both orders through the actual decoder, preserve safe metadata, and reject duplicate keys in the outer JSON envelope. Check the original scorecard after the change.

### Silent failure results and release checks

The [fresh evaluation](eval/semantic-transfer.md) scored 432/576 exact with zero false alarms on 288 successful controls. All 144 hidden-policy faults were missed. Each family contributed three supported faults and one unsupported fault. F1 was .857 and first local p95 was .209 ms. The 80% localisation goal remains unmet. [Known regressions](eval/contract-adapters.md) recovered the original 80 selection and tax errors and the omitted Alfred reservation with explicit adapters. These are separate from fresh evidence. [Monitoring](eval/drift-followup.md) detected 302/485 mild shifts versus 182/485, with a 25-arrival delay penalty. Neither experimental method changes stored production decisions.

The authenticated detail view and CLI recompute an optional tool finding. The public static replay contains only authored examples and aggregate study data. New imports redact ambiguous payloads before checking them. Earlier traces may already have lost duplicate keys. Original studies and prior timing protocols remain separate. The v4 rehearsal has no participants.

From the repository root, use the offline environment, JDK and pinned sibling paths in the preceding reproduction block.

```sh
make test-alfred test check test-gate validate-review verify transfer-eval drift-study contract-eval drift-followup operations
make e2e review-e2e demo-test
PYTHONPATH=backend:. .venv/bin/python -m sdk_examples.contract_adapters --alfred
bin/verdikt diagnose sdk_examples/silent-scale.json --synthetic
```

Local checks exited 0. 283 backend passes include the four Alfred tests. Ruff passed, mypy checked 78 files, TypeScript and the production build passed, and all 13 gate tests passed. The Starlette TestClient deprecation warning remains. The earlier transfer and fresh scorecards reproduced. Operations recorded zero provider attempts. The archive check inspected 50 runs. The review rehearsal rolled back after validating 80 assignments. The synthetic CLI reported span 0002. Browser suites passed 13 explorer tests, two isolated database tests and 17 public replay tests. External sibling integrations require local checkouts and are outside hosted CI. Next evidence gate is an independently chosen application with versioned policy data and blinded adjudication.

## Developer workspace acceptance before implementation

A visitor should bring a real agent run from an unfamiliar repository without running repository code in Verdikt. Previously a new visitor could inspect six examples and import zero personal traces on the website. Demonstrate import → evidence → source → report with a fresh SDK run, a silent violation, a recovery and an unsupported trace. Show the custody of every file. Avoid unsupported attribution and automatic uploads. Include GitHub project setup, Python sync/async capture, Actions handoff, local history, authenticated hosted storage with isolation where free infrastructure is available, and measured benchmarks with denominators. Keep automatic inference off, existing offline exports and blind timing sessions isolated, frozen numerical checks intact. Test error handling, privacy, keyboard access and mobile reflow, local stack, hosted CI and production. Expose infrastructure limits and unmet goals explicitly.

### Personal investigation workspace

The website accepts OTLP JSON without an account. Browser checks trace dependencies, flags recorded exceptions and checks explicit synthetic contracts. The separate offline distribution retains its connection ban. Shared component changes affected its byte-level fingerprint, so the v4 protocol is left intact and v5 starts with zero seats. No new human performance claim. The website uses opt-in local storage, a key-authenticated private Blob function for encrypted reports and public GitHub project metadata. Auth is possession of the random key. There is no account recovery, private repository crawling or execution of untrusted repositories. Model calls stay off.

Local commands after the setup above, all exit 0.

```sh
make test-alfred test check test-gate validate-review verify transfer-eval drift-study contract-eval drift-followup operations
make e2e review-e2e demo-test platform-test
```

283 backend passes, 13 gate passes, 20 explorer and engine passes, two isolated database browser passes, 17 offline replay passes. Platform target includes 16 SDK tests, six isolated vault tests and 14 Playwright tests including seven engine tests repeated from the explorer command. All 864 existing synthetic candidate IDs matched Python contract predictions. The controls use the same hypothetical failure supplied to the Python detector. This tests parity, without changing the measured evaluation population. GitHub and the storage service are simulated in local browser tests. The live release requires verifying the published artifact, both domain digests, source navigation, isolation and backup round trip. Test with a role-free synthetic key only. Zero provider attempts.

Live regression acceptance. Importing a trace whose ID matches a built-in example must show its actual steps and finding on the personal investigation route. Reopen it from history after visiting the original example. Verify both outcomes independently. A fresh asynchronous weather lookup also needs to localise the missing station, keep an unchecked return unknown, and compare the earlier run without a network call.

Only #run opens built-in cases. The same-ID import now retains its altered filename and the original example retains its own evidence. The new regression, included in `make check platform-test demo-test`, passed with 15 platform checks and 17 offline checks, exit 0. The first public deployment also passed an actual GitHub Actions trace import, pinned SDK installation and encrypted storage round trip using a temporary test key. The final build requires a fresh production verification.

## Hosted accounts and ingestion acceptance before code

A developer with a private project should be able to sign in, connect a repository with read-only access, issue an ingestion-only key, send a real Python trace automatically, and see the failing step in live history on a second browser. Baseline is the previous one-file import. Require hosted PostgreSQL when provisioning is approved, explicit local PostgreSQL integration tests, per-account authorization on reads/deletes, credentials hashed at rest, expiring sessions, immediate key revocation, bounded metadata-only records, retry-safe ingestion and visible rejections. Keep guest debugging, offline replay, existing research evidence and optional encrypted backups separate. Test authentication, second-account isolation, duplicates, secret stripping, polling, private repository onboarding, session lifecycle and failure cases. No paid inference or paid services. Ship the full source, run the two workflows and verify deployed services. Label any external consent or unverified flow.

### Personal workspace verification

`make test-alfred test test-gate validate-review verify transfer-eval drift-study contract-eval drift-followup operations` returned 4 adapter, 283 backend and 13 gate passes. Provider attempts remained zero. `make check e2e review-e2e demo-test platform-test` returned 20 explorer, 2 isolated database browser, 17 offline, 24 SDK, 6 vault and 19 platform passes. The platform suite includes a real PostgreSQL database and the actual hosted handlers, 864 frozen parity cases, private GitHub stubs and the browser account lifecycle. The follow-up automatic delivery check observed both an unknown normal return and a localised failure without its input. Local Blob tests use a substitute. The private GitHub connection uses a fine-grained browser token and has no OAuth integration. Neither CI nor this release provides independent human accuracy or hosted load measurements.

Production verification requires the same committed bundle on both aliases, the account and ingestion tests with synthetic credentials against the hosted database, the trace from the manual GitHub workflow and a separate synthetic encrypted backup. Keep real private GitHub credentials out of tests.
