# Adjudication and explanation review

## Acceptance criteria

- Only closed, non-training, revision-matched rounds can supply evidence. Require at least two submitted reviews per run for primary metrics. Keep skipped and single-reviewed cases out of the human target denominator and expose their counts.
- Preserve disagreement records, independent submissions and raw agreement after resolution. Never conflate a disagreement with a judgment of ambiguous causality.
- An independent human must supply the decision and rationale. Bind decisions to the frozen input, reviewer votes and exact explanation. Refuse overwrites, stale packets, modified evidence and duplicate votes. No AI-generated labels.
- Keep trace content and notes in private packets only. Show aggregate support and abstain when no assessments exist. Keep local evaluator and provider timing separate.

## Private workflow

Use an operator machine with the private database configured, migration v7 applied and the repository virtual environment active. Run from the repository root. Replace `study` with the registered cohort name and `2` with the closed round number. Only the latest closed round for each exact revision is eligible. Resolve any open reviews first.

1. Choose an independent human who did not submit either original review or build the evaluated method. Keep the files, original notes, findings and held-out traces private. Never send them to an AI service or publish them. The operator is responsible for verifying independence. The CLI records an attestation and a hash of the round and alias. It cannot verify a person's identity.
2. Prepare the disagreement packet. An empty queue prints zero and writes no file. In that case, skip to step 5.

   ```sh
   export PYTHONPATH=backend:.
   mkdir -p .local
   python -m app.adjudication prepare study 2 resolve .local/resolutions.json
   ```

3. Have the assessor edit the file locally. Use a pseudonym for `assessor` starting with a letter, 3–25 ASCII letters, digits, underscores or hyphens. Set `independent` to true only if accurate. Preserve all evidence, ordering and metadata. Replace each applicable null `answer` with an object containing a one-based integer `pick` from the anonymous choices and a nonempty `reason` of up to 500 characters. Leave undecided items null.

   If no choice is correct, use `replacement` in place of `pick`. Include exactly `attribution_state`, `candidate_id` and `step_labels` in the replacement. Follow the same rubric and [label schema](../backend/app/review.py) as the original reviewers. Label every visible step. Use only `span_id`, `field` and `quote` for each citation. The server checks and computes offsets. A candidate must be a linked, unrecovered, non-environmental failure. Use a null candidate for all other states.
4. Submit at least one decision. The CLI checks the full packet against current evidence before writing in one transaction. A stale or changed packet fails. Prepare a fresh file with a new name after each partial submission. The CLI creates owner-only files and refuses to overwrite an existing path.

   ```sh
   python -m app.adjudication submit .local/resolutions.json
   ```

5. Once disputes are resolved, request a separate explanation review. This exposes method findings only after resolving human references.

   ```sh
   python -m app.adjudication prepare study 2 support .local/support.json
   ```

6. Set the assessor and independence fields as above. For each assessed item, enter a boolean `supported` and a brief `reason` in `answer`. Check whether the trace supports the specific explanation. A matching quote alone is insufficient. Record false for unsupported claims. Leave unassessed items null. Submit only when at least one assessment is present.

   ```sh
   python -m app.adjudication submit .local/support.json
   ```

7. Generate a fresh scorecard. Earlier reports, raw agreement and original disagreement records remain intact. The adjudicator does not count as a third blind reviewer. Unique agreed or adjudicated failures in the locked split enter localisation. Explanation support counts positive assessments over explicit votes for the exact method, evaluator, span and finding. Unassessed explanations yield no vote. Report coverage and denominators alongside any claim.

Tests use a synthetic fixture in an isolated database schema. They demonstrate workflow behavior only. Neither command invokes inference.
