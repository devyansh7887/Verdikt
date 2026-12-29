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
