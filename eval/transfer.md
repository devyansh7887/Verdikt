# Can Verdikt localise a failure in an unfamiliar workflow?

**160 of 240 injected faults found with synthetic tool arguments and results. 80 of 240 with metadata alone.** The existing worker rules found zero exact targets on these two workflows. The experimental detector is available through the local CLI. The worker keeps its previous behaviour.

## Design

The [frozen predictor](../backend/app/transfer.py) and sampling plan were committed at `a7eacbb` before inspecting the workflows. A separate coding agent designed [the two programs and their executable checks](holdout.md) without using the predictors. Both sides knew the span format, retry conventions and requirement to preserve shared field names where meaningful. The generator and scorer were recorded at `2e4bac8` before scoring. The seed was 47192 and there was no training, calibration, tuning or exclusion on these workflows. This is a held-out synthetic stress test developed within this project. No outside researchers or human labels were involved.

Each workflow contains 40 generated task families. Each family contributes a clean pass, a noisy pass and three single-fault runs. Noise includes recovered timeouts and cache failures outside the submission path. Each failed run has a passing twin with identical inputs and noise. Separate output checks enumerate valid route choices or use decimal invoice arithmetic. The first different action must match the intervention and reach submission. This establishes a unique target under the simulation assumptions. Across the 400 runs, 240 failed by design. The sample cannot estimate natural prevalence.

All seven methods see one trace at a time. A field allowlist removes private labels, the evaluator sees the same hypothetical failed outcome for every trace, and only the scorer sees reference targets. Prediction finishes before the join. Reversing span order and adding privileged metadata left every prediction unchanged. [Hashes](transfer.sha256) bind the classifier code. The [aggregate report](transfer-results.json) includes the population, generator and prediction digests. Repeated runs are regression tests. Retire these templates for future generalisation claims.

## Results

A method predicts failure when it names any action. An abstention on a failure counts as a miss. Top-1 requires the specific injected step. A wrong step on a failed run is a run-level true positive and both a missed target and a spurious step. At step level only the injected action is positive. This measures selection of the initiating step, even when a downstream symptom also failed. A dash means no predictions.

| Method | Exact step / 240 | Run TP / FP / FN / TN | Run precision | Run recall | Run F1 | False alarms / 160 passes | Step precision | Step recall | Step F1 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| First error | 54 (22.5%) | 160 / 80 / 80 / 80 | 66.7% | 66.7% | .667 | 80 (50%) | 22.5% | 22.5% | .225 |
| Last error | 0 | 160 / 80 / 80 / 80 | 66.7% | 66.7% | .667 | 80 (50%) | 0% | 0% | 0 |
| First unrecovered error | 80 (33.3%) | 132 / 52 / 108 / 108 | 71.7% | 55.0% | .623 | 52 (32.5%) | 43.5% | 33.3% | .377 |
| Direct predecessor of submission | 120 (50.0%) | 240 / 160 / 0 / 0 | 60.0% | 100% | .750 | 160 (100%) | 30.0% | 50.0% | .375 |
| Existing rules | 0 | 0 / 0 / 240 / 160 | — | 0% | 0 | 0 | — | 0% | 0 |
| Existing lookup check | 0 | 0 / 0 / 240 / 160 | — | 0% | 0 | 0 | — | 0% | 0 |
| Experimental dependency check | 160 (66.7%) | 160 / 0 / 80 / 160 | 100% | 66.7% | .800 | 0 | 100% | 66.7% | .800 |

The new method looks back from a single terminal step. It ignores recovered errors and disconnected actions. It considers linked execution errors, existing rule findings and disagreements between a tool's scalar argument and same-key values from successful direct dependencies. It abstains on competing earliest candidates. A successful step can pass incorrect information downstream without an error status.

| Intervention | Route planning | Invoice processing | Correct / failed |
| --- | --- | --- | ---: |
| Invalid argument followed by an error | Nonexistent hub | Invalid coupon | 80/80 |
| Silent change between tools | Hub replaced during reservation | Subtotal changed before discount | 80/80 |
| Silent computation or selection error | Second-best hub chosen | Wrong divisor in tax calculation | 0/80 |

Each workflow scored 80/120. The experimental method found 160/240 targets with no incorrect IDs, 80 missed targets and 2,024 true negative actions. Its coverage was 66.7%. Zero false alarms here depends on the controls. In a separate [counterexample](../backend/tests/test_transfer.py), passing a distance of 2 km to the next tool as 2,000 metres causes a false alarm. Shared names alone cannot establish unchanged units. The [Alfred intervention](alfred.md) also exposed a missed list omission.

### Uncertainty

Resample the 80 whole families in matched pairs across methods, with replacement, 2,000 times at seed 290921. The experimental method improved top-1 by **44.2 percentage points** over first error (95% percentile interval +40.8 to +47.5), and **16.7 points** over the terminal predecessor (+12.9 to +20.4). Zero invalid replicates. These intervals quantify variation among the generated families only. Every family has the same three fault types, making some intervals degenerate. Two templates cannot represent population-level uncertainty. Noise patterns cycle every six families and are slightly imbalanced over the predeclared 40. No additional families were selected after measurement.

## Cost and capture

[Timing measurements](transfer-latency.json) on local Apple Silicon, Python 3.12.12, cover 6–8 spans per trace. After warm-up, five interleaved passes over all 400 traces produced 2,000 calls per path. The table includes input filtering. Peak allocation is the median of a separate 400-call tracemalloc pass. It excludes native allocations and resident process memory.

| Path | Median wall | p95 wall | p99 wall | Median CPU | Median peak Python bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Input filtering alone | 90.8 µs | 131.8 µs | 140.4 µs | 91 µs | 2,982 |
| Filtering and existing rules | 116.8 µs | 160.2 µs | 172.8 µs | 117 µs | 9,840 |
| Filtering and experimental dependency check | 133.8 µs | 179.5 µs | 193.0 µs | 134 µs | 12,020 |

Median paired added wall time was 16.5 µs versus rules. No inference requests or provider fees. These measurements exclude agent execution, database and worker queue waits, browser rendering and human diagnosis time.

After the primary study, a [paired OTLP replay](transfer-capture.json) encoded the same 400 traces to protobuf and passed them through Verdikt's decoder. With safe synthetic capture all seven predictors reproduced their selections. The experimental method took 248.5 µs median and 310.2 µs p95 including decode. Under default metadata capture it took 105.8 µs median and 133.5 µs p95, finding 80/240 with zero false alarms. It lost the ability to compare arguments. The input wire bytes were identical in both passes. These numbers measure local decoding and diagnosis, with no network or queue. Avoid sending sensitive content to obtain richer traces.

## Reproduction

After native setup run from the repository root.

```sh
make transfer-eval drift-study
bin/verdikt diagnose fixtures/wrong-target.json --synthetic
```

The first command compares exact scores and hashes, then writes fresh measurements under `.local/transfer/`. Time and allocation values vary by run. Use `--protobuf` with a binary file. The CLI accepts a single complete trace up to 4 MiB and prints candidate IDs only. Omit `--synthetic` to withhold task and tool payloads. The CLI validates parent and dependency references before running the experimental method. The underlying predictor assumes normalized, structurally valid input.

For a separate integration test see [Alfred Desktop](alfred.md). For monitor sensitivity and false alarms see the [controlled drift study](drift-study.md).
