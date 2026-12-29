import { useState } from "react";
import { ScanSearch, ListChecks, Activity } from "lucide-react";
import { label } from "../data";
import { Table, Estimate, Range } from "./shared";
import type { Score, Steps, Cell, Drift } from "./types";
const cellNames = {
  tp: "True positives",
  fp: "False positives",
  tn: "True negatives",
  fn: "False negatives",
};
const number = (n: number | null) => (n == null ? "—" : n.toFixed(3));
function Detection({ steps: s }: { steps: Steps }) {
  const [selected, select] = useState<Cell>();
  const cell = (k: Cell) => (
    <td>
      {s.examples[k]?.length ? (
        <button
          className="secondary"
          aria-label={cellNames[k] + " · " + s[k]}
          aria-pressed={k === selected}
          onClick={() => select(k)}
        >
          {s[k]} <ScanSearch />
        </button>
      ) : (
        s[k]
      )}
    </td>
  );
  return (
    <>
      <div className="split-score">
        <div>
          <Table title="Step confusion matrix">
            <thead>
              <tr>
                <th>Human ↓</th>
                <th>Predicted fail</th>
                <th>Predicted pass</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <th>Fail</th>
                {cell("tp")}
                {cell("fn")}
              </tr>
              <tr>
                <th>Pass</th>
                {cell("fp")}
                {cell("tn")}
              </tr>
            </tbody>
          </Table>
          <p>
            Step κ {number(s.kappa)} · Macro F1 {number(s.macro_f1)}
          </p>
          {selected && (
            <div aria-live="polite">
              <h3>{cellNames[selected]} · permitted examples</h3>
              {s.examples[selected].map((e) => (
                <a
                  className="chip"
                  key={e.trace_id + e.span_id}
                  href={
                    "#run/" +
                    e.trace_id +
                    "/" +
                    e.span_id +
                    "?revision=" +
                    e.revision
                  }
                >
                  {e.trace_id.slice(0, 8)} / {e.span_id.slice(-6)}
                </a>
              ))}
            </div>
          )}
        </div>
        <Table title="Detection rates">
          <tbody>
            {(
              [
                ["Precision", s.precision],
                ["Recall", s.recall],
                ["F1", s.f1],
                ["Abstention", s.abstention],
                ["Recall including abstentions", s.adjusted_recall],
              ] as const
            ).map(([name, m]) => (
              <tr key={name}>
                <th>{name}</th>
                <td>
                  <Estimate metric={m} />
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      </div>
      <p>
        Category scores cover human-labelled failures. Predictions of failure on
        steps marked as passing are counted separately ({s.unmatched}{" "}
        unmatched).
      </p>
      <Table title="Failure categories">
        <thead>
          <tr>
            <th>Category</th>
            <th>Support</th>
            <th>Precision</th>
            <th>Recall</th>
            <th>F1</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(s.category).map(([key, m]) => (
            <tr key={key}>
              <th>{label(key)}</th>
              <td>{m.support}</td>
              <td>
                <Estimate metric={m.precision} />
              </td>
              <td>
                <Estimate metric={m.recall} />
              </td>
              <td>
                <Estimate metric={m.f1} />
              </td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );
}
export function Scorecard({ score: s }: { score: Score }) {
  const [method, set] = useState("rules");
  const methods = Object.keys(s.baselines);
  const active = methods.includes(method) ? method : methods[0];
  return (
    <div className="inspection">
      <section className="panel">
        <div className="sectionTitle">
          <ListChecks />
          Failure localisation<small>{s.eligible} eligible</small>
        </div>
        <div className="pad">
          {!s.eligible && <h2 className="gold">No eligible human targets</h2>}
          <p>
            Exact matches use independently failed runs with a unique human
            target. Abstentions count as misses. Coverage counts unique
            predictions.
          </p>
          <p>
            {s.reviewed} reviewed · {s.unreviewed_failures} unreviewed locked
            failures · {s.judge_runs} judged · {s.ambiguous} ambiguous ·{" "}
            {s.unlocalisable} unlocalisable · {s.excluded} excluded
          </p>
          {s.double_reviewed != null && (
            <p>
              {s.single_reviewed} single reviews · {s.double_reviewed} double
              reviews · {s.disagreements} disagreements · {s.adjudicated}{" "}
              adjudicated · {s.disputed_failures} disputed failures ·{" "}
              {s.single_review_failures} failures with one reviewer
            </p>
          )}
          <Table title="Localisation methods">
            <thead>
              <tr>
                <th>Method</th>
                <th>Top 1</th>
                <th>95% interval</th>
                <th>Coverage</th>
                <th>Correct when predicted</th>
                <th>Spurious on passes</th>
                <th>Valid citations</th>
                <th>Reviewer support</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(s.baselines).map(([name, m]) => (
                <tr key={name}>
                  <th>
                    {label(name)}
                    {["judge", "hybrid"].includes(name) &&
                      (m.status === "judge_unavailable" || !s.judge_runs ? (
                        <small className="gold">Judge unavailable</small>
                      ) : m.status === "partial_judge" ? (
                        <small>
                          Judge coverage {m.available_runs} / {s.runs}
                        </small>
                      ) : null)}
                  </th>
                  <td>
                    <Estimate metric={m.localisation} />
                  </td>
                  <td>
                    <Range interval={m.interval} />
                  </td>
                  <td>
                    <Estimate metric={m.coverage} />
                  </td>
                  <td>
                    <Estimate metric={m.conditional_accuracy} />
                  </td>
                  <td>
                    <Estimate metric={m.spurious} />
                  </td>
                  <td>
                    <Estimate metric={m.valid_pointers} />
                  </td>
                  <td>
                    <Estimate metric={m.confirmed_support} />
                  </td>
                </tr>
              ))}
            </tbody>
          </Table>
          <p>
            Mean rule latency{" "}
            {s.latency_ms == null
              ? "unavailable"
              : s.latency_ms.toFixed(2) + " ms"}{" "}
            · Provider attempts {s.attempts ?? "unavailable"} · Mean provider
            latency{" "}
            {s.provider_latency_ms == null
              ? "unavailable"
              : s.provider_latency_ms.toFixed(2) + " ms"}{" "}
            ({s.provider_timed_attempts ?? 0} timed) · Tokens{" "}
            {s.provider_tokens ?? "unavailable"} · Estimated cost{" "}
            {s.cost_usd == null ? "unavailable" : "$" + s.cost_usd}
          </p>
        </div>
      </section>
      <section className="panel">
        <div className="sectionTitle">
          <ScanSearch />
          Step detection<small>{s.steps} steps</small>
        </div>
        <div className="pad">
          <div className="row">
            <label>
              Method{" "}
              <select value={active} onChange={(e) => set(e.target.value)}>
                {methods.map((m) => (
                  <option key={m} value={m}>
                    {label(m)}
                  </option>
                ))}
              </select>
            </label>
            <small>Human to human κ {number(s.human_agreement.kappa)}</small>
          </div>
          {s.baselines[active] && (
            <Detection key={active} steps={s.baselines[active].steps} />
          )}
          <p>
            Counts link to permitted examples when available. A dash means the
            estimate is undefined or lacks eligible observations.
          </p>
        </div>
      </section>
    </div>
  );
}
export function DriftPanel({ drift: d }: { drift: Drift }) {
  return (
    <section className="panel">
      <div className="sectionTitle">
        <Activity />
        Distribution drift<small>{label(d.status)}</small>
      </div>
      <div className="pad">
        <h2>
          {d.status === "insufficient_history"
            ? "Not enough history for drift analysis"
            : label(d.status)}
        </h2>
        <p>
          Each group needs 200 baseline runs and 100 subsequent runs. The
          population stability index (PSI) is checked every 25 arrivals. Two
          consecutive readings above 0.20 trigger a warning.
        </p>
        {d.groups.map((g, i) => (
          <div className="stratum" key={i}>
            <div className="row">
              <b>
                {g.service} · {g.stratum}
              </b>
              <span>{label(g.status)}</span>
            </div>
            <p>
              {g.runs} runs · {g.capture_profile} · Evaluator{" "}
              <code>{g.evaluator_id.slice(0, 12)}</code> · PSI {number(g.psi)}
            </p>
            {g.windows?.length ? (
              <details open>
                <summary>Recent windows</summary>
                <ul>
                  {g.windows.slice(-8).map((w) => (
                    <li key={w.end}>
                      Arrival {w.end} · PSI {w.psi.toFixed(4)} ·{" "}
                      {w.warning ? "Warning" : "No warning"}
                    </li>
                  ))}
                </ul>
                <p>
                  Latest window ends{" "}
                  {g.runs - g.windows[g.windows.length - 1].end} arrivals before
                  the last run. Adjacent windows share 75 runs.
                </p>
              </details>
            ) : null}
            {g.psi != null && (
              <Table title="PSI contributions">
                <thead>
                  <tr>
                    <th>Bin</th>
                    <th>Baseline</th>
                    <th>Current</th>
                    <th>Contribution</th>
                  </tr>
                </thead>
                <tbody>
                  {g.bins.map((bin, j) => (
                    <tr key={bin}>
                      <th>{label(bin)}</th>
                      <td>{g.baseline[j]}</td>
                      <td>{g.current[j]}</td>
                      <td>{number(g.contributions[j])}</td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
