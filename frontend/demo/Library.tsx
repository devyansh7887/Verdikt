import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  ArrowLeftRight,
  ChevronRight,
  CircleCheck,
  CircleX,
  FileDiff,
  FileCode2,
  FolderOpen,
  GitBranch,
  Terminal,
} from "lucide-react";
import { runLink, title, type Detail } from "../src/data";
import examples from "../contract-examples.json?raw";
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

type Example = {
  name: string;
  tool: string;
  description: string;
  input: string;
  observed: string;
  expected: string;
};
const contracts: Example[] = JSON.parse(examples);

function SilentFailures() {
  const [selected, select] = useState(0);
  const [corrected, toggle] = useState(false);
  const example = contracts[selected];
  const output = corrected ? example.expected : example.observed;
  const matches = output === example.expected;
  return (
    <section className="contract-demo" aria-labelledby="contract-title">
      <div className="library-title">
        <h2 id="contract-title">
          <FileDiff />
          Silent failures
        </h2>
        <small>Synthetic replay</small>
      </div>
      <p>
        A tool can finish successfully and still return the wrong answer.
        Compare its output with the result required by an explicit tool
        contract.
      </p>
      <div className="sample-console">
        <div
          role="group"
          aria-label="Tool examples"
          className="contract-examples"
        >
          {contracts.map(({ name }, index) => (
            <button
              key={name}
              aria-pressed={selected === index}
              onClick={() => {
                select(index);
                toggle(false);
              }}
            >
              <span aria-hidden="true">
                {String(index + 1).padStart(2, "0")}
              </span>
              {name}
            </button>
          ))}
        </div>
        <div className="contract-body">
          <div aria-live="polite" aria-atomic="true">
            <div className="contract-line">
              <code>
                <span>$</span> inspect <b>{example.tool}</b>
              </code>
              <span className="green">
                <CircleCheck aria-hidden="true" />
                Execution OK
              </span>
            </div>
            <p>{example.description}</p>
            <dl>
              <dt>Input</dt>
              <dd>{example.input}</dd>
              <dt>{corrected ? "Corrected" : "Observed"}</dt>
              <dd className={matches ? "green" : "red"}>{output}</dd>
              <dt>Expected</dt>
              <dd>{example.expected}</dd>
            </dl>
            <div className="contract-line">
              {matches ? (
                <span className="green">
                  <CircleCheck aria-hidden="true" />
                  Contract satisfied
                </span>
              ) : (
                <span className="red">
                  <CircleX aria-hidden="true" />
                  Contract violated
                </span>
              )}
            </div>
          </div>
          <div className="contract-actions">
            <button className="secondary" onClick={() => toggle(!corrected)}>
              <ArrowLeftRight aria-hidden="true" />
              {corrected ? "Restore faulty output" : "Show corrected output"}
            </button>
            <a
              href="https://github.com/devyansh7887/Verdikt/blob/main/eval/semantic-transfer.md"
              target="_blank"
              rel="noreferrer"
            >
              How we tested <ArrowUpRight aria-hidden="true" />
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Library({
  runs,
  intro,
}: {
  runs: Detail[];
  intro?: React.ReactNode;
}) {
  const featured = runs[0];
  return (
    <div className="library">
      {intro ?? (
        <section className="intro" aria-label="About Verdikt">
          <div>
            <div className="eyebrow">
              <GitBranch /> Agent trace debugger
            </div>
            <h1>
              Find the first <em>wrong step.</em>
            </h1>
            <p>
              Follow an AI agent’s actions from its task to the final output.
              See which mistakes mattered, which it recovered from, and where
              evidence runs out.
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
      )}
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
      <SilentFailures />
    </div>
  );
}
