# Controlled drift study

## Protocol and acceptance criteria fixed before measuring

This stress test injects distributions of synthetic evaluator outputs into the same population stability index (PSI) calculation used for Verdikt reports. It measures the monitor's response to a changed mix of findings. No traces, reviewers or model calls enter this simulation. Production reports must continue excluding synthetic rows.

1. Freeze 200 independent pseudorandom streams with integer seeds 290921 through 291120 inclusive. Reuse the same uniform draws across scenarios within a seed. Every stream has 800 arrivals. Use the first 200 to fix the reference and monitor every 25 arrivals starting at 300 with a trailing 100. Keep the existing seven bins, 0.5 smoothing, strict threshold of 0.20 and two-window warning and clearance rule.
2. The reference distribution assigns 10% to tool misuse, 5% to incomplete evidence, 3% to hallucination, 3% to retry exhaustion, 2% to goal drift, 2% to other failures and 75% to no failure. Keep this mix through arrival 400. Then transfer probability from no failure to tool misuse for 200 arrivals. Test zero (stationary), +10 percentage points (mild), +40 points (strong), a linear rise from +0.2 to +40 points (gradual) and +40 points for only 25 arrivals (transient). Separately transfer 40 points to incomplete evidence for 200 arrivals. Revert to reference after each injection.
3. Report active alerts at 400 separately. Exclude these seeds from onset comparisons in **every** scenario. Count first warnings during the common 401–600 observation period. Use the stationary rate over this period as a matched false alarm control. Also count seeds with any warning anywhere in stationary monitoring. Lag is arrivals after 400 until first warning among detected streams. A transient warning after arrival 425 is delayed.
4. For streams with a new warning, report first clearance within 200 arrivals of reversion among warnings active at reversion. Count delayed warnings separately. Report counts and median lags, with missing values for empty denominators. Test known window boundaries, production parity, deterministic reproduction, pre-existing alerts, transient delays and missed or uncleared warnings. Retain negative results. No threshold tuning or merge gate.

## Observed response

The monitor caught all 196 eligible strong shifts and missed 116 of 196 mild shifts. Across the entire 800-arrival stationary experiment, 19 of 200 streams (9.5%) raised a warning at least once. Four streams had an active warning at arrival 400. Among the remaining 196, six stationary streams raised a warning during the matched observation period (3.1%).

| Injection | New warnings | Median lag | Cleared / active at reversion | Median clearance lag | Excess over stationary, percentage points (95% interval) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Stationary | 6/196 (3.1%) | 75 | — | — | — |
| Mild | 80/196 (40.8%) | 125 | 54/54 | 50 | +37.8 (31.1 to 44.9) |
| Strong | 196/196 (100%) | 75 | 194/196 | 100 | +96.9 (94.4 to 99.0) |
| Gradual | 195/196 (99.5%) | 150 | 192/194 | 100 | +96.4 (93.4 to 99.0) |
| Transient | 48/196 (24.5%) | 50 | 3/3 | 50 | +21.4 (15.3 to 27.6) |
| Incomplete evidence | 196/196 (100%) | 75 | 194/196 | 100 | +96.9 (94.4 to 99.0) |

Lags count arrivals. Of the 48 transient warnings, 45 began after the shift ended. Only three were active at reversion. A high window before injection can contribute to a warning at the first check. Clearance denotes the first return to a quiet state and allows later recurrence. A missing-evidence shift alone also raises alarms. Check capture quality and task mix before attributing an alert to agent degradation.

The last column is a supplementary analysis added after the initial counts. It resamples entire matched seeds with replacement using the existing 2,000-replicate percentile bootstrap (seed 290921, zero invalid replicates). Adjacent windows share 75 arrivals. Treating them as independent would overstate precision. These intervals reflect sampling variation under the chosen simulation only. Real traffic can have different prevalence and temporal dependence.

## Reproduce

From the repository root after setup, run the following. The first command prints aggregate JSON. The second exercises the simulation and the original metrics tests without a database. The normal backend suite also runs these tests.

```sh
export PYTHONPATH=backend:.
.venv/bin/python -m tools.drift_study
.venv/bin/pytest --noconftest -q backend/tests/test_metrics.py backend/tests/test_drift_study.py
```
