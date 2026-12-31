"""Local OTLP JSON with optional metadata-only delivery."""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar, cast

__all__ = ["trace_agent", "trace_tool"]

F = TypeVar("F", bound=Callable[..., Any])
Row = dict[str, Any]
_REPO = re.compile(r"https://github\.com/[\w-]{1,39}/[\w.-]{1,100}", re.ASCII)
_SHA = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
_PRIVATE = re.compile(
    r"(?i)token|password|passwd|authoriz|credential|cookie|bearer|reasoning|analysis|thinking|"
    r"private[._-]?key|api[._-]?key|secret|gh[pousr]_|github_pat_|sk-|AKIA|AIza|[\w-]{32,}"
)


def _safe_repository(url: str) -> bool:
    return bool(
        _REPO.fullmatch(url)
        and not _PRIVATE.search(url)
        and url.split("/")[-1] not in {".", ".."}
    )


def _label(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_][\w.-]{0,63}", name, re.ASCII) or _PRIVATE.search(
        name
    ):
        raise ValueError("Choose a short non-sensitive name without spaces.")
    return name


def _attr(key: str, value: str | int | list[str]) -> Row:
    if isinstance(value, list):
        typed: Row = {"arrayValue": {"values": [{"stringValue": x} for x in value]}}
    elif isinstance(value, int):
        typed = {"intValue": str(value)}
    else:
        typed = {"stringValue": value}
    return {"key": key, "value": typed}


def _checkout() -> tuple[Path, str | None]:
    root = Path.cwd()
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel", "HEAD"],
            capture_output=True,
            timeout=1,
            check=True,
            text=True,
        )
        path, sha = result.stdout.splitlines()
        return Path(path), sha if _SHA.fullmatch(sha) else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return root, None


@dataclass
class _Run:
    directory: Path
    synthetic: bool
    trace: str = field(default_factory=lambda: secrets.token_hex(16))
    spans: list[Row] = field(default_factory=list)
    closed: bool = False
    overflow: bool = False


def _matches_checkout(run: _Run, sha: str) -> bool:
    """Never link a working copy edit or untracked source to committed code."""
    files = sorted(
        {
            item["value"]["stringValue"]
            for span in run.spans
            for item in span["attributes"]
            if item["key"] == "code.file.path"
        }
    )
    if not files:
        return False

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args, "--", *files],
            cwd=run.directory,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
            capture_output=True,
            check=True,
            text=True,
            timeout=2,
        ).stdout

    try:
        # Inspect only cited paths. Raw blob comparison disables clean filters.
        entries = git("ls-tree", "-z", sha).rstrip("\0").split("\0")
        committed = {}
        for entry in entries:
            if not entry:
                return False
            info, path = entry.split("\t", 1)
            mode, kind, blob = info.split(" ")
            if kind != "blob" or mode not in ("100644", "100755"):
                return False
            committed[path] = blob
        if set(committed) != set(files):
            return False
        return git("hash-object", "--no-filters").splitlines() == [
            committed[f] for f in files
        ]
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


@dataclass
class _Frame:
    run: _Run
    span_id: str
    errors: list[tuple[BaseException, str]] = field(default_factory=list)


_current: ContextVar[_Frame | None] = ContextVar("verdikt_frame", default=None)


def _source(code: Any, root: Path, error: BaseException | None) -> list[Row]:
    try:
        path = Path(code.co_filename).resolve().relative_to(root.resolve()).as_posix()
    except (OSError, RuntimeError, ValueError):
        return []
    if (
        len(path) > 240
        or not re.fullmatch(r"[a-zA-Z0-9_./-]+\.py", path)
        or _PRIVATE.search(path)
        or any(part.startswith(".") for part in path.split("/"))
    ):
        return []
    line = code.co_firstlineno
    tb = error.__traceback__ if error is not None else None
    while tb:
        if tb.tb_frame.f_code is code:
            line = tb.tb_lineno
            break
        tb = tb.tb_next
    return [_attr("code.file.path", path), _attr("code.line.number", line)]


def _integer(n: Any) -> bool:
    return type(n) is int and abs(n) <= 10**18


