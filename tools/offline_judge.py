"""A deterministic protocol demonstration, never an estimate of Gemini quality."""

import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

from app import ingest, judge


def main() -> None:
    valid: dict = {
        "span_id": "0000000000000003",
        "status": "fail",
        "category": "tool_misuse",
        "reason": "The target conflicts with the task.",
        "evidence": [
            {"span_id": "0000000000000003", "field": "input", "quote": "b.py"}
        ],
    }
    samples = []
    for name, quote, expected in [
        ("wrong-target", "b.py", "fail"),
        ("wrong-target", "nonexistent", "unjudged"),
        ("missing-content", "a.py", "insufficient_data"),
    ]:
        spans, bad = ingest.decode(
            Path(f"fixtures/{name}.json").read_bytes(), ingest.JSON, True
        )
        assert not bad
        valid["evidence"][0]["quote"] = quote

        def fake(ctx: judge.Context, name: str = name) -> dict:
            if name == "missing-content":
                raise AssertionError("unexpected attempt")
            return valid

        for _ in range(100):
            start = perf_counter_ns()
            ctx = judge.build_step(spans, "0000000000000003")
            result = judge.run(ctx, fake, lambda _: None)
            samples.append((perf_counter_ns() - start) / 1000)
            assert result["status"] == expected
        print("SYNTHETIC • fake provider", name, json.dumps(result))
    print(
        f"300 offline context + validation runs, p50 {median(samples):.1f} µs, p95 {quantiles(samples, n=100)[94]:.1f} µs. Zero network calls, $0."
    )


if __name__ == "__main__":
    main()
