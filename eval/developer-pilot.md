# Supervised developer timing rehearsal

This procedure checks whether the investigation workflow is ready for a human study. Both cases are authored five-span failures. They differ in failure mechanism and difficulty. They cannot establish performance on natural runs. No invitations, consent, observations or human labels are implied.

## Acceptance criteria

- Freeze cases, key, tool and replay before exposure. Never grade a changed protocol.
- Rotate case and condition order over four consecutive participant numbers. Each person sees each case once, with one plain trace and one Verdikt session. Hide fixture names, the walkthrough and the case chooser. Verdikt's actual prediction remains part of the treatment.
- Time the first submitted span and brief evidence rationale together with a monotonic ten-minute deadline. Record confidence and the evidence that changed the decision separately. Keep the answer key and grading private.
- Require both the exact span and a facilitator-approved rationale. Show wrong responses, timeouts, missing responses, pending grades, successful medians and capped times together. Never manufacture responses or claim an experiment occurred based on tests.

## Facilitator protocol

Recruit at least five consenting developers unfamiliar with both cases before drawing any conclusions. Eight completes two balanced blocks. Confirm everyone is new to these fixtures and record consent separately. Use only consecutive anonymous seat numbers, no identities, source code or private reasoning. One facilitator operates a trusted local Mac. Do not send the bundle to participants. The static trial view removes hints, but is not a secure examination environment. Keep other tabs, source files, private records and the key inaccessible. Use the same browser, font size, terminal, instructions and machine for every seat.

From the project root, after native setup, run these commands once before the first participant.

```sh
make demo
PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot freeze
```

Open a fresh terminal for each seat. Run the following with the appropriate unused number. The facilitator should open only the requested trial URL when displayed and close it before continuing. The time includes opening the link. Enter the complete span ID or its last four digits. No identifying information. The facilitator may supervise, never coach. Read the same prompt aloud before each case.

```sh
PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot run 1
```

“Identify the earliest consequential mistake linked to the failure. Give the span and one short evidence-based reason. You can answer unknown. You have ten minutes including the reason.”

The first response is final. Afterward record confidence from 1 to 5 and which evidence changed the decision, if any. End a session if a person withdraws. Never reuse a seat after an interruption. The summary counts unfinished tasks explicitly. Private files stay in .local/developer-pilot-v4, outside the product and all study metrics. Agree on retention and deletion with participants first.

After the participants leave, have a facilitator evaluate the short explanations separately from the condition and time. Repeat the grade command for every complete seat, then inspect the aggregate.

```sh
PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot grade 1
PYTHONPATH=backend:. .venv/bin/python -m tools.developer_pilot summary
```

Award credit only when the key matches and the rationale cites the specific conflicting evidence and consequence. Record no partial credit. The capped mean charges every wrong answer and timeout the full 600 seconds. Successful medians include only exact, supported responses. Pending or missing observations are excluded from both and reported separately. Do not interpret incomplete results or generalize rehearsal times. Use separately approved unfamiliar cases and an independently frozen key for a real developer study.
