import assert from "node:assert/strict";
import { randomBytes } from "node:crypto";
import test from "node:test";
import { createVault } from "../api/vault.mjs";

const key = () => randomBytes(32).toString("hex");
const alice = key();
const bob = key();
const host = "vault.example.org";
function sample() {
  return {
    iv: randomBytes(12).toString("base64"),
    data: randomBytes(64).toString("base64"),
  };
}
function fixture() {
  const files = new Map();
  const handler = createVault({
    get(path, options) {
      assert.deepEqual(options, { access: "private", useCache: false });
      if (!files.has(path)) return null;
      const json = files.get(path);
      return {
        statusCode: 200,
        blob: { size: Buffer.byteLength(json) },
        stream: new Response(json).body,
      };
    },
    put(path, json, options) {
      assert.equal(options.access, "private");
      assert.equal(options.addRandomSuffix, false);
      assert.equal(options.allowOverwrite, true);
      assert.equal(options.ttlDays, 14);
      files.set(path, json);
    },
    del(path) {
      files.delete(path);
    },
  });
  async function send(
    method,
    token = alice,
    body,
    headers = {},
    path = "/api/vault",
  ) {
    const request = {
      url: path,
      method,
      headers: {
        authorization: "Bearer " + token,
        "content-type": "application/json",
        origin: "https://" + host,
        "sec-fetch-site": "same-origin",
        host,
        ...headers,
      },
      get body() {
        if (body instanceof Error) throw body;
        return body;
      },
    };
    const response = {
      headers: {},
      setHeader(k, v) {
        this.headers[k] = v;
      },
      end(text) {
        this.body = JSON.parse(text);
        assert.equal(text.includes(alice) || text.includes(bob), false);
      },
    };
    await handler(request, response);
    assert.equal(response.headers["Cache-Control"], "private, no-store");
    assert.equal(response.headers["Access-Control-Allow-Origin"], undefined);
    return response;
  }
  return { send, files };
}

test("private snapshots round-trip and a new save replaces the previous one", async () => {
  const { send, files } = fixture();
  assert.equal((await send("GET")).statusCode, 404);
  for (const value of [sample(), sample()]) {
    assert.equal((await send("PUT", alice, value)).statusCode, 200);
    assert.deepEqual((await send("GET")).body, value);
    assert.equal(files.size, 1);
    const [[path, payload]] = files;
    assert.match(path, /^verdikt\/v1\/[a-f0-9]{64}\.json$/);
    assert.equal(path.includes(alice), false);
    assert.deepEqual(JSON.parse(payload), value);
  }
  assert.equal((await send("DELETE")).statusCode, 200);
  assert.equal((await send("GET")).statusCode, 404);
});

test("one capability cannot read, overwrite or delete another snapshot", async () => {
  const { send, files } = fixture();
  const record = sample();
  await send("PUT", alice, record);
  assert.equal((await send("GET", bob)).statusCode, 404);
  await send("PUT", bob, sample());
  assert.equal(files.size, 2);
  await send("DELETE", bob);
  assert.deepEqual((await send("GET", alice)).body, record);
  assert.equal(
    (await send("GET", bob, undefined, {}, "/api/vault?path=other")).statusCode,
    400,
  );
});

test("missing bearer, malformed capabilities, cross-origin and unsupported methods fail", async () => {
  const { send, files } = fixture();
  for (const authorization of [
    "",
    "Bearer test",
    "Bearer " + alice.toUpperCase(),
    "Basic " + alice,
  ]) {
    assert.equal(
      (await send("GET", alice, null, { authorization })).statusCode,
      401,
    );
  }
  for (const headers of [
    { origin: "https://other.example.org" },
    { origin: "null" },
    { "sec-fetch-site": "cross-site" },
  ]) {
    assert.equal((await send("PUT", alice, sample(), headers)).statusCode, 403);
  }
  assert.equal((await send("POST")).statusCode, 405);
  assert.equal(files.size, 0);
});

test("reject raw spans, oversized and invalid envelopes without persisting anything", async () => {
  const { send, files } = fixture();
  for (const body of [
    { resourceSpans: [] },
    { ...sample(), secret: "private" },
    { ...sample(), iv: "short" },
    { ...sample(), data: "bad".repeat(14) + "!@" },
    { ...sample(), data: randomBytes(16).toString("base64") },
    { ...sample(), data: randomBytes(48 * 1024 + 1).toString("base64") },
    new SyntaxError("canary"),
  ]) {
    assert.equal((await send("PUT", alice, body)).statusCode, 400);
  }
  assert.equal(
    (await send("PUT", alice, sample(), { "content-length": "70000" }))
      .statusCode,
    413,
  );
  assert.equal(
    (await send("PUT", bob, sample(), { "content-type": "text/plain" }))
      .statusCode,
    415,
  );
  assert.equal(files.size, 0);
});

test("the write burst limit applies even if the IP changes", async () => {
  const { send } = fixture();
  for (let i = 0; i < 8; i++) {
    assert.equal((await send("PUT", alice, sample())).statusCode, 200);
  }
  const limited = await send("PUT", alice, sample(), {
    "x-vercel-forwarded-for": "192.0.2.5",
  });
  assert.equal(limited.statusCode, 429);
  assert.equal(limited.headers["Retry-After"], "60");
  assert.equal((await send("GET", alice)).statusCode, 200);
});

test("corrupt storage yields only a generic failure", async () => {
  const { send, files } = fixture();
  await send("PUT", alice, sample());
  const [path] = files.keys();
  for (const invalid of ["canary", '{"private":"canary"}', "a".repeat(70000)]) {
    files.set(path, invalid);
    const result = await send("GET");
    assert.equal(result.statusCode, 503);
    assert.deepEqual(result.body, { error: "Vault unavailable" });
  }
});
