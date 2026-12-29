"""Verify a cold native PostgreSQL backup by starting a separate disposable copy."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def main() -> None:
    source = Path(".local/pg")
    if (source / "postmaster.pid").exists():
        raise SystemExit("Stop the native cluster with make down first")
    ctl = Path(
        "infra/node_modules/@embedded-postgres/darwin-arm64/native/bin/pg_ctl"
    ).resolve()
    base = Path(tempfile.mkdtemp(prefix="restore-", dir=".local")).resolve()
    copy = base / "restored"
    shutil.copytree(source, base / "backup")
    shutil.copytree(base / "backup", copy)

    def control(*args: str) -> None:
        subprocess.run([str(ctl), "-D", str(copy), *args], check=True)

    control(
        "-l",
        str(base / "restore.log"),
        "-o",
        "-h 127.0.0.1 -p 55439 -k '' -c shared_buffers=48MB",
        "start",
    )
    try:
        db = create_engine(make_url(os.environ["DATABASE_URL"]).set(port=55439))
        with db.connect() as c:
            assert Path(c.execute(text("SHOW data_directory")).scalar_one()).samefile(
                copy
            )
            for table in ("runs", "spans", "receipts", "reports", "reviews"):
                print(
                    table, c.execute(text("SELECT count(*) FROM " + table)).scalar_one()
                )
            assert not c.execute(
                text(
                    "SELECT count(*) FROM spans LEFT JOIN runs USING(trace_id) WHERE runs.trace_id IS NULL"
                )
            ).scalar_one()
            assert (
                c.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                == "v7"
            )
        db.dispose()
    finally:
        control("stop", "-m", "fast")
    print("Verified backup", base / "backup")


if __name__ == "__main__":
    main()
