import { useEffect, useRef, useState } from "react";
import { ArrowRight, Check, Copy, Download, Github } from "lucide-react";
import starter from "../../sdk/starter.py?raw";
import { download, github } from "./history";

export type Project = {
  url: string;
  language: string;
  files: string[];
  truncated: boolean;
  hints: string[];
  python: boolean;
  private?: boolean;
};
class SetupError extends Error {}

export async function discover(
  value: string,
  token?: string,
  signal?: AbortSignal,
): Promise<Project> {
  const url = github(value);
  if (!url)
    throw new SetupError(
      "Enter a GitHub repository as owner/repo or https://github.com/owner/repo.",
    );
  const privateMode = token !== undefined;
  if (privateMode && !/^github_pat_[A-Za-z0-9_]{20,220}$/.test(token))
    throw new SetupError(
      "Use a fine-grained GitHub token for this repository.",
    );
  const endpoint =
    "https://api.github.com/repos/" + url.split("/").slice(-2).join("/");
  async function read(path: string) {
    const r = await fetch(endpoint + path, {
      credentials: "omit",
      redirect: "error",
      referrerPolicy: "no-referrer",
      cache: "no-store",
      signal: signal
        ? AbortSignal.any([signal, AbortSignal.timeout(12000)])
        : AbortSignal.timeout(12000),
      headers: token ? { Authorization: "Bearer " + token } : {},
    });
    if (privateMode && [401, 403, 404].includes(r.status))
      throw new SetupError(
        "GitHub denied access. Check the repository, token expiry, Contents read permission and any required organisation approval.",
      );
    if (r.status === 403 || r.status === 429)
      throw new SetupError(
        "GitHub rate limit reached. You can still open a trace directly.",
      );
    if (r.status === 404)
      throw new SetupError(
        "Public repository unavailable. Check the name or choose Private.",
      );
    if (!r.ok)
      throw new SetupError(
        "Could not read this repository. Check its default branch and try again.",
      );
    return r.json();
  }
  const meta = await read("");
  if (
    typeof meta?.full_name !== "string" ||
    meta.private !== privateMode ||
    github(meta.full_name)?.toLowerCase() !== url.toLowerCase()
  )
    throw new SetupError(
      "Could not verify the repository name and visibility. Check the selected mode.",
    );
  const tree = await read("/git/trees/HEAD?recursive=1");
  const files: string[] = (tree.tree ?? [])
    .filter((x: { type: string }) => x.type === "blob")
    .map((x: { path: string }) => x.path);
  const markers = files.filter((p) =>
    /(^|\/)(pyproject\.toml|requirements\.txt|agent\.py|main\.py|package\.json|pom\.xml|go\.mod|Cargo\.toml|langgraph\.json)$/.test(
      p,
    ),
  );
  const hints = [
    ["LangGraph", /(^|\/)langgraph\.json$/],
    ["CrewAI", /(^|\/)config\/agents\.ya?ml$/],
    ["Google ADK", /(^|\/)agent\.py$/],
    ["OpenTelemetry", /(^|\/)(otelcol[-.].*ya?ml|otel-config\.ya?ml)$/],
  ] as const;
  return {
    python: meta.language === "Python" || files.some((p) => p.endsWith(".py")),
    hints: hints
      .filter(
        ([name, re]) =>
          files.some((path) => re.test(path)) &&
          (name !== "Google ADK" ||
            files.some((path) => path.endsWith("agent_engine_config.json"))),
      )
      .map(([name]) => name),
    url,
    private: privateMode,
    language: meta.language || "Unknown",
    files: markers.slice(0, 8),
    truncated: tree.truncated === true,
  };
}
function Code({ text }: { text: string }) {
  const [label, set] = useState("Copy");
  return (
    <div className="vd-code">
      <pre>{text}</pre>
      <button
        className="vd-copy"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            set("Copied");
          } catch {
            set("Select code manually");
          }
        }}
      >
        {label === "Copied" ? <Check /> : <Copy />}
        {label}
      </button>
    </div>
  );
}
export function Connect({ onProject }: { onProject: (p: Project) => void }) {
  const [url, edit] = useState("");
  const [error, set] = useState("");
  const [busy, working] = useState(false);
  const [privateMode, mode] = useState(false);
  const tokenField = useRef<HTMLInputElement>(null);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);

  return (
    <form
      className="vd-stack"
      autoComplete="off"
      noValidate
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        const token = privateMode
          ? (tokenField.current?.value.trim() ?? "")
          : undefined;
        if (tokenField.current) tokenField.current.value = "";
        const controller = new AbortController();
        request.current = controller;
        set("");
        working(true);
        try {
          const project = await discover(url, token, controller.signal);
          if (!controller.signal.aborted) onProject(project);
        } catch (e) {
          if (controller.signal.aborted) return;
          set(
            e instanceof SetupError
              ? e.message
              : "GitHub could not be reached. Check your connection or open a trace directly.",
          );
        } finally {
          working(false);
        }
      }}
    >
      <div
        className="vd-actions"
        role="group"
        aria-label="Repository visibility"
      >
        {[false, true].map((value) => (
          <button
            type="button"
            className="secondary"
            disabled={busy}
            key={String(value)}
            aria-pressed={privateMode === value}
            onClick={() => {
              if (privateMode === value) return;
              if (tokenField.current) tokenField.current.value = "";
              edit("");
              set("");
              mode(value);
            }}
          >
            {value ? "Private" : "Public"}
          </button>
        ))}
      </div>
      <label>
        {privateMode ? "Private" : "Public"} GitHub repository
        <input
          required
          disabled={busy}
          autoComplete="off"
          spellCheck={false}
          placeholder="https://github.com/owner/repository"
          value={url}
          onChange={(e) => edit(e.target.value)}
        />
      </label>
      {privateMode ? (
        <>
          <p>
            <a
              href="https://github.com/settings/personal-access-tokens/new"
              target="_blank"
              rel="noreferrer"
            >
              Create a fine-grained token ↗
            </a>{" "}
            for the repository owner. Set a short expiry, select only this
            repository and grant Contents read-only. GitHub includes Metadata
            read access.
          </p>
          <label>
            Fine-grained GitHub token
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              autoCapitalize="none"
              required
              disabled={busy}
              ref={tokenField}
            />
          </label>
          <p>
            Your browser sends the token directly to GitHub for two reads.
            Verdikt clears the field when you connect. Revoke access in{" "}
            <a
              href="https://github.com/settings/personal-access-tokens"
              target="_blank"
              rel="noreferrer"
            >
              GitHub settings ↗
            </a>{" "}
            after setup.
          </p>
          <p>
            Connected runs can include private repository names and paths.
            Review them before saving, sharing or streaming.
          </p>
        </>
      ) : null}
      <p>
        Verdikt reads the repository language and default branch file names. No
        code is run. A recorded trace is required to see what happened.
      </p>
      <button className="primary" disabled={busy}>
        <Github />
        {busy ? "Reading repository…" : "Connect repository"}
        <ArrowRight />
      </button>
      {error && (
        <p className="red" role="alert">
          {error}
        </p>
      )}
      <p>
        Prefer to stay offline? <a href="#setup">Use the local recorder</a>{" "}
        without sharing credentials.
      </p>
    </form>
  );
}
export function Setup({ project }: { project?: Project }) {
  const [tab, choose] = useState(
    project && !project.python ? "OpenTelemetry" : "Python",
  );
  const install =
    'python -m pip install "git+https://github.com/devyansh7887/Verdikt.git@3f49a6d109b158f08436e8019b49d7381c4672ee#subdirectory=sdk"';
  const options = project ? ', repository="' + project.url + '"' : "";
  return (
    <div className="vd-stack">
      {project && (
        <div className="vd-summary">
          <strong>Connected · {project.url.slice(19)}</strong>
          {project.private && (
            <p>
              Private repository verified ·{" "}
              <a
                href="https://github.com/settings/personal-access-tokens"
                target="_blank"
                rel="noreferrer"
              >
                Revoke token ↗
              </a>
            </p>
          )}
          <p>Primary language · {project.language}</p>
          {project.files.length > 0 && <code>{project.files.join(" · ")}</code>}
          {project.hints.length > 0 && (
            <p>
              Possible framework from file names · {project.hints.join(", ")}
            </p>
          )}
          <p>
            {project.python
              ? "Wrap your Python entry point and individual tool calls."
              : "Use your existing OpenTelemetry exporter to capture a run."}
          </p>
          {project.truncated && <p>GitHub returned a partial tree.</p>}
        </div>
      )}
      <div className="vd-actions">
        {["Python", "OpenTelemetry", "GitHub Actions"].map((x) => (
          <button
            key={x}
            className="secondary"
            aria-pressed={tab === x}
            onClick={() => choose(x)}
          >
            {x}
          </button>
        ))}
      </div>
      {tab === "Python" && (
        <>
          <h3>1. Install in your project</h3>
          <p>
            Use a virtual environment with Git and Python 3.10 or newer. The
            recorder runs locally without a model key.
          </p>
          <Code text={install} />
          <h3>2. Record one run</h3>
          <p>
            Try a deliberate lookup error in a scratch directory. Save the
            starter as starter.py and run it once.
          </p>
          <button
            className="secondary"
            onClick={() => download("starter.py", starter)}
          >
            <Download />
            Download starter.py
          </button>
          <Code text="python starter.py" />
          <p>
            For your own code, decorate the entry point and the functions it
            calls. Use explicit dependencies for sequential steps. The file is
            replaced on each run.
          </p>
          <Code
            text={
              'from verdikt import trace_agent, trace_tool\n\n@trace_tool(name="lookup")\ndef lookup(item):\n    return {"pine": 12}[item]\n\n@trace_agent(project="my-agent"' +
              options +
              ')\ndef run(item):\n    return lookup(item)\n\nrun("maple")  # raises KeyError after recording'
            }
          />
          <h3>3. Open verdikt-trace.json</h3>
          <p>
            Run from a committed Git checkout for file and line links. Ignore
            verdikt-trace*.json in Git. Keep synthetic content off for real
            inputs.
          </p>
          <h3>Optional · Stream completed traces</h3>
          <a href="#cloud">Open live workspace</a>
          <p>
            Create an ingestion key. Use your secret manager to inject it as{" "}
            <code>VERDIKT_STREAM_KEY</code> into the agent process. Keep it out
            of source control. The GitHub token is only for setup.
          </p>
          <Code
            text={
              '@trace_agent(project="my-agent"' + options + ", upload=True)"
            }
          />
          <p>
            Replace the entry point decorator above to send metadata after each
            run. Leave upload off for local-only recording.
          </p>
        </>
      )}
      {tab === "OpenTelemetry" && (
        <>
          <h3>Export a trace from any language</h3>
          <p>
            Choose an OTLP JSON export with resourceSpans, scopeSpans and spans.
            Use hex IDs, integer status codes and nanosecond timestamps. Console
            logs and repository archives are unsupported.
          </p>
          <p>
            Record verdikt.outcome as pass, fail or unknown on the root. Link
            the root or a submit tool to upstream spans with verdikt.depends_on.
            Include gen_ai.tool.name and error.type where available.
          </p>
          <p>
            Add code.file.path, code.line.number, vcs.repository.url.full and
            vcs.ref.head.revision for revision-specific source links. Use the
            local service for binary Protobuf or streaming.
          </p>
          <a
            href="https://github.com/devyansh7887/Verdikt#data-and-decisions"
            target="_blank"
            rel="noreferrer"
          >
            Local receiver guide ↗
          </a>
        </>
      )}
      {tab === "GitHub Actions" && (
        <>
          <h3>Bring in a CI investigation</h3>
          <p>
            Instrument your entry point using the Python instructions. Put this
            step after the run in a trusted, private job. Artifact readers can
            see metadata, including file names. Review it before uploading.
          </p>
          <Code
            text={
              "- uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9\n  if: always()\n  with:\n    name: agent-trace\n    path: verdikt-trace.json\n    retention-days: 1\n    if-no-files-found: error"
            }
          />
          <p>
            Open the job summary, download the artifact, unzip it and select the
            JSON file here.
          </p>
          <a
            href={
              (project?.url ?? "https://github.com/devyansh7887/Verdikt") +
              "/actions"
            }
            target="_blank"
            rel="noreferrer"
          >
            Open Actions ↗
          </a>
          <a
            href="https://github.com/devyansh7887/Verdikt/blob/main/.github/workflows/trace-example.yml"
            target="_blank"
            rel="noreferrer"
          >
            View the complete example ↗
          </a>
        </>
      )}
      <a className="primary" href="#cases">
        Return to import <ArrowRight />
      </a>
    </div>
  );
}
