import { randomUUID, scrypt, timingSafeEqual } from "node:crypto";
import { transaction, configuration } from "../lib/db.mjs";
import {
  handler,
  check,
  digest,
  random,
  rawBody,
  limit,
} from "../lib/http.mjs";
const cookie = "__Host-verdikt";
const policy = "; Path=/; HttpOnly; Secure; SameSite=Strict";
const denied = "Check your username and credentials.";
const expired = "Sign in to open your hosted workspace.";
const verifier = (password, salt) =>
  new Promise((resolve, reject) => {
    scrypt(
      password,
      salt,
      64,
      { N: 32768, r: 8, p: 3, maxmem: 64 * 1024 * 1024 },
      (err, value) => (err ? reject(err) : resolve(value.toString("hex"))),
    );
  });
const equal = (a, b) =>
  timingSafeEqual(Buffer.from(a, "hex"), Buffer.from(b, "hex"));
function credentials(body) {
  check(
    typeof body.handle === "string" &&
      /^[A-Za-z][A-Za-z0-9_-]{2,31}$/.test(body.handle),
    400,
    "Use 3–32 letters, numbers, underscores or hyphens, starting with a letter.",
  );
  check(
    typeof body.password === "string" &&
      body.password.length >= 15 &&
      body.password.length <= 128,
    400,
    "Use a password of 15–128 characters.",
  );
  return body.handle.toLowerCase();
}
async function authenticate(req, res, body) {
  const handle = credentials(body);
  await limit(req, "auth", 24);
  await limit(req, "handle", 12, handle);
  const member = await transaction(
    async (c) =>
      (
        await c.query("SELECT * FROM verdikt_live.members WHERE handle=$1", [
          handle,
        ])
      ).rows[0],
  );
  const salt = body.op === "login" && member ? member.salt : random();
  const hash = await verifier(body.password, salt);
  const session = random(),
    recovery = random();
  const result = await transaction(async (c) => {
    let owner = member?.id;
    if (body.op === "register") {
      owner = randomUUID();
      const created = await c.query(
        `INSERT INTO verdikt_live.members (id,handle,salt,verifier,recovery)
    VALUES ($1,$2,$3,$4,$5) ON CONFLICT(handle) DO NOTHING`,
        [owner, handle, salt, hash, digest(recovery)],
      );
      check(created.rowCount, 409, "That username is unavailable.");
    } else if (body.op === "recover") {
      check(
        member &&
          typeof body.recovery === "string" &&
          /^[a-f0-9]{64}$/.test(body.recovery),
        401,
        denied,
      );
      const update = await c.query(
        "UPDATE verdikt_live.members SET salt=$2,verifier=$3,recovery=$4 WHERE id=$1 AND recovery=$5",
        [owner, salt, hash, digest(recovery), digest(body.recovery)],
      );
      check(update.rowCount, 401, denied);
      await c.query("DELETE FROM verdikt_live.sessions WHERE owner=$1", [
        owner,
      ]);
      await c.query("DELETE FROM verdikt_live.keys WHERE owner=$1", [owner]);
    } else {
      check(member && equal(hash, member.verifier), 401, denied);
      check(
        (
          await c.query(
            "SELECT id FROM verdikt_live.members WHERE id=$1 AND verifier=$2 FOR UPDATE",
            [owner, hash],
          )
        ).rowCount,
        401,
        denied,
      );
    }
    await c.query(
      "DELETE FROM verdikt_live.sessions WHERE digest IN (SELECT digest FROM verdikt_live.sessions WHERE owner=$1 ORDER BY expires DESC OFFSET 4)",
      [owner],
    );
    await c.query(
      "INSERT INTO verdikt_live.sessions VALUES($1,$2,now()+interval '7 days')",
      [digest(session), owner],
    );
    return { handle, recovery: body.op === "login" ? undefined : recovery };
  });
  res.setHeader(
    "Set-Cookie",
    cookie + "=" + session + policy + "; Max-Age=604800",
  );
  return result;
}

