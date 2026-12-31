// Acceptance: the real receiver and database must isolate accounts, enforce
// revocation and immutable IDs, and keep streamed runs out of guest storage.
// Only the generated SDK starter may be sent. No live calls without opt-in.
import { expect, test, type APIRequestContext } from "@playwright/test";
import { audit } from "./accessibility";
import { execFile } from "node:child_process";
import { randomBytes } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { promisify } from "node:util";

test.skip(
  process.env.WITH_PLATFORM !== "1",
  "Requires the built platform and PostgreSQL",
);
test.use({ trace: "off", screenshot: "off", video: "off" });

const secret = () => randomBytes(24).toString("hex");
const member = () => ({
  handle: "ci_" + randomBytes(10).toString("hex"),
  password: secret(),
});
const created: ReturnType<typeof member>[] = [];

function origin(baseURL: string | undefined) {
  const url = new URL(baseURL!);
  if (
    process.env.VERDIKT_LIVE === "1"
      ? url.origin !== "https://verdikkt.vercel.app"
      : url.protocol !== "http:" || url.hostname !== "127.0.0.1"
  )
    throw Error("Unexpected test receiver");
  return url.origin;
}

function account(
  api: APIRequestContext,
  host: string,
  op: string,
  fields = {},
) {
  return api.post(host + "/api/account", {
    headers: { Origin: host, "X-Verdikt": "1" },
    data: { op, ...fields },
    maxRedirects: 0,
  });
}

// Use fresh authentication so even a failed UI step cannot remove another user.
test.afterEach(async ({ request, baseURL, page }) => {
  // Keep even the failure-only Playwright page snapshot free of one-time codes.
  if (!page.isClosed()) await page.goto("about:blank").catch(() => {});
  const host = origin(baseURL);
  for (const user of created.splice(0)) {
    const login = await account(request, host, "login", user);
    const owned = login.ok() && (await login.json()).handle === user.handle;
    expect.soft(owned, "Authenticate synthetic account for cleanup").toBe(true);
    if (!owned) continue;
    const removal = await account(request, host, "remove", {
      password: user.password,
    });
    expect.soft(removal.status(), "Delete synthetic account").toBe(200);
  }
});