def _arithmetic(name: str, args: Row, output: Any) -> list[Row]:
    # Only intentionally narrow numerical shapes. Never stringify arbitrary objects.
    if type(output) is dict and list(output) == ["value"]:
        output = output["value"]
    if not _integer(output):
        return []
    if name == "scale" and args.keys() == {"value", "numerator", "denominator"}:
        if not all(map(_integer, args.values())):
            return []
    elif name in ("sum", "product") and args.keys() == {"values"}:
        numbers = args["values"]
        if (
            type(numbers) is not list
            or not 1 <= len(numbers) <= 128
            or not all(map(_integer, numbers))
        ):
            return []
    else:
        return []
    return [
        _attr("gen_ai.tool.call.arguments", json.dumps(args)),
        _attr("gen_ai.tool.call.result", json.dumps({"value": output})),
    ]


def _save(run: _Run, output: str | Path) -> bytes:
    # A partial dependency graph can suggest the wrong culprit.
    if run.overflow or any("endTimeUnixNano" not in s for s in run.spans):
        raise ValueError("Incomplete run")
    data = json.dumps(
        {
            "resourceSpans": [
                {
                    "scopeSpans": [
                        {"scope": {"name": "verdikt.python"}, "spans": run.spans}
                    ]
                }
            ]
        },
        separators=(",", ":"),
    ).encode()
    if len(data) > 4 * 1024**2:
        raise ValueError("Oversized trace")
    target = Path(str(output).replace("{trace_id}", run.trace))
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        try:
            tmp.write(data)
            tmp.close()
            os.replace(tmp.name, target)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return data


@contextmanager
def _record(
    fn: Callable[..., Any],
    name: str,
    args: tuple,
    kwargs: Row,
    config: tuple[str | Path, bool, str | None, str | None] | None,
    depends_on: tuple[str, ...],
    pending: list[bytes],
) -> Iterator[list[Any]]:
    parent = None if config else _current.get()
    attrs: list[Row] = []
    if config is not None:
        _output, synthetic, repository, revision = config
        directory, sha = _checkout()
        run = _Run(directory, synthetic)
        repo = os.getenv("GITHUB_REPOSITORY")
        if not repository and os.getenv("GITHUB_ACTIONS") == "true" and repo:
            repository = "https://github.com/" + repo
        attrs.extend(
            [
                _attr("gen_ai.operation.name", "invoke_agent"),
                _attr("verdikt.task_id", name),
            ]
        )
        if repository and _safe_repository(repository):
            attrs.append(_attr("vcs.repository.url.full", repository))
    elif parent is not None and not parent.run.closed:
        run = parent.run
        attrs.extend(
            [
                _attr("gen_ai.operation.name", "execute_tool"),
                _attr("gen_ai.tool.name", name),
            ]
        )
    else:
        yield []
        return
    if len(run.spans) >= 512:
        run.overflow = True
        yield []
        return
    deps = []
    for key in depends_on:
        prior = [
            s["spanId"]
            for s in run.spans
            if s["name"] == key and "endTimeUnixNano" in s
        ]
        if len(prior) == 1:
            deps.extend(prior)
        else:
            # A missing or repeated declared producer invalidates the edge.
            deps = []
            break
    start = time.time_ns()
    frame = _Frame(run, secrets.token_hex(8))
    span: Row = {
        "traceId": run.trace,
        "spanId": frame.span_id,
        "name": name,
        "kind": 1,
        "startTimeUnixNano": str(start),
        "attributes": attrs,
    }
    if parent:
        span["parentSpanId"] = parent.span_id
    run.spans.append(span)
    token = _current.set(frame)
    error = None
    result: list[Any] = []
    try:
        yield result
    except BaseException as exc:
        error = exc
        if parent:
            parent.errors.append((exc, frame.span_id))
        deps.extend(i for child, i in frame.errors if child is exc)
        raise
    finally:
        _current.reset(token)
        frame.errors.clear()
        try:
            span["endTimeUnixNano"] = str(max(start, time.time_ns()))
            span["status"] = {"code": 2 if error is not None else 1}
            attrs.extend(_source(fn.__code__, run.directory, error))
            if error is not None:
                error_type = type(error).__name__
                attrs.append(
                    _attr(
                        "error.type",
                        error_type
                        if type(error).__module__ == "builtins"
                        and not _PRIVATE.search(error_type)
                        else "ApplicationError",
                    )
                )
            if deps:
                attrs.append(_attr("verdikt.depends_on", list(dict.fromkeys(deps))))
            if config is not None:
                run.closed = True
                attrs.append(
                    _attr("verdikt.outcome", "fail" if error is not None else "unknown")
                )
                if revision or (sha and _matches_checkout(run, sha)):
                    attrs.append(_attr("vcs.ref.head.revision", revision or sha or ""))
                pending.append(_save(run, config[0]))
            elif run.synthetic and result:
                bound = inspect.signature(fn).bind(*args, **kwargs)
                attrs.extend(_arithmetic(name, bound.arguments, result[0]))
        except Exception:  # noqa: BLE001 - never mask the wrapped failure
            # Never leak argument values, file paths or the original exception.
            try:
                warnings.warn(
                    "Verdikt could not record this trace completely.",
                    RuntimeWarning,
                    stacklevel=2,
                )
            except Warning:
                pass


