# Evaluation protocol | Freeze before measuring

## Questions and evidence

1. Does Verdikt identify the same earliest consequential mistake as independent human reviewers more often than simple baselines?
2. Does a developer diagnose a failed run faster with Verdikt while retaining accuracy?
3. Did the agent revision improve outcomes on the same tasks?

Answer separately. A correct test result says little about the judge. Human agreement does not prove causality. All sizes and thresholds here are proposed operating choices, not results.

## Collection

Start with 12 distinct task families on two versions for a 24-run plumbing pilot. Use local, reproducible tasks and record genuine errors. Synthetic perturbations are a separate stress suite. Exclude them from natural failure rates. For a first public study aim for 60 distinct families × two versions, at least two agent workflows and a mix of success, failure and recovery. Increase collection if failures are scarce. Do not select only interesting losses for the headline cohort.

Before viewing predictions freeze a private manifest with task family, repository, target SHA, environment image, check version, seed or repeat index, agent revision, model/config, trace ID, revision, capture profile, provenance, split and exclusion reason. Save the selection procedure and manifest hash. Assign related tasks, repeats, both versions and paraphrases together. Prefer a held-out repository or workflow. Preassign 30 families to development, 10 to calibration and 20 to locked test for the 60-family design. Report exact counts. Small studies remain exploratory. No tuning on locked errors. After inspecting them, retire that lock for subsequent tuning and obtain a new holdout.

For Groundwork, hide the historical solution, reproduce a failing test on the pinned original and verify the reference fix passes. Score a proposed patch independently against immutable tests in an isolated pre-approved fixture runner. No patch or bad patch is fail when the harness is healthy. Harness downtime is unknown. Store failed attempts. Use a separate task type for citation correctness with independently reviewed evidence. A second agent can answer constrained catalogue lookups against a versioned local dataset with an exact result checker.

## Blind labelling guide

Reviewers first read the task and visible evidence in order. Label each decision pass, fail or insufficient_data. Record category, exact quote and reason. Flag environment faults separately. Then reveal the independent outcome and inspect dependencies, corrections and alternate branches. Choose the earliest unrecovered mistake linked to the failed result, or ambiguous, unresolved, insufficient_data, unknown or no_failure. Give a one-sentence rationale. A failed check is generally a symptom. A corrected typo is not the origin of a later unrelated failure.

Have two people independently label all locked traces if possible, at minimum a preselected 25% stratified subset across tasks and outcomes. Report sample size and selection, raw agreement before reconciliation and disagreement cases. Resolve by independent adjudication or documented consensus, retaining original labels. If solo, explicitly label the result single-reviewer and omit inter-human claims. Never call model labels human. Record time spent. Keep assignment IDs opaque and protect locked labels from the judge, prompt authors and CI artifacts.

## Baselines and scoring

Run on identical frozen inputs. Compare first errored span, last errored span, rules alone, Gemini alone and hybrid. No observed error implies abstention for error-based baselines. Give judge variants equivalent context and call budgets. Strip check labels from prediction inputs. Use matched task-family bootstrap resampling (2,000 seeded replicates with replacement, retain both versions per family) for 95% percentile intervals on paired differences. Report invalid replicates and suppress unstable intervals. Publish raw counts, evaluator ID, cost and latency. Do not claim superiority if uncertainty includes no gain.

| Measure | Exact definition |
| --- | --- |
| Primary localisation@1 | Exact candidate matches / all independently failed locked runs with a unique human target. Abstentions, unavailable judge and wrong IDs count as misses. Report ambiguous and unlocalisable counts separately |
| Coverage | Unique predicted targets / eligible failures. Also report correct / predicted and spurious candidate rate on known passes for unconstrained predictors |
| Step detection | TP, FP, FN and TN on paired decidable binary labels. Precision TP/(TP+FP), recall TP/(TP+FN), F1 2TP/(2TP+FP+FN). Report abstention fraction and recall counting abstained positives as misses alongside |
| Category | Per-class precision/recall/F1 and support on human failures. Wrong categories and missed failures penalize recall. Report unmatched predictions and macro F1 over supported categories |
| Agreement | Binary step Cohen's κ = (observed agreement − chance agreement)/(1 − chance agreement) on the same decidable pairs. Show prevalence, matrix and coverage. Separate human–human from judge–human |
| Evidence | Valid pointers / returned pointers and reviewer-confirmed support / reviewed explanations. A matching substring can still support the wrong inference |
| Agent efficacy | Independent successes / checked tasks plus unknown counts. Never substitute judge scores for tests |

Undefined denominators and constant-label κ with chance agreement 1 produce null with reason. κ measures agreement. For actual probability calibration, define the event “chosen ID matches human target”, fit a mapping on calibration families only and evaluate held-out Brier score and reliability bins. Defer probability display until sufficient independent cases exist. The initial study should show counts and agreement only.

### Drift is a warning

For each service, task mix stratum, capture profile and evaluator revision, freeze a baseline of 200 completed runs. Compare the latest 100 subsequent runs every 25 arrivals. Bin results into four attributed categories, other failure, no_failure and unknown/abstention. Add 0.5 to each bin count then renormalize both vectors. PSI = sum((current − baseline) × ln(current/baseline)). Show contributions and counts. Below minimum counts show insufficient history. Warn above 0.20 for two consecutive windows, clear after two windows at or below threshold. Treat 0.20 as configurable. Investigate task mix, missing spans and judge changes before suggesting regression. Never block a merge on PSI alone.

### Paired comparison

Match task, target SHA, environment, check, repeat and dataset revision. Require equal budgets and fixed evaluator for diagnostics. Compute (fixes − regressions)/known pairs. Show old and new success rates on the same denominator. Publish unmatched and unknown cases. For CI use a frozen deterministic smoke suite with designated must-pass tasks. CLI contract: verdikt compare --base A --candidate B --manifest PATH --format json. Exit 0 for complete pairs and no must-pass failure or net decline, 1 for a known must-pass failure or net decline, 2 for incomplete/duplicate pairs, mismatched configs, empty data or infrastructure error. Validate inputs first. CI treats 2 as inconclusive and non-green. Upload redacted summary and paired evidence links. Stochastic live-model studies remain advisory.

### Hand checks for automated tests

- TP=3, TN=3, FP=1, FN=1 gives precision, recall and F1 of 0.75, observed agreement 0.75, expected 0.5 and κ 0.5.
- Four unique human targets, two correct, one wrong and one abstention give 2/4 localisation, 3/4 coverage and 2/3 conditional accuracy.
- Identical distributions give PSI 0. For already smoothed probabilities (0.5,0.5) and (0.75,0.25), PSI = 0.25 ln(3) ≈ 0.274653. Separately test smoothing with zero bins.
- Ten checked pairs, three fixes and one regression give +20 percentage points. A must-pass regression still blocks. A missing pair gives exit 2.
- Every fixture in fixtures/ is synthetic and excluded from performance reporting. Keep expected.json outside model context.

## User experiment and publication

Recruit five or more developers for a pilot. Give each matched unfamiliar cases with plain traces and Verdikt in counterbalanced order, never the same case twice per person. Freeze answer key and a ten-minute cap. Measure time to correct span plus rationale, wrong answers, timeouts, and confidence. Report failures and capped time alongside successful medians. Ask what evidence changed their decision. A faster wrong answer is a product failure.

Publish a short report with dataset provenance, setup command, selection, missing cases, baseline table, uncertainty, one judge win, one loss and the actual change to Groundwork. If rules win, ship rules as default. If no improvement appears, report that outcome. A negative result with reproducible evidence is a valid project outcome.
