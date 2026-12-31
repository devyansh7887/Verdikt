import { useEffect, useState, useRef } from "react";
import type { ReactNode } from "react";
import "@fontsource-variable/inter/index.css";
import "../src/style.css";
import "./replay.css";
import { Library } from "./Library";
import { TraceCompare } from "../src/TraceCompare";
import { Workspace } from "../src/Workspace";
import { runLink, title, type Detail } from "../src/data";
import raw from "../demo-data.json?raw";
import mark from "../public/mark.svg?url";
import { Commands, go } from "../src/Commands";
import {
  BookOpen,
  ArrowLeft,
  LockKeyhole,
  ChevronLeft,
  ChevronRight,
  ChartNoAxesColumn,
  X,
} from "lucide-react";

const favicon = document.createElement("link");
favicon.rel = "icon";
favicon.href = mark;
document.head.append(favicon);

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
export function Replay({
  home,
  benchmarks,
}: {
  home?: (runs: Detail[], route: string) => ReactNode;
  benchmarks?: ReactNode;
}) {
  if (!runs.length) return <p>Unknown trial.</p>;
  return <Shell home={home} benchmarks={benchmarks} />;
}
function Shell({
  home,
  benchmarks,
}: {
  home?: (runs: Detail[], route: string) => ReactNode;
  benchmarks?: ReactNode;
}) {
  const platform = !!home && trial === null;
  const study = useRef<HTMLDialogElement>(null);
  const openStudy = () => study.current?.showModal();
  const [route, setRoute] = useState(location.hash);
  useEffect(() => {
    const update = () => setRoute(location.hash);
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const [view, id, step] = route.split("?")[0].split("/");
  const index = Math.max(
    0,
    runs.findIndex((r) => r.trace_id === id),
  );
  const run = runs[index];
  const library =
    trial === null && (view !== "#run" || !runs.some((r) => r.trace_id === id));
  useEffect(() => {
    window.scrollTo(0, 0);
    document.title = library
      ? "Verdikt · Agent trace debugger"
      : title(run) + " · Verdikt replay";
  }, [run, library, route]);
  return (
    <>
      <header className="demo-header">
        <div className="frame row">
          {trial === null ? (
            <a
              className="brand"
              href="#cases"
              aria-label="Verdikt trace library"
            >
              <img src={mark} alt="" />
              Verdikt
            </a>
          ) : (
            <span className="brand">
              <img src={mark} alt="" />
              Verdikt
            </span>
          )}
          <small className="replay-label">
            <LockKeyhole />
            {platform
              ? library
                ? "Private workspace"
                : "Example replay"
              : "Read-only replay"}
          </small>
          {trial === null && (
            <>
              <Commands
                actions={[
                  { name: "study  View measured results", run: openStudy },
                  ...(platform
                    ? [
                        go("workspace  Debug a run", "#cases"),
                        go("setup  Connect GitHub", "#github"),
                        go("setup  Python SDK", "#setup"),
                        go("history  Investigations", "#history"),
                      ]
                    : []),
                  ...(!library ? [go("home  Trace library", "#cases")] : []),
                  ...runs.map((r, i) =>
                    go("replay " + (i + 1) + "  " + title(r), runLink(r)),
                  ),
                  ...(library ? [] : run.spans).map((s) =>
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
                  <h3>How to read the result</h3>
                  <p>
                    These numbers describe task success on two exact-match
                    workflows. They do not measure whether Verdikt identified
                    the right step. The{" "}
                    <a
                      href="https://github.com/devyansh7887/Verdikt#reported-human-evaluation"
                      target="_blank"
                      rel="noreferrer"
                    >
                      human evaluation notes
                    </a>{" "}
                    cover separately reported results and their limits.
                  </p>
                  {platform && benchmarks}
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
        {library ? (
          platform && home ? (
            home(runs, route)
          ) : (
            <Library runs={runs} />
          )
        ) : (
          <>
            {trial === null && (
              <a href="#cases" className="back-library">
                <ArrowLeft /> All traces
              </a>
            )}
            <Workspace
              key={run.trace_id}
              trial={trial !== null}
              tools={
                trial === null ? (
                  <TraceCompare run={run} runs={runs} />
                ) : undefined
              }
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
                        (location.hash = runLink(
                          runs[(index + 1) % runs.length],
                        ))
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
          </>
        )}
        <footer>
          {platform ? (
            <>
              Verdikt · Local trace analysis · No model calls ·{" "}
              <a
                href="https://github.com/devyansh7887/Verdikt"
                target="_blank"
                rel="noreferrer"
              >
                Source and documentation
              </a>
            </>
          ) : (
            "Six synthetic, redacted traces · Authored fixtures with no recording date · No live model calls"
          )}
        </footer>
      </main>
    </>
  );
}
