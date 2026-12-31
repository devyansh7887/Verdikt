"""OTLP 1.12.0. Convert wire values to the v1 evidence allowlist."""

import base64
import json
import math
import re
import zlib
from typing import Any

from google.protobuf.json_format import ParseDict
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest as Request,
)
from opentelemetry.proto.trace.v1.trace_pb2 import Span

LIMIT = 4 * 1024**2
PROTO = "application/x-protobuf"
JSON = "application/json"


class TooLarge(ValueError):
    pass


async def body(request: Any) -> bytes:
    gzip = request.headers.get("content-encoding", "identity")
    if gzip not in ("gzip", "identity"):
        raise ValueError
    stream = zlib.decompressobj(31) if gzip == "gzip" else None
    size = 0
    data = bytearray()
    async for chunk in request.stream():
        size += len(chunk)
        if size > LIMIT:
            raise TooLarge
        data.extend(
            stream.decompress(chunk, LIMIT + 1 - len(data)) if stream else chunk
        )
        if len(data) > LIMIT:
            raise TooLarge
    if stream and (not stream.eof or stream.unused_data):
        raise ValueError
    return bytes(data)


SECRET = re.compile(
    r"(?i)password|passwd|secret|token|api.?key|credential|authorization|cookie|private.?key|reasoning|chain.of.thought|thinking|analysis"
)
MASK = re.compile(
    r"(?i)\b(?:bearer|basic)\s+\S+|[\w.+-]+@[\w.-]+|(?:/(?:Users|home|root|private|etc|var)/|~/|[A-Z]:\\Users\\)\S*|[\w+/=-]{32,}|(?:sk-|ghp_|github_pat_)\S+"
)
FIELDS = {
    "service.name": "service",
    "service.version": "service_version",
    "gen_ai.operation.name": "operation",
    "gen_ai.tool.name": "tool",
    "gen_ai.tool.call.id": "tool_call_id",
    "gen_ai.tool.call.arguments": "input",
    "gen_ai.tool.call.result": "output",
    "gen_ai.input.messages": "input",
    "gen_ai.output.messages": "output",
    "gen_ai.request.model": "model",
    "error.type": "error_type",
    **{
        "verdikt." + k: k
        for k in [
            "task",
            "task_id",
            "agent_version",
            "outcome",
            "check_id",
            "dataset_version",
            "stage",
            "step_index",
            "attempt",
            "retry_group",
            "max_attempts",
            "depends_on",
        ]
    },
}


class DuplicateKey(ValueError):
    """A last-write-wins parse would change the evidence."""


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise DuplicateKey
    return result


def clean(x: Any, d: int = 0) -> Any:
    if d > 16:
        raise ValueError
    if isinstance(x, dict):
        if any("\0" in key for key in x):
            return "[redacted]"
        if str(x.get("role", "")).lower() == "analysis" or str(
            x.get("type", "")
        ).lower() in ("reasoning", "thinking", "analysis"):
            return "[redacted]"
        return {
            MASK.sub("[redacted]", k.replace(chr(0), "")): clean(v, d + 1)
            for k, v in x.items()
            if not SECRET.search(k)
        }
    if isinstance(x, list):
        return [clean(v, d + 1) for v in x]
    if isinstance(x, str):
        if x.lstrip().startswith(("{", "[")):
            try:
                obj = json.loads(x, object_pairs_hook=_unique)
            except DuplicateKey:
                return "[redacted]"
            except ValueError:
                pass
            else:
                parsed = clean(obj, d + 1)
                if parsed == "[redacted]":
                    return parsed
                return json.dumps(
                    parsed,
                    ensure_ascii=False,
                    sort_keys=True,
                    allow_nan=False,
                )
        if SECRET.search(x) or "<think" in x.lower():
            return "[redacted]"
        return MASK.sub("[redacted]", x.replace("\0", ""))
    if isinstance(x, float) and not math.isfinite(x):
        raise ValueError
    return x


def value(v: Any, d: int = 0) -> Any:
    if d > 16:
        raise ValueError
    k = v.WhichOneof("value")
    if k == "array_value":
        return [value(a, d + 1) for a in v.array_value.values]
    if k == "kvlist_value":
        try:
            return _unique(
                [(a.key, value(a.value, d + 1)) for a in v.kvlist_value.values]
            )
        except DuplicateKey:
            return "[redacted]"
    if k in ("string_value", "bool_value", "double_value", "int_value"):
        return getattr(v, k)
    return None


def valid(x: str, n: int) -> str:
    if (
        not isinstance(x, str)
        or len(x) != n
        or not re.fullmatch("[a-fA-F0-9]+", x)
        or not int(x, 16)
    ):
        raise ValueError
    return x.lower()


