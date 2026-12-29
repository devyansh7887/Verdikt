import { useEffect, useState } from "react";
import {
  Download,
  Layers3,
  ArrowRight,
  ClipboardCheck,
  RefreshCw,
} from "lucide-react";
import { label, request } from "../data";
import { Scorecard, DriftPanel } from "./Scorecard";
import { Compare } from "./Compare";
import type { Manifest, Report } from "./types";
import { Estimate } from "./shared";
import "./reports.css";
import { Commands, destinations } from "../Commands";

const views = ["Comparison", "Scorecard", "Drift"];
function download(data: Report, format: "json" | "md") {
  const blob = new Blob(
    [format === "json" ? JSON.stringify(data, null, 2) : data.markdown],
    { type: format === "json" ? "application/json" : "text/markdown" },
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "verdikt-" + data.id.slice(0, 12) + "." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function Result({ report: r }: { report: Report }) {
  const [view, setView] = useState(views[0]);
  const c = r.comparison;
  return (
    <>
      <section className="row result-meta">
        <div>
          <h2>
            {label(r.manifest)} · {label(r.config.cohort)} · {r.score.runs} runs
          </h2>
          <p>
            Independent checks <Estimate metric={r.score.efficacy} /> ·{" "}
            {r.score.unknown} unknown
          </p>
          <small>
            Evaluator{" "}
            <code title={r.config.evaluator}>
              {r.config.evaluator.slice(0, 8)}
            </code>{" "}
            · Snapshot <code title={r.id}>{r.id.slice(0, 12)}</code> ·{" "}
            {new Date(r.created_at).toLocaleString()}
          </small>
        </div>
        <div className="exports">
          <span
            className={
              "badge " +
              (c.exit_code === 0 && c.known && !c.unknown && !c.unmatched
                ? "green"
                : c.exit_code === 1
                  ? "red"
                  : "gold")
            }
          >
            {c.exit_code === 0 && c.known && !c.unknown && !c.unmatched
              ? "Gate passed"
              : c.exit_code === 1
                ? "Gate failed"
                : "Inconclusive"}
          </span>
          <button className="secondary" onClick={() => download(r, "json")}>
            <Download />
            JSON
          </button>
          <button className="secondary" onClick={() => download(r, "md")}>
            <Download />
            Markdown
          </button>
        </div>
      </section>
      <div className="toggle">
        {views.map((v) => (
          <button key={v} aria-pressed={v === view} onClick={() => setView(v)}>
            {v}
          </button>
        ))}
      </div>
      {view === views[0] ? (
        <Compare comparison={c} />
      ) : view === views[1] ? (
        <Scorecard score={r.score} />
      ) : (
        <DriftPanel drift={r.drift} />
      )}
    </>
  );
}
export default function Reports() {
  const [items, manifests] = useState<Manifest[]>();
  const [name, choose] = useState("");
  const [cohort, setCohort] = useState("all");
  const [base, setBase] = useState("");
  const [candidate, setCandidate] = useState("");
  const [report, setReport] = useState<Report>();
  const [busy, setBusy] = useState(true);
  const [error, fail] = useState("");
  const [refresh, reload] = useState(0);
  const selected = items?.find((m) => m.name === name);
  function change(m: Manifest) {
    setCohort("all");
    choose(m.name);
    setBase(m.versions[0] || "");
    setCandidate(m.versions[1] || "");
  }
  useEffect(() => {
    let active = true;
    async function load() {
      setBusy(true);
      fail("");
      try {
        await request("session", "{}");
        const { items } = await request<{ items: Manifest[] }>("manifests");
        if (!active) return;
        manifests(items);
        const id = new URLSearchParams(location.hash.split("?")[1]).get("id");
        if (!id && items.length === 0) return;
        const first = items.find((m) => m.name === "pilot") || items[0];
        if (first) change(first);
        const snapshot =
          id ||
          (
            await request<{ id: string }>(
              "reports",
              JSON.stringify({ manifest: first.name }),
            )
          ).id;
        const r = await request<Report>(
          "reports/" + encodeURIComponent(snapshot),
        );
        if (!active) return;
        setReport(r);
        choose(r.manifest);
        setCohort(r.config.cohort);
        setBase(r.comparison.base);
        setCandidate(r.comparison.candidate);
        if (!id)
          history.replaceState(
            null,
            "",
            "#reports?id=" + encodeURIComponent(r.id),
          );
      } catch (e) {
        if (active) fail(String(e));
      } finally {
        if (active) setBusy(false);
      }
    }
    void load();
    return () => {
      active = false;
    };
  }, [refresh]);
  async function compare() {
    setBusy(true);
    fail("");
    try {
      const { id } = await request<{ id: string }>(
        "compare",
        JSON.stringify({ manifest: name, base, candidate, cohort }),
      );
      const r = await request<Report>("reports/" + encodeURIComponent(id));
      setReport(r);
      if (location.hash.startsWith("#reports"))
        history.replaceState(null, "", "#reports?id=" + encodeURIComponent(id));
    } catch (e) {
      fail(String(e));
    } finally {
      setBusy(false);
    }
  }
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
          </nav>
          <Commands actions={destinations} />
          <a className="review-link" href="#review">
            <ClipboardCheck />
            Review
          </a>
        </div>
      </header>
      <main className="frame reports">
        <div className="hero">
          <div className="eyebrow">Evaluation / Frozen snapshots</div>
          <h1>Reports</h1>
        </div>
        {selected && (
          <form
            className="report-settings panel"
            onSubmit={(e) => {
              e.preventDefault();
              void compare();
            }}
          >
            <label>
              Manifest
              <select
                value={name}
                onChange={(e) =>
                  change(items!.find((m) => m.name === e.target.value)!)
                }
              >
                {items?.map((m) => (
                  <option value={m.name} key={m.name}>
                    {label(m.name)} · {m.count} runs
                  </option>
                ))}
              </select>
            </label>
            <label>
              Cohort
              <select
                value={cohort}
                onChange={(e) => setCohort(e.target.value)}
              >
                {(name === "study"
                  ? ["all", "development", "calibration", "locked"]
                  : ["all", "development"]
                ).map((v) => (
                  <option key={v} value={v}>
                    {label(v)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Baseline
              <select value={base} onChange={(e) => setBase(e.target.value)}>
                {selected.versions.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <label>
              Candidate
              <select
                value={candidate}
                onChange={(e) => setCandidate(e.target.value)}
              >
                {selected.versions.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
            <button
              className="primary"
              disabled={busy || !base || !candidate || base === candidate}
            >
              Compare <ArrowRight />
            </button>
            {base === candidate && (
              <span className="gold">Choose different versions.</span>
            )}
          </form>
        )}
        {error ? (
          <p className="panel pad" role="alert">
            Could not open this report. {error}{" "}
            <button
              onClick={() => {
                history.replaceState(null, "", "#reports");
                reload((n) => n + 1);
              }}
            >
              <RefreshCw />
              Reload manifests
            </button>
          </p>
        ) : busy ? (
          <p className="empty" role="status">
            Loading the report…
          </p>
        ) : report ? (
          <Result key={report.id} report={report} />
        ) : (
          <section className="empty panel">
            <h2>No local manifests</h2>
            <p>
              Run <code>make collect-local</code> to collect a pilot, then{" "}
              <button onClick={() => reload((n) => n + 1)}>
                refresh reports
              </button>
              .
            </p>
          </section>
        )}
      </main>
    </>
  );
}
