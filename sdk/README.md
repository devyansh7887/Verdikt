# Verdikt Python recorder

## Acceptance criteria

Starting from a clean Python 3.10+ environment, a developer can install the local package and reproduce a failed invocation without credentials, a model or an exporter service. Capture synchronous and asynchronous tool boundaries as OTLP JSON. Retain exception identity and application results, isolate parallel runs, preserve nested parentage and report source locations relative to a checkout. Never infer causality from timing. No arguments, results, exception messages or absolute paths by default. Check non-disclosure with a canary, malformed configuration, bounded size, atomic writes, real OTLP decoding and a working manual CI artifact.

## Try it

From the Verdikt checkout, run these commands in a virtual environment.

```sh
python -m pip install ./sdk
python sdk/starter.py
```

Open [Verdikt](https://verdikkt.vercel.app/) and choose `verdikt-trace.json` from your working directory. A missing catalogue entry raises a real `LookupError` inside `lookup` and propagates through `submit`. The starter catches it after the recorder finishes. No keys or model required.

## Use in your own checkout

Install directly from GitHub. For repeatable builds, replace `main` with a reviewed commit SHA.

```sh
python -m pip install 'git+https://github.com/devyansh7887/Verdikt.git@main#subdirectory=sdk'
```

```python
from verdikt import trace_agent, trace_tool

@trace_tool(name="lookup")
def lookup(key: str) -> int:
    return {"pine": 12}[key]

@trace_tool(name="submit", depends_on=("lookup",))
def submit(price: int) -> int:
    return price * 2

@trace_agent(project="catalogue", output="verdikt-trace-{trace_id}.json")
def run(key: str) -> int:
    return submit(lookup(key))

run("pine")
run("maple")  # records the trace, then propagates KeyError
```

Use `async def` for coroutines. If a function yields values, trace its consumer instead. Await background tasks before leaving the agent. The SDK uses context variables to isolate concurrent runs. Calls to tools outside a traced run pass through. Each invocation of a decorated agent starts a separate trace.

- **History.** The default output replaces `verdikt-trace.json` atomically on each completed invocation, including a failed one. Use the trace ID template above for concurrent runs. Add `verdikt-trace*.json` to your project’s `.gitignore`. Ensure the output directory already exists. Oversized or incomplete runs and write failures issue a warning and preserve the previous file. Check for warnings before opening an existing file. Limits are 512 spans and 4 MiB per run.
- **Dependencies.** Spans include their enclosing parent. An error escaping from a nested tool establishes an edge when the exact same exception propagates. For data dependencies, declare the names of unique, completed earlier tool calls in `depends_on`. Missing or repeated producers leave the declared edges unset. A clean return has an unknown task outcome because execution success alone proves no business rule.
- **Source.** Run inside your Git checkout. The recorder reads the local revision via `git rev-parse` and exports relative Python file paths and line numbers. For exceptions it records the failing line within each decorated function. For successful calls it records the first line of the definition. Automatic revision links are withheld when a cited file is missing from the commit or differs from its committed bytes. This check covers only the cited paths on disk at export time. It cannot establish the revision of dynamically loaded code or unrelated files. Set `repository="https://github.com/owner/repo"` on `trace_agent` to identify a repository. GitHub Actions supplies this automatically. Set `revision` to a full lowercase commit SHA to explicitly assert a revision instead. The recorder trusts an explicit override, so verify it before sharing. No remote Git credentials are read.
- **Privacy.** Use neutral project and tool names. The recorder exports those names, status, timings, IDs, links, source metadata and built-in exception types. It omits messages, stack dumps, prompts and payloads by default. Project names, filenames, revisions and repo URLs may identify a private project. Review traces before sharing. The default is file-only. For deliberately synthetic arithmetic examples only, `synthetic=True` allows small integer operands and the integer result of tools named `sum`, `product` and `scale` with the exact supported argument shapes. Treat those numbers as public.
- **Offline import.** The file uses [OTLP JSON](https://opentelemetry.io/docs/specs/otlp/#json-protobuf-encoding). You can also open the [local workspace](http://127.0.0.1:5173/#runs) and choose **Import trace → OTLP file**. The browser and the full local evaluator use different checks. Both may abstain.

## Send each completed run to a hosted workspace

Install SDK 0.2.0 or later. Create a stream key in your Verdikt workspace and supply it through your runtime’s secret manager as `VERDIKT_STREAM_KEY`. Keep it out of code, browser scripts, logs and untrusted pull request jobs. Setting a key alone does nothing. Opt in on each agent you want to monitor.

```python
from verdikt import trace_agent

@trace_agent(project="catalogue", output="verdikt-trace-{trace_id}.json", upload=True)
def run(key: str) -> int:
    return {"pine": 12}[key]

run("pine")
```

After saving the file, the recorder posts the entire run to `https://verdikkt.vercel.app/api/ingest` with bearer authentication. It sends only metadata, including project and tool labels, relative source locations, timings, IDs, links, status and exception types. It strips arguments and results even for synthetic traces. Check these labels and paths before enabling delivery. Payload-dependent checks can abstain on the hosted copy. Use the local file for those checks.

For self-hosting, set `VERDIKT_ENDPOINT` to your trusted HTTPS origin plus `/api/ingest`. HTTP is limited to localhost, 127.0.0.1 and [::1]. No redirects, credentials in URLs, query strings or alternate paths are accepted.

- Runs are capped at 512 spans, 4 MiB on disk and 256 KiB of metadata per upload. Failed writes skip delivery.
- Each call waits for delivery. Async agents use a worker thread for network I/O. Socket operations have a five-second timeout. Network errors and HTTP 408, 429, 500, 502, 503 or 504 trigger one retry after 250 ms.
- HTTP 200 indicates acceptance. On failure, the SDK warns and leaves the local file intact. Check the key for HTTP 401. HTTP 409 indicates conflicting data for a previously used trace ID. Inspect the original run before retrying.
- To retry, use the **original unchanged file**. This preserves the trace ID and applies the same metadata filters. There is no background queue.

```sh
python -m verdikt upload verdikt-trace.json
```

Substitute the actual filename when using the history template.

## GitHub Actions

In the Verdikt repository or your fork, choose **Actions → Record a Verdikt trace → Run workflow**. Download the `verdikt-example` artifact, unzip it and import `verdikt-trace.json`. The [workflow](../.github/workflows/trace-example.yml) checks out the SDK, runs the synthetic starter and publishes just this trace for one day. It does not run another repository’s code. GitHub readers may be able to download artifacts. Only publish reviewed test data.

To test locally after Verdikt setup, run these commands from the repository root.

```sh
PYTHONPATH=sdk/src:backend:. .venv/bin/pytest -q sdk/tests
.venv/bin/ruff check sdk/src sdk/tests sdk/starter.py
MYPYPATH=sdk/src:backend .venv/bin/mypy --ignore-missing-imports --explicit-package-bases sdk/src sdk/tests sdk/starter.py
```

## Hosted delivery acceptance

The default must remain file-only. Explicit uploads send one complete metadata-only trace after local persistence, preserve both successes and exceptions, use scoped environment credentials and never follow redirects. Check failed delivery, retry safety, isolated concurrent invocations and synthetic payload removal using a loopback server and the real OTLP decoder. A manual retry must validate the saved SDK file and omit payloads too.
