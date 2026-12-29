# Verdikt | December 29 handoff

Verdikt is a new project. This folder contains the design, test cases and a tested inventory script. The product itself has yet to be implemented. Keep Groundwork read-only. Use PROMPTS.md for each session. A phase groups the specified milestones. Stop at the end of that phase, with a runnable local demonstration. Each milestone still requires its own tests and local checkpoint.

## Why this release is different

Build the experience around an actual failed run. Can a developer find the earliest supported error, inspect the observation and decision together, and know when the evaluator cannot tell? A red span is often a recovered tool call. A passing Git check can precede a failed regression. This distinction is the product.

Start with the Sphinx regression failure and the SymPy success documented in Groundwork docs/phase2/trajectories.md. Their benchmark task IDs are sphinx-doc__sphinx-8459 and sympy__sympy-12096. These IDs refer to benchmark tasks. Use the recorded issue links for user-facing issue numbers. Include sphinx-doc__sphinx-8269 for recovery with an inconclusive environment. If metadata cannot support attribution, display that limitation prominently. Show an authored fixture separately to demonstrate a confirmed wrong target.

## Groundwork import contract

Use tools/check_groundwork.py and inventory.json. Run python3 -IB tools/check_groundwork.py from this directory. It reads three files using git show at the pinned revision. If that checkout is absent, read the same files via the public GitHub repository devyansh7887/groundwork at the exact revision. Compare hashes. Never execute imported code or copy credentials, dependencies, .local, model weights or historical repositories. Keep imported records private and ignored by Git. The inventory check is an integration test and must not be required in clean offline CI.

The archived JSONL is a distinct input format from OTLP. Build a separate adapter into the normalized domain. Preserve stage, trace/span/parent, retries, run_id, task_id, target_sha, agent_sha, model provenance from source, dependencies, elapsed ms and local stage status. Spans arrive on completion. Preserve source ordinal but never infer start order or causality from row order. Allow unknown timestamps for historical imports, store duration separately and never add nested durations. Keep logical dependency names distinct from span IDs. Fail explicitly on inconsistent identifiers. Idempotence must survive repeated imports and partial failures.

Import two generation files from docs/phase2/continuation/data. Expect 256 + 246 solver spans across 50 runs, 25 task/revision pairs, and 49 runtime events in the separate runtime.trace.jsonl. Count neither runtime events nor test fixtures as new solver runs. Consult docs/phase2/trajectories.md and docs/phase2/continuation/README.md. Link model + task + revision through rechecked.json and patch digest to checks.independent and the runtime report. A guest event alone cannot establish a result. Keep ambiguous joins unresolved. Distinguish imported historical reports from independently verified signed receipts. Never expose outcome metadata, benchmark IDs containing answers or evaluator labels to the judge.

The archive lacks some semantic content. Do not invent task instructions, tool arguments, model decisions or evidence. A failed regression establishes the outcome only. Missing essentials must produce insufficient_data or unresolved, even when the UI could look more impressive with a guess. Collect new authorized local runs with structured, sanitized evidence for semantic scoring. Include a second independent agent workflow.

## Engineering choices

Use a real local PostgreSQL instance. Offer a project-local native setup when Compose is unavailable. Use project-local isolated tooling and trusted free dependencies. No system changes, paid services, uploading private traces, publishing or external messages. Build on a 16 GB Apple Silicon Mac. Run locally on free loopback ports, prefer 5173 and 8010. Default judging off. Keep the optional provider configurable. One simple local setup command must work from a clean checkout.

Preserve the 120+ genuine run goal, with independent human labels and developer feedback. Separate historical import counts from eligible fresh study counts. Do not count replay duplicates or multiple spans as runs. Use held-out task families. The existing Groundwork data are development material. Follow EVALUATION.md. Record exact commands, versions, limitations, outstanding manual decisions and next action in STATUS.md after each milestone. If API or research access is unavailable, finish the offline work. Save coherent local commits without changing any other project.
