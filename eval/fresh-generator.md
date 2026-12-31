# Fresh synthetic workflow checks

## Acceptance criteria fixed before implementation

The user is a developer checking whether a localiser can find an incorrect action when every consequential call succeeds. The simplest comparator picks a transport error, abstaining when none exists. These scripted interventions test a specified tool vocabulary. They cannot measure naturally occurring failure rates, human agreement or productivity.

- Generate three new workflows, with the requested number of seeded families **per workflow**. Each family has one clean success, one success with recovered or irrelevant noise, and four single interventions. Two failures share each control's exact nuisance pattern.
- Every fault changes a successful action upstream of a successful submission. Include both early and late faults and one operation per family whose private reference data is absent from the trace. Keep these cases in the denominator. Their causal labels are known from intervention, even when local attribution lacks evidence.
- Execute an independent check of the submitted answer against original inputs. Require a passing matched twin, a failed intervention and the declared action as the first divergence on the submission dependency path.
- Predictor inputs contain only normalised spans. Keep outcome, family, intervention name, target and reference answers outside those spans. Use deterministic opaque identifiers and ordered leaves with explicit dependency IDs.
- Test determinism, variation, sample counts, blind inputs, control matching, graph ancestry, local operation semantics, failure effectiveness and rejection of invalid family counts. Run lint and static typing on the generator and tests.

## Executed checks

The [generator](../sdk_examples/fresh.py) builds a tile order, a repeated radio programme and a qualifying result. It executes the clean and mutated paths from the same original seed. The output check uses the original supplier register, schedule or time correction. Those facts stay outside the observed tools' arguments. Target construction rejects failed controls, ineffective faults and incorrect first divergences.

Run `PYTHONPATH=backend:. .venv/bin/pytest -q --noconftest backend/tests/test_fresh_generator.py` for three generator tests and `make contract-eval` for all 864 OTLP round trips. Both passed. The generator was developed separately from the predictor within this project. Its scripted case mix is a test of explicit operations. [Results and limitations](semantic-transfer.md) explain the fixed proportion of unsupported faults.
