import { useState } from "react";
import {
  ArrowLeft,
  ArrowUpRight,
  Download,
  ScanSearch,
  TriangleAlert,
} from "lucide-react";
import { report, sourceLink, download, type RecordOfRun } from "./history";

export function InvestigationView({
  run,
  previous,
  back,
}: {
  run: RecordOfRun;
  back?: () => void;
  previous?: RecordOfRun;
}) {
  const { steps, candidate } = run;
  const suspect = steps.find((s) => s.id === candidate);
  const [selected, select] = useState(
    suspect?.id ??
      steps.find((s) => s.reason && !s.recovered)?.id ??
      steps[0].id,
  );
  const index = Math.max(
    0,
    steps.findIndex((s) => s.id === selected),
  );
  const step = steps[index];
  const href = sourceLink(run, index);
  const [compare, toggle] = useState(false);
  const peak = Math.max(...steps.map((s) => s.duration), 0.001);
  return (
    <section className="vd-invest" aria-label="Your investigation">
      {back ? (
        <button className="back-library" onClick={back}>
          <ArrowLeft /> Back to feed
        </button>
      ) : (
        <a className="back-library" href="#cases">
          <ArrowLeft /> All investigations
        </a>
      )}
      <div className="vd-line">
        <h1>{run.name}</h1>
        <button
          className="secondary"
          onClick={() =>
            download(
              "verdikt-report-" + run.id.slice(-8) + ".json",
              JSON.stringify(report(run), null, 2),
            )
          }
        >
          <Download /> Download report
        </button>
      </div>
      <div className="vd-actions">
        <span
          className={
            run.outcome === "fail"
              ? "red"
              : run.outcome === "pass"
                ? "green"
                : "gold"
          }
        >
          Reported outcome · {run.outcome}
        </span>
        <code>{run.id}</code>
        {run.repo && (
          <code>
            {run.repo.slice(19)} {run.revision?.slice(0, 8)}
          </code>
        )}
      </div>
      <div className="vd-lead">
        <h2>
          {suspect ? (
            <>
              <TriangleAlert /> Suspected step · {suspect.name}
            </>
          ) : (
            <>
              <ScanSearch /> No unique suspect
            </>
          )}
        </h2>
        <p>{run.reason}</p>
        {suspect && (
          <button onClick={() => select(suspect.id)}>
            Inspect {suspect.name} · {suspect.id.slice(-4)}
          </button>
        )}
        {previous && (
          <>
            <button
              className="vd-compare"
              onClick={() => toggle(!compare)}
              aria-expanded={compare}
            >
              Compare previous run
            </button>
            {compare && (
              <div className="vd-summary">
                <strong>
                  {previous.name} · {previous.outcome} · {previous.steps.length}{" "}
                  steps
                </strong>
                <p>{previous.reason}</p>
                <a href={"#inspect/" + previous.id}>
                  Open earlier investigation
                </a>
              </div>
            )}
          </>
        )}
      </div>
      <div className="vd-detail">
        <div className="panel">
          <h2 className="sectionTitle">
            Execution timeline <small>{steps.length} spans</small>
          </h2>
          <div className="vd-list">
            {steps.map((s) => (
              <button
                key={s.id}
                aria-pressed={selected === s.id}
                onClick={() => select(s.id)}
              >
                <span>
                  {s.name} <small>· {s.id.slice(-4)}</small>
                </span>
                <small
                  className={
                    s.id === candidate
                      ? "red"
                      : s.recovered
                        ? "gold"
                        : s.status === "error"
                          ? "red"
                          : ""
                  }
                >
                  {s.id === candidate
                    ? "Suspect"
                    : s.recovered
                      ? "Recovered"
                      : s.status}{" "}
                  · {+s.duration.toFixed(3)} ms
                </small>
                <i
                  style={{
                    width: Math.max(1, (s.duration * 100) / peak) + "%",
                    background:
                      s.id === candidate || s.status === "error"
                        ? "#ff9387"
                        : "var(--accent)",
                  }}
                />
              </button>
            ))}
          </div>
        </div>
        <section className="panel" aria-label="Selected step">
          <h2 className="sectionTitle">Step evidence</h2>
          <div className="vd-stack vd-pad" aria-live="polite">
            <h3>{step.name}</h3>
            <code>
              {step.id} · {step.status}
            </code>
            <p>
              {step.reason ??
                "No direct violation was established for this step."}
            </p>
            {step.file && (
              <div>
                <strong>Source reported by recorder</strong>
                <p>
                  {href ? (
                    <a href={href} target="_blank" rel="noreferrer">
                      {step.file}:{step.line}
                      <ArrowUpRight />
                    </a>
                  ) : (
                    step.file + (step.line ? ":" + step.line : "")
                  )}
                </p>
                {!href && (
                  <small>
                    For GitHub links, record the repository and commit SHA.
                  </small>
                )}
              </div>
            )}
            {step.input && (
              <div>
                <strong>Input</strong>
                <pre>{step.input}</pre>
              </div>
            )}
            {step.output && (
              <div>
                <strong>Output</strong>
                <pre>{step.output}</pre>
              </div>
            )}
            <div>
              <strong>Depends on</strong>
              <div className="vd-actions">
                {!step.dependencies.length && "No explicit links"}
                {step.dependencies.map((d) => {
                  const other = steps.find((s) => s.id === d);
                  return other ? (
                    <button key={d} onClick={() => select(d)}>
                      {other.name} · {d.slice(-4)}
                    </button>
                  ) : (
                    <code key={d}>Missing · {d.slice(-4)}</code>
                  );
                })}
              </div>
            </div>
            <p>
              Durations can overlap. Order alone does not establish causality.
              The report omits arguments and outputs.
            </p>
          </div>
        </section>
      </div>
    </section>
  );
}
