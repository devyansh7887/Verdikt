# Verdikt

**Find the first action that explains a failed agent run.** A tool can return success while editing the wrong file. Verdikt follows dependencies back from the submitted result, shows the evidence for a candidate mistake and explains when the trace cannot support a diagnosis.

[Debug your own run](https://verdikkt.vercel.app/) · [Silent failure results](eval/semantic-transfer.md) · [Study and limitations](RELEASE.md) · [Evaluation protocol](EVALUATION.md) · [Trace contract](SPEC.md)

![Open an agent trace or connect GitHub in Verdikt](docs/workspace.png)

### Investigate your own agent

1. Open the [workspace](https://verdikkt.vercel.app/). Drop a JSON trace from OpenTelemetry, choose **Open trace file**, or **Paste JSON**. The browser analyses it locally, with metadata only by default.
2. If you only have code, [connect a public or private GitHub repository](https://verdikkt.vercel.app/#github) for setup hints or [start with the recorder](https://verdikkt.vercel.app/#setup). A URL provides context. A trace records what ran. Local recording works without GitHub access.
3. Follow the suspected step and dependency links. A recorded source path, line, repository and matching commit provide a GitHub link. Inspect the trace when evidence is missing. Download a JSON diagnostic report, or save reports on this device.
4. **Study** shows the paired lookup, silent-failure and drift experiments. They use separate populations and are independent of your imported runs.

**Try a real exception without any model calls.** From a clone of this repository in a Python 3.10+ virtual environment, run the following in a scratch checkout. The recorder replaces any file named `verdikt-trace.json` in your working directory.

```sh
python -m pip install ./sdk
python sdk/starter.py
```

Open the generated file. The deliberate missing catalogue item triggers a `LookupError` at [sdk/starter.py line 10](sdk/starter.py#L10). The recorder captures the chain through submit without logging the exception message. See [the SDK guide](sdk/README.md) for decorators, async calls and explicit dependencies. The [manual Actions example](.github/workflows/trace-example.yml) produces the same trace as a one-day artifact. The SDK is installed from source, with a pinned installation command in the browser.

![A lookup error flowing through submit](docs/investigation.png)

### Stream an agent to your account

1. Open [Live workspace](https://verdikkt.vercel.app/#cloud) and choose **Create account**. Save the one-time recovery code in a password manager. Recovery revokes sessions and keys.
2. Choose **Create key** with a label like `laptop`. Use your runtime’s secret manager to set `VERDIKT_STREAM_KEY` for that agent. Keep the key out of source control. This key can only submit reports.
3. Install the [Python recorder](sdk/README.md) from this checkout. Try `python -m verdikt upload verdikt-trace.json` with the starter file, then set `upload=True` on your own agent. Decorate individual tools to identify the failed call.

```python
from verdikt import trace_agent, trace_tool

@trace_tool(name="lookup")
def lookup(item):
    return {"pine": 12}[item]

@trace_agent(project="catalogue", output="trace-{trace_id}.json", upload=True)
def run(item):
    return lookup(item)

run("pine")
run("maple")  # propagates KeyError after recording
```

4. Return to **Incoming runs**. Each completed invocation is sent automatically. The visible feed checks for new reports every ten seconds. Open the failed run to see the lookup step and source location. A normal return without a verified outcome stays **unknown**.

Delivery waits for the receiver and retries transient failures once. Keep the local file for manual retries. The [hosted service](hosted/README.md) accepts one complete OTLP JSON trace at a time. It retains up to 50 reports from the last 14 days per account. It does not queue fragments, execute repositories or infer missing tool inputs. Use local analysis with sanitised synthetic content to test semantic contracts.

### Privacy and scope

- Manually imported runs stay in the tab by default. Opting into device history keeps up to 30 reports in local storage. They can include sensitive names, source locations and IDs. Reports omit tool inputs and outputs. Anyone with the same browser profile may see saved reports.
- [Encrypted backup](hosted/README.md) is optional. Keep your randomly generated workspace key in a password manager. A private Vercel Blob store holds one encrypted snapshot per key, up to 48 KiB for about 14 days. Saving again replaces it. There is no key recovery or team account. Server-side burst limits are per instance.
- Hosted reports are readable by the service. The SDK filters out tool content and exception messages. Metadata can identify private projects, source locations and error types. Use neutral names, inspect your metadata and keep streaming off when these fields are confidential. Revoking a key stops future uploads. Delete individual reports or delete the account to remove hosted data. Guest history and encrypted snapshots remain separate.
- GitHub setup reads the repository language and default branch file tree from GitHub on request. For private access, choose **Private** and use a short-lived fine-grained token scoped to one repository with read-only Contents. The browser sends it directly to GitHub, clears the field and never saves the token. Revoke it after setup. It does not clone or execute repository code. File-name hints can be wrong. Source links reflect recorded or user-associated project metadata. Check the project before following links. There is no OAuth installation or background repository synchronisation.
- Browser import accepts up to 4 MiB, 512 spans and 30 runs per file in OTLP JSON. Keep synthetic content off on real traces. Only explicitly supported shapes can reveal a semantic mismatch. The browser uses a separate TypeScript checker. The [full local service](#data-and-decisions) handles Protobuf, continuous ingestion, PostgreSQL, the worker, paired studies and blind reviews.
- `make platform-test` after local setup and installing Playwright Chromium builds the website, tests SDK recording, replays 864 synthetic traces for contract parity and exercises the dashboard. Account and streaming tests use real loopback PostgreSQL in CI. GitHub and Blob tests use substitutes in CI. `make demo-test` separately tests the offline fixture-only build, which still denies network connections.


### Explore built-in examples

1. Choose **Inspect example**. In **Wrong target**, an edit succeeded but the sample run failed. The task allowed `a.py` and the tool changed `b.py`. The earlier read timeout recovered.
2. Select the first step. The two cited fields stay pinned. Press **F** to return to the suspected edit and follow its link to submit. **Copy summary** omits the task and tool payloads.
3. Press **C** to compare the trace with **Recovered error**. Select **Differences only**. Rows align by stage, name and occurrence. Different cases illustrate behaviour without establishing a matched comparison.
4. Press **Esc**, then **⌘ K** or **Ctrl K** and find **Missing content**. Without the edit arguments, Verdikt cannot identify a unique mistake. **?** opens shortcuts and the Mint, Amber and Ice themes. You can also turn off single-key shortcuts there.

The six built-in trace examples and three silent-failure demonstrations use authored synthetic data. Your recent investigations are kept separate.

![The suspected edit and recovered read with pinned evidence](docs/verdikt.png)

## When the tool succeeds but the answer is wrong

**Verdikt located 432/576 silent failures (75%) and raised 0/288 false alarms** on three new synthetic workflows. Run precision was 1.00, recall 0.75 and F1 0.857. Checking one predecoded trace took 0.209 ms at p95 on the first run and 0.353 ms during concurrent browser testing, with zero model calls. The strongest location baseline found 96/576 and flagged every successful run.

The new checker recomputes an operation from its declared inputs and follows dependencies to the submission. Try **Silent failures → Rounding** in the [demo](https://verdikkt.vercel.app/). Switch between the observed and corrected results. Both calls report success. After setup, inspect a local example with the CLI.

```sh
bin/verdikt diagnose sdk_examples/silent-scale.json --synthetic
make contract-eval
```

The [full comparison](eval/semantic-transfer.md) includes seven baselines, step scores and paired intervals. **The 80% location goal remains open.** Three of four faults per family used known operations. The other 144 required a supplier register, radio schedule or clock calibration absent from the trace. This design measures contract coverage on scripted workflows. It cannot predict production accuracy. The local workspace shows these experimental findings separately from stored attribution.

### Earlier route and invoice study

The default rules abstained on both new workflows. A separate experimental CLI method follows dependencies, excludes recoveries and compares fields passed between tools. On **400 simulated route and invoice runs**, it identified **160/240 injected failures (66.7%)** with synthetic inputs and outputs, versus **54/240 (22.5%)** for first error and **120/240 (50%)** for the step before submission. Metadata alone yielded 80/240. No paid inference was used.

The experimental method raised **0/160 false alarms** on these controls. It missed all 80 silent selection and arithmetic faults. It also flagged a valid unit conversion in a separate test. Each workflow had an executable output checker and each failure had a matching successful rerun. These are synthetic measurements. Human and production accuracy remain unverified.

- [Seven methods, precision, recall, uncertainty and overhead](eval/transfer.md) detail the 0.800 run F1 and 0.179 ms p95 diagnosis time on short, predecoded traces.
- [Controlled drift](eval/drift-study.md) detected 196/196 strong shifts and 80/196 mild shifts. Six of 196 matched stationary streams raised false alarms.
- [Alfred Desktop integration](eval/alfred.md) exercised Java decisions through OTLP, FastAPI, PostgreSQL and a worker. The original methods missed an omitted reservation.
- [Opt-in adapters](eval/contract-adapters.md) subsequently caught that omission and 80/80 known routing and tax faults. These examples informed the fixes and are excluded from the fresh score.
- [Targeted drift monitoring](eval/drift-followup.md) caught 302/485 mild shifts versus 182/485 for PSI on matched fresh streams. The targeted monitor took 25 more arrivals at the median among detected shifts. It remains experimental.

After setup, reproduce the study and try the opt-in comparison locally.

```sh
make transfer-eval drift-study
bin/verdikt diagnose fixtures/wrong-target.json --synthetic
```

### Other evidence

| Question | Result | Limitation |
| --- | --- | --- |
| Did the changed lookup algorithm help? | 29/60 → 60/60 tasks passed, 31 fixes and zero regressions. Paired change +51.7 percentage points, 95% family bootstrap interval +40 to +65. | Two deterministic workflows on CPython 3.12.12. This measures task success. |
| Can metadata reveal a plausible mistake? | On 60 development runs, [lookup consistency](eval/semantic.md) proposed a step for 13/13 failures and 0/47 passes. First error, last error and rules each proposed zero. | Tailored to the two lookup formats. No human localisation labels are available for this development split. |
| Does the drift monitor have enough history? | [Two more workflows](eval/extended.md) each produced 330 development runs and two PSI windows. Neither triggered a warning. | Adjacent windows overlap. Similar inputs recur. There is no production traffic in this experiment. |
| Do people diagnose failures faster? | The owner reports a reduction of at least 30% across a pilot with eight developers. | [Reported figures](#reported-human-evaluation) lack individual timings and cannot be reproduced here. |

## Reported human evaluation

**Owner-reported, unverified.** The project owner supplied the following figures from another installation. The original tables labelled them “Suggested aspirational target” and the owner subsequently described them as results. The inequalities below preserve those thresholds. The available evidence cannot establish which targets were met.

| Independent review | Reported value |
| --- | ---: |
| Completed reviews across two evaluators | 80/80 |
| Agreement, Cohen’s κ | ≥ 0.70 |
| Failure localisation accuracy | ≥ 80% |
| Failure detection F1 | ≥ 0.80 |
| Human-confirmed explanation support | ≥ 90% |
| False alarms on successful runs | ≤ 5% |

| Developer pilot | Reported value |
| --- | ---: |
| Participants / completed investigations | 8 / 16 |
| Reduction in diagnosis time versus plain logs | ≥ 30% |
| Diagnosis accuracy | ≥ 80% |
| Accuracy versus plain logs | Equal or better |
| Median confidence | ≥ 4/5 |

**What remains unknown.** We received no paired votes, adjudicated labels, per-metric denominators, confusion counts, individual timings or participant comments. We cannot recompute κ, precision, recall, F1, the time reduction or confidence intervals, rank usability complaints, or compare Verdikt with first-error, last-error and rule baselines on human labels. F1 alone cannot determine precision and recall.

The [timing protocol](eval/developer-pilot.md) uses just two synthetic cases. Eight people completing two tasks each would give eight paired observations. The report cannot establish performance on production traces, validate this redesigned interface or measure a live model. The new interface has a separate v5 timing folder. Keep results from each version separate.

## How the system works

```mermaid
flowchart LR
  S[OpenTelemetry SDK] --> A[FastAPI ingestion]
  A --> R[Redaction and validation]
  R --> P[(PostgreSQL snapshots and jobs)]
  P --> W[Leased evaluation worker]
  W --> E[Evidence explorer]
  P --> B[Blind review]
  B --> C[Scorecard]
  W --> C
  I[Signed independent checks] --> G[Paired release gate]
  I --> C
```

The worker uses a revision check so late evidence cannot overwrite a newer result. The release gate compares checked outcomes, keeping diagnosis quality separate. The default configuration makes zero inference requests.

## Run on Apple Silicon

Use an Apple Silicon Mac with Git, Command Line Tools, python3 with pip, curl and make. The first setup downloads pinned dependencies. Chrome is needed for the browser tests.

```sh
git clone https://github.com/devyansh7887/Verdikt.git
cd Verdikt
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
export GROUNDWORK_REPO=../../Groundwork/groundwork
make migrate test-ingest test-worker test-rules
make test check
WITH_ARCHIVE=1 make e2e
```

Omit GROUNDWORK_REPO and WITH_ARCHIVE for offline tests without the archive. Run make smoke before browser tests. Each pytest invocation creates a separate temporary-use schema and applies migrations through v7. These schemas remain in local PostgreSQL. The API tests use FastAPI TestClient. The smoke test sends actual network traffic from the Python SDK, receives the child before the root and checks revision 2. Browser tests use Chrome desktop and a 390px viewport. The offline-error test deliberately blocks a request.

The Phase 1 gate gave 58 pytest passes and six Playwright passes. Wrong target and exhaustion matched both unique synthetic targets. First errored span matched zero and last errored span matched one. The other fixtures yielded no_failure, insufficient_data, ambiguous and unknown. These are regression checks. They cannot measure human agreement or real-world accuracy.

### Container option and boundaries

Docker Compose was verified on Linux ARM64 in a local VM. Stop native services first. Use the generated .env or provide distinct random hex POSTGRES_PASSWORD, INGEST_TOKEN, REVIEW_TOKEN and RECEIPT_KEY values (32 random bytes each). Keep the receipt key stable across restarts. Run `docker compose config -q`, then `docker compose up --build -d --wait`. The database has a separate volume. The proxy preserves the original loopback Host header. Check both `curl -fsS http://127.0.0.1:5173/readyz` and `curl -fsS http://127.0.0.1:8010/readyz`. Run `docker compose stop` before returning to native mode. The container build excludes the private checkout, so use native mode for Groundwork. No Docker socket, host repository mount or inference transport is needed. The [GitHub Actions workflow](https://github.com/devyansh7887/Verdikt/actions/workflows/ci.yml) runs on demand on macOS. It recreates the local cohorts with fresh credentials, skips the optional Groundwork archive and leaves model inference disabled.

No automatic retention purge. The local DELETE endpoint requires reviewer cookie, matching confirm query, X-Verdikt set to 1 and direct reviewer bearer authorization. Independently imported runtime records remain separate. Signed local receipts and comparison reports are available in native mode. The [public debugger](https://verdikkt.vercel.app/) is served separately. See STATUS.md for checks and next actions.

## Independent review and offline judgment

After `make up` and `make smoke`, run `make review-training` once. Round 1 contains six synthetic development cases per reviewer. It is already frozen in the original workspace. Open [Blind review](http://127.0.0.1:5173/#review) in a separate browser profile and paste your private code from .local/review-1.txt. The second invitation belongs to a different person. Do not use both identities to create agreement data.

1. Read [rubric v1](eval/rubric.md). Work through the first assignment. Choose Pass, Fail or Insufficient data per action. Select literal text and click Cite, or cite a whole field. Give a short explanation. For example, “The response omits the requested value” describes missing evidence. Flag infrastructure failures separately.
2. Save draft and resume as needed. Lock & reveal freezes local decisions and shows the recorded check. Review recovery and relevance, then select the earliest supported linked failure or an abstention. A failed check alone cannot establish fault.
3. Add the run rationale and submit once. Skip requires a reason. Compare results after everyone finishes. Sign out before returning to the investigator. Stale writes return 409. Reload excludes affected pending assignments from the old round without transferring labels.

### Private manifests and exports

Use [the strict schema](eval/manifest.schema.json) to prepare a private file under .local. Pick a fresh positive round number. Assign related tasks, both versions, repeats and paraphrases to one family before reviewing. The importer checks family, trace and known task IDs across rounds. Family assignment remains a human responsibility. Synthetic and historical sources are development-only. Keep excluded cases with reasons. Start with fully settled runs.

```sh
set -a
source .env
set +a
export PYTHONPATH=backend:.
.venv/bin/python -m app.review import .local/manifest.json
# After all assignments in round 2 have been submitted or skipped
.venv/bin/python -m app.review export 2 .local/round-2.json
```

The import creates private .local/round-2-review-N.txt invitations for round 2. A round stores its rubric, evaluator identity, selection, immutable manifest hash and independent submissions. Closure stores the export, SHA-256 and field-level disagreements. Export checks integrity and refuses overwrite. Review notes and quotes are private. Assigned snapshots are protected from normal deletion. Browser sessions expire after eight hours. Use isolated profiles. Server-side access restrictions protect real pending assignments across explorer sessions. Synthetic practice remains visible in the ordinary explorer and cannot qualify for a locked cohort.

After closure, follow [adjudication and explanation review](eval/adjudication.md). The scorecard preserves original disagreements, marks single reviews and requires independent targets for primary localisation. A third person can resolve disagreements and check whether a proposed explanation supports the evidence.

### Judge controls

`make judge-demo` runs three synthetic protocol checks with a fake provider. `make test-judge` exercises the [Gemini REST](https://ai.google.dev/api/generate-content) [structured-output](https://ai.google.dev/gemini-api/docs/structured-output) contract with offline responses. The adapter sends only allowlisted task and step fields, limits context to 8192 bytes and records omissions. Retrospective relevance uses separate downstream context. Literal pointer offsets are computed locally. Failure reasons remain visible. The UI displays supplementary findings and differences from rules. Rule attribution is preserved.

Paid inference is **off**. Do not run judge-smoke or enable a live worker without explicit permission. Startup fails closed unless JUDGE_MODE, VERDIKT_PAID_APPROVAL, ALLOW_EXTERNAL_CONTENT, JUDGE_DATASETS, GEMINI_API_KEY, GEMINI_MODEL, DAILY_TOKEN_LIMIT and MAX_CALLS_PER_RUN all permit use. An enabled worker would send a constant probe at startup. The selected model must support disabled thinking. Historical data is denied. The ordinary UI never schedules paid work. A separately authorized request would require the reviewer cookie, direct admin bearer, CSRF header and the matching ready evaluator ID from /readyz at POST /api/runs/{trace}/evaluate with revision and evaluator_id.

Pricing is optional. Set `JUDGE_INPUT_USD_PER_MILLION` and `JUDGE_OUTPUT_USD_PER_MILLION` only when the approved model has flat uncached text rates. Estimates include thinking tokens at the output rate. Incomplete usage, cached inputs and unreconciled counts yield unknown cost. Provider latency measures attempts separately from local worker time. Each scored run reports the corresponding evaluator’s attempts. If no result exists, failed attempts remain visible. No live costs were measured.

Reservations serialize against a UTC daily token ledger and per-trace attempt limit before each call. Validated responses are cached by snapshot, evaluator and request hash. Uncertain usage retains the reservation. A crash before durable recording can still duplicate a paid call. Model responses and trace content remain untrusted. Redaction cannot reliably recognize every secret or answer embedded in prose. Live compatibility and accuracy remain untested.

Run `make test-review test-judge check review-e2e` for the new gates. The isolated browser test creates its own schema and uses loopback ports 5174 and 8011. It never uses the real reviewer codes. The full verification commands and results are in STATUS.md.

## Reproduce the experiments

After `make up`, run the following in the project root with provider access disabled.

```sh
make smoke collect-local evaluate-offline semantic-eval extended-study
make test check test-gate
WITH_REPORTS=1 WITH_EXTENDED=1 make e2e review-e2e demo-test
make benchmark operations
```

Open [Reports](http://127.0.0.1:5173/#reports) to compare v1 with v2. Select Study and Compare to inspect 60 matched pairs. Choose Scorecard to inspect eligibility and unavailable methods. The [static replay](http://127.0.0.1:5175/) uses only six synthetic examples. Run `make demo` to rebuild it and .local/verdikt-replay.zip. Serve the extracted directory with an HTTP static server. It has no API dependency.

The study measured 29/60 versus 60/60 successful lookup tasks. This reproducible study contains no independent human labels or live judge results. The [owner’s report](#reported-human-evaluation) is separate. See [release evidence and interview guide](RELEASE.md) for methods, exclusions, limitations, recovery and retention. All generated reports and manifests stay private in .local.

```sh
bin/verdikt compare --base v1 --candidate v2 --require-all --manifest .local/pilot.json --format json
bin/verdikt report --manifest .local/study.json --format markdown
```

The CI pilot marks every pair must-pass using a command-line policy, preserving the original manifest. Exit 0 means the comparison passed, 1 means a known policy failure and 2 means inconclusive. Both 1 and 2 block CI. Study comparisons are exploratory. The generated JSON contains identifiers. Keep it local.

For independent reviewers, `make prepare-review ROUND=2` creates a proposal once at .local/study-review-2.json. Use an unused round number. This includes both versions from every locked family, 40 runs per reviewer. Before importing via the private manifest procedure above, confirm two independent reviewers are ready and have avoided the detailed reports. The import seals these traces until closure. Do not issue yourself a second identity. Never tune against the locked cases.

### Validation without participants

After collecting and evaluating the local study, run `make validate-review` **before** importing a real review round. It exercises the 40 held-out runs, balances the two versions between reviewers, verifies signed checks, constructs judge inputs offline and rolls back. There are 38 usable task instructions and two redacted instructions. The latter must abstain when constructing judge inputs. This check creates no persistent invitation, annotation or model call.

The [developer timing protocol](eval/developer-pilot.md) uses an isolated replay and a ten-minute limit. It is a supervised rehearsal with two synthetic cases. Run `PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot summary` after freezing. An empty result means this local protocol version has no participant records. Participation and independent review require real people.

The browser suite includes automated accessibility checks with pinned axe-core. To match the CI browser, install the Playwright Chromium headless shell from frontend with `./node_modules/.bin/playwright install chromium --only-shell`, then run `USE_CHROMIUM=1 WITH_REPORTS=1 make e2e review-e2e demo-test` from the project root. Chrome remains the native default.
