# Synthetic workflow holdout

## Acceptance before implementation

For every seed and positive family count, generate that many route-planning families and invoice-processing families. Each family contains five executions. Keep the workflow templates out of evaluator development. Separate spans from the evaluation-only case metadata and expose no outcome, check, variant, family, injection site or target field to the predictor. All actions use synthetic inputs. Require two passing controls and three failed single interventions per family, including faults with no local error status. Include irrelevant branches, successful retries and propagated errors. Vary the intervention site. Keep formula, graph and distraction parameters fixed in each intervention and its clean twin.

Establish correctness with an independent executable output check. Verify each injected failure by rerunning without the intervention and comparing action transcripts. Reject a failed clean twin, an ineffective intervention, an unexpected first difference, or an intervention outside the terminal dependency path. Verify deterministic generation, opaque unique identifiers, explicit dependencies, class counts, single-cause checks and evidence boundaries in automated tests. Never include these synthetic examples in a natural failure rate or a human study.

## How the cases work

| Workflow | Agent | Independent check | Interventions, one per failed run |
| --- | --- | --- | --- |
| Transfer | Combine two legs for each available hub, rank hubs by travel time, reserve and submit. | Enumerate the original connections. Require an actual reservation with matching duration and no faster connection. Generated total times are unique. | Request a nonexistent hub during reservation, substitute the runner-up during handoff to reservation, or select the runner-up during ranking. |
| Billing | Total an itemised basket, apply a coupon, add tax and submit integer cents. | Expand quantities and use decimal dollars with half-up rounding after discount and tax. Check the submitted cents. | Apply an invalid coupon, alter the subtotal at handoff to the coupon tool, or shift the decimal place during taxation. |

Each family has one clean control and another with a timeout followed by a successful retry, an unrelated preview cache failure, or both. The three failed executions use the same nuisance patterns as the controls. Across blocks of six families, nuisance pattern frequencies match between passes and failures. An invalid tool argument leads to downstream errors. The two silent interventions produce an accepted submission with incorrect content. A successful submission therefore says only that storage succeeded.

The generator replays each execution with the same pseudorandom input and noise configuration, removing the intervention. It requires a passing twin and a changed final result for every failure. The earliest changed action must match the scheduled tool and be an ancestor of submission. A local error in an unrelated branch supplies no target. The target ID and pass flag stay outside the normalised spans. Supply only one trace at a time to each predictor and keep the twins out of its context.

These checks establish the effect of a single programmed change under the simulated conditions. The agent and checker use separate algorithms in the same module. Both share the task specification and input data. There is no independent human adjudication. Simulated clocks encode ordering only. The imposed 60% failure rate, two short workflow templates and repeated task structure limit generalisation. Use whole families when estimating uncertainty. Once evaluated, retire these templates for future claims of unseen performance.

## Reproduce the integrity checks

With the local test database available through the project's setup, run the following from the repository root.

```sh
export PYTHONPATH=backend:. JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false
export DATABASE_URL="$(grep '^DATABASE_URL=' .env | cut -d= -f2-)"
.venv/bin/pytest -q backend/tests/test_holdout.py
.venv/bin/ruff check sdk_examples/holdout.py backend/tests/test_holdout.py
.venv/bin/mypy --ignore-missing-imports --explicit-package-bases sdk_examples/holdout.py backend/tests/test_holdout.py
.venv/bin/python - <<'PY'
from collections import Counter
from sdk_examples.holdout import cases
print(Counter((r.workflow, r.passed) for r in cases(77, 60)))
PY
```

All four checks exited 0. Five tests passed, Ruff passed and mypy found no issues. The seed 77 integrity run produced 180 failures and 120 passing controls per workflow. This count checks the generator only. Generator SHA-256 is `dcc6136834f8946b2d8115a6c807b5029332f4e70cac3b119cbb598a8e9139ca`.
