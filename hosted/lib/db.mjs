// Only the hosted function connects here. Never inherit the local application's URL.
import pg from "pg";
const migration = `
CREATE SCHEMA IF NOT EXISTS verdikt_live;
CREATE TABLE IF NOT EXISTS verdikt_live.members (
 id uuid PRIMARY KEY, handle varchar(32) UNIQUE NOT NULL,
 salt text NOT NULL, verifier text NOT NULL, recovery text NOT NULL,
 created timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS verdikt_live.sessions (
 digest text PRIMARY KEY, owner uuid NOT NULL REFERENCES verdikt_live.members ON DELETE CASCADE,
 expires timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS member_sessions ON verdikt_live.sessions(owner,expires);
CREATE TABLE IF NOT EXISTS verdikt_live.keys (
 digest text PRIMARY KEY, owner uuid NOT NULL REFERENCES verdikt_live.members ON DELETE CASCADE,
 id uuid UNIQUE NOT NULL, title varchar(40) NOT NULL, created timestamptz NOT NULL DEFAULT now(),
 used timestamptz
);
CREATE INDEX IF NOT EXISTS member_keys ON verdikt_live.keys(owner);
CREATE TABLE IF NOT EXISTS verdikt_live.runs (
 owner uuid NOT NULL REFERENCES verdikt_live.members ON DELETE CASCADE,
 trace varchar(32) NOT NULL, report jsonb NOT NULL, received timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(owner,trace)
);
CREATE INDEX IF NOT EXISTS member_runs ON verdikt_live.runs(owner,received DESC);
CREATE INDEX IF NOT EXISTS run_expiry ON verdikt_live.runs(received);
CREATE TABLE IF NOT EXISTS verdikt_live.limits (
 bucket text PRIMARY KEY, expires timestamptz NOT NULL, hits int NOT NULL
);
CREATE INDEX IF NOT EXISTS limit_expiry ON verdikt_live.limits(expires);
`;
let pool;
let ready;
export function configuration() {
  const raw =
    process.env.VERDIKT_TEST_DB && !process.env.VERCEL
      ? process.env.VERDIKT_TEST_DB
      : process.env.POSTGRES_URL ||
        (process.env.VERCEL ? process.env.DATABASE_URL : null);
  if (!raw) return;
  const url = new URL(raw);
  const local =
    !process.env.VERCEL && ["127.0.0.1", "localhost"].includes(url.hostname);
  if (!local) url.searchParams.set("sslmode", "verify-full");
  return {
    connectionString: url.toString(),
    max: 3,
    connectionTimeoutMillis: 10000,
    idleTimeoutMillis: 5000,
    allowExitOnIdle: true,
    query_timeout: 12000,
  };
}
export async function transaction(fn) {
  const config = configuration();
  if (!config) throw Error("Postgres unavailable");
  if (!pool) {
    pool = new pg.Pool(config);
    pool.on("error", () => {}); // Never print connection strings or driver errors.
  }
  const c = await pool.connect();
  try {
    await c.query("BEGIN");
    const result = await fn(c);
    await c.query("COMMIT");
    return result;
  } catch (err) {
    await c.query("ROLLBACK").catch(() => {});
    throw err;
  } finally {
    c.release();
  }
}
export function initialize() {
  ready ??= transaction(async (c) => {
    await c.query("SELECT pg_advisory_xact_lock(78210842)");
    await c.query(migration);
  }).catch((e) => {
    ready = undefined;
    throw e;
  });
  return ready;
}
export async function close() {
  if (pool) await pool.end();
  pool = ready = undefined;
}
