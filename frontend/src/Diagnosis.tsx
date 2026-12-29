import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Check, Copy, Pin } from "lucide-react";
import { type Detail, type Span, type Verdict, label, runLink } from "./data";
import "./diagnosis.css";

export function Excerpts({
  run,
  verdict,
  pinned = false,
}: {
  run: Detail;
  verdict: Verdict;
  pinned?: boolean;
}) {
  const span = run.spans.find((s) => s.span_id === verdict.span_id);
  return (
    <div
      className={pinned ? "pinned-evidence" : undefined}
      role="group"
      aria-label={pinned ? "Pinned evidence" : "Step evidence"}
    >
      {pinned && (
        <div className="pin-title">
          <Pin /> Pinned evidence
          <a href={runLink(run, verdict.span_id)}>
            {span?.name} · {verdict.span_id.slice(-4)} <ArrowUpRight />
          </a>
        </div>
      )}
      <div className="excerpts">
        {verdict.evidence.map((e, i) => {
          const source = run.spans.find((p) => p.span_id === e.span_id);
          const value = source?.[e.field as keyof Span];
          const content = typeof value === "string" ? value : e.quote;
          const j = [...content].slice(0, e.start).join("").length;
          return (
            <div className="quote" key={i}>
              <a href={runLink(run, e.span_id)}>
                {source?.name} / {e.field}
                <ArrowUpRight />
              </a>
              <pre>
                {content.slice(j, j + e.quote.length) === e.quote ? (
                  <>
                    {content.slice(0, j)}
                    <mark>{e.quote}</mark>
                    {content.slice(j + e.quote.length)}
                  </>
                ) : (
                  e.quote
                )}
              </pre>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// Only controlled labels and structural counts may leave the UI. Never copy
// arbitrary task names, tool content, trace IDs, explanations or evidence.
function summary(run: Detail): string {
  const { result, spans } = run;
  const candidate = result?.verdicts.find(
    (v) => v.span_id === result.candidate_id,
  );
  const recovered = new Set(
    result?.verdicts.filter((v) => v.recovered).map((v) => v.span_id),
  );
  for (const s of spans) if (s.recovered_by) recovered.add(s.span_id);
  const state = result?.attribution_state;
  const lines = [
    "Verdikt · Deterministic rules",
    "Run outcome · " +
      (run.outcome === "pass"
        ? "Passed"
        : run.outcome === "fail"
          ? "Failed"
          : "Unknown"),
    spans.length + " spans · " + recovered.size + " recovered",
  ];
  if (candidate && state === "candidate") {
    const category = result?.category;
    const issue =
      category &&
      [
        "tool_misuse",
        "retry_exhaustion",
        "goal_drift",
        "hallucination",
      ].includes(category)
        ? label(category)
        : "Rule violation";
    lines.push("Suspected mistake · " + issue);
    const ids = candidate.path?.length ? candidate.path : [candidate.span_id];
    if (ids.every((id) => /^[a-f0-9]{16}$/i.test(id))) {
      lines.push(
        (ids.length > 1 ? "Path to output" : "Span") +
          " · " +
          ids.map((id) => id.slice(-4)).join(" → "),
      );
    }
    lines.push(
      "Evidence suggests a link to the output. Causality is unconfirmed.",
    );
  } else if (state === "ambiguous") {
    lines.push(
      "Ambiguous · " +
        result!.alternatives.length +
        " possible mistakes. No unique first step.",
    );
  } else if (state === "no_failure") {
    lines.push("The check passed. Local mistakes may still be present.");
  } else if (state === "insufficient_data") {
    lines.push("Insufficient evidence to identify the first mistake.");
  } else {
    lines.push("No conclusive attribution available.");
  }
  return lines.join("\n");
}

export function CopySummary({ run }: { run: Detail }) {
  const [copied, setCopied] = useState(false);
  const fallback = useRef<HTMLDialogElement>(null);
  const text = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (!copied) return;
    const timer = window.setTimeout(() => setCopied(false), 2500);
    return () => window.clearTimeout(timer);
  }, [copied]);
  async function copy() {
    const report = summary(run);
    try {
      await navigator.clipboard.writeText(report);
      setCopied(true);
    } catch {
      setCopied(false);
      if (!fallback.current || !text.current) return;
      text.current.value = report;
      fallback.current.showModal();
      text.current.focus();
      text.current.select();
    }
  }
  return (
    <>
      <button
        type="button"
        className="secondary"
        aria-label="Copy summary"
        title="Copy the diagnosis without trace content"
        onClick={copy}
      >
        {copied ? <Check /> : <Copy />}
        <span aria-live="polite">{copied ? "Copied" : "Copy summary"}</span>
      </button>
      <dialog
        ref={fallback}
        className="summary-copy"
        aria-labelledby="summary-title"
      >
        <h2 id="summary-title">Copy diagnostic summary</h2>
        <p>
          Clipboard access is unavailable. Copy the selected text with your
          browser or keyboard.
        </p>
        <textarea
          ref={text}
          readOnly
          rows={9}
          aria-label="Diagnostic summary"
          onFocus={(e) => e.currentTarget.select()}
        />
        <button className="secondary" onClick={() => fallback.current?.close()}>
          Close
        </button>
      </dialog>
    </>
  );
}
