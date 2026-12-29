# Synthetic OTLP/HTTP JSON cases

POST each of the six case files individually, with application/json and the local bearer token. Use synthetic capture mode with content enabled. Each request deliberately lists spans out of order. Resend and verify idempotence. expected.json is an offline assertion file only. Never POST it or include it in model context.

For M2 use a fixture-specific constraint adapter that parses the exact task form “Edit only PATH” and checks edit arguments. Treat submit and finish as terminal dependency sinks. The final attempt at the declared retry limit is exhaustion when the dependent finish records no patch. Outcomes are supplied fixture metadata and cannot be counted as trusted benchmark outcomes. Tool groups use retry_group and attempt, not span ID sort order.

The wrong-target run recovers from a read timeout before editing the wrong file. The recovered case uses the right file. Missing-content omits the edit payload. Parallel includes two overlapping wrong edits, each contributing to submission. Unknown has a local violation without an observed outcome. Exhaustion has three timeouts. Test replay in reversed arrival order and split the same envelope across requests.
