"""Serial OTLP/HTTP JSON benchmark in a fresh local schema, with a real worker."""

from __future__ import annotations

import json
import math
import os
import platform
import socket
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import psycopg
from sqlalchemy.engine import make_url

BATCHES = 100
SIZE = 50


def envelope(trace: str) -> bytes:
    start = time.time_ns() - SIZE * 1000
    spans = []
    for i in reversed(range(SIZE)):
        span = {
            "traceId": trace,
            "spanId": f"{i + 1:016x}",
            "name": "lookup" if i else "batch",
            "startTimeUnixNano": str(start + i * 1000),
            "endTimeUnixNano": str(start + (i + 1 if i else SIZE) * 1000),
            "status": {"code": 1},
        }
        if i:
            span["parentSpanId"] = "0000000000000001"
        spans.append(span)
    return json.dumps(
        {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {
                                "key": "service.name",
                                "value": {"stringValue": "synthetic-benchmark"},
                            },
                            {
                                "key": "verdikt.dataset_version",
                                "value": {"stringValue": "synthetic-benchmark"},
                            },
                        ]
                    },
                    "scopeSpans": [{"spans": spans}],
                }
            ]
        },
        separators=(",", ":"),
    ).encode()


def exercise(client: httpx.Client, schema: str) -> dict:
    from app.db import engine, sql

    with engine.connect() as c:
        if (
            sql(c, "SELECT current_schema()").scalar_one() != schema
            or sql(c, "SELECT count(*) FROM runs").scalar_one()
        ):
            raise RuntimeError("Benchmark requires a fresh private schema")
        postgres = sql(c, "SHOW server_version").scalar_one()
    ingest = {
        "Authorization": "Bearer " + os.environ["INGEST_TOKEN"],
        "Content-Type": "application/json",
    }
    admin = {"Authorization": "Bearer " + os.environ["REVIEW_TOKEN"], "X-Verdikt": "1"}
    client.post("/api/session", headers=admin).raise_for_status()
    durations = []
    accepted = 0
    for _ in range(BATCHES):
        trace = uuid.uuid4().hex
        raw = envelope(trace)
        start = time.perf_counter()
        response = client.post("/v1/traces", headers=ingest, content=raw)
        end = time.perf_counter()
        response.raise_for_status()
        durations.append(1000 * (end - start))
        accepted += int(response.headers["X-Accepted"])
        if response.json() or response.headers["X-Duplicates"] != "0":
            raise RuntimeError("OTLP partial failure or duplicate")
    with engine.connect() as c:
        persisted = sql(c, "SELECT count(*) FROM spans").scalar_one()
        waiting = sql(c, "SELECT count(*) FROM jobs WHERE state<>'done'").scalar_one()
        while True:
            done, failed, retries = sql(
                c,
                """SELECT count(*) FILTER(WHERE state='done'),count(*) FILTER(WHERE state='failed'),
              sum(greatest(0,attempts-1)) FROM jobs""",
            ).one()
            if done == BATCHES:
                break
            if failed or time.perf_counter() - end > 60:
                raise RuntimeError("Queue failed to drain")
            time.sleep(0.05)
        clearance = time.perf_counter() - end
        calls, errors = sql(
            c,
            "SELECT count(*),count(*) FILTER(WHERE state<>'validated') FROM judge_attempts",
        ).one()
        result_count = sql(c, "SELECT count(*) FROM run_results").scalar_one()
    if (
        accepted != BATCHES * SIZE
        or persisted != accepted
        or result_count != BATCHES
        or calls
    ):
        raise RuntimeError("Benchmark integrity check failed")
    path = "/api/runs/" + trace
    client.get(path).raise_for_status()
    client.delete(path, headers=admin, params={"confirm": trace}).raise_for_status()
    if client.get(path).status_code != 404:
        raise RuntimeError("Deleted run still visible")
    with engine.connect() as c:
        for table in (
            "runs",
            "snapshots",
            "spans",
            "outcomes",
            "jobs",
            "verdicts",
            "run_results",
        ):
            if sql(
                c, f"SELECT count(*) FROM {table} WHERE trace_id=:t", t=trace
            ).scalar_one():
                raise RuntimeError("Deletion did not cascade")
        if sql(c, "SELECT count(*) FROM runs").scalar_one() != BATCHES - 1:
            raise RuntimeError("Deletion affected other runs")
    return {
        "recorded_at": datetime.now(UTC).isoformat(),
        "hardware": platform.machine(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "postgres": postgres,
        "workload": "Synthetic OTLP/HTTP JSON, sequential loopback keepalive, one worker",
        "batches": BATCHES,
        "spans_per_batch": SIZE,
        "persisted": persisted,
        "dropped": SIZE * BATCHES - persisted,
        "ingest_p50_ms": round(statistics.median(durations), 3),
        "ingest_p95_ms": round(sorted(durations)[math.ceil(0.95 * BATCHES) - 1], 3),
        "pending_after_ingest": waiting,
        "clearance_after_final_ack_seconds": round(clearance, 3),
        "quiet_window_seconds": 10,
        "completed_jobs": done,
        "worker_retries": retries,
        "provider_calls": calls,
        "provider_failures": errors,
        "deletion_verified": True,
    }


def main() -> None:
    url = make_url(os.environ["DATABASE_URL"])
    if url.host not in ("127.0.0.1", "localhost", "::1") or url.query:
        raise RuntimeError("Use native local PostgreSQL without query parameters")
    schema = "bench_" + uuid.uuid4().hex
    with psycopg.connect(
        url.set(drivername="postgresql").render_as_string(hide_password=False)
    ) as conn:
        conn.execute("CREATE SCHEMA " + schema)
    os.environ.update(
        DATABASE_URL=url.update_query_dict(
            {"options": "-csearch_path=" + schema}
        ).render_as_string(hide_password=False),
        INGEST_TOKEN=uuid.uuid4().hex,
        REVIEW_TOKEN=uuid.uuid4().hex,
        RECEIPT_KEY=uuid.uuid4().hex,
        JUDGE_MODE="off",
        VERDIKT_PAID_APPROVAL="false",
        GEMINI_API_KEY="",
        ALLOW_EXTERNAL_CONTENT="false",
    )
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    processes = []
    try:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            processes.append(
                subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "uvicorn",
                        "app.api:app",
                        "--fd",
                        str(sock.fileno()),
                        "--no-access-log",
                        "--log-level",
                        "warning",
                    ],
                    pass_fds=(sock.fileno(),),
                )
            )
            processes.append(subprocess.Popen([sys.executable, "-m", "app.worker"]))
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10
            ) as client:
                for _ in range(100):
                    if any(proc.poll() is not None for proc in processes):
                        raise RuntimeError("Benchmark service failed")
                    try:
                        if (
                            client.get("/readyz").raise_for_status().json()["judge"]
                            == "off"
                        ):
                            break
                    except httpx.RequestError:
                        pass
                    time.sleep(0.1)
                else:
                    raise RuntimeError("Startup timeout")
                result = exercise(client, schema)
    finally:
        for proc in processes:
            proc.terminate()
        for proc in processes:
            proc.wait(timeout=10)
    if sys.platform == "darwin":
        result["hardware"] = subprocess.check_output(
            ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    out = Path(".local/benchmark.json")
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(out.read_text())


if __name__ == "__main__":
    main()
