import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/index.css";
import "../src/style.css";
import "./replay.css";
import { Workspace } from "../src/Workspace";
import { runLink, title, type Detail } from "../src/data";
import raw from "../demo-data.json?raw";
import mark from "../public/mark.svg?url";
import { BookOpen, LockKeyhole } from "lucide-react";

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
      <header>
        <div className="frame row">
          <span className="brand">
            <img src={mark} alt="" />
            Verdikt
          </span>
          <small className="row">
            <LockKeyhole />
            Read-only replay
          </small>
        </div>
      </header>
      <main className="frame replay">
        {trial === null && (
          <section className="guide" aria-label="Case guide">
            <div className="row">
              <label htmlFor="case">
                <BookOpen />
                Evidence walkthrough · {index + 1} / 6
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
            </div>
            <p aria-live="polite">{guides[index]}</p>
          </section>
        )}
        <Workspace key={run.trace_id} run={run} runs={runs} selected={step} />
        <footer>
          Verdikt fixtures · Synthetic, redacted examples · Authored scenarios
          without a recording date. No private traces or live model calls.
        </footer>
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(
  runs.length ? <Replay /> : <p>Unknown trial.</p>,
);
