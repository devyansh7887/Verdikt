// Single encrypted snapshot per bearer capability. No route or body supplies a path.
import { createHash } from "node:crypto";
import { get, put, del } from "@vercel/blob";

const maximum = 48 * 1024;
const envelopeLimit = (maximum * 4) / 3 + 256;
const digest = (text) => createHash("sha256").update(text).digest("hex");

function envelope(body) {
  if (!body || typeof body !== "object" || Object.keys(body).length !== 2)
    return null;
  const { iv, data } = body;
  if (
    typeof iv !== "string" ||
    typeof data !== "string" ||
    iv.length !== 16 ||
    data.length > (maximum * 4) / 3
  )
    return null;
  const nonce = Buffer.from(iv, "base64");
  const sealed = Buffer.from(data, "base64");
  if (
    nonce.length !== 12 ||
    sealed.length <= 16 ||
    nonce.toString("base64") !== iv ||
    sealed.toString("base64") !== data
  )
    return null;
  return { iv, data };
}

// A bounded per-instance burst brake. Persistent quotas require a platform rule.
function windowLimiter() {
  let reset = 0;
  const counters = new Map();
  function under(key, maximum) {
    const count = (counters.get(key) || 0) + 1;
    counters.set(key, count);
    return count <= maximum;
  }
  return (headers, namespace, write) => {
    if (Date.now() >= reset) {
      counters.clear();
      reset = Date.now() + 60_000;
    }
    const ip = digest(headers["x-vercel-forwarded-for"] || "unknown");
    return (
      under("all", 240) &&
      under("ip:" + ip, 60) &&
      (!write ||
        (under("writes", 48) &&
          under("write:" + ip, 16) &&
          under("key:" + namespace, 8)))
    );
  };
}

export function createVault(storage) {
  const allow = windowLimiter();
  return async function vault(req, res) {
    res.setHeader("Cache-Control", "private, no-store");
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Cross-Origin-Resource-Policy", "same-origin");
    const reply = (status, value) => {
      res.statusCode = status;
      res.end(JSON.stringify(value));
    };
    const { method, headers } = req;
    if (!["GET", "PUT", "DELETE"].includes(method)) {
      res.setHeader("Allow", "GET, PUT, DELETE");
      return reply(405, { error: "Method not allowed" });
    }
    const site = headers["sec-fetch-site"];
    if (
      (site && site !== "same-origin") ||
      (headers.origin && headers.origin !== "https://" + headers.host)
    )
      return reply(403, { error: "Use the same origin" });
    if (req.url.includes("?")) return reply(400, { error: "Unexpected query" });
    const auth = /^Bearer ([a-f0-9]{64})$/.exec(headers.authorization || "");
    if (!auth) return reply(401, { error: "Missing or invalid access key" });
    const namespace = digest(auth[1]);
    if (!allow(headers, namespace, method !== "GET")) {
      res.setHeader("Retry-After", "60");
      return reply(429, { error: "Try again in one minute" });
    }
    const path = "verdikt/v1/" + namespace + ".json";
    let record;
    if (method === "PUT") {
      if (Number(headers["content-length"]) > envelopeLimit)
        return reply(413, { error: "Snapshot too large" });
      if (!/^application\/json(?:\s*;|$)/i.test(headers["content-type"] || ""))
        return reply(415, { error: "Expected application/json" });
      try {
        // Vercel exposes parsed JSON through a lazy getter that can throw.
        record = envelope(req.body);
      } catch {
        record = null;
      }
      if (!record) return reply(400, { error: "Invalid encrypted snapshot" });
    }

    try {
      if (method === "GET") {
        const blob = await storage.get(path, {
          access: "private",
          useCache: false,
        });
        if (!blob) return reply(404, { error: "No saved snapshot" });
        if (blob.statusCode !== 200 || blob.blob.size > envelopeLimit)
          throw new Error("Invalid store response");
        const result = envelope(await new Response(blob.stream).json());
        if (!result) throw new Error("Invalid snapshot");
        return reply(200, result);
      }
      if (method === "DELETE") {
        await storage.del(path);
      } else {
        await storage.put(path, JSON.stringify(record), {
          access: "private",
          allowOverwrite: true,
          addRandomSuffix: false,
          cacheControlMaxAge: 60,
          contentType: "application/json",
          ttlDays: 14,
        });
      }
      return reply(200, { ok: true });
    } catch {
      // Never return provider errors or log request headers.
      return reply(503, { error: "Vault unavailable" });
    }
  };
}

export default createVault({ get, put, del });
