import { useEffect, useState, useRef } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import "../src/style.css";
import "./replay.css";
import { Workspace } from "../src/Workspace";
import { runLink, title, type Detail } from "../src/data";
import raw from "../demo-data.json?raw";
import mark from "../public/mark.svg?url";
import { Commands, go } from "../src/Commands";
import {
  BookOpen,
  LockKeyhole,
  ChevronLeft,
  ChevronRight,
  ChartNoAxesColumn,
  X,
} from "lucide-react";

const fixtures: Detail[] = JSON.parse(raw);
// A supervised timing trial omits the walkthrough and descriptive case names.
const trial = new URLSearchParams(location.search).get("trial");
const runs =
  trial === null
    ? fixtures
    : fixtures
        .filter((r) => r.trace_id === trial)
        .map((r) => ({ ...r, task_id: "Investigation" }));
const guides = [
  "Follow the read timeout through its successful retry. Compare the task’s allowed file with the edit argument, then follow the dependency to submit.",
  "Inspect the edit. Its arguments were never recorded. The failed check establishes the outcome, but the missing action prevents a diagnosis.",
  "Two edits feed the same submission. Neither depends on the other, so the timestamps cannot establish a unique first mistake.",
  "Look for the successful retry after the timeout. A local error can coexist with a passing check.",
  "Inspect the last read and its attempt limit. The dependent finish records that the task ended without a patch.",
  "The edit conflicts with the permitted target. Without a recorded check, its effect on the final outcome is unknown.",
];
function Replay() {
  const study = useRef<HTMLDialogElement>(null);
  const openStudy = () => study.current?.showModal();
  const [route, setRoute] = useState(location.hash);
  useEffect(() => {
    const update = () => setRoute(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const [, id, step] = route.split("?")[0].split("/");
  const index = Math.max(
    0,
    runs.findIndex((r) => r.trace_id === id),
  );
  const run = runs[index];
  useEffect(() => {
    window.scrollTo(0, 0);
    document.title = title(run) + " · Verdikt replay";
  }, [run]);
  return (
    <>
      <header className="demo-header">
        <div className="frame row">
          <span className="brand">
            <img src={mark} alt="" />
            Verdikt
          </span>
          <small className="replay-label">
            <LockKeyhole />
            Read-only replay
          </small>
          {trial === null && (
            <>
              <Commands
                actions={[
                  { name: "study  View measured results", run: openStudy },
                  ...runs.map((r, i) =>
                    go("replay " + (i + 1) + "  " + title(r), runLink(r)),
                  ),
                  ...run.spans.map((s) =>
                    go(
                      "span " + s.span_id.slice(-4) + "  " + s.name,
                      runLink(run, s.span_id),
                    ),
                  ),
                ]}
              />
              <button
                className="study-link"
                onClick={openStudy}
                aria-haspopup="dialog"
              >
                <ChartNoAxesColumn />
                Study
              </button>
              <dialog
                ref={study}
                aria-labelledby="study-title"
                className="study"
              >
                <div className="sectionTitle">
                  <ChartNoAxesColumn />{" "}
                  <h2 id="study-title">Paired lookup study</h2>
                  <button
                    aria-label="Close study"
                    onClick={() => study.current?.close()}
                  >
                    <X />
                  </button>
                </div>
                <div className="pad">
                  <div className="eyebrow">
                    Task success · 60 paired families
                  </div>
                  <div className="study-row">
                    First match{" "}
                    <span>
                      <i style={{ width: (29 / 60) * 100 + "%" }} />
                    </span>
                    29/60
                  </div>
                  <div className="study-row">
                    Exact lookup{" "}
                    <span>
                      <i style={{ width: "100%" }} />
                    </span>
                    60/60
                  </div>
                  <p>
                    <strong>+51.7 percentage points</strong> · 95% family
                    bootstrap interval of +40 to +65 points. 31 fixes, zero
                    regressions.
                  </p>
                  <h3>How we tested</h3>
                  <p>
                    Two deterministic agents searched Python declarations and
                    HTML entities with three actions each. Both faced the same
                    tasks and independent checks on CPython 3.12.12. The six
                    synthetic replay cases are separate.
                  </p>
                  <h3>What remains unmeasured</h3>
                  <p>
                    Human review of failure localisation is pending. These
                    exact-match tasks share templates and a runtime. Results may
                    differ on broader agent workflows.
                  </p>
                  <h3>Local architecture</h3>
                  <p className="pipeline">
                    OpenTelemetry traces → redaction → PostgreSQL queue →
                    evaluation worker → evidence and paired reports
                  </p>
                </div>
              </dialog>
            </>
          )}
        </div>
      </header>
      <main className="frame replay">
        <Workspace
          key={run.trace_id}
          run={run}
          runs={runs}
          selected={step}
          action={
            trial === null && (
              <div className="switcher">
                <button
                  aria-label="Previous case"
                  onClick={() =>
                    (location.hash = runLink(
                      runs[(index + runs.length - 1) % runs.length],
                    ))
                  }
                >
                  <ChevronLeft />
                </button>
                <label htmlFor="case">
                  Case {index + 1}/{runs.length}
                </label>
                <select
                  id="case"
                  value={index}
                  onChange={(e) =>
                    (location.hash = runLink(runs[Number(e.target.value)]))
                  }
                >
                  {runs.map((r, i) => (
                    <option key={i} value={i}>
                      {title(r)}
                    </option>
                  ))}
                </select>
                <button
                  aria-label="Next case"
                  onClick={() =>
                    (location.hash = runLink(runs[(index + 1) % runs.length]))
                  }
                >
                  <ChevronRight />
                </button>
              </div>
            )
          }
          guide={
            trial === null && (
              <section className="guide panel" aria-label="Case guide">
                <div className="sectionTitle">
                  <BookOpen />
                  Evidence walkthrough
                </div>
                <p aria-live="polite">{guides[index]}</p>
              </section>
            )
          }
        />
        <footer>
          Six synthetic, redacted traces · Authored fixtures with no recording
          date · No live model calls
        </footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  runs.length ? <Replay /> : <p>Unknown trial.</p>,
);
