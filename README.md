# Verdikt

Inspect a failed agent run, follow the evidence to an earlier action, and see when the record cannot support a diagnosis. Phase 1 runs entirely on local rules. No provider key is needed.

## Run on Apple Silicon

Use an Apple Silicon Mac with Git, Command Line Tools, python3 with pip, curl and make. The first setup downloads pinned dependencies. Chrome is needed for the browser tests.

```sh
cd /Users/devyansh/Desktop/Projects/VERDIKT/Verdikt
make up
make archive     # optional, requires the pinned Groundwork checkout
make smoke       # six synthetic traces and one fresh SDK lookup
make verify      # after archive jobs have had 10 seconds to settle
```

Open [Verdikt](http://127.0.0.1:5173/) and [API documentation](http://127.0.0.1:8010/docs). Use `make down` then `make up` to restart. Storage survives restart. Worker, API, PostgreSQL and Vite logs live under .local. To restart just the worker, stop its recorded PID with SIGTERM, wait for exit, then run `bash tools/services.sh`. Abandoned leases expire after 60 seconds.

The native bootstrap installs Python 3.12.12, Node 22.16.0 and PostgreSQL 17.12 into the workspace. PostgreSQL uses loopback port 55432 with SCRAM and 48 MiB shared buffers. Keep .env, .local and local screenshots private. The Vite proxy automatically exchanges the reviewer token for an eight-hour HttpOnly SameSite cookie. **Anyone with local access to port 5173 can view the runs.** Use only on a trusted single-user machine. Keep all listeners on loopback. Refresh after session expiry.

### What to inspect

- [Sphinx #8452](http://127.0.0.1:5173/#run/cf5781e707cb7017bb4357be44c7e3c1) — the patch applied. The reference passed 18/18 checks, the candidate passed 17/18. Inspect checks.apply and checks.independent separately. Tool arguments and decisions are absent.
- [SymPy #12092](http://127.0.0.1:5173/#run/f27069798e9ad811429176288f16cad4) — the historical check passed 44/44.
- [Sphinx #8268](http://127.0.0.1:5173/#run/01859b99d333a40a4fdcc2acfa72e5eb) — inspect the recovered tool.edit. Environment preflight failed, leaving the run outcome unknown.
- [Synthetic wrong target](http://127.0.0.1:5173/#run/00000000000000000000000000000001) — read timeout recovered, task permitted a.py, edit targeted b.py. Follow the highlighted evidence through submit.

### Data and decisions

1. FastAPI accepts OTLP/HTTP at POST /v1/traces with a bearer INGEST_TOKEN. Send application/json or application/x-protobuf and optionally gzip. The [OTLP 1.12.0 wire contract](https://opentelemetry.io/docs/specs/otlp/) uses hex IDs for JSON. The versioned allowlist in backend/app/ingest.py maps selected [GenAI attributes](https://opentelemetry.io/docs/specs/semconv/gen-ai/) with OTel Python 1.46.2. Metadata is the default. Only use X-Verdikt-Capture set to synthetic for safe synthetic payloads. Unknown attributes are dropped. Field redaction is best effort. Never send secrets or private reasoning. The SDK example emits metadata only.
2. SQLAlchemy transactions lock each trace in sorted order, preserve sanitized spans in JSONB, store immutable snapshots, and enqueue work before acknowledgment. Each changed batch advances one revision. Replays are harmless. Conflicts preserve the original. Limits are 4 MiB, 512 spans per batch, 2,000 per trace and 16 KiB per captured field. Zero timestamps are rejected on OTLP. Historical timestamps stay null.
3. The archive adapter reads Git blobs at b91ab7d8a241d04172f8a6e4b4c4bc75bcdacd54. It compares digests, checks model/task/target and attempt assignments, then matches patch digests to independent events and runtime reports. Guest events alone prove no result. Source order is completion order. Durations are local, never summed. No repository code runs. All historical results are unsigned development evidence. The pinned archive is the only JSONL importer in this phase.
4. A separate worker uses PostgreSQL SKIP LOCKED, a 10-second quiet period or 120 seconds for missing context, lease renewal every 20 seconds, and up to three attempts. A revision and lease token fence publication. Explicit links, adjacent declared steps and unique tool-call relations support ordering. Containment groups spans. The evaluator follows dependencies back from submit or finish, excludes recoveries and retains incomparable alternatives. Candidates are hypotheses. Only known synthetic constraints support semantic target checks. No general-purpose factual judge is active.
5. React renders a parent tree, stage findings, archived checks and excerpt links. The explorer drains cursor pages for local filtering. Regenerate client types with the server running using `export PATH="$PWD/.local/node/bin:$PATH"; cd frontend && curl -fsS http://127.0.0.1:8010/openapi.json -o openapi.json && npm run types`.

### Reproduce

```sh
export GROUNDWORK_REPO=/Users/devyansh/Desktop/Projects/Groundwork/groundwork
make migrate test-ingest test-worker test-rules
make test check
WITH_ARCHIVE=1 make e2e
```

Omit GROUNDWORK_REPO and WITH_ARCHIVE for offline tests without the archive. Run make smoke before browser tests. Each pytest invocation creates a separate temporary-use schema and exercises v1 then v2 migrations. These schemas remain in local PostgreSQL. The API tests use FastAPI TestClient. The smoke test sends actual network traffic from the Python SDK, receives the child before the root and checks revision 2. Browser tests use Chrome desktop and a 390px viewport. The offline-error test deliberately blocks a request.

The last full gate gave 58 pytest passes and six Playwright passes. Wrong target and exhaustion matched both unique synthetic targets. First errored span matched zero and last errored span matched one. The other fixtures yielded no_failure, insufficient_data, ambiguous and unknown. These are regression checks. They cannot measure human agreement or real-world accuracy.

### Container option and boundaries

Docker Compose is supplied but untested locally. Stop native services, provide random distinct hex POSTGRES_PASSWORD, INGEST_TOKEN and REVIEW_TOKEN in .env, then use `docker compose up --build`. It has a separate volume. The container build excludes the private checkout, so use native mode for Groundwork. No Docker socket, host repository mount or inference transport is needed. CI is manual and has not run remotely.

No automatic retention purge. The local DELETE endpoint requires reviewer cookie, matching confirm query, X-Verdikt set to 1 and direct reviewer bearer authorization. Independently imported runtime records remain separate. Human review, model judgment, study splits, signed receipts, public deployment and comparative reporting are outside this milestone. See STATUS.md for checks and next actions.