test("hosted accounts, SDK delivery, isolation, revocation and recovery", async ({
  page,
  request,
  playwright,
  baseURL,
}) => {
  test.setTimeout(150_000);
  const host = origin(baseURL);
  const endpoint = host + "/api/ingest";
  const starter =
    process.env.VERDIKT_STARTER_FILE ||
    "../.local/platform/sdk-run/verdikt-trace.json";
  const doc = JSON.parse(readFileSync(starter, "utf8"));
  const [root, , lookup] = doc.resourceSpans[0].scopeSpans[0].spans;
  expect(root.name).toBe("catalogue-agent");
  expect(lookup.name).toBe("lookup");
  const id: string = root.traceId;
  const a = member(),
    b = member();
  const button = (name: string) =>
    page.getByRole("button", { name, exact: true });
  const field = (name: string) => page.getByLabel(name, { exact: true });
  const credentials = async (password: string) => {
    await field("Username").fill(a.handle);
    await field("Password").fill(password);
  };
  const once = async (label: string) => {
    const input = field(label);
    await expect(input).toBeVisible({ timeout: 20_000 });
    const value = await input.inputValue();
    expect(value.length >= 64).toBe(true);
    await button("Saved").click();
    await expect(input).toHaveCount(0);
    return value;
  };
  const makeKey = async (label: string) => {
    await field("Key label").fill(label);
    await button("Create key").click();
    return once("Save stream key");
  };
  const ingest = (key: string, data: unknown) =>
    fetch(endpoint, {
      method: "POST",
      redirect: "error",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + key,
      },
      body: JSON.stringify(data),
      signal: AbortSignal.timeout(20_000),
    });
  const own = (op: string, fields = {}) =>
    account(page.request, host, op, fields);
  const other = (op: string, fields = {}) => account(request, host, op, fields);
  const noGuestHistory = async () => {
    expect(
      await page.evaluate(() =>
        [localStorage, sessionStorage].every(
          (store) =>
            !store.getItem("verdikt.history.v1") &&
            !/catalogue-agent|LookupError|vdk_|[a-f0-9]{64}/.test(
              JSON.stringify(store),
            ),
        ),
      ),
    ).toBe(true);
  };

  page.on("dialog", (dialog) => dialog.accept());
  await page.goto("/");
  await page.getByRole("link", { name: "Live workspace", exact: true }).click();
  await page.setViewportSize({ width: 320, height: 760 });
  const checkFit = async () =>
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
  await button("Create account").click();
  await checkFit();
  await audit(page);
  await credentials(a.password);
  const registration = page.waitForResponse(
    (r) =>
      r.url() === host + "/api/account" &&
      r.request().postDataJSON()?.op === "register",
  );
  await button("Register").click();
  expect((await registration).status()).toBe(200);
  created.push(a);
  const recovery = await once("Save recovery code");
  const key = await makeKey("starter");
  await checkFit();
  await audit(page);
  await noGuestHistory();

  // A partial delivery must not consume the trace ID or block the SDK retry.
  const partial = structuredClone(doc);
  partial.resourceSpans[0].scopeSpans[0].spans.pop();
  expect((await ingest(key, partial)).status).toBe(400);
  const open = button("Open catalogue-agent");
  await expect(open).toHaveCount(0);
  const { stdout } = await promisify(execFile)(
    resolve("../.venv/bin/python"),
    ["-m", "verdikt", "upload", starter],
    {
      timeout: 25_000,
      env: {
        ...process.env,
        PYTHONPATH: resolve("../sdk/src"),
        VERDIKT_ENDPOINT: endpoint,
        VERDIKT_STREAM_KEY: key,
      },
    },
  );
  expect(stdout.trim() === "Receiver accepted the trace metadata.").toBe(true);
  // No manual reload or refresh. This observes actual feed polling.
  await expect(open).toBeVisible({ timeout: 35_000 });
  await open.click();
  await expect(
    page.getByRole("heading", { name: "Suspected step · lookup" }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(page.getByLabel("Selected step")).toContainText("LookupError");
  await noGuestHistory();
  await button("Back to feed").click();

  const duplicate = await ingest(key, doc);
  expect(duplicate.status).toBe(200);
  expect((await duplicate.json()).duplicate).toBe(true);
  const changed = structuredClone(doc);
  changed.resourceSpans[0].scopeSpans[0].spans[2].status.code = 1;
  expect((await ingest(key, changed)).status).toBe(409);
  const state = await (await own("state")).json();
  expect(state.runs).toHaveLength(1);
  expect(state.runs[0].candidate).toBe(lookup.spanId);
  expect(JSON.stringify(state).includes(key)).toBe(false);

  expect((await other("register", b)).status()).toBe(200);
  created.push(b);
  const empty = await (await other("state")).json();
  expect(empty.handle).toBe(b.handle);
  expect(empty.keys).toHaveLength(0);
  expect(empty.runs).toHaveLength(0);
  for (const op of ["report", "forget"])
    expect((await other(op, { id })).status()).toBe(404);
  expect((await other("revoke", { id: state.keys[0].id })).status()).toBe(404);
  const otherKey = (await (await other("create", { title: "other" })).json())
    .key;
  expect((await ingest(otherKey, changed)).status).toBe(200);
  const otherReport = await other("report", { id });
  expect(otherReport.status()).toBe(200);
  expect((await otherReport.json()).candidate).toBe(
    doc.resourceSpans[0].scopeSpans[0].spans[1].spanId,
  );
  expect((await other("forget", { id, handle: a.handle })).status()).toBe(403);
  expect((await (await own("report", { id })).json()).candidate).toBe(
    lookup.spanId,
  );

  await button("Delete run").click();
  await expect(open).toHaveCount(0);
  expect((await own("report", { id })).status()).toBe(404);
  expect((await other("report", { id })).status()).toBe(200);
  await button("Revoke").click();
  await expect(button("Revoke")).toHaveCount(0);
  expect((await ingest(key, doc)).status).toBe(401);
  const beforeReset = await makeKey("before reset");
  // Automatic delivery on both normal and exceptional returns, no manual retries.
  const auto = await promisify(execFile)(
    resolve("../.venv/bin/python"),
    [
      "-c",
      `
import tempfile
from verdikt import trace_agent, trace_tool
with tempfile.TemporaryDirectory() as folder:
    @trace_tool(name="station")
    def station(key):
        return {"ok": 7}[key]
    @trace_agent(project="weather", output=folder+"/trace-{trace_id}.json", upload=True)
    def weather(key):
        return station(key)
    assert weather("ok")==7
    try:
        weather("private-input-marker")
    except KeyError:
        pass
    else:
        raise AssertionError
`,
    ],
    {
      timeout: 38000,
      env: {
        ...process.env,
        PYTHONPATH: resolve("../sdk/src"),
        VERDIKT_STREAM_KEY: beforeReset,
        VERDIKT_ENDPOINT: endpoint,
      },
    },
  );
  expect(auto.stderr.includes("Warning")).toBe(false);
  const streamed = (await (await own("state")).json()).runs;
  expect(streamed).toHaveLength(2);
  expect(
    streamed.map((run: { outcome: string }) => run.outcome).sort(),
  ).toEqual(["fail", "unknown"]);
  for (const run of streamed) {
    const report = await (await own("report", { id: run.id })).json();
    expect(JSON.stringify(report).includes("private-input-marker")).toBe(false);
    if (run.outcome === "fail")
      expect(
        report.steps.find(
          (step: { id: string }) => step.id === report.candidate,
        )?.name,
      ).toBe("station");
  }
  const forbidden = await page.request.post(host + "/api/account", {
    headers: { Origin: "https://other.invalid", "X-Verdikt": "1" },
    data: { op: "state" },
  });
  expect(forbidden.status()).toBe(403);
  expect((await page.request.post(endpoint, { data: doc })).status()).toBe(401);

  await button("Sign out").click();
  await expect(button("Sign in")).toBeVisible();
  expect((await (await own("state")).json()).handle).toBeNull();
  await credentials(a.password);
  await button("Sign in").click();
  await expect(button("Sign out")).toBeVisible({ timeout: 15_000 });
  await button("Sign out").click();

  const prior = await playwright.request.newContext();
  try {
    expect((await account(prior, host, "login", a)).status()).toBe(200);
    await button("Recover account").click();
    const old = { ...a };
    const replacement = secret();
    await credentials(replacement);
    await field("Recovery code").fill(recovery);
    const resetResponse = page.waitForResponse(
      (r) =>
        r.url() === host + "/api/account" &&
        r.request().postDataJSON()?.op === "recover",
    );
    await button("Reset password").click();
    expect((await resetResponse).status()).toBe(200);
    a.password = replacement;
    const rotated = await once("Save recovery code");
    expect(rotated !== recovery).toBe(true);
    expect(
      (await (await account(prior, host, "state")).json()).handle,
    ).toBeNull();
    expect((await account(prior, host, "login", old)).status()).toBe(401);
    expect(
      (await account(prior, host, "recover", { ...old, recovery })).status(),
    ).toBe(401);
    expect((await ingest(beforeReset, doc)).status).toBe(401);
    const reset = await (await own("state")).json();
    expect(reset.handle).toBe(a.handle);
    expect(reset.keys).toHaveLength(0);
    await noGuestHistory();
    // A sign-in in another tab replaces the shared cookie. Discard old fields.
    await field("Key label").fill("previous-device");
    await page.locator("summary").filter({ hasText: "Delete account" }).click();
    await field("Confirm password").fill("synthetic-password");
    expect((await own("login", b)).status()).toBe(200);
    await button("Refresh").click();
    await expect(page.getByText("@" + b.handle, { exact: true })).toBeVisible();
    await expect(field("Key label")).toHaveValue("");
    await expect(page.locator('input[name="password"]')).toHaveValue("");
  } finally {
    await prior.dispose();
  }
});
