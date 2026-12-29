import { useEffect, useRef, useState } from "react";

import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  Copy,
  FileUp,
  Layers3,
  ChartNoAxesColumn,
  ClipboardCheck,
  RefreshCw,
  Search,
  Upload,
  X,
} from "lucide-react";
import {
  getRuns,
  request,
  Run,
  Detail,
  runLink,
  title,
  synthetic,
  label,
  archive,
} from "./data";
import { TraceCompare } from "./TraceCompare";
import { Workspace, Badge } from "./Workspace";

import { Commands, destinations, go } from "./Commands";

function loadComparison(run: Run) {
  return request<Detail>(
    "runs/" + encodeURIComponent(run.trace_id) + "?revision=" + run.revision,
  );
}

function JudgeStatus() {
  const [health, setHealth] = useState<{
    judge: string;
    judge_reason?: string;
    judge_ready: boolean;
  }>();
  useEffect(() => {
    const read = () =>
      fetch("/readyz")
        .then((r) => (r.ok ? r.json() : undefined))
        .then(setHealth)
        .catch(() => setHealth(undefined));
    void read();
    const timer = window.setInterval(read, 30000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <small
      role="status"
      className={
        "local" +
        (health
          ? health.judge === "off" || health.judge_ready
            ? ""
            : " warn"
          : " warn")
      }
    >
      Local · Judge{" "}
      {health?.judge_ready
        ? "ready"
        : health?.judge === "off"
          ? "off"
          : label(health?.judge_reason || "unavailable")}
    </small>
  );
}
function Import({
  close,
  refresh,
}: {
  close: () => void;
  refresh: () => void;
}) {
  const modal = useRef<HTMLDialogElement>(null);
  const [archive, setArchive] = useState(false);
  const [capture, setCapture] = useState(false);
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [id, setId] = useState("");
  useEffect(() => modal.current?.showModal(), []);
  async function upload() {
    setBusy(true);
    setMessage("");
    setId("");
    try {
      if (archive) {
        const r = await request<{
          runs: number;
          spans: number;
          runtime: number;
        }>("groundwork", "{}");
        setMessage(
          `${r.runs} runs · ${r.spans} solver spans · ${r.runtime} runtime events`,
        );
      } else if (file) {
        const response = await request<{
          accepted: number;
          duplicates: number;
          rejected: number;
          trace_ids: string[];
        }>(
          "import?capture=" + capture,
          file,
          /\.json$/i.test(file.name)
            ? "application/json"
            : "application/x-protobuf",
        );
        setMessage(
          `${response.accepted} accepted · ${response.duplicates} duplicate · ${response.rejected} rejected`,
        );
        setId(
          (response.accepted + response.duplicates && response.trace_ids[0]) ||
            "",
        );
      }
      refresh();
    } catch (error) {
      setMessage("Import failed. " + String(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog ref={modal} onClose={close} aria-labelledby="import-title">
      <div className="row">
        <h2 id="import-title">Import trace</h2>
        <button aria-label="Close" className="icon" onClick={close}>
          <X />
        </button>
      </div>
      <div className="toggle">
        {["OTLP file", "Groundwork"].map((s, i) => (
          <button
            key={s}
            disabled={busy}
            aria-pressed={archive === !!i}
            onClick={() => {
              setArchive(!!i);
              setId("");
              setMessage("");
            }}
          >
            {s}
          </button>
        ))}
      </div>
      {archive ? (
        <p>
          Load the pinned JSONL archive from the local Groundwork checkout.
          Existing records are preserved.
        </p>
      ) : (
        <>
          <label className="drop">
            <FileUp />
            {file?.name || "Choose OTLP JSON or Protobuf"}
            <input
              disabled={busy}
              type="file"
              accept=".json,.pb,.protobuf,.bin"
              onChange={(e) => {
                setFile(e.target.files?.[0]);
                setMessage("");
                setId("");
              }}
            />
          </label>
          <label>
            <input
              type="checkbox"
              checked={capture}
              onChange={(e) => setCapture(e.target.checked)}
            />{" "}
            Include synthetic content
          </label>
          <p>
            Metadata only by default. Use content capture only with sanitized
            test data. Limit 4 MiB.
          </p>
        </>
      )}
      <p role="status">{message}</p>
      {id ? (
        <a className="primary" href={"#run/" + id} onClick={close}>
          Open run <ArrowRight />
        </a>
      ) : (
        <button
          className="primary"
          disabled={busy || (!file && !archive)}
          onClick={upload}
        >
          {busy ? "Importing…" : "Import"}
        </button>
      )}
    </dialog>
  );
}
function Explorer({
  runs,
  filters,
  update,
}: {
  runs: Run[];
  filters: string[];
  update: (f: string[]) => void;
}) {
  const keys = ["model", "agent_version", "outcome"] as const;
  const edit = (i: number, s: string) =>
    update(filters.map((v, j) => (j === i ? s : v)));
  const matches = runs.filter(
    (r) =>
      (title(r) + " " + r.trace_id + " " + r.task_id + " " + r.service)
        .toLowerCase()
        .includes(filters[0].trim().toLowerCase()) &&
      keys.every((k, i) => !filters[i + 1] || filters[i + 1] === r[k]) &&
      (!filters[4] ||
        filters[4] ===
          (synthetic(r) ? "Synthetic" : archive(r) ? "Historical" : "OTLP")),
  );
  return (
    <>
      <div className="hero">
        <h1>
          Runs <small>{matches.length}</small>
        </h1>
      </div>
      <div className="filters">
        <label>
          <Search />
          <input
            type="search"
            aria-label="Search runs"
            placeholder="Search task or trace ID"
            value={filters[0]}
            onChange={(e) => edit(0, e.target.value)}
          />
        </label>
        {["Model", "Version", "Outcome", "Source"].map((key, i) => (
          <select
            key={key}
            aria-label={key}
            value={filters[i + 1]}
            onChange={(e) => edit(i + 1, e.target.value)}
          >
            <option value="">{key}</option>
            {(i === 3
              ? ["Historical", "Synthetic", "OTLP"]
              : [...new Set(runs.map((r) => r[keys[i]]).filter(Boolean))]
            ).map((v) => (
              <option key={v} value={v || undefined}>
                {v}
              </option>
            ))}
          </select>
        ))}
      </div>
      <section className="panel explorer">
        <div className="columns legend">
          <span>Task / source</span>
          <span>Model / version</span>
          <span>Outcome</span>
          <span>Attribution</span>
          <span>Trace</span>
        </div>
        {matches.map((r) => (
          <a key={r.trace_id} href={runLink(r)} className="columns">
            <span>
              {title(r)}
              <small>
                {synthetic(r) ? "Synthetic" : r.service} ·{" "}
                {r.check?.status
                  ? label(r.check.status)
                  : r.check_id || "No check"}
              </small>
            </span>
            <span>
              {r.model || "—"}
              <small className="mono" title={r.agent_version || undefined}>
                {r.agent_version?.slice(0, 10) || "Unversioned"}
              </small>
            </span>
            <Badge status={r.outcome} />
            <span>
              {label(r.attribution_state || r.job_state)}
              <small>
                {[r.category, String(r.review_state || "unreviewed")]
                  .filter(Boolean)
                  .map((v) => label(String(v)))
                  .join(" · ")}
              </small>
            </span>
            <span>
              {r.span_count} spans<small>{label(r.completeness)}</small>
            </span>
            <ChevronRight />
          </a>
        ))}
        {!matches.length && (
          <p className="empty">
            {runs.length
              ? "No matching runs."
              : "Import a trace to begin, or run make smoke in the project directory."}
          </p>
        )}
      </section>
    </>
  );
}
export default function App() {
  const [hash, route] = useState(location.hash);
  const [runs, list] = useState<Run[]>();
  const [detail, show] = useState<Detail>();
  const [error, fail] = useState("");
  const [modal, open] = useState(false);
  const [version, reload] = useState(0);
  const [copied, copy] = useState(false);
  const [filters, filter] = useState(["", "", "", "", ""]);
  const refresh = () => reload((v) => v + 1);
  useEffect(() => {
    const navigate = () => {
      if (/^#(review|reports)/.test(location.hash)) return;
      route(location.hash);
      copy(false);
      if (location.hash === "#runs") refresh();
    };
    window.addEventListener("hashchange", navigate);
    return () => window.removeEventListener("hashchange", navigate);
  }, []);
  useEffect(() => {
    let active = true;
    fail("");
    getRuns()
      .then((r) => {
        if (active) list(r);
      })
      .catch((e) => {
        if (active) fail(String(e));
      });
    return () => {
      active = false;
    };
  }, [version]);
  const first =
    runs?.find(
      (r) => r.task_id === "sphinx-doc__sphinx-8459" && r.outcome === "fail",
    ) ||
    runs?.find((r) => r.outcome === "fail") ||
    runs?.[0];
  const explorer = hash === "#runs" || (!hash && !first);
  const [path, query] = hash.split("?");
  const rev = new URLSearchParams(query).get("revision");
  const id = explorer ? "" : path.split("/")[1] || first?.trace_id || "";
  useEffect(() => {
    if (
      !explorer ||
      !runs?.some((r) => ["pending", "running"].includes(r.job_state))
    )
      return;
    const timer = window.setTimeout(refresh, 5000);
    return () => clearTimeout(timer);
  }, [explorer, runs]);
  useEffect(() => {
    if (!runs) return;
    fail("");
    window.scrollTo(0, 0);
    if (!id) return;
    let active = true,
      timer: number;
    async function load() {
      try {
        const data = await request<Detail>(
          "runs/" +
            encodeURIComponent(id) +
            (rev ? "?revision=" + encodeURIComponent(rev) : ""),
        );
        if (!active) return;
        show(data);
        if (!data.result && !["failed", "superseded"].includes(data.job_state))
          timer = window.setTimeout(load, 2500);
      } catch (e) {
        if (active) fail(String(e));
      }
    }
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, runs, rev]);
  return (
    <>
      <header>
        <div className="frame row">
          <a href="#runs" className="brand">
            <img alt="" src="/mark.svg" />
            Verdikt
          </a>
          <nav>
            <a href="#runs">
              <Layers3 />
              Runs
            </a>
            {id && (
              <>
                <ChevronRight />
                <button
                  className="icon mono"
                  title="Copy trace ID"
                  aria-label="Copy trace ID"
                  onClick={async () => {
                    await navigator.clipboard.writeText(id);
                    copy(true);
                  }}
                >
                  {id.slice(0, 8)}
                  {copied ? <Check /> : <Copy />}
                </button>
              </>
            )}
          </nav>
          <JudgeStatus />
          <Commands
            actions={[
              ...destinations,
              { name: "import  Load trace", run: () => open(true) },
              ...(detail && !explorer && detail.trace_id === id
                ? detail.spans.map((s) =>
                    go(
                      "span " + s.span_id.slice(-4) + "  " + s.name,
                      runLink(detail, s.span_id),
                    ),
                  )
                : []),
              ...(runs || []).map((r) =>
                go(
                  "open  " + title(r) + "  " + r.trace_id.slice(0, 8),
                  runLink(r),
                ),
              ),
            ]}
          />
          <a className="review-link" href="#reports">
            <ChartNoAxesColumn />
            Reports
          </a>
          <a className="review-link" href="#review" aria-label="Blind review">
            <ClipboardCheck />
            Review
          </a>
          <button
            className="primary"
            aria-label="Import trace"
            onClick={() => open(true)}
          >
            <Upload />
            Import trace
          </button>
        </div>
      </header>
      <main className="frame">
        {modal && <Import close={() => open(false)} refresh={refresh} />}
        {error ? (
          <div className="empty" role="alert">
            <h2>
              {error.includes("404")
                ? "Run unavailable"
                : "Could not load traces"}
            </h2>
            <p>{error}</p>
            <button onClick={refresh}>
              <RefreshCw />
              Retry
            </button>{" "}
            <a href="#runs">
              <ArrowLeft />
              All runs
            </a>
          </div>
        ) : runs && explorer ? (
          <Explorer runs={runs} filters={filters} update={filter} />
        ) : detail && runs && detail.trace_id === id ? (
          <Workspace
            key={id}
            run={detail}
            runs={runs}
            selected={path.split("/")[2]}
            tools={
              <TraceCompare run={detail} runs={runs} load={loadComparison} />
            }
          />
        ) : (
          <p className="empty" role="status">
            Loading traces…
          </p>
        )}
      </main>
    </>
  );
}