def normalize(s: Any, resource: Any, scope: str, capture: bool) -> dict:
    t = valid(s.trace_id.hex(), 32)
    i = valid(s.span_id.hex(), 16)
    p = valid(s.parent_span_id.hex(), 16) if s.parent_span_id else None
    a, b = s.start_time_unix_nano, s.end_time_unix_nano
    if (
        s.kind not in range(6)
        or p == i
        or not a
        or b < a
        or b >= 2**63
        or not s.name
        or s.status.code not in (0, 1, 2)
    ):
        raise ValueError
    row: dict = {
        "trace_id": t,
        "span_id": i,
        "parent_id": p,
        "start_ns": a,
        "end_ns": b,
        "duration_ms": (b - a) / 1e6,
        "kind": s.kind,
        "status": ["unset", "ok", "error"][s.status.code],
        "depends_on": [],
        "links": [],
    }

    def put(k: str, v: Any) -> None:
        if (
            k in ("agent_version", "service_version")
            and isinstance(v, str)
            and re.fullmatch("[a-fA-F0-9]{40}", v)
        ):
            row[k] = v
            return
        v = clean(v)
        if not isinstance(v, str):
            v = json.dumps(v, sort_keys=True, allow_nan=False)
        if len(v.encode()) > 16384:
            row.setdefault("truncated", []).append(k)
            v = v.encode()[:16384].decode(errors="ignore")
        row[k] = v

    put("scope", scope)
    put("name", s.name)
    for link in s.links:
        lt = valid(link.trace_id.hex(), 32)
        li = valid(link.span_id.hex(), 16)
        row["links"].append({"trace_id": lt, "span_id": li})
        if lt == t:
            row["depends_on"].append(li)
    attrs = [*resource.attributes, *s.attributes]
    tool_span = any(
        a.key == "gen_ai.tool.name"
        or (a.key == "gen_ai.operation.name" and a.value.string_value == "execute_tool")
        for a in attrs
    )
    for attr in attrs:
        if tool_span and attr.key in (
            "gen_ai.input.messages",
            "gen_ai.output.messages",
        ):
            continue
        key = FIELDS.get(attr.key)
        if not key or (key in ("input", "output", "task") and not capture):
            continue
        if key in ("input", "output", "task", "tool") and key in row:
            row[key] = "[redacted]"
            continue
        v = value(attr.value)
        if v is None:
            continue
        if key == "depends_on":
            if isinstance(v, str):
                v = json.loads(v)
            if not isinstance(v, list):
                raise ValueError
            row[key].extend(valid(x, 16) for x in v)
        elif key in ("step_index", "attempt", "max_attempts"):
            if type(v) != int or v < 0:
                raise ValueError
            row[key] = v
        elif key == "outcome" and v not in ("pass", "fail", "unknown"):
            raise ValueError
        else:
            put(key, v)
    row["depends_on"] = sorted(set(row["depends_on"]))
    if i in row["depends_on"]:
        raise ValueError
    if row.get("dataset_version") == "historical":
        raise ValueError
    return row


def wire_span(item: dict) -> Any:
    for obj in [item, *item.get("links", [])]:
        for k, n in [("traceId", 32), ("spanId", 16), ("parentSpanId", 16)]:
            if k == "parentSpanId" and obj.get(k) == "":
                continue
            if k in obj:
                obj[k] = base64.b64encode(bytes.fromhex(valid(obj[k], n))).decode()
            elif k != "parentSpanId":
                raise ValueError
    if (
        type(item.get("kind", 0)) != int
        or type(item.get("status", {}).get("code", 0)) != int
    ):
        raise ValueError
    return ParseDict(item, Span(), ignore_unknown_fields=True, max_recursion_depth=32)


def decode(raw: bytes, mime: str, capture: bool = False) -> tuple[list[dict], int]:
    req = Request()
    groups: list[tuple[Any, Any, Any]] = []
    if mime == JSON:
        data = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(data, dict) or (data and "resourceSpans" not in data):
            raise ValueError
        if not isinstance(data.get("resourceSpans", []), list):
            raise ValueError
        for r in data.get("resourceSpans", []):
            res = req.resource_spans.add().resource
            ParseDict(
                r.get("resource", {}),
                res,
                ignore_unknown_fields=True,
                max_recursion_depth=32,
            )
            if not isinstance(r.get("scopeSpans", []), list):
                raise ValueError  # noqa: TRY004 - invalid envelope
            for g in r.get("scopeSpans", []):
                group = g.get("spans", [])
                if not isinstance(group, list):
                    raise ValueError  # noqa: TRY004 - invalid envelope
                groups.append((res, g.get("scope", {}).get("name", ""), group))
    elif mime == PROTO:
        req.ParseFromString(raw)
        groups = [
            (rs.resource, ss.scope.name, ss.spans)
            for rs in req.resource_spans
            for ss in rs.scope_spans
        ]
    else:
        raise ValueError
    if sum(len(g[2]) for g in groups) > 512:
        raise TooLarge
    rows = []
    bad = 0
    for res, scope, items in groups:
        for item in items:
            try:
                rows.append(
                    normalize(
                        wire_span(item) if mime == JSON else item, res, scope, capture
                    )
                )
            except Exception:  # noqa: BLE001 - isolate malformed spans
                bad += 1
    return rows, bad
