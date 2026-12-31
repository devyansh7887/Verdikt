"""Opt-in SDK transport. Reconstruct each field before sending anything."""

from __future__ import annotations

import builtins
import http.client
import json
import os
import re
import ssl
import time
from typing import Any
from urllib.parse import urlsplit

from . import _PRIVATE, _SHA, Row, _attr, _label, _safe_repository

DEFAULT = "https://verdikkt.vercel.app/api/ingest"
LIMIT = 256 * 1024
FILE_LIMIT = 4 * 1024 * 1024
TRANSIENT = {408, 429, 500, 502, 503, 504}


class DeliveryError(Exception):
    """Public error messages never include trace, credentials or remote content."""


def _unique(items: list[tuple[str, Any]]) -> Row:
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def _identifier(s: str, size: int = 16) -> str:
    if len(s) != size or not re.fullmatch("[0-9a-f]+", s) or not int(s, 16):
        raise ValueError
    return s


def _attributes(span: Row) -> list[Row]:
    result = []
    for item in span["attributes"]:
        key = item["key"]
        typed = item["value"]
        v = typed.get("stringValue")
        if key == "verdikt.depends_on":
            ids = [_identifier(a["stringValue"]) for a in typed["arrayValue"]["values"]]
            result.append(_attr(key, ids))
            continue
        if key == "code.line.number":
            n = typed["intValue"]
            if not re.fullmatch("[1-9][0-9]{0,8}", n):
                raise ValueError
            result.append(_attr(key, int(n)))
            continue
        if key == "code.file.path":
            if (
                len(v) > 240
                or not re.fullmatch(r"[a-zA-Z0-9_./-]+\.py", v)
                or any(not p or p.startswith(".") for p in v.split("/"))
                or _PRIVATE.search(v)
            ):
                raise ValueError
        elif key == "error.type":
            typ = getattr(builtins, _label(v), None)
            if v != "ApplicationError" and not (
                isinstance(typ, type) and issubclass(typ, BaseException)
            ):
                raise ValueError
        elif key in ("verdikt.task_id", "gen_ai.tool.name"):
            if v != span["name"]:
                raise ValueError
        elif key == "vcs.repository.url.full":
            if not _safe_repository(v):
                raise ValueError
        elif key == "vcs.ref.head.revision":
            if not _SHA.fullmatch(v):
                raise ValueError
        elif key == "verdikt.outcome":
            if v not in ("pass", "fail", "unknown"):
                raise ValueError
        elif key == "gen_ai.operation.name":
            if v not in ("invoke_agent", "execute_tool"):
                raise ValueError
        else:
            # Includes arguments and results even when synthetic capture is on.
            continue
        result.append(_attr(key, v))
    if len({i["key"] for i in result}) != len(result):
        raise ValueError
    return result


def _metadata(raw: bytes) -> bytes:
    if len(raw) > FILE_LIMIT:
        raise ValueError
    doc = json.loads(raw, object_pairs_hook=_unique)
    (resource,) = doc["resourceSpans"]
    (group,) = resource["scopeSpans"]
    if (
        group["scope"]["name"] != "verdikt.python"
        or not 1 <= len(group["spans"]) <= 512
    ):
        raise ValueError
    spans = []
    for s in group["spans"]:
        status = s["status"]["code"]
        if type(status) is not int or status not in (1, 2):
            raise ValueError
        span: Row = {
            "name": _label(s["name"]),
            "traceId": _identifier(s["traceId"], 32),
            "spanId": _identifier(s["spanId"]),
            "kind": 1,
            "status": {"code": status},
            "attributes": _attributes(s),
        }
        if "parentSpanId" in s:
            span["parentSpanId"] = _identifier(s["parentSpanId"])
        for field in ("startTimeUnixNano", "endTimeUnixNano"):
            if not re.fullmatch("[1-9][0-9]{0,19}", s[field]):
                raise ValueError
            span[field] = s[field]
        if int(span["endTimeUnixNano"]) < int(span["startTimeUnixNano"]):
            raise ValueError
        spans.append(span)
    if (
        len({s["traceId"] for s in spans}) != 1
        or len({s["spanId"] for s in spans}) != len(spans)
        or sum("parentSpanId" not in s for s in spans) != 1
    ):
        raise ValueError
    return json.dumps(
        {
            "resourceSpans": [
                {"scopeSpans": [{"scope": {"name": "verdikt.python"}, "spans": spans}]}
            ]
        },
        separators=(",", ":"),
    ).encode()


def _destination() -> tuple[str, str, int | None]:
    try:
        endpoint = os.getenv("VERDIKT_ENDPOINT", DEFAULT)
        if not re.fullmatch(
            r"https?://(?:[A-Za-z0-9.-]+|\[::1\])(?::[0-9]+)?/api/ingest", endpoint
        ):
            raise ValueError
        parsed = urlsplit(endpoint)
        host = parsed.hostname
        if (
            not host
            or parsed.port == 0
            or (
                parsed.scheme == "http"
                and host not in ("localhost", "127.0.0.1", "::1")
            )
        ):
            raise ValueError
        return parsed.scheme, host, parsed.port
    except ValueError:
        raise DeliveryError("Check VERDIKT_ENDPOINT.") from None


def upload_trace(raw: bytes) -> None:
    """Send one complete SDK trace, retrying transient failures once."""
    try:
        data = _metadata(raw)
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError):
        raise DeliveryError("Expected one valid Verdikt SDK trace.") from None
    if len(data) > LIMIT:
        raise DeliveryError("Metadata exceeds 256 KiB.")
    key = os.getenv("VERDIKT_STREAM_KEY", "")
    if not re.fullmatch("[A-Za-z0-9_-]{16,256}", key):
        raise DeliveryError("Check VERDIKT_STREAM_KEY.")
    scheme, host, port = _destination()
    kind = (
        http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
    )
    for attempt in range(2):
        connection = kind(host, port, timeout=5)
        try:
            connection.request(
                "POST",
                "/api/ingest",
                data,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": "Bearer " + key,
                },
            )
            status = connection.getresponse().status
            if status == 200:
                return
            if attempt or status not in TRANSIENT:
                raise DeliveryError(f"Receiver returned HTTP {status}.")
        except ssl.SSLError:
            raise DeliveryError("TLS verification or handshake failed.") from None
        except (OSError, http.client.HTTPException):
            if attempt:
                raise DeliveryError("Receiver unreachable.") from None
        finally:
            connection.close()
        time.sleep(0.25)
