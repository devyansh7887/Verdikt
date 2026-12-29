import { useEffect, useState } from "react";
import { ArrowUpRight, GitCompareArrows, ListTree } from "lucide-react";
import { label, request, duration, type Detail, type Span } from "../data";
import { Badge } from "../Workspace";
import type { Comparison, Pair } from "./types";
import { Estimate, Range } from "./shared";

const sides = ["base", "candidate"] as const;
type Side = (typeof sides)[number];
function trace(p: Pair, side: Side) {
  const id = p[`${side}_trace`],
    revision = p[`${side}_revision`];
  return id && revision ? { id, revision } : null;
}
function link(p: Pair, side: Side, span?: Span) {
  const row = trace(p, side);
  return row
    ? "#run/" +
        row.id +
        (span ? "/" + span.span_id : "") +
        "?revision=" +
        row.revision
    : undefined;
}
function grouped(run: Detail | null) {
  const groups = new Map<string, Span[]>();
  for (const step of run?.spans || []) {
    const stage = step.stage || step.name;
    if (!groups.has(stage)) groups.set(stage, []);
    groups.get(stage)!.push(step);
  }
  return groups;
}
function Aligned({
  pair: p,
  comparison: c,
}: {
  pair: Pair;
  comparison: Comparison;
}) {
  const [data, update] = useState<(Detail | null)[]>();
  const [error, fail] = useState(false);
  const [retry, reload] = useState(0);
  useEffect(() => {
    let live = true;
    fail(false);
    Promise.all(
      sides.map((side) => {
        const r = trace(p, side);
        return r
          ? request<Detail>(
              "runs/" + encodeURIComponent(r.id) + "?revision=" + r.revision,
            )
          : null;
      }),
    )
      .then((v) => {
        if (live) update(v);
      })
      .catch(() => {
        if (live) fail(true);
      });
    return () => {
      live = false;
    };
  }, [p, retry]);
  const groups = data?.map(grouped);
  const stages = [...new Set(groups?.flatMap((group) => [...group.keys()]))];
  return (
    <section className="panel aligned">
      <div className="sectionTitle">
        <ListTree />
        Stage comparison
      </div>
      <div className="pad">
        <div className="row">
          <h2>{p.task_id || p.family}</h2>
          <small>
            {label(p.change)}
            {p.must_pass ? " · Must pass" : ""}
          </small>
        </div>
        <div className="two">
          {sides.map((side) => (
            <div key={side}>
              <h3>
                {label(side)} · {c[side]}
              </h3>
              {trace(p, side) ? (
                <>
                  <Badge status={p[`${side}_outcome`] || "unknown"} />
                  <a href={link(p, side)}>
                    {trace(p, side)?.id.slice(0, 8)} · r{p[`${side}_revision`]}{" "}
                    <ArrowUpRight />
                  </a>
                </>
              ) : (
                <small>Trace unavailable</small>
              )}
            </div>
          ))}
        </div>
        {error ? (
          <p role="alert">
            Could not load the snapshots.{" "}
            <button onClick={() => reload((x) => x + 1)}>Retry</button>
          </p>
        ) : !data ? (
          <p role="status">Loading stages…</p>
        ) : (
          stages.map((stage) => (
            <div key={stage} className="stage-block">
              <strong>{stage}</strong>
              <div className="two">
                {sides.map((side, i) => (
                  <div key={side}>
                    {groups?.[i].get(stage)?.map((s) => (
                      <a
                        key={s.span_id}
                        href={link(p, side, s)}
                        aria-label={
                          label(side) +
                          " " +
                          s.name +
                          " · " +
                          stage +
                          " · " +
                          s.status
                        }
                      >
                        <span>{s.name}</span>
                        <small className={s.status === "error" ? "red" : ""}>
                          {label(s.status)} · {duration(s.duration_ms)}
                        </small>
                      </a>
                    )) || <small>Absent</small>}
                  </div>
                ))}
              </div>
            </div>
          ))
        )}
        <p>
          Open a step to inspect its recorded evidence. Stage names align across
          versions. Repeated calls stay separate.
        </p>
      </div>
    </section>
  );
}
export function Compare({ comparison: c }: { comparison: Comparison }) {
  const [filter, set] = useState("");
  const [index, choose] = useState(0);
  const pairs = c.pairs.filter((p) => !filter || p.change === filter);
  const active = pairs[index];
  return (
    <div className="inspection">
      <section className="panel">
        <div className="sectionTitle">
          <GitCompareArrows />
          Paired outcomes{" "}
          <small>
            {c.known} known · {c.unknown} unknown · {c.unmatched} unmatched
          </small>
        </div>
        <div className="pad">
          <div className="rate-row">
            <div>
              <h3>Baseline · {c.base}</h3>
              <b>
                <Estimate metric={c.base_rate} />
              </b>
            </div>
            <div>
              <h3>Candidate · {c.candidate}</h3>
              <b>
                <Estimate metric={c.candidate_rate} />
              </b>
            </div>
            <div>
              <h3>Net change</h3>
              <b>
                <Estimate metric={c.delta} delta />
              </b>
            </div>
            <div>
              <h3>95% interval</h3>
              <b>
                <Range interval={c.interval} delta />
              </b>
            </div>
          </div>
          <p>
            {c.fixes} fixes · {c.regressions} regressions · {c.unchanged_pass}{" "}
            unchanged passes · {c.unchanged_fail} unchanged failures
          </p>
          {c.errors.length > 0 && (
            <p className="gold">{c.errors.map(label).join(" · ")}</p>
          )}
        </div>
      </section>
      <div className="pair-grid">
        <section className="panel">
          <div className="sectionTitle">
            Task pairs<small>{pairs.length} shown</small>
          </div>
          <div className="pad">
            <select
              aria-label="Pair change"
              value={filter}
              onChange={(e) => {
                set(e.target.value);
                choose(0);
              }}
            >
              <option value="">All changes</option>
              {[...new Set(c.pairs.map((p) => p.change))].map((v) => (
                <option key={v} value={v}>
                  {label(v)}
                </option>
              ))}
            </select>
          </div>
          <div className="pair-list">
            {pairs.map((p, i) => (
              <button
                key={i}
                aria-pressed={i === index}
                onClick={() => choose(i)}
              >
                <strong>{p.task_id || p.family}</strong>
                <small
                  className={
                    p.change === "regression"
                      ? "red"
                      : p.change === "fix"
                        ? "green"
                        : ""
                  }
                >
                  {label(p.change)} · {label(p.base_outcome)} →{" "}
                  {label(p.candidate_outcome)}
                </small>
              </button>
            ))}
            {!pairs.length && <p className="pad">No pairs available.</p>}
          </div>
        </section>
        {active && (
          <Aligned pair={active} comparison={c} key={filter + index} />
        )}
      </div>
    </div>
  );
}
