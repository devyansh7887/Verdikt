# Alfred Desktop integration

## Acceptance criteria before measurement

A developer should be able to trace a decision made by another application without opening a personal profile or enabling external services. Run Alfred's real Java 21 tag extraction, eligibility check and, for eligible roles, scheduling policy from an immutable revision against fictional inputs. Disallow any source whose digest differs. Preserve actual call times and dependencies. Compare the final plan against independently specified policy examples. Include a paired intervention in which a busy slot is hidden from scheduling. Failure means the proposed plan violates the independent check. Excluding an unsuitable opportunity is a successful plan.

Require a real OTLP round trip through Verdikt's decoder and rules. Also test the authenticated API, PostgreSQL queue and worker in an isolated test schema. Record abstentions when presented with a different domain. Keep these synthetic examples separate from natural accuracy estimates and hidden evaluation sets. Never send a message or launch the outreach service.

## What ran

The [Java bridge](../sdk_examples/AlfredBridge.java) drives two policy classes from the unrelated Alfred Desktop outreach application. Their source comes from commit `6226b815737fbdcb54b095785671eba6c0c64145` using local Git blobs and the SHA-256 allowlist in [the adapter](../sdk_examples/alfred.py). A JDK 21 compiler runs with annotation processing disabled in a temporary directory. The bridge takes a fictional role and calendar read mode. It uses Alfred's `Matching.tags`, `Matching.evaluate` and, only for eligible roles, `Pacing.slot`. The bridge supplies the reservation reader and final plan. No Spring server, database belonging to Alfred, profiles, Gmail integration or live model is involved.

The bridge records each operation on the JVM monotonic clock anchored to wall time. Python converts the ordered events into OpenTelemetry SDK spans with explicit dependencies and encodes them as OTLP protobuf. The independent check compares the final plan with predefined policy examples outside Java. It supplies a run outcome for retrospective evaluation. All seven [blind methods](../backend/app/transfer.py) receive the same view with check labels removed and the same hypothetical failure on every run. No expected plan or read-mode flag is supplied to them.

## Reproduce locally

From the Verdikt root after native setup, use a trusted checkout containing the pinned revision and a JDK 21 installation. These example paths match the tested sibling layout. Use a different `JAVA_HOME` if necessary. The first command runs the bridge entirely in memory. The test requires the Verdikt database started by `make up`.

```sh
export ALFRED_REPO=../../Alfred-Outreach/Alfred-Desktop
export JAVA_HOME="$ALFRED_REPO/.tools/jdk-21.0.13.1+2/Contents/Home"
export JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false ALLOW_EXTERNAL_CONTENT=false
PYTHONPATH=backend:. .venv/bin/python -m sdk_examples.alfred
make test-alfred
```

The external checkout is a local prerequisite and its sources are absent from this repository. With `ALFRED_REPO` unset, the ordinary test suite skips the Java integration and runs the three negative tests. A supplied checkout with missing or changed sources fails the integration.

## Observed results

All times below are India Standard Time on Monday, April 6, 2026 in the synthetic scenario. The source calendar already contains 10:00. The independent check requires the earliest available time with 20 minutes of separation for eligible roles.

| Input | Expected | Observed | Spans | Retrospective result |
| --- | --- | --- | ---: | --- |
| Eligible backend opening | 10:20 | 10:20 | 6 | no_failure |
| Senior opening above the selected level | No proposal | No proposal | 4 | no_failure |
| Same eligible opening with a dropped reservation | 10:20 | 10:00 | 6 | unresolved |

The only intervention changes the bridge's **reservations** output from one occupied slot to an empty list. Restoring the busy slot repairs the conflict. The scheduling function returns a valid time for the list it receives. This exercises a bad handoff outside Alfred's scheduling policy. All calls complete successfully.

**All seven methods missed the initiating step on this one injected failure.** First error, last error, first unrecovered error, existing rules, lookup consistency and experimental dependency checking abstained on all three runs. The dependency check compares matching scalar fields across adjacent tools. This example loses a calendar entry inside a tool whose input and output are lists. The predecessor baseline selected scheduling on the failure and raised two false alarms in two controls. The comparison is a diagnostic example with one intervention. It cannot estimate production accuracy or the natural frequency of defects. A useful follow-up would evaluate an explicit contract for preserving calendar entries on fresh cases.

## Checks and scope

Tested locally with javac 21.0.13.1. The SDK example exited 0 and returned the three rows above. [Four integration and guard tests](../backend/tests/test_alfred.py) passed with the external checkout. The API accepted 16 spans and recognized all 16 as duplicates on replay. Each trace remained complete at revision 1. The test authenticated to the in-process FastAPI application, made its isolated PostgreSQL jobs due immediately, ran the real worker and compared the readback against direct evaluation. This bypasses network transport and the normal quiet period. The test uses its own schema and evaluator identity. It leaves the main trace library unchanged. The run produced a Starlette TestClient deprecation warning. Local Ruff and mypy checks passed. No paid inference was enabled.
