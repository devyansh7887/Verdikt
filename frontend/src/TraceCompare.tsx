import { useSingleKeys } from "./shortcuts";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowUpRight, Columns2, X } from "lucide-react";
import {
  duration,
  label,
  runLink,
  synthetic,
  title,
  type Detail,
  type Run,
  type Span,
} from "./data";
import "./trace-compare.css";

interface Props {
  run: Detail;
  runs: Run[];
  load?: (run: Run) => Promise<Detail>;
}

// A shared name alone is insufficient to call two runs a matched pair.
function sameTask(a: Run, b: Run) {
  return (
    !!a.task_id &&
    a.task_id === b.task_id &&
    !!a.dataset_version &&
    a.dataset_version === b.dataset_version &&
    a.service === b.service &&
    !synthetic(a) &&
    a.target_sha === b.target_sha
  );
}
function paired(a: Run, b: Run) {
  return (
    sameTask(a, b) &&
    !!a.target_sha &&
    (a.model !== b.model || a.agent_version !== b.agent_version)
  );
}
function displayName(r: Run) {
  return [title(r), r.model || r.agent_version, r.trace_id.slice(-8)]
    .filter(Boolean)
    .join(" · ");
}
interface Step {
  s: Span;
  state: string;
  flag: string;
  evidence: (string | undefined)[];
}
function indexSpans(r: Detail): Map<string, Step> {
  const findings = new Map(r.result?.verdicts.map((v) => [v.span_id, v]));
  const counts = new Map<string, number>();
  const ordered = [...r.spans].sort(
    (a, b) =>
      (a.ordinal ?? 0) - (b.ordinal ?? 0) ||
      String(a.start_ns ?? "")
        .padStart(20, "0")
        .localeCompare(String(b.start_ns ?? "").padStart(20, "0")) ||
      a.span_id.localeCompare(b.span_id),
  );
  return new Map(
    ordered.map((s) => {
      const group = JSON.stringify([s.stage, s.name]);
      const n = (counts.get(group) ?? 0) + 1;
      counts.set(group, n);
      const verdict = findings.get(s.span_id);
      const candidate = r.result?.candidate_id === s.span_id;
      const recovered = !!(verdict?.recovered || s.recovered_by);
      const state = recovered
        ? "Recovered"
        : candidate
          ? "Suspected cause"
          : verdict?.status === "fail"
            ? "Local failure"
            : label(s.status);
      const flag = recovered
        ? "gold"
        : candidate || verdict?.status === "fail" || s.status === "error"
          ? "red"
          : "";
      const evidence = [
        s.task,
        s.input,
        s.output,
        s.error_type,
        s.local_outcome,
        verdict?.category,
      ];
      return [group + "/" + n, { s, state, flag, evidence }] as const;
    }),
  );
}
const fields = ["Task", "Input", "Output", "Error", "Result", "Category"];
function Cell({
  run,
  step,
  other,
  close,
}: {
  run: Detail;
  step?: Step;
  other?: Step;
  close: () => void;
}) {
  if (!step) return <div className="tc-gap">No matching step</div>;
  const { s, state, flag, evidence } = step;
  return (
    <div>
      <a
        href={runLink(run, s.span_id)}
        onClick={close}
        aria-label={`Open ${s.name} · ${s.span_id.slice(-4)} in ${title(run)}, revision ${run.revision}`}
      >
        <span>
          {s.name} · {s.span_id.slice(-4)}
        </span>
        <ArrowUpRight />
      </a>
      <div className="tc-line">
        <span className={flag}>
          {state}
          {state !== label(s.status) ? " · " + label(s.status) : ""}
        </span>
        {s.duration_ms != null && <small>{duration(s.duration_ms)}</small>}
      </div>
      {fields.map((name, i) => {
        const value = evidence[i],
          different = !!other && value !== other.evidence[i];
        if (!value && !different) return null;
        return (
          <div key={name} className={different ? "tc-delta" : "tc-value"}>
            <small>
              {name}
              {different ? " · differs" : ""}
            </small>
            <code>
              {value
                ? value.length > 160
                  ? value.slice(0, 160) + "…"
                  : value
                : "Not recorded"}
            </code>
          </div>
        );
      })}
    </div>
  );
}

