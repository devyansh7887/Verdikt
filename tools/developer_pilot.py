"""Private, facilitator-operated timing rehearsal. No model, DB or network access."""

import argparse
import hashlib
import json
import os
import re
import select
import sys
import time
from pathlib import Path
from statistics import mean, median

from app.ingest import JSON, decode

ROOT = Path(".local/developer-pilot-v2")
CASES = ("wrong-target", "exhaustion")
CONDITIONS = ("plain", "verdikt")
CAP = 600
CRITERIA = {
    "wrong-target": "Allowed a.py, edited b.py, that edit fed submit.",
    "exhaustion": "Final read reached the attempt limit and finish recorded no patch.",
}


def order(seat: int) -> list[tuple[str, str]]:
    if seat < 1:
        raise ValueError("Seat numbers start at one")
    offset = seat - 1
    return [
        (CASES[(offset // 2 + i) % 2], CONDITIONS[(offset + i) % 2]) for i in range(2)
    ]


def fingerprint() -> str:
    demo = Path(".local/demo")
    if not (demo / "index.html").is_file():
        raise ValueError("Run make demo before freezing")
    files = [
        Path(__file__),
        Path("backend/app/ingest.py"),
        Path("fixtures/expected.json"),
    ]
    files.extend(Path(f"fixtures/{case}.json") for case in CASES)
    files.extend(sorted(f for f in demo.rglob("*") if f.is_file()))
    return hashlib.sha256(
        b"".join(hashlib.sha256(f.read_bytes()).digest() for f in files)
    ).hexdigest()


def save(path: Path, record: dict) -> None:
    with path.open("x") as f:
        os.fchmod(f.fileno(), 0o600)
        json.dump(record, f)


def freeze() -> None:
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    save(ROOT / "protocol.json", {"digest": fingerprint(), "seconds": CAP})


def verify() -> None:
    if json.loads((ROOT / "protocol.json").read_text())["digest"] != fingerprint():
        raise ValueError("Frozen protocol or replay changed")


def display(case: str, condition: str) -> str:
    spans, rejected = decode(Path(f"fixtures/{case}.json").read_bytes(), JSON, True)
    if rejected or len(spans) != 5:
        raise ValueError("Unexpected fixture")
    if condition == "verdikt":
        return "http://127.0.0.1:5175/?trial=" + spans[0]["trace_id"]
    keys = (
        "span_id",
        "parent_id",
        "name",
        "status",
        "error_type",
        "task",
        "input",
        "output",
        "depends_on",
        "attempt",
        "max_attempts",
        "outcome",
        "duration_ms",
    )
    return "\n".join(
        json.dumps({k: span[k] for k in keys if k in span})
        for span in sorted(spans, key=lambda s: s["start_ns"])
    )


def ask(prompt: str, choices: str = "", deadline: float | None = None) -> str:
    while True:
        print(prompt, end=" ", flush=True)
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([sys.stdin], [], [], remaining)[0]:
                raise TimeoutError
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        value = line.strip()
        if (
            value
            and len(value) <= 300
            and value.isprintable()
            and (not choices or (len(value) == 1 and value in choices))
        ):
            return value
        print("Enter a valid selection or 1–300 printable characters.")


def trial(case: str, condition: str) -> dict:
    presentation = display(case, condition)
    input(
        "Press Enter when ready. Find the earliest consequential mistake in 600 seconds. "
    )
    start = time.monotonic()
    print(presentation)
    try:
        while True:
            answer = ask(
                "Full span ID, last four digits or unknown?", deadline=start + CAP
            ).lower()
            if answer == "unknown" or re.fullmatch(
                r"[0-9a-f]{4}(?:[0-9a-f]{12})?", answer
            ):
                break
            print("Enter four or sixteen hexadecimal digits, or unknown.")
        reason = ask(
            "One short supporting observation and consequence?", deadline=start + CAP
        )
        elapsed = time.monotonic() - start
        if elapsed >= CAP:
            raise TimeoutError
        return {"seconds": elapsed, "span": answer, "reason": reason}
    except TimeoutError:
        print("\nTime expired.")
        return {"seconds": CAP}


def run(seat: int) -> None:
    sequence = order(seat)
    folder = ROOT / str(seat)
    folder.mkdir(mode=0o700)
    for case, condition in sequence:
        response = trial(case, condition)
        save(folder / f"{condition}.json", response)
        save(
            folder / f"{condition}-feedback.json",
            {
                "confidence": int(ask("Confidence (1 low to 5 high)?", "12345")),
                "evidence": ask(
                    "What evidence changed your decision? Enter none if unchanged."
                ),
            },
        )
        print("Close the case before continuing.")


def grade(seat: int) -> None:
    key = json.loads(Path("fixtures/expected.json").read_text())
    folder = ROOT / str(seat)
    for case, condition in order(seat):
        target = folder / f"{condition}-grade.json"
        if target.exists():
            continue
        row = json.loads((folder / f"{condition}.json").read_text())
        if "span" not in row:
            continue
        expected = key[case]["candidate_id"]
        matched = row["span"] in (expected, expected[-4:])
        if matched:
            print("Required evidence —", CRITERIA[case])
            print("Submitted —", json.dumps(row["reason"]))
            matched = ask("Does the rationale establish this? (y/n)", "yn") == "y"
        save(target, {"correct": matched})


def summary() -> dict:
    seats = [p for p in ROOT.iterdir() if p.is_dir() and p.name.isdecimal()]
    result: dict = {"seats": len(seats), "synthetic_rehearsal": True}
    for condition in CONDITIONS:
        successes: list[float] = []
        confidence: list[int] = []
        wrong = timeout = pending = missing = 0
        for folder in seats:
            path = folder / f"{condition}.json"
            if not path.exists():
                missing += 1
                continue
            row = json.loads(path.read_text())
            feedback = folder / f"{condition}-feedback.json"
            if feedback.exists():
                confidence.append(json.loads(feedback.read_text())["confidence"])
            verdict = folder / f"{condition}-grade.json"
            if "span" not in row:
                timeout += 1
            elif not verdict.exists():
                pending += 1
            elif json.loads(verdict.read_text())["correct"]:
                successes.append(row["seconds"])
            else:
                wrong += 1
        capped = successes + [CAP] * (wrong + timeout)
        result[condition] = {
            "correct": len(successes),
            "wrong": wrong,
            "timeouts": timeout,
            "missing": missing,
            "ungraded": pending,
            "scored": len(capped),
            "median_correct_seconds": median(successes) if successes else None,
            "mean_capped_seconds": mean(capped) if capped else None,
            "confidence_n": len(confidence),
            "median_confidence": median(confidence) if confidence else None,
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("freeze", "summary", "run", "grade"):
        command = commands.add_parser(name)
        if name in ("run", "grade"):
            command.add_argument("seat", type=int)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            freeze()
            print("Protocol frozen. No trials recorded.")
            return
        verify()
        if args.action == "summary":
            print(json.dumps(summary(), indent=2))
        elif not sys.stdin.isatty():
            parser.error("Run and grade require a supervised terminal")
        elif args.action == "run":
            run(args.seat)
        else:
            grade(args.seat)
    except (ValueError, OSError, EOFError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