export default handler(async (req, res) => {
  check(req.method === "POST", 405);
  const headers = req.headers;
  const expected =
    (process.env.VERDIKT_TEST_DB && !process.env.VERCEL
      ? "http://"
      : "https://") + headers.host;
  check(
    headers.origin === expected &&
      headers["x-verdikt"] === "1" &&
      (!headers["sec-fetch-site"] ||
        headers["sec-fetch-site"] === "same-origin"),
    403,
    "Use the workspace on the same site.",
  );
  const raw = await rawBody(req, 4096);
  let body;
  try {
    body = JSON.parse(raw);
  } catch {
    check(false);
  }
  check(body && typeof body.op === "string");
  if (["register", "login", "recover"].includes(body.op))
    return authenticate(req, res, body);
  const token = headers.cookie
    ?.split(/;\s*/)
    .find((v) => v.startsWith(cookie + "="))
    ?.slice(cookie.length + 1);
  if (!token && body.op === "state")
    return { handle: null, available: Boolean(configuration()) };
  check(token && /^[a-f0-9]{64}$/.test(token), 401, expired);
  await limit(req, "session", 150);
  return transaction(async (c) => {
    const session = digest(token);
    const member = (
      await c.query(
        `SELECT m.* FROM verdikt_live.members m JOIN verdikt_live.sessions s ON m.id=s.owner
    WHERE s.digest=$1 AND s.expires>now() FOR UPDATE OF m`,
        [session],
      )
    ).rows[0];
    const active =
      member &&
      (
        await c.query(
          "SELECT 1 FROM verdikt_live.sessions WHERE digest=$1 AND owner=$2 AND expires>clock_timestamp()",
          [session, member.id],
        )
      ).rowCount;
    if (!active && body.op === "state") return { handle: null };
    check(active, 401, expired);
    if (body.handle !== undefined)
      check(
        body.handle === member.handle,
        403,
        "Your account changed. Reload the workspace.",
      );
    const owner = member.id;
    switch (body.op) {
      case "state": {
        const keys = (
          await c.query(
            "SELECT id,title,created,used FROM verdikt_live.keys WHERE owner=$1 ORDER BY created DESC",
            [owner],
          )
        ).rows;
        const runs = (
          await c.query(
            `SELECT trace AS id,received,report->>'name' AS name,report->>'outcome' AS outcome,
     report->>'candidate' AS candidate FROM verdikt_live.runs WHERE owner=$1 AND received>=now()-interval '14 days' ORDER BY received DESC LIMIT 50`,
            [owner],
          )
        ).rows;
        return { handle: member.handle, keys, runs };
      }
      case "create": {
        check(
          typeof body.title === "string" &&
            /^[\w][\w .-]{0,39}$/.test(body.title),
          400,
          "Choose a short label like laptop.",
        );
        const key = "vdk_" + random();
        check(
          (
            await c.query(
              "INSERT INTO verdikt_live.keys(digest,owner,id,title) SELECT $1,$2,$3,$4 WHERE (SELECT count(*) FROM verdikt_live.keys WHERE owner=$2::uuid)<5",
              [digest(key), owner, randomUUID(), body.title],
            )
          ).rowCount,
          409,
          "Revoke an existing key before adding another.",
        );
        return { key };
      }
      case "revoke":
        check(typeof body.id === "string" && /^[0-9a-f-]{36}$/.test(body.id));
        check(
          (
            await c.query(
              "DELETE FROM verdikt_live.keys WHERE owner=$1 AND id::text=$2",
              [owner, body.id],
            )
          ).rowCount,
          404,
          "Unknown key.",
        );
        return { ok: true };
      case "report":
      case "forget": {
        check(typeof body.id === "string" && /^[0-9a-f]{32}$/.test(body.id));
        const r = await c.query(
          body.op === "report"
            ? "SELECT report,received FROM verdikt_live.runs WHERE owner=$1 AND trace=$2 AND received>=now()-interval '14 days'"
            : "DELETE FROM verdikt_live.runs WHERE owner=$1 AND trace=$2",
          [owner, body.id],
        );
        check(r.rowCount, 404, "Run unavailable.");
        return body.op === "report"
          ? { ...r.rows[0].report, opened: r.rows[0].received.getTime() }
          : { ok: true };
      }
      case "remove":
        check(
          typeof body.password === "string" &&
            equal(await verifier(body.password, member.salt), member.verifier),
          401,
          denied,
        );
        await c.query("DELETE FROM verdikt_live.members WHERE id=$1", [owner]);
        break;
      case "logout":
        await c.query("DELETE FROM verdikt_live.sessions WHERE digest=$1", [
          session,
        ]);
        break;
      default:
        check(false);
    }
    res.setHeader("Set-Cookie", cookie + "=" + policy + "; Max-Age=0");
    return { ok: true };
  });
});