function Comparison({
  left,
  right,
  close,
}: {
  left: Detail;
  right: Detail;
  close: () => void;
}) {
  const [differences, filter] = useState(false);
  const a = indexSpans(left),
    b = indexSpans(right);
  const rows = [...new Set([...a.keys(), ...b.keys()])].map((key) => {
    const x = a.get(key),
      y = b.get(key);
    return {
      key,
      x,
      y,
      diff:
        !x ||
        !y ||
        x.state !== y.state ||
        x.s.status !== y.s.status ||
        x.evidence.some((v, i) => v !== y.evidence[i]),
    };
  });
  const changed = rows.filter((r) => r.diff);
  return (
    <>
      <p className="tc-context">
        {paired(left, right)
          ? "Same task and target revision."
          : sameTask(left, right)
            ? "Same task, pairing unverified."
            : "Different cases. No paired outcome can be inferred."}{" "}
        Aligned by stage, step name and occurrence. Timing alone does not count
        as a difference.
      </p>
      <div className="tc-grid tc-overview">
        {[left, right].map((r, i) => (
          <div key={r.trace_id}>
            <small>
              {i ? "B" : "A"} / Rev {r.revision} ·{" "}
              {r.model || r.agent_version || "Unversioned"}
            </small>
            <h3>{title(r)}</h3>
            <div className="tc-line">
              <strong
                className={
                  r.outcome === "pass"
                    ? "green"
                    : r.outcome === "fail"
                      ? "red"
                      : "gold"
                }
              >
                {label(r.outcome)}
              </strong>
              <span>
                {r.spans.length} spans ·{" "}
                {
                  [...(i ? b : a).values()].filter(
                    (row) => row.state === "Recovered",
                  ).length
                }{" "}
                recovered
              </span>
            </div>
            <div>
              {label(r.result?.attribution_state || r.job_state)}
              {r.result?.category && " · " + label(r.result.category)}
            </div>
          </div>
        ))}
      </div>
      <div className="tc-filters">
        <span role="status">
          {changed.length} of {rows.length} rows differ
        </span>
        <label>
          <input
            type="checkbox"
            checked={differences}
            onChange={(e) => filter(e.target.checked)}
          />{" "}
          Differences only
        </label>
      </div>
      <div className="tc-rows">
        {(differences ? changed : rows).map(({ key, x, y, diff }) => (
          <div key={key} className={"tc-grid" + (diff ? " tc-changed" : "")}>
            <Cell run={left} step={x} other={y} close={close} />
            <Cell run={right} step={y} other={x} close={close} />
          </div>
        ))}
        {differences && !changed.length && (
          <p className="tc-context">
            No differences in recorded states or compared fields.
          </p>
        )}
      </div>
    </>
  );
}

export function TraceCompare({ run, runs, load }: Props) {
  const singleKeys = useSingleKeys();
  const popup = useRef<HTMLDialogElement>(null);
  const [choice, select] = useState("");
  const [right, setRight] = useState<Detail>();
  const [failed, fail] = useState(false);
  const request = useRef(0);
  const options = runs.filter((r) => r.trace_id !== run.trace_id);
  async function choose(next: Run) {
    const serial = ++request.current;
    select(next.trace_id);
    setRight(undefined);
    fail(false);
    try {
      const item = load ? await load(next) : (next as Detail);
      if (
        item.trace_id !== next.trace_id ||
        item.revision !== next.revision ||
        !Array.isArray(item.spans)
      )
        throw Error("Unavailable revision");
      if (request.current === serial) setRight(item);
    } catch {
      if (request.current === serial) fail(true);
    }
  }
  function open() {
    const best =
      options.find((r) => r.trace_id === choice) ??
      options.find((r) => paired(run, r)) ??
      options.find((r) => sameTask(run, r)) ??
      options.find(
        (r) =>
          r.dataset_version === run.dataset_version && r.outcome === "pass",
      ) ??
      options.find((r) => r.dataset_version === run.dataset_version) ??
      options[0];
    if (!best) return;
    void choose(best);
    popup.current?.showModal();
  }
  useEffect(() => {
    if (!singleKeys) return;
    function shortcut(e: KeyboardEvent) {
      if (
        e.key.toLowerCase() !== "c" ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey ||
        e.shiftKey ||
        e.repeat ||
        e.isComposing ||
        e.defaultPrevented ||
        document.querySelector("dialog[open]") ||
        (e.target instanceof Element &&
          e.target.closest("input,textarea,select,[contenteditable]"))
      )
        return;
      open();
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  });
  const close = () => popup.current?.close();
  if (!options.length) return null;
  return (
    <>
      <button
        type="button"
        className="secondary tc-launch"
        aria-haspopup="dialog"
        aria-keyshortcuts={singleKeys ? "C" : undefined}
        title={singleKeys ? "Compare traces (C)" : "Compare traces"}
        onClick={open}
      >
        <Columns2 />
        Compare traces{singleKeys && <kbd aria-hidden="true">C</kbd>}
      </button>
      {createPortal(
        <dialog
          ref={popup}
          className="trace-compare"
          aria-labelledby="tc-title"
          onClose={(event) => {
            // A queued close event can arrive after the next showModal().
            if (event.currentTarget.open) return;
            request.current++;
            setRight(undefined);
          }}
        >
          <div className="tc-head">
            <h2 id="tc-title">
              <Columns2 />
              Compare traces
            </h2>
            <button aria-label="Close comparison" onClick={close}>
              <X />
            </button>
          </div>
          <label className="tc-picker">
            Compare with
            <select
              value={choice}
              onChange={(e) => {
                const next = options.find((r) => r.trace_id === e.target.value);
                if (next) void choose(next);
              }}
            >
              {choice &&
                options.map((r) => (
                  <option key={r.trace_id} value={r.trace_id}>
                    {displayName(r)}
                  </option>
                ))}
            </select>
          </label>
          {failed ? (
            <p role="alert" className="tc-context">
              This revision could not be loaded. Select a different run or{" "}
              <button onClick={open}>retry</button>.
            </p>
          ) : right ? (
            <Comparison left={run} right={right} close={close} />
          ) : (
            <p role="status" className="tc-context">
              Loading comparison…
            </p>
          )}
        </dialog>,
        document.body,
      )}
    </>
  );
}
