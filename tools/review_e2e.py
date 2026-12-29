"""Run two synthetic browser sessions against a fresh, isolated PostgreSQL schema."""

import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import psycopg
from sqlalchemy.engine import make_url


def main() -> None:
    schema = "browser_" + uuid.uuid4().hex
    url = make_url(os.environ["DATABASE_URL"])
    with psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    ) as conn:
        conn.execute("CREATE SCHEMA " + schema)
    env = {
        **os.environ,
        "DATABASE_URL": url.update_query_dict(
            {"options": "-csearch_path=" + schema}
        ).render_as_string(hide_password=False),
        "JUDGE_MODE": "off",
        "VERDIKT_TEST_ORIGIN": "http://127.0.0.1:5174",
        "VERDIKT_API": "http://127.0.0.1:8011",
        "INGEST_TOKEN": uuid.uuid4().hex,
        "REVIEW_TOKEN": uuid.uuid4().hex,
    }
    os.environ.update(env)
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    from app import db, ingest, worker

    rows, bad = ingest.decode(
        Path("fixtures/wrong-target.json").read_bytes(), ingest.JSON, True
    )
    assert rows and not bad
    with db.engine.begin() as c:
        db.merge(c, rows)
        db.sql(c, "UPDATE jobs SET next_attempt=now()")
    lease = worker.claim()
    assert lease and worker.process(lease)
    with TemporaryDirectory() as tmp:
        subprocess.run(
            [sys.executable, "-m", "app.review", "training", "--single"],
            cwd=tmp,
            env=env,
            check=True,
        )

        def code(i: int) -> str:
            return (Path(tmp) / f".local/review-{i}.txt").read_text().strip()

        procs = []
        try:
            for args, endpoint in [
                (
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "app.api:app",
                        "--port",
                        "8011",
                        "--no-access-log",
                    ],
                    env["VERDIKT_API"] + "/readyz",
                ),
                (
                    [
                        "frontend/node_modules/.bin/vite",
                        "frontend",
                        "--port",
                        "5174",
                        "--strictPort",
                        "--bypass-lock",
                    ],
                    env["VERDIKT_TEST_ORIGIN"],
                ),
            ]:
                proc = subprocess.Popen(args, env=env)
                procs.append(proc)
                for _ in range(100):
                    time.sleep(0.1)
                    if proc.poll() is not None:
                        raise RuntimeError("Test service exited")
                    try:
                        if httpx.get(endpoint, timeout=1).is_success:
                            break
                    except httpx.RequestError:
                        continue
                else:
                    raise RuntimeError("Test service unavailable")
            subprocess.run(
                ["./node_modules/.bin/playwright", "test", "review.spec.ts"],
                cwd="frontend",
                check=True,
                env=dict(
                    env,
                    REVIEW_E2E="1",
                    REVIEW_URL=env["VERDIKT_TEST_ORIGIN"],
                    REVIEW_CODE_ONE=code(1),
                    REVIEW_CODE_TWO=code(2),
                ),
            )
        finally:
            for proc in reversed(procs):
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":
    main()
