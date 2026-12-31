# Known-failure regression checks

## Acceptance before implementation

Developers can explicitly adapt three known schemas for the frozen tool-contract detector. Require a unique minimum for a time-based hub choice, integer half-up rounding in an inclusive tax total, and preservation of every busy calendar entry, including repeats. Accept only the approved synthetic workflows and the pinned Alfred bridge. Check copies of sanitised spans without outcome or target fields. Reject ambiguous or malformed inputs. Keep the original source spans, benchmark predictions, detector and worker defaults unchanged.

Re-run all 400 old transfer executions and report the 80 previously missed choices and tax errors, the other 160 failures and all 160 passing controls. Independently replay the two Alfred controls and dropped-reservation example through real Java and OTLP. Treat these as development regressions because their faults were already known during adapter design. Do not pool their results with fresh workflow measurements.

## Observed on the known examples

The opt-in adapter localised 80 of 240 injected faults (33.3% overall) and raised no alarms on 160 passing controls. All 80 hits were in the two targeted fault families. This is a diagnostic replay with access to the workflow specification. The original blind results remain unchanged.

| Old transfer cases | Runs | Runs with a contract checked | Alarms | Exact localisations |
|---|---:|---:|---:|---:|
| Wrong hub | 40 | 40 | 40 | 40 |
| Wrong tax total | 40 | 40 | 40 | 40 |
| Invalid reservation | 40 | 40 | 0 | 0 |
| Invalid coupon | 40 | 0 | 0 | 0 |
| Incorrect handoff | 80 | 80 | 0 | 0 |
| Clean and noisy controls | 160 | 160 | 0 | — |

The hub check compares a returned ID to the shortest duration in the supplied table. It cannot tell whether the table itself is right. The tax check compares the total in cents to the net multiplied by (100 + tax percent) / 100, rounded half up. It cannot validate the incoming net. An invalid coupon prevents the tax step from returning a usable result.

The local Alfred Desktop replay compiled the pinned Java policies at revision `6226b815737fbdcb54b095785671eba6c0c64145` and decoded all three synthetic OTLP traces. The adapter flagged the omitted reservation at `reservations`. The eligible control preserved the calendar and the ineligible control skipped the calendar check. Neither raised an alarm. Only the bridge's UTC whole-second calendar lists are supported. A missing reservation cannot be detected if the source list is absent or already incorrect. These three executions do not measure production accuracy.

## Reproduce offline

From the repository root with the project dependencies installed, run the following commands. Set `ALFRED_REPO` to a local Alfred Desktop checkout containing the pinned commit and `JAVA_HOME` to JDK 21 for the optional Java replay. Without those, omit `--alfred` and the Java test skips when `ALFRED_REPO` is unset.

```sh
export PYTHONPATH=backend:. JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false
.venv/bin/python -m sdk_examples.contract_adapters --alfred
.venv/bin/pytest --noconftest -q backend/tests/test_contract_adapters.py
```

The local run with Java passed 14 tests. The adapter only accepts decoded spans from the listed synthetic service and scope pairs. Service and version fields identify a schema, so callers must still trust the source. No inference provider, network access or database is needed.
