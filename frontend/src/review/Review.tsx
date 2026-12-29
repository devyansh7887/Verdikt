import { useEffect, useState } from "react";
import {
  ArrowRight,
  ClipboardCheck,
  LockKeyhole,
  LogOut,
  RefreshCw,
} from "lucide-react";
import { caption, Comparison, Queue, review, ReviewError } from "./types";
import { AssignmentForm } from "./AssignmentForm";
import "./review.css";

export default function Review() {
  const [queue, setQueue] = useState<Queue | null>();
  const [results, setResults] = useState<Comparison[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function load(auth?: "session" | "logout", token?: string) {
    setBusy(true);
    setError("");
    try {
      if (auth) await review("/" + auth, token ? { token } : {});
      if (auth === "logout") {
        setQueue(null);
        setResults([]);
        return;
      }
      const next = await review<Queue>("/next");
      if (next.closed)
        setResults((await review<{ items: Comparison[] }>("/results")).items);
      setQueue(next);
      window.scrollTo(0, 0);
    } catch (err) {
      if (err instanceof ReviewError && err.status === 401) {
        setQueue(null);
        if (!auth) return;
      }
      setError(
        err instanceof ReviewError
          ? err.message
          : "Could not reach the review queue.",
      );
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  return (
    <>
      <header>
        <div className="frame row">
          <span className="brand">
            <img alt="" src="/mark.svg" />
            Verdikt
          </span>
          <nav>
            <span className="review-heading">
              <ClipboardCheck /> Blind review
            </span>
          </nav>
          {queue ? (
            <button disabled={busy} onClick={() => load("logout")}>
              <LogOut /> Sign out
            </button>
          ) : queue === null ? (
            <a href="#runs">
              Runs <ArrowRight />
            </a>
          ) : null}
        </div>
      </header>
      <main className="frame blind">
        {error && (
          <p className="panel pad red" role="alert">
            {error}{" "}
            <button onClick={() => load()}>
              <RefreshCw /> Retry
            </button>
          </p>
        )}
        {queue === undefined ? (
          <p role="status" className="empty">
            Opening review queue…
          </p>
        ) : queue === null ? (
          <form
            className="panel pad access"
            onSubmit={(e) => {
              e.preventDefault();
              const code = new FormData(e.currentTarget).get("code") as string;
              e.currentTarget.reset();
              void load("session", code.trim());
            }}
          >
            <h2>
              <LockKeyhole /> Reviewer access
            </h2>
            <p>
              Use your individual reviewer code. Keep this session separate from
              the investigator workspace.
            </p>
            <label>
              Reviewer code
              <input required name="code" autoComplete="off" type="password" />
            </label>
            <button className="primary" disabled={busy}>
              Open assignment <ArrowRight />
            </button>
          </form>
        ) : (
          <>
            <div className="hero">
              {queue.excluded_stale > 0 && (
                <p role="status">
                  Changed snapshots were excluded from this round. No labels
                  were transferred.
                </p>
              )}
              <div className="eyebrow">
                {queue.training ? "Synthetic · Practice" : "Independent review"}{" "}
                <span>/</span> Round {queue.round} <span>/</span> Rubric{" "}
                {queue.rubric_version}
              </div>
              <div className="row">
                <h1>
                  {queue.assignment
                    ? queue.assignment.state === "revealed"
                      ? "Trace the consequence"
                      : "Review each step"
                    : queue.closed
                      ? "Round closed"
                      : "Queue complete"}
                </h1>
                <small>
                  {queue.total - queue.remaining} of {queue.total} complete
                </small>
              </div>
            </div>
            {queue.assignment ? (
              <AssignmentForm
                key={queue.assignment.trace_id + queue.assignment.state}
                queue={queue}
                assignment={queue.assignment}
                reload={() => load()}
              />
            ) : queue.closed ? (
              <section className="panel pad">
                <h2>Closed round comparison</h2>
                <p>
                  Compare your attribution with the automated finding. Reviewer
                  disagreement requires separate adjudication.
                </p>
                {results.map((item) => (
                  <div key={item.trace_id} className="matrix">
                    <div className="row">
                      <code>{item.trace_id}</code>
                      {item.disagreement && (
                        <b className="gold">Reviewer disagreement</b>
                      )}
                    </div>
                    <dl>
                      <dt>Your attribution</dt>
                      <dd>
                        {caption(item.own_attribution_state || "Skipped")}{" "}
                        {item.own_candidate_id}
                      </dd>
                      <dt>Prediction</dt>
                      <dd>
                        {caption(item.attribution_state || "Unavailable")}{" "}
                        {item.candidate_id}
                      </dd>
                    </dl>
                  </div>
                ))}
              </section>
            ) : (
              <section className="panel pad">
                <h2>
                  <LockKeyhole /> Results are sealed
                </h2>
                <p>
                  Predictions become available after all reviewers finish this
                  round.
                </p>
                <button className="chip" onClick={() => load()} disabled={busy}>
                  <RefreshCw /> Check round
                </button>
              </section>
            )}
          </>
        )}
      </main>
    </>
  );
}
