# Detecting sustained increases in tool misuse

## Protocol fixed before running

A developer who knows which failure category matters can monitor its frequency directly. This optional offline experiment compares the existing seven-bin population stability index (PSI) with a targeted warning and with the union of both warnings. The original [drift study](drift-study.md) and default monitor remain unchanged.

- Use 500 previously unused seeds 735041–735540, with no fitting or threshold search. Run each method on identical streams for all six original scenarios. Retain 800 arrivals, a frozen reference of 200, checks every 25 arrivals from 300, and the intervention after 400. Compare both stationary and increased missing evidence as controls for a rise in tool misuse. PSI intentionally responds to missing evidence.
- The targeted warning counts candidate findings of tool misuse over the last 150 arrivals, first eligible at 350 to avoid reference overlap. Compute the increase over reference divided by the pooled standard error of two proportions. Use zero for constant samples. Raise after two consecutive scores above 2.30 and clear after two consecutive scores at or below 2.30. The score is a one-sided heuristic. Overlap and repeated looks preclude interpreting it as a calibrated significance test.
- Exclude streams already alert under either method at arrival 400 from both methods' onset comparison in every scenario. Compare first warnings in arrivals 401–600 and median lag among detected streams. Count first clearances within 200 arrivals of reversion among eligible alerts active at reversion. Report stationary warnings at any time across all 500 streams as well. Report the union to expose the cost of adding a second warning.
- Primary contrast is the targeted warning minus PSI on the sustained 10 percentage point rise. Also report the stationary false alarm contrast. Use matched bootstrap intervals over whole seeds with 2,000 resamples and bootstrap seed 290921. Require the lower sensitivity difference bound above zero to claim improvement. Report costs regardless. Neither method blocks releases.
- Verify fixed-window boundaries, persistence and clearance, no warning for identical rates or decreases, correct exclusion of pre-existing warnings, matched denominators and deterministic counts.

## Measured response

**Mild shift detection increased from 182/485 (37.5%) to 302/485 (62.3%).** The difference of +24.7 percentage points has a paired 95% interval of +20.4 to +29.1. The longer window also increased median onset lag by 25 arrivals among detected streams. The targeted check still missed 183 mild shifts. Comparisons use the same 485 seeds for each scenario after excluding the 15 already warning under at least one method at arrival 400.

| Scenario | PSI warnings | Targeted warnings | Either warning | Median lag, PSI / targeted / either |
| --- | ---: | ---: | ---: | --- |
| Stationary | 21 | 6 | 24 | 100 / 62.5 / 75 |
| Mild | 182 | 302 | 314 | 125 / 150 / 125 |
| Strong | 485 | 485 | 485 | 75 / 75 / 75 |
| Gradual | 473 | 479 | 480 | 150 / 150 / 150 |
| Transient | 147 | 198 | 225 | 50 / 50 / 50 |
| Missing evidence | 485 | 6 | 485 | 50 / 62.5 / 50 |

Stationary false alarms declined from 21/485 (4.3%) to 6/485 (1.2%) during arrivals 401–600, a change of −3.1 percentage points (95% interval −5.2 to −1.4). Across the entire 800-arrival stationary stream, at least one warning occurred on 55/500 (11.0%) under PSI and 21/500 (4.2%) under the targeted check, a change of −6.8 points (−9.8 to −3.8). Neither comparison had invalid bootstrap replicates. The first eligible window differs across methods. The matched period is the cleaner comparison.

**Combining both warnings has a cost.** Either warning caught 314/485 mild shifts, but raised a false alarm in 69/500 full stationary streams. The methods share data and their windows overlap. The intervals capture variation under this simulator only. These results cannot calibrate a production alarm budget.

| Scenario | PSI cleared / active | Targeted cleared / active | Either cleared / active | Median clearance lag, PSI / targeted / either |
| --- | ---: | ---: | ---: | --- |
| Mild | 139/139 | 294/299 | 302/307 | 50 / 100 / 100 |
| Strong | 485/485 | 476/485 | 474/485 | 100 / 150 / 150 |
| Gradual | 472/472 | 470/479 | 469/480 | 100 / 150 / 150 |
| Transient | 7/7 | 2/2 | 8/8 | 75 / 175 / 125 |
| Missing evidence | 482/485 | 1/1 | 481/485 | 100 / 75 / 100 |

Counts concern alerts present at reversion, including the original study's 25-arrival transient. In that scenario 196 of the targeted check's 198 warnings first arrived **after** reversion. Clearance means first quiet reading within the next 200 arrivals, allowing later recurrence. Onset and clearance medians condition on different subsets under each method.

Use this statistic only when a specific rise in tool misuse is the question. It ignores changes to other categories by design. The missing-evidence scenario preserves the exact tool-misuse indicators of its paired stationary stream, explaining the identical targeted warning counts. Its failure to notice missing telemetry makes the broader PSI monitor valuable. Production logic and existing cohorts have not changed.

## Reproduce

From the project root with installed Python dependencies, run the following offline commands.

```sh
export PYTHONPATH=backend:.
.venv/bin/python -m tools.drift_followup
.venv/bin/pytest --noconftest -q backend/tests/test_drift_followup.py
```

The command prints aggregate JSON only. The [implementation](../tools/drift_followup.py) was frozen before opening the results with SHA-256 `53f2f00eb825355df514725e7998ff94430f26e58b5ee5bdbc88796da218e23b`. The five [tests](../backend/tests/test_drift_followup.py) include a deterministic replay of the frozen counts. No model calls or external services are required.
