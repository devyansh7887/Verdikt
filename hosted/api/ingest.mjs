import { transaction } from "../lib/db.mjs";
import { handler, check, digest, limit, rawBody } from "../lib/http.mjs";
import { analyze } from "../engine/analyze.js";

export default handler(async (req) => {
  check(req.method === "POST", 405);
  const key = /^Bearer (vdk_[a-f0-9]{64})$/.exec(
    req.headers.authorization ?? "",
  )?.[1];
  check(key, 401, "Ingestion key required.");
  await limit(req, "stream", 120);
  const raw = await rawBody(req, 256 * 1024);
  return transaction(async (c) => {
    const auth = digest(key);
    const { rows } = await c.query(
      "SELECT owner FROM verdikt_live.keys WHERE digest=$1",
      [auth],
    );
    const owner = rows[0]?.owner;
    check(owner, 401, "Invalid or revoked ingestion key.");
    await c.query(
      "SELECT id FROM verdikt_live.members WHERE id=$1 FOR UPDATE",
      [owner],
    );
    check(
      (
        await c.query(
          "UPDATE verdikt_live.keys SET used=now() WHERE digest=$1 AND owner=$2",
          [auth, owner],
        )
      ).rowCount,
      401,
      "Invalid or revoked ingestion key.",
    );
    let reports;
    try {
      reports = analyze(raw, false);
    } catch {
      check(
        false,
        400,
        "Expected a complete OTLP JSON trace with 1–512 spans.",
      );
    }
    check(reports.length === 1, 400, "Send one complete trace per request.");
    const [run] = reports;
    // The local viewer can inspect fragments. Never reserve a hosted ID for one.
    const spans = JSON.parse(raw).resourceSpans.flatMap((r) =>
      (r.scopeSpans ?? []).flatMap((s) => s.spans ?? []),
    );
    const ids = new Set(run.steps.map((s) => s.id));
    check(
      spans.filter((s) => !s.parentSpanId).length === 1 &&
        spans.every(
          (s) => !s.parentSpanId || ids.has(s.parentSpanId.toLowerCase()),
        ) &&
        run.steps.every((s) => s.dependencies.every((id) => ids.has(id))),
      400,
      "Complete the trace before uploading. Check parent and dependency IDs.",
    );
    const report = JSON.stringify(run);
    check(
      Buffer.byteLength(report) <= 128 * 1024,
      413,
      "Report exceeds the storage limit.",
    );
    const written = await c.query(
      "INSERT INTO verdikt_live.runs(owner,trace,report) VALUES($1,$2,$3) ON CONFLICT DO NOTHING",
      [owner, run.id, report],
    );
    if (!written.rowCount) {
      const existing = await c.query(
        "SELECT 1 FROM verdikt_live.runs WHERE owner=$1 AND trace=$2 AND report=$3::jsonb",
        [owner, run.id, report],
      );
      check(existing.rowCount, 409, "Trace ID already has a different report.");
    }
    await c.query(
      "DELETE FROM verdikt_live.runs WHERE owner=$1 AND trace IN (SELECT trace FROM verdikt_live.runs WHERE owner=$1 ORDER BY received DESC OFFSET 50)",
      [owner],
    );
    return {
      accepted: run.steps.length,
      duplicate: !written.rowCount,
      trace: run.id,
    };
  });
});
