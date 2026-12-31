// Platform tests exercise the real functions in a unique loopback database.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { randomUUID } from "node:crypto";
import pg from "pg";
import { close } from "../lib/db.mjs";
import account from "../api/account.mjs";
import ingest from "../api/ingest.mjs";
const url = new URL(
  process.env.DATABASE_URL.replace("postgresql+psycopg:", "postgresql:"),
);
if (process.env.VERCEL || !["localhost", "127.0.0.1"].includes(url.hostname))
  throw Error("Requires a local test database");
const admin = new pg.Client({ connectionString: url.href });
const name = "verdikt_test_" + randomUUID().replaceAll("-", "");
await admin.connect();
await admin.query("CREATE DATABASE " + name);
url.pathname = "/" + name;
process.env.VERDIKT_TEST_DB = url.href;
const server = createServer(async (req, res) => {
  const path = req.url.split("?")[0];
  if (path === "/api/account") return account(req, res);
  if (path === "/api/ingest") return ingest(req, res);
  const target = path === "/" ? "/index.html" : path;
  const ext = target.split(".").at(-1);
  const mime = {
    html: "text/html",
    js: "text/javascript",
    css: "text/css",
    woff2: "font/woff2",
    svg: "image/svg+xml",
    txt: "text/plain",
  }[ext];
  try {
    if (!mime || !/^\/(assets\/)?[\w.-]+$/.test(target)) throw Error();
    const data = await readFile(
      new URL("../../.local/platform/web" + target, import.meta.url),
    );
    res.setHeader("Content-Type", mime);
    res.end(data);
  } catch {
    res.writeHead(404);
    res.end();
  }
});
let stopping = false;
async function cleanup() {
  if (stopping) return;
  stopping = true;
  server.close();
  await close();
  await admin.query("DROP DATABASE " + name);
  await admin.end();
}
process.on("SIGTERM", cleanup);
process.on("SIGINT", cleanup);
server.listen(5186, "127.0.0.1");
