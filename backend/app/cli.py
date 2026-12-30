"""Local release CLI. No judge calls or network publication."""

import argparse
import json
import sys

from . import metrics


def main(argv: list[str] | None = None) -> int:
    args_in = sys.argv[1:] if argv is None else argv
    if args_in[:1] == ["diagnose"]:
        from . import diagnose

        return diagnose.main(args_in[1:])
    parser = argparse.ArgumentParser(
        prog="verdikt",
        epilog="For offline OTLP comparison, run verdikt diagnose --help.",
    )
    parser.add_argument("action", choices=("compare", "report"))
    parser.add_argument("--base", default="v1")
    parser.add_argument("--candidate", default="v2")
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument(
        "--require-all",
        action="store_true",
        help="Mark every selected pair as must-pass",
    )
    args = parser.parse_args(argv)
    try:
        from .reports import load_manifest

        rows = load_manifest(args.manifest)
        if args.require_all:
            rows = [dict(row, must_pass=True) for row in rows]
        comparison = metrics.compare(rows, args.base, args.candidate)
        payload = {"comparison": comparison}
        if args.action == "report":
            payload.update(score=metrics.score(rows), drift=metrics.drift(rows))
        if args.format == "markdown":
            print(metrics.markdown(payload), end="")
        else:
            print(
                json.dumps(
                    comparison if args.action == "compare" else payload,
                    sort_keys=True,
                    allow_nan=False,
                )
            )
        return int(comparison["exit_code"]) if args.action == "compare" else 0
    except Exception:  # noqa: BLE001 - never log private database or manifest content
        print(json.dumps({"exit_code": 2, "errors": ["manifest_or_storage_error"]}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
