import { Workspace } from "./Workspace";
import { createRoot } from "react-dom/client";
import { useState, useRef, useEffect } from "react";
import {
  ArrowRight,
  Cloud,
  FileUp,
  Github,
  History,
  Laptop,
  LockKeyhole,
  Terminal,
  X,
  Trash2,
} from "lucide-react";
import { Replay } from "../demo/replay";
import { Library } from "../demo/Library";
import { runLink, type Detail } from "../src/data";
import { analyze } from "../demo/platform/analyze";
import { Connect, Setup, type Project } from "./Setup";
import { Vault } from "./Vault";
import { InvestigationView } from "./Investigation";
import {
  loadHistory,
  storeName,
  merge,
  report,
  type RecordOfRun,
} from "./history";
import "./platform.css";

function Benchmarks() {
  return (
    <section className="vd-study">
      <h3>Silent failures · 864 synthetic runs</h3>
      <p>
        <strong>432/576 localised (75%)</strong> · precision 100% · recall 75% ·
        F1 0.857 · 0/288 false alarms. Each family deliberately includes one
        hidden policy and three supported operations. These numbers describe the
        Python contract checker on scripted cases.
      </p>
      <a
        href="https://github.com/devyansh7887/Verdikt/blob/main/eval/semantic-transfer.md"
        target="_blank"
        rel="noreferrer"
      >
        Read the comparison ↗
      </a>
      <h3>Mild drift · 485 matched streams</h3>
      <p>
        Targeted detection reached <strong>302/485 (62.3%)</strong> versus
        182/485 (37.5%) for PSI. Median detection lag rose from 125 to 150
        arrivals among detected shifts.
      </p>
      <a
        href="https://github.com/devyansh7887/Verdikt/blob/main/eval/drift-followup.md"
        target="_blank"
        rel="noreferrer"
      >
        Read the drift study ↗
      </a>
    </section>
  );
}
const modalTitles: Record<string, string> = {
  "#setup": "Record an agent run",
  "#github": "Connect GitHub",
  "#backup": "Encrypted backup",
  "#paste": "Paste OTLP JSON",
};
function Dashboard({
  runs,
  route,
  rows,
  update,
  project,
  connect,
  remember,
  save,
  notice,
}: {
  runs: Detail[];
  route: string;
  rows: RecordOfRun[];
  update: (rows: RecordOfRun[]) => void;
  project?: Project;
  connect: (p?: Project) => void;
  remember: boolean;
  save: (yes: boolean) => void;
  notice: string;
}) {
  const [content, allow] = useState(false);
  const [error, fail] = useState("");
  const [text, edit] = useState("");
  const [drag, highlight] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const recent = useRef<HTMLElement>(null);
  const title = Object.hasOwn(modalTitles, route) ? modalTitles[route] : null;
  const selected = route.startsWith("#inspect/")
    ? rows.find((r) => r.id === route.slice(9))
    : undefined;
  useEffect(() => {
    if (route.startsWith("#inspect/") || route === "#cases")
      window.scrollTo(0, 0);
    if (title) {
      if (!dialog.current?.open) dialog.current?.showModal();
      dialog.current?.scrollTo(0, 0);
    } else {
      dialog.current?.close();
    }
    if (route === "#history") recent.current?.scrollIntoView();
    if (route !== "#paste") edit("");
    fail("");
  }, [route, title]);
  function add(batch: RecordOfRun[]) {
    update(merge(batch, rows));
  }
  function open(raw: string) {
    try {
      const results = analyze(raw, content);
      if (results.length > 30)
        throw Error(
          "Open up to 30 runs at once. Split this batch into smaller files.",
        );
      const batch = results.map((r) => ({
        ...r,
        opened: Date.now(),
        repo: r.repo ?? project?.url,
      }));
      add(batch);
      allow(false);
      fail("");
      location.hash = "inspect/" + batch[0].id;
    } catch (e) {
      fail(e instanceof Error ? e.message : "Could not read the trace.");
    }
  }
  async function file(f?: File) {
    if (!f) return;
    if (f.size > 4194304) return fail("Select an OTLP JSON file up to 4 MiB.");
    try {
      open(await f.text());
    } catch {
      fail("Could not read this file. Check file permissions and try again.");
    }
  }
  if (route === "#cloud") return <Workspace />;
  if (selected)
    return (
      <>
        <InvestigationView
          key={selected.id}
          run={selected}
          previous={rows
            .slice(rows.indexOf(selected) + 1)
            .find((r) => r.name === selected.name && r.repo === selected.repo)}
        />
        {notice && <p role="status">{notice}</p>}
      </>
    );
  const check = (
    <label className="vd-check">
      <input
        type="checkbox"
        checked={content}
        onChange={(e) => allow(e.target.checked)}
      />
      Check sanitised synthetic inputs and outputs
    </label>
  );
  return (
    <Library
      runs={runs}
      intro={
        <>
          <section className="intro vd-intro" aria-label="Debug a run">
            <div>
              <div className="eyebrow">
                <Terminal /> Agent trace debugger
              </div>
              <h1>
                Find the first <em>wrong step.</em>
              </h1>
              <p>
                Open a trace to see where your agent went wrong. Starting with a
                repository? Connect it and record a run first.
              </p>
              <div className="launch">
                <a className="primary" href="#github">
                  <Github />
                  Connect GitHub
                </a>
                <a href="#setup">
                  Set up an agent <ArrowRight />
                </a>
              </div>
              <div className="vd-example vd-actions">
                <a href="#cloud">
                  <Cloud /> Live workspace
                </a>
                <span>Sign in to stream runs</span>
              </div>
              <div className="vd-example">
                No trace yet?{" "}
                <a href={runLink(runs[0])}>
                  Inspect example <ArrowRight />
                </a>
              </div>
            </div>
            <div className="sample-console vd-import">
              <div className="sample-title">
                <Laptop /> New investigation <span>Local analysis</span>
              </div>
              <div className="vd-pad">
                <input
                  type="file"
                  ref={input}
                  accept=".json,application/json"
                  aria-label="OTLP JSON file"
                  hidden
                  onChange={(e) => {
                    file(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <button
                  className="vd-open"
                  data-drag={drag}
                  onDragOver={(e) => {
                    e.preventDefault();
                    highlight(true);
                  }}
                  onDragLeave={() => highlight(false)}
                  onDrop={(e) => {
                    e.preventDefault();
                    highlight(false);
                    if (e.dataTransfer.files.length !== 1)
                      return fail("Drop one OTLP file at a time.");
                    file(e.dataTransfer.files[0]);
                  }}
                  onClick={() => input.current?.click()}
                >
                  <FileUp />
                  <b>Open trace file</b>
                  <span>or drop OTLP JSON here · 4 MiB max</span>
                </button>
                <div className="vd-line">
                  <small>
                    <LockKeyhole /> Trace stays in this tab
                  </small>
                  <a href="#paste">Paste JSON</a>
                </div>
                {check}
                {error && !title && (
                  <p className="red" role="alert">
                    {error}
                  </p>
                )}
              </div>
            </div>
          </section>
          {project && (
            <div className="vd-line vd-summary">
              <a href="#setup">
                <Github />
                {project.url.slice(19)} · Setup
              </a>
              <button onClick={() => connect(undefined)}>Disconnect</button>
            </div>
          )}
          <section
            className="vd-history"
            ref={recent}
            aria-label="Recent investigations"
          >
            <div className="library-title">
              <h2>
                <History /> Recent investigations
              </h2>
              <a href="#backup">
                <Cloud /> Encrypted backup
              </a>
            </div>
            {notice && <p role="status">{notice}</p>}
            {route.startsWith("#inspect/") && (
              <p role="alert">
                This trace is no longer in this tab. Reopen the original export.
              </p>
            )}
            {rows.length === 0 ? (
              <p className="vd-empty">
                Open your first run above. History stays in this tab unless you
                choose to save reports.
              </p>
            ) : (
              <div className="vd-records">
                {rows.map((r) => (
                  <div key={r.id}>
                    <a href={"#inspect/" + r.id}>
                      <b>{r.name}</b>
                      <span>
                        {r.steps.find((s) => s.id === r.candidate)?.name ??
                          "No unique suspect"}
                      </span>
                      <small>{new Date(r.opened).toLocaleString()}</small>
                      <strong
                        className={
                          r.outcome === "fail"
                            ? "red"
                            : r.outcome === "pass"
                              ? "green"
                              : "gold"
                        }
                      >
                        {r.outcome}
                      </strong>
                    </a>
                    <button
                      aria-label={"Forget " + r.name}
                      onClick={() => {
                        if (
                          confirm(
                            "Forget this report here? An existing encrypted backup is separate.",
                          )
                        )
                          update(rows.filter((x) => x.id !== r.id));
                      }}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </div>
            )}
            <label className="vd-check">
              <input
                type="checkbox"
                checked={remember}
                onChange={(e) => save(e.target.checked)}
              />
              Remember the last 30 reports on this device, without tool inputs
              or outputs
            </label>
          </section>
          <dialog
            ref={dialog}
            className="vd-modal"
            aria-labelledby="vd-title"
            onCancel={() => (location.hash = "cases")}
          >
            <div className="vd-line">
              <h2 id="vd-title">{title}</h2>
              <button
                aria-label="Close panel"
                onClick={() => (location.hash = "cases")}
              >
                <X />
              </button>
            </div>
            {route === "#github" && (
              <Connect
                onProject={(p) => {
                  connect(p);
                  location.hash = "setup";
                }}
              />
            )}
            {route === "#setup" && <Setup project={project} />}
            {route === "#backup" && <Vault rows={rows} restore={add} />}
            {route === "#paste" && (
              <div className="vd-stack">
                <p>
                  Analysis runs in this tab. Paste the JSON export, never access
                  keys.
                </p>
                <textarea
                  aria-label="OTLP JSON"
                  placeholder='{"resourceSpans": […]}'
                  spellCheck={false}
                  value={text}
                  onChange={(e) => edit(e.target.value)}
                />
                {check}
                {error && (
                  <p className="red" role="alert">
                    {error}
                  </p>
                )}
                <button
                  className="primary"
                  disabled={!text.trim()}
                  onClick={() => open(text)}
                >
                  Analyse trace
                </button>
              </div>
            )}
          </dialog>
        </>
      }
    />
  );
}
function App() {
  const [rows, set] = useState(loadHistory);
  const [project, connect] = useState<Project>();
  const [remember, flag] = useState(() => {
    try {
      return localStorage.getItem(storeName) !== null;
    } catch {
      return false;
    }
  });
  const [notice, warn] = useState("");
  function persist(items: RecordOfRun[], yes: boolean) {
    try {
      if (yes) {
        const body = JSON.stringify(items.map(report));
        if (body.length > 2000000) throw Error();
        localStorage.setItem(storeName, body);
      } else localStorage.removeItem(storeName);
      flag(yes);
      warn("");
    } catch {
      warn(
        "Device storage unavailable or full. Changes are only in this tab. Earlier saved reports may remain.",
      );
    }
  }
  return (
    <Replay
      benchmarks={<Benchmarks />}
      home={(runs, route) => (
        <Dashboard
          {...{ runs, route, rows, project, connect, remember, notice }}
          update={(next) => {
            set(next);
            if (remember) persist(next, true);
          }}
          save={(yes) => {
            if (
              yes ||
              confirm(
                "Remove this device’s saved reports? Open reports remain in this tab.",
              )
            )
              persist(rows, yes);
          }}
        />
      )}
    />
  );
}
createRoot(document.getElementById("root")!).render(
  new URLSearchParams(location.search).has("trial") ? <Replay /> : <App />,
);
