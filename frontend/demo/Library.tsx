import {
  ArrowRight,
  ArrowUpRight,
  ChevronRight,
  FileCode2,
  FolderOpen,
  GitBranch,
  Terminal,
} from "lucide-react";
import { runLink, title, type Detail } from "../src/data";
import "./library.css";

const missions: Record<string, string> = {
  "synthetic-1":
    "A tool edited the wrong file. Follow the change to submission.",
  "synthetic-2":
    "A read timed out. See how a successful retry changed the outcome.",
  "synthetic-3":
    "The edit arguments are missing. Decide what the trace can prove.",
  "synthetic-4":
    "Two edits ran in parallel. Look for evidence that puts one first.",
  "synthetic-5":
    "The final check is missing. Separate a risky edit from its impact.",
  "synthetic-6":
    "The agent ran out of retries. Find the step that blocked delivery.",
};

export function Library({ runs }: { runs: Detail[] }) {
  const featured = runs[0];
  return (
    <div className="library">
      <section className="intro" aria-label="About Verdikt">
        <div>
          <div className="eyebrow">
            <GitBranch /> Agent trace debugger
          </div>
          <h1>
            Find the first <em>wrong step.</em>
          </h1>
          <p>
            Follow an AI agent’s actions from its task to the final output. See
            which mistakes mattered, which it recovered from, and where evidence
            runs out.
          </p>
          <div className="launch">
            <a className="primary" href={runLink(featured)}>
              Inspect example <ArrowRight />
            </a>
            <a
              href="https://github.com/devyansh7887/Verdikt"
              target="_blank"
              rel="noreferrer"
            >
              View source <ArrowUpRight />
            </a>
          </div>
        </div>
        <div className="sample-console">
          <div className="sample-title">
            <Terminal />
            wrong-target.trace <span>Sample run</span>
          </div>
          <div className="sample-body">
            <div className="sample-command">
              <span>$</span> inspect <b>edit</b> <small>· 0003</small>
            </div>
            <div className="sample-line">
              <span>task</span>
              <code>
                Edit only <b>a.py</b>
              </code>
            </div>
            <div className="sample-line">
              <span>input</span>
              <code>
                {'{"path": "'}
                <strong>b.py</strong>
                {'"}'}
              </code>
            </div>
            <div className="sample-line">
              <span>output</span>
              <code>changed</code>
            </div>
            <a
              href={runLink(featured, featured.result?.candidate_id)}
              className="sample-clue"
            >
              <FileCode2 />
              The edit succeeded on the wrong file.
              <ArrowRight />
            </a>
          </div>
        </div>
      </section>
      <section aria-labelledby="cases-title">
        <div className="library-title">
          <h2 id="cases-title">
            <FolderOpen />
            Trace library
          </h2>
          <small>{runs.length} synthetic runs</small>
        </div>
        <div className="sample-list">
          {runs.map((run, i) => (
            <a key={run.trace_id} href={runLink(run)} className="sample-row">
              <span className="sample-number">
                {String(i + 1).padStart(2, "0")}
              </span>
              <span className="sample-name">{title(run)}</span>
              <span className="sample-question">
                {missions[run.task_id || ""]}
              </span>
              <span
                className={
                  "sample-status " +
                  (run.outcome === "fail"
                    ? "red"
                    : run.outcome === "pass"
                      ? "green"
                      : "gold")
                }
              >
                {run.outcome === "fail"
                  ? "Run failed"
                  : run.outcome === "pass"
                    ? "Run passed"
                    : "Unknown"}
              </span>
              <ChevronRight />
            </a>
          ))}
        </div>
      </section>
    </div>
  );
}
