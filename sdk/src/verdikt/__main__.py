"""Explicitly resend a saved SDK trace after a delivery failure."""

import argparse
from pathlib import Path

from .delivery import FILE_LIMIT, DeliveryError, upload_trace


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m verdikt")
    parser.add_argument("command", choices=["upload"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        with args.file.open("rb") as stream:
            upload_trace(stream.read(FILE_LIMIT + 1))
    except DeliveryError as exc:
        parser.exit(1, f"Verdikt upload failed. {exc}\n")
    except (OSError, ValueError):
        parser.exit(1, "Could not read or send this trace.\n")
    print("Receiver accepted the trace metadata.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