def _attempt(data: bytes) -> None:
    from .delivery import DeliveryError, upload_trace

    try:
        upload_trace(data)
    except DeliveryError as exc:
        _warn(str(exc))


def _warn(reason: str) -> None:
    try:
        warnings.warn(
            "Verdikt upload failed. " + reason + " Local trace preserved.",
            RuntimeWarning,
            stacklevel=3,
        )
    except Exception:  # noqa: BLE001 - warning filters must not affect the application
        return


def _decorator(
    name: str,
    config: tuple[str | Path, bool, str | None, str | None] | None,
    depends_on: tuple[str, ...],
    upload: bool = False,
) -> Callable[[F], F]:
    _label(name)

    def wrap(fn: F) -> F:
        if inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn):
            raise TypeError("Trace the function consuming the generator instead.")
        if inspect.iscoroutinefunction(fn):

            @wraps(fn)
            async def async_call(*args: Any, **kwargs: Any) -> Any:
                pending: list[bytes] = []
                try:
                    with _record(
                        fn, name, args, kwargs, config, depends_on, pending
                    ) as result:
                        result.append(await fn(*args, **kwargs))
                        return result[0]
                finally:
                    if upload and pending:
                        try:
                            await asyncio.to_thread(_attempt, pending[0])
                        except Exception:  # noqa: BLE001 - executor may be shutting down
                            _warn("Upload unavailable.")

            return cast(F, async_call)

        @wraps(fn)
        def call(*args: Any, **kwargs: Any) -> Any:
            pending: list[bytes] = []
            try:
                with _record(
                    fn, name, args, kwargs, config, depends_on, pending
                ) as result:
                    result.append(fn(*args, **kwargs))
                    return result[0]
            finally:
                if upload and pending:
                    try:
                        _attempt(pending[0])
                    except Exception:  # noqa: BLE001 - preserve the application result
                        _warn("Upload unavailable.")

        return cast(F, call)

    return wrap


def trace_agent(
    *,
    project: str,
    output: str | Path = "verdikt-trace.json",
    repository: str | None = None,
    revision: str | None = None,
    synthetic: bool = False,
    upload: bool = False,
) -> Callable[[F], F]:
    """Write one trace after each invocation. Use {trace_id} in output for history."""
    if repository is not None and not _safe_repository(repository):
        raise ValueError("Expected a bare HTTPS GitHub repository URL")
    if revision is not None and not _SHA.fullmatch(revision):
        raise ValueError("Expected a full lowercase Git SHA")
    if type(synthetic) is not bool:
        raise ValueError("synthetic must be boolean")
    if type(upload) is not bool:
        raise ValueError("upload must be boolean")
    return _decorator(project, (output, synthetic, repository, revision), (), upload)


def trace_tool(*, name: str, depends_on: tuple[str, ...] = ()) -> Callable[[F], F]:
    """Trace a tool and optionally declare unique prior producers by name."""
    return _decorator(name, None, tuple(_label(dep) for dep in depends_on))
