"""Exercise the opt-in transport exclusively against a loopback receiver."""

import asyncio
import json
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from app.ingest import JSON, decode
from verdikt import trace_agent, trace_tool
from verdikt.delivery import DeliveryError, _destination, upload_trace

KEY = "vdk_" + "7" * 64
Calls = list[tuple[str, str, bytes]]


@pytest.fixture
def receiver(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[list[int], Calls]]:
    statuses: list[int] = []
    calls: Calls = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            calls.append((self.path, self.headers["Authorization"], body))
            self.send_response_only(statuses.pop(0) if statuses else 200)
            self.send_header("Location", endpoint)
            self.end_headers()

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}/api/ingest"
        monkeypatch.setenv("VERDIKT_ENDPOINT", endpoint)
        monkeypatch.setenv("VERDIKT_STREAM_KEY", KEY)
        worker = threading.Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        try:
            yield statuses, calls
        finally:
            server.shutdown()
            worker.join()


def test_opt_in_and_retry(tmp_path: Path, receiver: tuple[list[int], Calls]) -> None:
    statuses, calls = receiver
    target = tmp_path / "trace.json"

    @trace_tool(name="scale")
    def scale(value: int, numerator: int, denominator: int) -> int:
        return value * numerator // denominator

    def job() -> int:
        return scale(35, 3, 2)

    assert trace_agent(project="shop", output=target)(job)() == 52
    assert not calls
    statuses.extend([503, 200])
    run = trace_agent(project="shop", output=target, synthetic=True, upload=True)(job)
    assert run() == 52
    assert len(calls) == 2 and calls[0] == calls[1]
    path, auth, body = calls[0]
    assert path == "/api/ingest" and auth == "Bearer " + KEY
    assert "numerator" in target.read_text()
    assert b"numerator" not in body and b"output" not in body
    rows, rejected = decode(body, JSON, capture=True)
    assert not rejected and len(rows) == 2
    assert rows[0]["trace_id"] in target.read_text()
    assert rows[1]["parent_id"] == rows[0]["span_id"]

    doc = json.loads(target.read_text())
    resource = doc["resourceSpans"][0]
    resource["resource"] = {"unexpected": "canary"}
    root = resource["scopeSpans"][0]["spans"][0]
    root["status"]["message"] = "canary"
    root["attributes"].append({"key": "other", "value": {"stringValue": "canary"}})
    target.write_text(json.dumps(doc))
    subprocess.run([sys.executable, "-m", "verdikt", "upload", str(target)], check=True)
    assert len(calls) == 3 and calls[2] == calls[0]


@pytest.mark.parametrize("status,count", [(307, 1), (401, 1), (409, 1), (502, 2)])
def test_application_error_survives(
    tmp_path: Path, receiver: tuple[list[int], Calls], status: int, count: int
) -> None:
    statuses, calls = receiver
    statuses.extend([status] * count)
    target = tmp_path / "trace.json"
    error = LookupError("sensitive payload")

    @trace_tool(name="lookup")
    def lookup() -> None:
        raise error

    @trace_agent(project="shop", output=target, upload=True)
    def job() -> None:
        lookup()

    with (
        pytest.warns(RuntimeWarning, match=f"HTTP {status}"),
        pytest.raises(LookupError) as result,
    ):
        job()
    assert result.value is error and target.exists()
    assert len(calls) == count and b"sensitive payload" not in calls[0][2]
    rows, rejected = decode(calls[0][2], JSON)
    assert not rejected and rows[0]["depends_on"] == [rows[1]["span_id"]]


def test_async_runs(tmp_path: Path, receiver: tuple[list[int], Calls]) -> None:
    _, calls = receiver

    @trace_agent(project="shop", output=tmp_path / "{trace_id}.json", upload=True)
    async def job(value: int) -> int:
        await asyncio.sleep(0)
        return value

    async def both() -> None:
        assert await asyncio.gather(job(1), job(2)) == [1, 2]

    asyncio.run(both())
    ids = {decode(body, JSON)[0][0]["trace_id"] for _, _, body in calls}
    assert len(ids) == 2 and ids == {p.stem for p in tmp_path.glob("*.json")}


def test_upload_limits(
    tmp_path: Path, receiver: tuple[list[int], Calls], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, calls = receiver
    file = tmp_path / "test.json"

    @trace_agent(project="shop", output=file, upload=True)
    def job() -> int:
        return 12

    monkeypatch.delenv("VERDIKT_STREAM_KEY")
    with pytest.warns(RuntimeWarning, match="VERDIKT_STREAM_KEY"):
        assert job() == 12
    with pytest.raises(ValueError, match="boolean"):
        trace_agent(project="shop", upload="false")  # type: ignore[arg-type]
    monkeypatch.setenv("VERDIKT_STREAM_KEY", KEY)
    doc = json.loads(file.read_text())
    spans = doc["resourceSpans"][0]["scopeSpans"][0]["spans"]
    spans.extend(
        [
            dict(spans[0], parentSpanId=spans[0]["spanId"], spanId=f"{i:016x}")
            for i in range(1, 513)
        ]
    )
    with pytest.raises(DeliveryError, match="valid"):
        upload_trace(json.dumps(doc).encode())
    spans.pop()
    for span in spans:
        span["attributes"] = [
            a for a in span["attributes"] if a["key"] != "code.file.path"
        ]
        span["attributes"].append(
            {"key": "code.file.path", "value": {"stringValue": "path/" * 45 + "x.py"}}
        )
    with pytest.raises(DeliveryError, match="256 KiB"):
        upload_trace(json.dumps(doc).encode())
    assert not calls


def test_restrict_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VERDIKT_ENDPOINT", raising=False)
    assert _destination() == ("https", "verdikkt.vercel.app", None)
    for bad in [
        "http://example.com/api/ingest",
        "https://user@example.com/api/ingest",
        "https://example.com/api/ingest?x=1",
        "https://example.com/other",
        "http://localhost.example.com/api/ingest",
    ]:
        monkeypatch.setenv("VERDIKT_ENDPOINT", bad)
        with pytest.raises(DeliveryError):
            _destination()
