# Can Verdikt find a wrong result when the tool reports success?

**432 of 576 silent faults located. No alarms on 288 successful runs.** The remaining 144 faults required private facts absent from the trace. This misses the 80% localisation goal. The run-level F1 of 0.857 and observed false alarm rate of 0% meet the 0.80 and 5% goals on this synthetic set.

For example, a tool reports that 35 × 3/2 rounds to 52. If it declares half-up rounding, the result must be 53. If it declares no rounding rule, 52 could be legitimate. This is why the checker requires a known operation and an exact argument and result shape.

## Reproduce

From the repository root after [setup](../README.md), with inference disabled, run the following.

```sh
export JUDGE_MODE=off VERDIKT_PAID_APPROVAL=false ALLOW_EXTERNAL_CONTENT=false
make contract-eval
bin/verdikt diagnose sdk_examples/silent-scale.json
bin/verdikt diagnose sdk_examples/silent-scale.json --synthetic
```

The first diagnosis withholds payloads and reports zero contract checks. With the synthetic fixture enabled, the contract candidate ends in `0002`. To see it in the local workspace, import this same file with **Include synthetic content** and follow **Inspect scale**. Only enable that option for synthetic data. The [public replay](https://verdikkt.vercel.app/) uses three separately authored examples.

## Method and boundaries

- The [detector](../backend/app/contracts.py) and sampling plan were committed in `a0e9b4a` before inspecting the new workflow implementations. A separate agent authored the [generator](../sdk_examples/fresh.py). The generator and [scorer](../tools/contract_eval.py) were committed in `a4dc810` before scoring. Both sides knew the same tool vocabulary and noise protocol. The workflows are new, the primitives are familiar, and this is an internal evaluation.
- Seed 713409 gives 48 families per workflow. Each has a clean success, a successful run with noise, and four single faults. Two interventions match each control's nuisance pattern. All consequential faulty calls return OK. Each submitted output is checked against original task inputs. The first divergent action on the dependency path from a matching passing twin supplies the location. [Generator checks](fresh-generator.md) cover validity and separation.
- All 864 cases round-trip through OTLP protobuf. The predictor sees sanitised observations without the family, target, intervention or true outcome. The harness rechecks every case without payloads. No contract can be checked in that mode.
- On the path to the sole terminal, check integer totals and products, nonnegative rational scaling with half-up rounding, a unique minimum or maximum, and retention of item counts regardless of order. The first upstream mismatch takes precedence over its downstream effects. Parallel independent mismatches yield ambiguity. Missing references, malformed fields, hidden checks, ties and truncated operands cannot supply a finding. New imports redact duplicate payload keys and reject ambiguous JSON envelopes. Earlier stored traces may already have lost duplicate keys during parsing.
- This check runs on demand in the CLI and authenticated detail response. It leaves stored worker attribution, release gates, review assignments and timing trials unchanged. It assumes the caller uses the declared tool semantics. The same name and shape with different business rules can yield a false alarm. A mismatch on a path alone does not prove causation. A clean check says nothing about unrecognised steps or bad input data.

## Comparison on the same traces

Exact localisation counts a missing or wrong action as a miss on a failed run. Detection counts any candidate as an alarm, even if it names the wrong action. Precision is undefined when there are no alarms.

| Method | Exact / 576 | Alarms on 288 controls | Run precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Tool contracts | 432 | 0 | 1.000 | 0.750 | 0.857 |
| Step before submission | 96 | 288 | 0.667 | 1.000 | 0.800 |
| First error | 0 | 144 | 0.667 | 0.500 | 0.571 |
| Last error | 0 | 144 | 0.667 | 0.500 | 0.571 |
| First unrecovered error | 0 | 96 | 0.667 | 0.333 | 0.444 |
| Stored rule algorithm | 0 | 0 | — | 0 | 0 |
| Lookup heuristic | 0 | 0 | — | 0 | 0 |
| Dependency heuristic | 0 | 0 | — | 0 | 0 |

All 432 contract candidates selected the injected action. Failure coverage was 75%. Step precision, recall and F1 were 1.000, 0.750 and 0.857. The [frozen scorecard](contract-results.json) includes every method, workflow, intervention, confusion matrix and paired delta. The make target checks the predictor hashes, population, predictions and scores. Timing varies by machine.

| Workflow | Exact | False alarms | Missing evidence for the 48 misses |
|---|---:|---:|---|
| Mosaic orders | 144/192 | 0/96 | Supplier's registered glaze |
| Radio playlists | 144/192 | 0/96 | Station's rotation schedule |
| Race qualifying | 144/192 | 0/96 | Clock calibration offset |

**The 75% is strongly determined by the design.** Each family deliberately contains three faults covered by the contracts and one hidden-policy fault. Repeating this design cannot estimate the share of real workflows with usable evidence. Resampling 144 whole families with replacement 2,000 times gives a paired top-1 gain of 58.33 percentage points over the predecessor, with a 95% interval of 56.42 to 60.24 points. Against the dependency baseline every resample gives +75 points because each family has the same contrast. Neither interval captures uncertainty about other workflows.

On the first local run, 864 calls to the detector on predecoded spans took 0.183 ms median, 0.209 ms p95 and 0.220 ms p99. A rerun during browser tests reached 0.353 ms p95. Treat these as machine-specific observations. This excludes OTLP decoding, database access, rendering and human diagnosis. There were zero model calls and no inference charges.

## Next test

Have an external application owner choose unseen workflows before seeing the detector. Capture versioned, authoritative policy inputs where permissible and pair the original trace with a copy withholding only those inputs. Include correct but surprising transformations, broken upstream data and parallel faults. Freeze adapters, case mix and adjudication before scoring. Publish both conditions, including abstentions and unsupported cases. Keep the [known regressions](contract-adapters.md) and [earlier transfer study](transfer.md) separate. This study adds no human labels or developer timings.
