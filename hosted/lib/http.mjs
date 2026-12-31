import { createHash, randomBytes } from "node:crypto";
import { initialize, transaction } from "./db.mjs";
export const random = () => randomBytes(32).toString("hex");
export const digest = (x) => createHash("sha256").update(x).digest("hex");
export class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}
export function check(value, status = 400, message = "Invalid request.") {
  if (!value) throw new HttpError(status, message);
}
export function handler(endpoint) {
  return async (req, res) => {
    res.setHeader("Cache-Control", "private, no-store");
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
    try {
      const result = await endpoint(req, res);
      res.statusCode = 200;
      res.end(JSON.stringify(result));
    } catch (e) {
      const known = e instanceof HttpError;
      res.statusCode = known ? e.status : 503;
      if (res.statusCode === 429) res.setHeader("Retry-After", "60");
      res.end(
        JSON.stringify({
          error: known
            ? e.message
            : "The hosted workspace is unavailable. You can still open traces locally.",
        }),
      );
    }
  };
}
export async function rawBody(req, max) {
  check(
    /^application\/json(?:\s*;|$)/i.test(req.headers["content-type"] ?? ""),
    415,
    "Use application/json.",
  );
  check(!req.headers["content-encoding"], 415);
  check(!(Number(req.headers["content-length"]) > max), 413, "Body too large.");
  const chunks = [];
  let length = 0;
  for await (const chunk of req) {
    length += chunk.length;
    check(length <= max, 413, "Body too large.");
    chunks.push(chunk);
  }
  try {
    return new TextDecoder("utf-8", { fatal: true }).decode(
      Buffer.concat(chunks),
    );
  } catch {
    throw new HttpError(400, "Invalid encoding.");
  }
}
export async function limit(req, kind, cap, scope) {
  await initialize();
  const bucket = digest(
    kind +
      ":" +
      (scope ||
        req.headers["x-vercel-forwarded-for"] ||
        req.socket?.remoteAddress ||
        "unknown"),
  );
  const hits = await transaction(async (c) => {
    const r = await c.query(
      `INSERT INTO verdikt_live.limits AS l VALUES($1,now()+interval '1 minute',1)
  ON CONFLICT(bucket) DO UPDATE SET hits=CASE WHEN l.expires<=now() THEN 1 ELSE l.hits+1 END,
   expires=CASE WHEN l.expires<=now() THEN now()+interval '1 minute' ELSE l.expires END RETURNING hits`,
      [bucket],
    );
    if (r.rows[0].hits === 1) {
      await c.query("DELETE FROM verdikt_live.limits WHERE expires<now()");
      await c.query("DELETE FROM verdikt_live.sessions WHERE expires<now()");
      await c.query(
        "DELETE FROM verdikt_live.runs WHERE received < now()-interval '14 days'",
      );
    }
    return r.rows[0].hits;
  });
  check(hits <= cap, 429, "Too many requests. Try again in a minute.");
}
