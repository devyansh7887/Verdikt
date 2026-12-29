# Groundwork integration and local collection

## Existing records

Run these commands from the Verdikt checkout with the pinned Groundwork checkout available at the path defined in tools/check_groundwork.py.

```sh
make up
python3 -IB tools/check_groundwork.py
make archive
make verify
```

The checker and adapter only read Git blobs at revision `b91ab7d8a241d04172f8a6e4b4c4bc75bcdacd54`. They never execute the checked-out solver, guest code, or patch. The native importer verifies all three trace digests and joins rechecked assignments on model, task, target revision, attempt and patch digest before accepting an independent runtime report. The 502 generation spans belong to 50 solver runs and 25 paired tasks. The 49 runtime events live separately. A guest event alone cannot establish an outcome.

Rows record completion order. The timeline uses parents for containment. Stage dependency names stay separate from span IDs. The archive omits start timestamps and important semantic content, so a failed check can support a failed run while leaving the earliest decision unknown. Reports stay unsigned and development-only. No historical check receives a fresh receipt. New Groundwork instrumentation remains pending separate authorization to change that project.

## Local pilot and study

```sh
make collect-local
make evaluate-offline
```

To run one cohort independently, load the local environment and invoke the module.

```sh
set -a
source .env
set +a
export PYTHONPATH=backend:.
.venv/bin/python -m sdk_examples.collect --pilot
.venv/bin/python -m sdk_examples.collect --study
```

The collector hashes the local CPython 3.12.12 standard library modules and HTML5 entity mapping. Selection uses the seed `verdikt-cpython-1` before any agent output is evaluated. A symbol family is one public module with a distinct public declaration. Entity families group aliases transitively by Unicode value and case-folded spelling. Per workflow, the first six families form the pilot. The other 30 are assigned in order to development (15), calibration (5) and locked test (10). Both policies always share the same task and split. The two workflows deliberately share a three-call budget.

- **Symbol search** scans the real module for exact word matches and returns a line number. Policy v1 selects the first mention. Policy v2 uses a declaration pattern. A separate AST checker compares the submitted line to the last top-level definition of that name.
- **Entity catalogue** queries the standard library's HTML5 entity mapping and returns Unicode code points. Policy v1 chooses the first case-insensitive candidate. Policy v2 requires exact spelling. The checker calls `html.unescape` independently of the agent's ranking. It uses the same underlying standard library catalogue, so it cannot independently validate that catalogue.

These are bounded deterministic tool workflows. They do not measure language-model reasoning, generalize to every agent or supply independent human labels. Closely related questions share the same task template even across distinct families. Treat the study as a local plumbing and policy comparison. Keep its results separate from Groundwork, synthetic fixtures, human agreement and claims about natural deployment failure rates.

The private files .local/pilot.json and .local/study.json freeze identities before each cohort executes. Keep their companion digest files and execution fingerprints. Reruns validate all identities, reload matching stored submissions and request the same signed check idempotently. Missing executions resume under their preassigned IDs. Changed manifests, conflicting snapshots or missing fingerprints fail closed. The exact checker runs after export. The sender omits the checker reference, labels, file bodies and local paths. It sends the agent's task, structured tool arguments, observations and selected answer by real SDK OTLP/HTTP protobuf over loopback. The local receipt binds the normalized snapshot, check version, outcome and evidence digest. This attests integrity relative to the trusted local harness. Anyone controlling the signing key can issue receipts, so keep the key separate from untrusted agents.

## Future instrumented Groundwork run

Use a fresh root per attempt, distinct immutable agent and repository revisions, and a stable task-family key. Propagate SDK context through async work and thread boundaries. Record bounded public tool fields only. Link decisions through actual span IDs, declare attempts and retry groups, and preserve cache provenance. Finish the root and flush the exporter before requesting the independent harness check. Submit a signed receipt only after verifying the exact trace revision and output digest. Keep hidden tests and answer keys outside the agent, blind labels and judge. A provider failure, unavailable harness or ambiguous patch assignment warrants an explicit abstention.
