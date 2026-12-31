import { useEffect, useRef, useState } from "react";
import { Activity, ArrowLeft, KeyRound, RefreshCw } from "lucide-react";
import { InvestigationView } from "./Investigation";
import type { RecordOfRun } from "./history";

type Mode = "login" | "register" | "recover";
type Feed = {
  handle: string | null;
  available?: boolean;
  keys?: { id: string; title: string; used: string | null }[];
  runs?: {
    id: string;
    received: string;
    name: string;
    outcome: string;
    candidate: string | null;
  }[];
};
type Secret = { label: string; value: string };
class Failure extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
async function request<T>(
  op: string,
  fields: Record<string, string> = {},
): Promise<T> {
  const response = await fetch("/api/account", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Verdikt": "1" },
    body: JSON.stringify({ op, ...fields }),
    signal: AbortSignal.timeout(25000),
    cache: "no-store",
    redirect: "error",
    credentials: "same-origin",
  });
  const value = await response.json();
  if (!response.ok)
    throw new Failure(response.status, value.error || "Workspace unavailable.");
  return value;
}
const stamp = (when: string) => new Date(when).toLocaleString();
export function Workspace() {
  const [feed, show] = useState<Feed>();
  const [mode, switchTo] = useState<Mode>("login");
  const [secret, reveal] = useState<Secret>();
  const [detail, inspect] = useState<RecordOfRun>();
  const [error, warn] = useState("");
  const [busy, setBusy] = useState(false);
  const locked = useRef(false);
  const identity = useRef<string | null>(null);
  function clear() {
    inspect(undefined);
    reveal(undefined);
    show(undefined);
    identity.current = null;
    switchTo("login");
  }
  async function refresh() {
    const next = await request<Feed>("state");
    if (next.handle !== identity.current) clear();
    identity.current = next.handle;
    show(next);
    inspect((old) =>
      next.runs?.some((run) => run.id === old?.id) ? old : undefined,
    );
  }
  async function act(
    op = "state",
    fields: Record<string, string> = {},
    silent = false,
  ) {
    if (locked.current) return;
    locked.current = true;
    setBusy(true);
    try {
      if (op === "report") {
        inspect(
          await request<RecordOfRun>(op, {
            ...fields,
            handle: identity.current!,
          }),
        );
        window.scrollTo(0, 0);
      } else {
        if (op !== "state") {
          const result = await request<{
            recovery?: string;
            key?: string;
            handle?: string;
          }>(
            op,
            identity.current ? { ...fields, handle: identity.current } : fields,
          );
          if (result.handle) {
            clear();
            identity.current = result.handle;
            if (result.recovery)
              reveal({ label: "Save recovery code", value: result.recovery });
          }
          if (result.key)
            reveal({ label: "Save stream key", value: result.key });
          if (op === "logout" || op === "remove") clear();
        }
        await refresh();
      }
      if (!silent) warn("");
    } catch (e) {
      if (
        e instanceof Failure &&
        (e.status === 403 || (e.status === 401 && op !== "remove")) &&
        identity.current
      )
        clear();
      warn(
        e instanceof Failure
          ? e.message
          : "Could not reach your workspace. Check your connection and refresh.",
      );
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  useEffect(() => {
    void act();
    const poll = () => {
      if (!document.hidden && identity.current) void act("state", {}, true);
    };
    const timer = setInterval(poll, 10000);
    document.addEventListener("visibilitychange", poll);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
    };
  }, []);
  const notice = error && (
    <div role="alert" className="vd-actions red">
      {error}
      <button className="secondary" disabled={busy} onClick={() => void act()}>
        Retry
      </button>
    </div>
  );
  if (detail)
    return (
      <>
        {notice}
        <InvestigationView run={detail} back={() => inspect(undefined)} />
      </>
    );
  return (
    <section key={feed?.handle ?? ""} className="vd-cloud vd-stack">
      <a className="back-library" href="#cases">
        <ArrowLeft /> Local investigations
      </a>
      <div className="vd-line">
        <h1>
          <Activity /> Live workspace
        </h1>
        {feed?.handle && (
          <div className="vd-actions">
            <strong>@{feed.handle}</strong>
            <button
              disabled={busy}
              className="secondary"
              onClick={() => void act("logout")}
            >
              Sign out
            </button>
          </div>
        )}
      </div>
      {notice}
      {secret && (
        <div className="vd-stack vd-summary">
          <label>
            {secret.label}
            <input
              readOnly
              autoComplete="off"
              value={secret.value}
              onFocus={(e) => e.target.select()}
            />
          </label>
          <p>
            Shown once. Save this in your password manager.{" "}
            {secret.label.includes("stream")
              ? "Use it as VERDIKT_STREAM_KEY in your agent environment."
              : "You'll need this code and your username to reset your password."}
          </p>
          <button className="primary" onClick={() => reveal(undefined)}>
            Saved
          </button>
        </div>
      )}
      {!feed ? (
        busy && <p role="status">Connecting…</p>
      ) : feed.available === false ? (
        <div className="vd-summary">
          <strong>Hosted accounts are awaiting database setup.</strong>
          <p>
            Keep recording locally. You can send saved traces after the
            workspace comes online.
          </p>
          <a href="#setup">Set up local recording →</a>
        </div>
      ) : !feed.handle ? (
        <div className="vd-columns">
          <form
            key={mode}
            className="vd-summary vd-stack"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              void act(
                mode,
                Object.fromEntries(data) as Record<string, string>,
              );
            }}
          >
            <h2>
              {mode === "login"
                ? "Sign in"
                : mode === "register"
                  ? "Create account"
                  : "Recover account"}
            </h2>
            <label>
              Username
              <input
                name="handle"
                required
                autoComplete="username"
                minLength={3}
                maxLength={32}
                placeholder="3–32 characters"
              />
            </label>
            {mode === "recover" && (
              <>
                <label>
                  Recovery code
                  <input
                    name="recovery"
                    type="password"
                    autoComplete="off"
                    required
                  />
                </label>
                <p>
                  Resetting signs out all devices and revokes every stream key.
                </p>
              </>
            )}
            <label>
              Password
              <input
                name="password"
                type="password"
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                required
                minLength={15}
                maxLength={128}
                placeholder="15–128 characters"
              />
            </label>
            <button className="primary" disabled={busy}>
              {mode === "login"
                ? "Sign in"
                : mode === "register"
                  ? "Register"
                  : "Reset password"}
            </button>
            <div className="vd-actions">
              {(["login", "register", "recover"] as const)
                .filter((x) => x !== mode)
                .map((x) => (
                  <button
                    type="button"
                    key={x}
                    className="secondary"
                    disabled={busy}
                    onClick={() => {
                      warn("");
                      switchTo(x);
                    }}
                  >
                    {x === "login"
                      ? "Sign in"
                      : x === "register"
                        ? "Create account"
                        : "Recover account"}
                  </button>
                ))}
            </div>
          </form>
          <div className="vd-stack vd-pad">
            <h2>Follow runs across devices</h2>
            <p>
              Give each agent its own write-only key. Completed runs appear here
              automatically. Open one to investigate the failure and jump to the
              source line.
            </p>
            <h3>What leaves your machine?</h3>
            <p>
              Only uploads you enable. The SDK sends metadata such as step
              names, timings, error types, repository and file paths. Keep
              sensitive data out of names. Tool inputs and outputs stay local.
            </p>
            <p>
              Hosted reports are readable by the service. Your local history and
              encrypted backup stay separate. Accounts use a recovery code
              instead of email.
            </p>
            <a href="#setup">Get the Python SDK →</a>
          </div>
        </div>
      ) : (
        <>
          <div className="vd-columns">
            <section className="vd-stack">
              <div className="vd-line">
                <h2>Incoming runs</h2>
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => void act()}
                >
                  <RefreshCw /> Refresh
                </button>
              </div>
              <p>
                Checks every 10 seconds while visible. Latest 50 reports from
                the last 14 days. Metadata only.
              </p>
              {!feed.runs?.length && (
                <div className="vd-summary">
                  <strong>Waiting for your first trace</strong>
                  <p>
                    Create a key and follow the setup instructions. You can also
                    send a saved SDK file.
                  </p>
                </div>
              )}
              {feed.runs?.map((run) => (
                <div className="vd-line vd-summary" key={run.id}>
                  <button
                    className="vd-open-run"
                    aria-label={"Open " + run.name}
                    disabled={busy}
                    onClick={() => void act("report", { id: run.id })}
                  >
                    {run.name} ↗
                  </button>
                  <span
                    className={
                      run.outcome === "fail"
                        ? "red"
                        : run.outcome === "pass"
                          ? "green"
                          : "gold"
                    }
                  >
                    {run.outcome}
                  </span>
                  <p>
                    {stamp(run.received)} · {run.id.slice(-8)} ·{" "}
                    {run.candidate
                      ? "Candidate " + run.candidate.slice(-6)
                      : "No candidate"}
                  </p>
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => {
                      if (confirm("Delete this hosted report permanently?"))
                        void act("forget", { id: run.id });
                    }}
                  >
                    Delete run
                  </button>
                </div>
              ))}
            </section>
            <section className="vd-stack vd-summary">
              <h2>
                <KeyRound /> Stream keys
              </h2>
              <p>
                Write access only. Create one per environment. Up to five active
                keys.
              </p>
              <form
                className="vd-stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  const title = String(
                    new FormData(e.currentTarget).get("title"),
                  ).trim();
                  void act("create", { title });
                }}
              >
                <label>
                  Key label
                  <input
                    name="title"
                    maxLength={40}
                    required
                    placeholder="laptop"
                  />
                </label>
                <button className="primary" disabled={busy || !!secret}>
                  Create key
                </button>
              </form>
              {feed.keys?.map((k) => (
                <div className="vd-line" key={k.id}>
                  <strong>{k.title}</strong>
                  <button
                    className="secondary"
                    disabled={busy}
                    onClick={() => {
                      if (confirm("Stop uploads from this key?")) {
                        reveal(undefined);
                        void act("revoke", { id: k.id });
                      }
                    }}
                  >
                    Revoke
                  </button>
                  <p>
                    {k.used ? "Last used " + stamp(k.used) : "No uploads yet"}
                  </p>
                </div>
              ))}
              <h3>Connect your Python agent</h3>
              <p>
                <a href="#setup">Install the SDK</a> and set{" "}
                <code>VERDIKT_STREAM_KEY</code> in your secret manager. Add this
                decorator to your entry point.
              </p>
              <pre>{'@trace_agent(project="my-agent", upload=True)'}</pre>
              <p>To send a saved trace or retry a failed upload, run</p>
              <pre>python -m verdikt upload verdikt-trace.json</pre>
              <p>
                Only send safe metadata. Reports include file paths and names.
                Inspect tool content locally.
              </p>
            </section>
          </div>
          <details>
            <summary>Delete account</summary>
            <form
              className="vd-stack vd-summary"
              onSubmit={(e) => {
                e.preventDefault();
                if (
                  confirm(
                    "Permanently delete this account, keys and hosted reports?",
                  )
                )
                  void act("remove", {
                    password: String(
                      new FormData(e.currentTarget).get("password"),
                    ),
                  });
              }}
            >
              <p>
                Deleting your account permanently removes all hosted runs and
                keys.
              </p>
              <label>
                Confirm password
                <input
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                />
              </label>
              <button className="secondary" disabled={busy}>
                Delete account permanently
              </button>
            </form>
          </details>
        </>
      )}
    </section>
  );
}
