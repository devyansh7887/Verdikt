import { useSingleKeys } from "./shortcuts";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { CopySummary, Excerpts } from "./Diagnosis";
import {
  ArrowDownRight,
  Crosshair,
  ArrowUpRight,
  Box,
  Check,
  ChevronRight,
  CircleCheck,
  CircleDashed,
  CircleHelp,
  CircleX,
  Clock3,
  FileSearch,
  GitCommitHorizontal,
  GitFork,
  History,
  Layers,
  ListTree,
  RotateCcw,
  ScanSearch,
  TriangleAlert,
  X,
} from "lucide-react";
import {
  Run,
  Detail,
  Span,
  Verdict,
  title,
  duration,
  label,
  runLink,
  archive,
  synthetic,
} from "./data";
const tone = (status: string) =>
  ["fail", "error", "regression_failed"].includes(status)
    ? "red"
    : ["pass", "ok", "verified", "no_failure"].includes(status)
      ? "green"
      : "gold";
function Status({ status }: { status: string }) {
  const Icon =
    tone(status) === "red"
      ? CircleX
      : tone(status) === "green"
        ? CircleCheck
        : CircleDashed;
  return <Icon className={tone(status)} aria-label={label(status)} />;
}
export function Badge({
  status,
  outcome = false,
}: {
  status: string;
  outcome?: boolean;
}) {
  return (
    <span className={"badge " + tone(status)}>
      <Status status={status} />
      {{
        fail: outcome ? "Run failed" : "Failed",
        pass: outcome ? "Run passed" : "Passed",
        unknown: outcome ? "Outcome unknown" : "Unknown",
        ok: "Execution OK",
        error: "Execution error",
      }[status] || label(status)}
    </span>
  );
}
function Timeline({
  run,
  current,
  select,
}: {
  run: Detail;
  current: string;
  select: () => void;
}) {
  const { spans, check, result } = run;
  const children = new Map<string, Span[]>();
  const ids = new Set(spans.map((s) => s.span_id));
  const sorted = spans.slice().sort(
    (a, b) =>
      (a.ordinal || 0) - (b.ordinal || 0) ||
      String(a.start_ns || "")
        .padStart(20, "0")
        .localeCompare(String(b.start_ns || "").padStart(20, "0")) ||
      a.span_id.localeCompare(b.span_id),
  );
  for (const s of sorted) {
    const key = s.parent_id && ids.has(s.parent_id) ? s.parent_id : "";
    children.set(key, [...(children.get(key) || []), s]);
  }
  const nodes: { s: Span; depth: number }[] = [];
  function walk(id: string, depth: number) {
    for (const s of children.get(id) || []) {
      nodes.push({ s, depth });
      walk(s.span_id, depth + 1);
    }
  }
  walk("", 0);
  // Use offsets from the first timestamp before converting nanoseconds to numbers.
  const timed =
    spans.length && spans.every((s) => s.start_ns != null && s.end_ns != null);
  const start = timed
    ? spans.reduce(
        (min, s) => (BigInt(s.start_ns!) < min ? BigInt(s.start_ns!) : min),
        BigInt(spans[0].start_ns!),
      )
    : 0n;
  const elapsed = (n: string) => Number(BigInt(n) - start);
  const total = timed ? Math.max(...spans.map((s) => elapsed(s.end_ns!))) : 0;
  return (
    <section className="panel timeline">
      <div className="sectionTitle">
        <ListTree /> Execution timeline <small>{spans.length} spans</small>
      </div>
      {total > 0 && (
        <div className="time-scale" aria-label="Time from start">
          <small>0 ms</small>
          <small>{duration(total / 2000000)}</small>
          <small>{duration(total / 1000000)}</small>
        </div>
      )}
      <div
        className={"tree" + (total > 0 ? " timed" : "")}
        onKeyDown={(e) => {
          if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
          const items = Array.from(e.currentTarget.querySelectorAll("a"));
          const at = items.indexOf(document.activeElement as HTMLAnchorElement);
          if (at < 0) return;
          e.preventDefault();
          const next =
            e.key === "Home"
              ? 0
              : e.key === "End"
                ? items.length - 1
                : at + (e.key === "ArrowUp" ? -1 : 1);
          items[next]?.focus();
        }}
      >
        {nodes.map(({ s, depth }) => {
          const v = result?.verdicts.find((v) => v.span_id === s.span_id);
          const candidate = result?.candidate_id === s.span_id;
          const alternative = result?.alternatives.includes(s.span_id);
          return (
            <a
              key={s.span_id}
              onClick={select}
              href={runLink(run, s.span_id)}
              aria-current={current === s.span_id}
              style={{ paddingLeft: 12 + Math.min(depth, 5) * 15 }}
            >
              {depth > 0 && <i className="branch" />}
              {v?.recovered || s.recovered_by ? (
                <RotateCcw className="gold" aria-label="Recovered" />
              ) : (
                <Status status={v?.category ? "fail" : s.status} />
              )}
              <code>{s.name}</code>
              {total > 0 && (
                <span className="span-id">{s.span_id.slice(-4)}</span>
              )}
              {total > 0 && (
                <span className="range-track" aria-hidden="true">
                  <i
                    className={
                      v?.recovered || s.recovered_by
                        ? "gold"
                        : tone(v?.category ? "fail" : s.status)
                    }
                    style={{
                      left: (elapsed(s.start_ns!) / total) * 100 + "%",
                      width:
                        ((elapsed(s.end_ns!) - elapsed(s.start_ns!)) / total) *
                          100 +
                        "%",
                    }}
                  />
                </span>
              )}
              {v?.recovered || s.recovered_by ? (
                <small className="gold disposition">Recovered</small>
              ) : candidate || alternative ? (
                <small className="red disposition">
                  {candidate ? "Suspected" : "Alternative"}
                </small>
              ) : (
                <small>{duration(s.duration_ms)}</small>
              )}
            </a>
          );
        })}
      </div>
      {archive(run) && (
        <>
          <div className="note">
            <History />
            Nested by parent. Siblings are listed in completion order. Start
            times unavailable.
          </div>
          <div className="runtime">
            <div className="eyebrow">Runtime report</div>
            <a
              onClick={select}
              aria-current={current === "check"}
              href={runLink(run, "check")}
            >
              <Status status={run.outcome} />
              <code>
                {check?.runtime_span_id
                  ? "checks.independent"
                  : "Outcome record"}
              </code>
              <ChevronRight />
            </a>
          </div>
        </>
      )}
    </section>
  );
}
function Matrix({ run }: { run: Detail }) {
  const check = run.check!;
  const rows = [
    ["Before", check.before],
    ["Reference fix", check.accepted],
    ["Candidate", check.after],
  ] as const;
  const max = Math.max(...rows.map(([, r]) => r?.vector?.length || 0));
  if (!max) return <p>No test vectors were recorded for this run.</p>;
  return (
    <div className="matrix">
      <div className="row">
        <strong>Regression checks</strong>
        <small>Tests passed</small>
      </div>
      {rows.map(([name, r]) => (
        <div className="vector" key={name}>
          <span>{name}</span>
          <div>
            {r?.vector
              ? [...r.vector].map((v, i) => (
                  <i
                    title={"Test " + (i + 1) + " · " + v}
                    key={i}
                    className={"cell " + v}
                  >
                    {v === "F" ? <X /> : v === "P" ? <Check /> : v}
                  </i>
                ))
              : "Unavailable"}
          </div>
          <code>
            {r?.vector
              ? [...r.vector].filter((v) => v === "P").length +
                " / " +
                r.vector.length
              : "—"}
          </code>
        </div>
      ))}
      <small>Each column is one test in the archived report.</small>
    </div>
  );
}
function RecordView({ data }: { data: unknown }) {
  return (
    <details>
      <summary>View recorded fields</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
function CheckView({ run }: { run: Detail }) {
  const c = run.check;
  if (!c) return <p>No runtime report.</p>;
  return (
    <>
      <div className="sectionTitle">
        <FileSearch />
        Evidence <small>Historical report · Unsigned</small>
      </div>
      <div className="pad">
        <div className="row">
          <h2>{run.check_id || "Outcome record"}</h2>
          <Badge status={c.status || "unknown"} />
        </div>
        {c.path && (
          <p>
            <code>{c.path}</code>
          </p>
        )}
        <Matrix run={run} />
        <dl>
          {c.runtime_span_id && (
            <>
              <dt>Runtime span</dt>
              <dd>{c.runtime_span_id}</dd>
            </>
          )}
          {c.patch_sha256 && (
            <>
              <dt>Patch SHA-256</dt>
              <dd>{c.patch_sha256}</dd>
            </>
          )}
          <dt>Task ID</dt>
          <dd>{run.task_id}</dd>
        </dl>
        <RecordView data={c} />
      </div>
    </>
  );
}
function SpanView({
  run,
  span: s,
  v,
  pinned,
}: {
  run: Detail;
  span: Span;
  v?: Verdict;
  pinned: boolean;
}) {
  const parents = (s.depends_on || []).concat(
    ...(s.dependencies || []).map((name) =>
      run.spans.filter((p) => p.name === name).map((p) => p.span_id),
    ),
  );
  const linked = (id: string) => {
    const item = run.spans.find((p) => p.span_id === id);
    return item ? (
      <a className="chip" href={runLink(run, id)} key={id}>
        <ArrowDownRight />
        {item.name} · {id.slice(-4)}
      </a>
    ) : (
      <code key={id}>Missing {id}</code>
    );
  };
  return (
    <>
      <div className="sectionTitle">
        <FileSearch />
        Span evidence<small>{s.span_id}</small>
      </div>
      <div className="pad">
        <div className="row">
          <h2>{s.name}</h2>
          <Badge status={s.status} />
        </div>
        {v && (
          <p>
            <b>{v.recovered ? "Recovered" : label(v.category || v.status)}</b> ·{" "}
            {v.reason}
          </p>
        )}
        {v?.recovered_by && <>Recovery {linked(v.recovered_by)}</>}
        {!pinned && !!v?.evidence.length && <Excerpts run={run} verdict={v} />}
        {v?.path && v.path.length > 1 && (
          <>
            <h3>Path to output</h3>
            {v.path.map(linked)}
          </>
        )}
        <dl>
          <dt>Duration</dt>
          <dd>{duration(s.duration_ms)}</dd>
          {s.local_outcome && (
            <>
              <dt>Local outcome</dt>
              <dd>{s.local_outcome}</dd>
            </>
          )}
          {s.error_type && (
            <>
              <dt>Error</dt>
              <dd>{s.error_type}</dd>
            </>
          )}
          {s.parent_id && (
            <>
              <dt>Parent</dt>
              <dd>{linked(s.parent_id)}</dd>
            </>
          )}
          {!!s.dependencies?.length && (
            <>
              <dt>Prerequisites</dt>
              <dd>{s.dependencies.join(", ")}</dd>
            </>
          )}
          {parents.length > 0 && (
            <>
              <dt>{archive(run) ? "Matching stages" : "Depends on"}</dt>
              <dd>{parents.map(linked)}</dd>
            </>
          )}
        </dl>
        {[
          ["Task", s.task],
          ["Input", s.input],
          ["Output", s.output],
        ].map(([k, val]) =>
          val ? (
            <div key={k}>
              <h3>{k}</h3>
              <pre>{typeof val === "string" ? val : JSON.stringify(val)}</pre>
            </div>
          ) : null,
        )}
        {!s.input && !s.output && <p>No input or output content captured.</p>}
        <RecordView data={s} />
      </div>
    </>
  );
}
export function Workspace({
  run,
  runs,
  selected,
  action,
  guide,
  trial = false,
  tools,
}: {
  run: Detail;
  runs: Run[];
  selected?: string;
  action?: ReactNode;
  guide?: ReactNode;
  trial?: boolean;
  tools?: ReactNode;
}) {
  const { spans, result, check } = run;
  const latest =
    runs.find((r) => r.trace_id === run.trace_id)?.revision || run.revision;
  const historical = archive(run);
  const root = spans.find((s) => !s.parent_id);
  const current =
    selected ||
    result?.candidate_id ||
    result?.alternatives[0] ||
    (historical ? "check" : root?.span_id || spans[0]?.span_id);
  const span = spans.find((s) => s.span_id === current);
  const verdict = result?.verdicts.find((v) => v.span_id === current);
  const pair =
    historical &&
    runs.find(
      (r) => archive(r) && r.task_id === run.task_id && r.model !== run.model,
    );
  const [steps, toggle] = useState(false);
  const candidate = result?.candidate_id;
  const pinned =
    !trial && candidate
      ? result?.verdicts.find(
          (v) => v.span_id === candidate && v.evidence.length,
        )
      : undefined;
  const evidencePanel = useRef<HTMLElement>(null);
  const singleKeys = useSingleKeys();
  const pendingJump = useRef(false);
  const [jumpCount, countJump] = useState(0);
  const jump = useCallback(() => {
    if (trial || !candidate) return;
    pendingJump.current = true;
    toggle(false);
    countJump((n) => n + 1);
    location.hash = runLink(run, candidate);
  }, [run, candidate, trial]);
  useEffect(() => {
    if (!singleKeys || !candidate || trial) return;
    function shortcut(e: KeyboardEvent) {
      if (
        e.defaultPrevented ||
        e.repeat ||
        e.isComposing ||
        e.metaKey ||
        e.ctrlKey ||
        e.altKey ||
        e.shiftKey ||
        e.key.toLowerCase() !== "f" ||
        document.querySelector("dialog[open]") ||
        (e.target instanceof Element &&
          e.target.closest(
            "input, textarea, select, [contenteditable], [role=textbox]",
          ))
      )
        return;
      e.preventDefault();
      jump();
    }
    document.addEventListener("keydown", shortcut);
    return () => document.removeEventListener("keydown", shortcut);
  }, [candidate, trial, jump, singleKeys]);
  useEffect(() => {
    toggle(false);
  }, [current]);
  useEffect(() => {
    if (
      !selected ||
      run.revision !==
        Number(new URLSearchParams(location.hash.split("?")[1]).get("revision"))
    )
      return;
    const frame = requestAnimationFrame(() => {
      const panel = evidencePanel.current;
      if (!panel) return;
      if (pendingJump.current && selected === candidate) {
        pendingJump.current = false;
        panel.focus({ preventScroll: true });
        const pin = panel.parentElement?.querySelector(".pinned-evidence");
        (pin || panel).scrollIntoView({ block: "start" });
        return;
      }
      const evidence = panel.querySelector("mark") || panel;
      const bounds = evidence.getBoundingClientRect();
      if (bounds.top < 0 || bounds.bottom > window.innerHeight)
        panel.scrollIntoView({ block: "start" });
    });
    return () => cancelAnimationFrame(frame);
  }, [selected, run.revision, candidate, jumpCount]);
  const issue = root?.issue_url?.match(
    /^https:\/\/github\.com\/[\w.-]+\/([\w.-]+)\/issues\/(\d+)$/,
  );
  const leads = result?.candidate_id
    ? [result.candidate_id]
    : result?.alternatives || [];
  const attribution = result?.attribution_state;
  const apply = spans.find(
    (s) => s.name === "checks.apply" && s.local_outcome === "applied",
  );
  return (
    <>
      <div className="hero">
        <div className="eyebrow">
          {synthetic(run)
            ? "Synthetic fixture"
            : historical
              ? "Groundwork · Historical run"
              : run.service + " · OTLP"}{" "}
          <span> / </span>{" "}
          {latest === 1 ? (
            "Revision " + run.revision
          ) : (
            <select
              aria-label="Revision"
              value={run.revision}
              onChange={(e) =>
                (location.hash = runLink(run) + "?revision=" + e.target.value)
              }
            >
              {Array.from({ length: latest }, (_, i) => (
                <option key={i} value={i + 1}>
                  Revision {i + 1}
                </option>
              ))}
            </select>
          )}
        </div>
        <div className="row">
          <h1>
            {issue ? (
              <a href={root?.issue_url} target="_blank" rel="noreferrer">
                {label(issue[1])} <span>#{issue[2]}</span>
                <ArrowUpRight />
              </a>
            ) : (
              title(run)
            )}{" "}
            <Badge status={run.outcome} outcome={!!action && !trial} />
          </h1>
          {action}
          {pair && (
            <a className="secondary" href={runLink(pair)}>
              <GitFork />
              Paired run · {pair.model}
              <ChevronRight />
            </a>
          )}
        </div>
        <div className="meta">
          {run.model && (
            <span>
              <Box />
              {historical ? "Qwen2.5 Coder " : ""}
              {run.model}
            </span>
          )}
          <span title={run.agent_version || undefined}>
            <GitCommitHorizontal />
            {run.agent_version?.slice(0, 12) || "Unversioned"}
          </span>
          {root?.duration_ms != null && (
            <span>
              <Clock3 />
              {duration(root.duration_ms)}
            </span>
          )}
          <span>
            <Layers />
            {label(run.completeness)} trace
          </span>
        </div>
      </div>
      {!trial && (
        <div className="diagnosis-bar" role="group" aria-label="Run actions">
          {candidate && (
            <button
              className="primary"
              onClick={jump}
              aria-keyshortcuts={singleKeys ? "F" : undefined}
            >
              <Crosshair />
              Jump to suspect{singleKeys && <kbd aria-hidden="true">F</kbd>}
            </button>
          )}
          <CopySummary run={run} />
          {tools}
        </div>
      )}
      {!trial && run.contract_check && run.contract_check.checked > 0 && (
        <section
          className="panel contract-result"
          aria-label="Tool contract checks"
        >
          <div className="sectionTitle">
            <ScanSearch /> Tool contract checks
            <small>{run.contract_check.checked} checked</small>
          </div>
          <div className="pad">
            <strong
              className={run.contract_check.candidate_id ? "red" : "gold"}
            >
              {run.contract_check.reason ??
                (run.contract_check.state === "ambiguous"
                  ? "Multiple independent violations. No single step can be selected."
                  : "No mismatch found in the operations checked.")}
            </strong>
            <p>
              Experimental · Only declared tool formats are checked. A mismatch
              alone cannot establish the cause of a failed run.
            </p>
            {run.contract_check.candidate_id && (
              <a
                className="chip"
                href={runLink(run, run.contract_check.candidate_id)}
                onClick={() => toggle(false)}
              >
                Inspect{" "}
                {
                  run.spans.find(
                    (s) => s.span_id === run.contract_check?.candidate_id,
                  )?.name
                }{" "}
                · {run.contract_check.candidate_id.slice(-4)}
                <ArrowUpRight />
              </a>
            )}
          </div>
        </section>
      )}
      <div className="toggle mobile">
        <button aria-pressed={steps} onClick={() => toggle(true)}>
          Steps
        </button>
        <button aria-pressed={!steps} onClick={() => toggle(false)}>
          Evidence
        </button>
      </div>
      <div className={"workspace " + (steps ? "steps" : "evidence")}>
        <aside className="trace-aside">
          <Timeline run={run} current={current} select={() => toggle(false)} />
          {guide}
        </aside>
        <div className="inspection">
          <section
            className={
              "panel attribution " + (attribution === "candidate" ? "hit" : "")
            }
          >
            <div className="sectionTitle">
              <ScanSearch />
              Failure attribution <small>Deterministic rules</small>
            </div>
            <div className="pad" role="status">
              <h2 className={tone(attribution || "")}>
                <CircleHelp />
                {attribution === "insufficient_data"
                  ? "Insufficient evidence"
                  : attribution === "candidate"
                    ? "Candidate · " + label(result?.category)
                    : label(attribution || run.job_state)}
              </h2>
              <p>
                {!result
                  ? run.job_state === "superseded"
                    ? "This revision was superseded before evaluation. Select a later revision to inspect its findings."
                    : run.job_state === "failed"
                      ? "Rule evaluation failed. Inspect the captured fields below."
                      : "Waiting for the trace to settle and the worker to evaluate it."
                  : check?.status === "regression_failed" && apply
                    ? "The patch applied cleanly but failed regression testing. The archive omits tool arguments and model decisions, so the first mistake cannot be identified."
                    : result.reason}
              </p>
              {apply && (
                <a className="chip" href={runLink(run, apply.span_id)}>
                  <Status status="ok" />
                  checks.apply
                </a>
              )}
              {historical && (
                <a className="chip" href={runLink(run, "check")}>
                  <Status status={run.outcome} />
                  {run.check_id || label(check?.status)}
                </a>
              )}
              {pinned && <Excerpts run={run} verdict={pinned} pinned />}
              {!pinned &&
                leads.map((id) => (
                  <a key={id} className="chip" href={runLink(run, id)}>
                    {spans.find((s) => s.span_id === id)?.name} · {id.slice(-4)}
                  </a>
                ))}
            </div>
          </section>
          <section
            className="panel span-panel"
            key={current}
            ref={evidencePanel}
            tabIndex={-1}
            aria-label={
              current === "check" ? "Runtime evidence" : "Selected step"
            }
          >
            {current === "check" && historical ? (
              <CheckView run={run} />
            ) : span ? (
              <SpanView
                run={run}
                span={span}
                v={verdict}
                pinned={pinned?.span_id === current}
              />
            ) : (
              <p className="pad">
                <TriangleAlert /> This span is unavailable.
              </p>
            )}
          </section>
          {result?.judge && (
            <section className="panel">
              <div className="sectionTitle">
                <ScanSearch />
                Judge findings <small>{result.judge.model}</small>
              </div>
              <div className="pad">
                <small>
                  Evaluator <code>{result.judge.evaluator_id}</code>
                </small>
                {!result.judge.findings.length && (
                  <p>No eligible steps for the judge.</p>
                )}
                {result.judge.findings.map((f) => (
                  <div key={f.span_id} className="judge-finding">
                    <div className="row">
                      <a href={runLink(run, f.span_id)}>
                        {spans.find((s) => s.span_id === f.span_id)?.name ||
                          f.span_id}{" "}
                        · {f.span_id.slice(-4)} <ArrowUpRight />
                      </a>
                      <b>
                        {label(f.status)}
                        {f.category && " · " + label(f.category)}
                      </b>
                    </div>
                    {f.needs_review && (
                      <p className="gold">
                        Needs review. Compare this finding with the rule
                        evidence.
                      </p>
                    )}
                    <p>
                      {f.error_code && <code>{label(f.error_code)} · </code>}
                      {f.reason}
                    </p>
                    {f.relevance && (
                      <p>
                        {label(f.relevance.relevance)} · {f.relevance.reason}
                      </p>
                    )}
                    {f.evidence?.map((e, i) => (
                      <div key={i} className="quote">
                        <a href={runLink(run, e.span_id)}>
                          {e.field} · {e.span_id.slice(-4)} <ArrowUpRight />
                        </a>
                        <pre>
                          <mark>{e.quote}</mark>
                        </pre>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </section>
          )}
          {result?.stages && (
            <details className="panel pad stages">
              <summary>Stage findings</summary>
              {Object.entries(result.stages).map(([stage, row]) => (
                <div key={stage}>
                  <h3>
                    {stage} · {label(row.status)}
                  </h3>
                  {row.status !== "not_applicable" && (
                    <p>
                      {row.pass} passed · {row.fail} failed ·{" "}
                      {row.insufficient_data} insufficient · {row.unjudged}{" "}
                      unjudged · {row.recovered} recovered
                    </p>
                  )}
                </div>
              ))}
            </details>
          )}
        </div>
      </div>
    </>
  );
}
