import { useState, useRef } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  Circle,
  CircleCheck,
  ClipboardCheck,
  FileSearch,
  LockKeyhole,
  Plus,
  Save,
  X,
} from "lucide-react";
import {
  Assignment,
  caption,
  Citation,
  Field,
  Label,
  Queue,
  review,
  ReviewError,
} from "./types";

function Excerpt({
  span,
  field,
  text,
  cite,
}: {
  span: string;
  field: Field;
  text: string;
  cite?: (c: Citation) => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  return (
    <div className="excerpt">
      <div className="row">
        <b>{caption(field)}</b>
        {cite && (
          <button
            type="button"
            aria-label={"Cite " + field}
            onClick={() => {
              const area = ref.current!;
              const quote =
                area.value.slice(area.selectionStart, area.selectionEnd) ||
                text;
              cite({ span_id: span, field, quote });
            }}
          >
            <Plus /> Cite
          </button>
        )}
      </div>
      <textarea
        ref={ref}
        value={text}
        aria-label={"Recorded " + field}
        readOnly
        rows={Math.min(
          7,
          Math.max(1, text.split("\n").length + Math.floor(text.length / 58)),
        )}
      />
    </div>
  );
}
const complete = (l?: Label) =>
  !!(
    l &&
    l.reason.trim() &&
    (l.status === "insufficient_data" || l.evidence.length)
  );
type Action = "draft" | "skip" | "reveal" | "submit";
export function AssignmentForm({
  queue,
  assignment: a,
  reload,
}: {
  queue: Queue;
  assignment: Assignment;
  reload: () => Promise<void>;
}) {
  const locked = a.state === "revealed";
  const [labels, edit] = useState<Record<string, Label>>(
    Object.fromEntries(a.step_labels.map((l) => [l.span_id, l])),
  );
  const [index, setIndex] = useState(
    Math.max(
      0,
      a.steps.findIndex((s) => !complete(labels[s.span_id])),
    ),
  );
  const [note, setNote] = useState(a.note || "");
  const [state, setState] = useState(a.attribution_state || "");
  const [candidate, setCandidate] = useState(a.candidate_id || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState(false);
  const [skipping, setSkipping] = useState(false);
  const [skip, setSkip] = useState("");
  const step = a.steps[index];
  const current = step && labels[step.span_id];
  const count = a.steps.filter((s) => complete(labels[s.span_id])).length;
  const linkedSteps = a.steps.filter((s) => {
    const l = labels[s.span_id];
    return (
      l?.status === "fail" &&
      l.relevance === "linked" &&
      !l.recovery &&
      !l.environment
    );
  });
  const describe = (id: string) => {
    const pos = a.steps.findIndex((s) => s.span_id === id);
    return pos < 0 ? "Task" : pos + 1 + " · " + a.steps[pos].name;
  };
  function update(patch: Partial<Label>) {
    const base: Omit<Label, "status"> = {
      span_id: step.span_id,
      category: null,
      evidence: [],
      reason: "",
      environment: false,
      recovery: false,
      relevance: "unclear",
    };
    edit({
      ...labels,
      [step.span_id]: { ...(current || base), ...patch } as Label,
    });
    setSaved(false);
    setError("");
  }
  function cite(c: Citation) {
    if (!current) return;
    if (!c.quote.trim() || [...c.quote].length > 500) {
      setError("Select 1 to 500 characters in the field before citing.");
      return;
    }
    if (current.evidence.length >= 4) {
      setError("Use up to four excerpts per step.");
      return;
    }
    if (
      current.evidence.some(
        (e) =>
          e.span_id === c.span_id && e.field === c.field && e.quote === c.quote,
      )
    ) {
      setError("That excerpt is already cited.");
      return;
    }
    update({ evidence: [...current.evidence, c] });
  }
  function go(i: number) {
    setIndex(i);
    setError("");
    document.getElementById("decision")?.scrollIntoView({ block: "nearest" });
  }
  async function save(action: Action) {
    setBusy(true);
    setError("");
    try {
      await review("", {
        action,
        round: queue.round,
        rubric_version: queue.rubric_version,
        trace_id: a.trace_id,
        revision: a.revision,
        step_labels: Object.values(labels),
        note: action === "skip" ? skip.trim() : note,
        ...(locked
          ? {
              attribution_state: state || null,
              candidate_id: state === "candidate" ? candidate || null : null,
            }
          : {}),
      });
      if (action === "draft") setSaved(true);
      else await reload();
    } catch (err) {
      setError(
        err instanceof ReviewError
          ? err.message
          : "Could not save the review. Try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  const citeFn = locked || !current ? undefined : cite;
  const eligible =
    a.outcome === "pass"
      ? ["no_failure"]
      : a.outcome === "unknown"
        ? ["unknown"]
        : ["candidate", "ambiguous", "unresolved", "insufficient_data"];
  const ready = locked
    ? state &&
      note.trim() &&
      (state !== "candidate" ||
        linkedSteps.some((s) => s.span_id === candidate))
    : count === a.steps.length && count > 0;
  return (
    <>
      <details className="panel rubric">
        <summary>
          <BookOpen /> Review rubric · {queue.rubric_version}
        </summary>
        <ol>
          {queue.rubric.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ol>
      </details>
      <div className="review-grid">
        <aside className="panel">
          <div className="sectionTitle">
            <ClipboardCheck /> Decisions{" "}
            <small>
              {count} / {a.steps.length} labeled
            </small>
          </div>
          <div className="decisions">
            {a.steps.map((s, i) => (
              <button
                key={s.span_id}
                aria-current={i === index}
                onClick={() => go(i)}
              >
                {complete(labels[s.span_id]) ? (
                  <CircleCheck className="green" />
                ) : (
                  <Circle />
                )}
                <code>
                  {i + 1} · {s.name}
                </code>
                <small>
                  {labels[s.span_id] ? caption(labels[s.span_id].status) : ""}
                </small>
              </button>
            ))}
          </div>
          <p className="note">
            {locked
              ? "Local judgments are frozen. Inspect dependencies and identify any corrections."
              : "Read in display order. Only explicit dependencies connect steps."}
          </p>
        </aside>
        <div className="inspection">
          {locked && (
            <section className="panel pad">
              <h2>
                <LockKeyhole /> Recorded outcome ·{" "}
                {caption(a.outcome || "unknown")}
              </h2>
              <p>{a.check_source || "No check source recorded"}</p>
            </section>
          )}
          {step ? (
            <section className="panel" id="decision">
              <div className="sectionTitle">
                <FileSearch /> Step {index + 1} · {step.name}
                <small>Revision {a.revision}</small>
              </div>
              <div className="pad">
                <h2>
                  {locked ? "Local judgment" : "How did this action perform?"}
                </h2>
                <div className="toggle">
                  {(["pass", "fail", "insufficient_data"] as const).map(
                    (value) => (
                      <button
                        key={value}
                        disabled={locked || busy}
                        aria-pressed={value === current?.status}
                        onClick={() =>
                          update({
                            status: value,
                            category:
                              value === "fail"
                                ? current?.category || null
                                : null,
                          })
                        }
                      >
                        {caption(value)}
                      </button>
                    ),
                  )}
                </div>
                {current?.status === "fail" && (
                  <label>
                    Category
                    <select
                      disabled={locked || busy}
                      value={current.category || ""}
                      onChange={(e) =>
                        update({
                          category:
                            (e.target.value as Label["category"]) || null,
                        })
                      }
                    >
                      <option value="">Outside taxonomy</option>
                      {[
                        "tool_misuse",
                        "hallucination",
                        "retry_exhaustion",
                        "goal_drift",
                      ].map((c) => (
                        <option key={c} value={c}>
                          {caption(c)}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {!locked && (
                  <p>
                    {current
                      ? "Cite a whole field or select a shorter phrase first. Pass and fail require a quote."
                      : "Choose a judgment to enable evidence selection."}
                  </p>
                )}
                {a.task && (
                  <Excerpt
                    span={a.root_id}
                    field="task"
                    text={a.task}
                    cite={citeFn}
                  />
                )}
                <div className="field-pair">
                  {(
                    ["name", "status", "input", "output", "error_type"] as const
                  ).map((k) =>
                    step[k] ? (
                      <Excerpt
                        key={k}
                        span={step.span_id}
                        field={k}
                        text={step[k]}
                        cite={citeFn}
                      />
                    ) : null,
                  )}
                </div>
                {step.depends_on?.map((dep) => {
                  const prev = a.steps.find((s) => s.span_id === dep);
                  return prev ? (
                    <details key={dep} className="prerequisite">
                      <summary>Prerequisite · {describe(dep)}</summary>
                      {(
                        [
                          "name",
                          "status",
                          "input",
                          "output",
                          "error_type",
                        ] as const
                      ).map((k) =>
                        prev[k] ? (
                          <Excerpt
                            key={k}
                            span={dep}
                            field={k}
                            text={prev[k]}
                            cite={citeFn}
                          />
                        ) : null,
                      )}
                    </details>
                  ) : (
                    <p key={dep}>A prerequisite is missing.</p>
                  );
                })}
                {current && (
                  <>
                    <h3>Quoted evidence · {current.evidence.length} / 4</h3>
                    {current.evidence.map((e, i) => (
                      <div className="citation" key={i}>
                        <div>
                          <small>
                            {describe(e.span_id)} / {e.field}
                          </small>
                          <pre>
                            <mark>{e.quote}</mark>
                          </pre>
                        </div>
                        {!locked && (
                          <button
                            aria-label={"Remove quote " + (i + 1)}
                            onClick={() =>
                              update({
                                evidence: current.evidence.filter(
                                  (_, j) => i !== j,
                                ),
                              })
                            }
                          >
                            <X />
                          </button>
                        )}
                      </div>
                    ))}
                    <label>
                      Step reason
                      <textarea
                        disabled={locked || busy}
                        maxLength={300}
                        placeholder="Explain the action or missing evidence in one sentence."
                        value={current.reason}
                        onChange={(e) => update({ reason: e.target.value })}
                      />
                    </label>
                    <label className="check">
                      <input
                        type="checkbox"
                        disabled={locked || busy}
                        checked={current.environment}
                        onChange={(e) =>
                          update({ environment: e.target.checked })
                        }
                      />{" "}
                      Environment fault
                    </label>
                    {locked && (
                      <>
                        <label className="check">
                          <input
                            type="checkbox"
                            checked={current.recovery}
                            onChange={(e) =>
                              update({ recovery: e.target.checked })
                            }
                          />{" "}
                          Recovered in a later step
                        </label>
                        <label>
                          Relevance to the outcome
                          <select
                            value={current.relevance}
                            onChange={(e) =>
                              update({
                                relevance: e.target.value as Label["relevance"],
                              })
                            }
                          >
                            {["unclear", "linked", "unrelated"].map((v) => (
                              <option key={v} value={v}>
                                {caption(v)}
                              </option>
                            ))}
                          </select>
                        </label>
                      </>
                    )}
                  </>
                )}
                {index + 1 < a.steps.length && (
                  <button className="next" onClick={() => go(index + 1)}>
                    Next step <ArrowRight />
                  </button>
                )}
              </div>
            </section>
          ) : (
            <p className="panel pad">
              No eligible steps. Skip this assignment with a reason.
            </p>
          )}
          <section className="panel pad review-actions">
            <h2>{locked ? "Run attribution" : "Independent check"}</h2>
            {locked ? (
              <>
                <label>
                  Attribution
                  <select
                    value={state}
                    onChange={(e) => {
                      setState(e.target.value);
                      setCandidate("");
                      setSaved(false);
                    }}
                  >
                    <option value="">Choose attribution</option>
                    {eligible.map((v) => (
                      <option value={v} key={v}>
                        {caption(v)}
                      </option>
                    ))}
                  </select>
                </label>
                {state === "candidate" && (
                  <>
                    <label>
                      Earliest implicated step
                      <select
                        value={candidate}
                        onChange={(e) => {
                          setCandidate(e.target.value);
                          setSaved(false);
                        }}
                      >
                        <option value="">Choose a step</option>
                        {linkedSteps.map((s) => (
                          <option value={s.span_id} key={s.span_id}>
                            {describe(s.span_id)}
                          </option>
                        ))}
                      </select>
                    </label>
                    <p>
                      Only failed steps marked linked and unrecovered qualify.
                    </p>
                  </>
                )}
                <label>
                  Run rationale
                  <textarea
                    maxLength={1000}
                    value={note}
                    onChange={(e) => {
                      setSaved(false);
                      setNote(e.target.value);
                    }}
                    placeholder="Explain how the dependencies support your attribution."
                  />
                </label>
                <p>
                  Submission is permanent. Check recovery and relevance before
                  submitting.
                </p>
              </>
            ) : (
              <p>
                Label every step and explain each judgment. Revealing the check
                freezes all local labels and quotes.
              </p>
            )}
            <div className="row controls">
              <button onClick={() => setSkipping(!skipping)}>
                {skipping ? "Cancel skip" : "Skip"}
              </button>
              <button
                className="secondary"
                disabled={busy}
                onClick={() => save("draft")}
              >
                {saved ? <Check /> : <Save />}
                {saved ? "Draft saved" : "Save draft"}
              </button>
              <button
                className="primary"
                disabled={!ready || busy}
                onClick={() => save(locked ? "submit" : "reveal")}
              >
                {locked ? "Submit review" : "Lock & reveal"} <LockKeyhole />
              </button>
            </div>
            {skipping && (
              <>
                <label>
                  Reason for skipping
                  <textarea
                    maxLength={1000}
                    value={skip}
                    onChange={(e) => setSkip(e.target.value)}
                  />
                </label>
                <button
                  disabled={!skip.trim() || busy}
                  className="secondary"
                  onClick={() => save("skip")}
                >
                  Confirm permanent skip
                </button>
              </>
            )}
          </section>
          {error && (
            <p className="panel pad red review-error" role="alert">
              {error} <button onClick={() => reload()}>Reload queue</button>
            </p>
          )}
        </div>
      </div>
    </>
  );
}
