import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { audit } from "./accessibility";
import { github } from "../platform/history";

const live = process.env.VERDIKT_LIVE === "1";
const starter =
  process.env.VERDIKT_STARTER_FILE ||
  "../.local/platform/sdk-run/verdikt-trace.json";
test.skip(!process.env.WITH_PLATFORM, "Requires built platform");

test("project URLs reject foreign origins, dotted paths and token shaped slugs", () => {
  for (const s of [
    "https://github.com.example/name/repo",
    "org/..",
    "https://token@github.com/name/repo",
    "org/ghp_abc",
    "a/b/c",
    "https://github.com/a/b?ref=secret",
  ])
    expect(github(s)).toBeUndefined();
  expect(github("org/example.git")).toBe("https://github.com/org/example");
});
for (const width of [1440, 390, 320])
  test(
    "local import, evidence, report, history and study at " + width,
    async ({ page }) => {
      const unexpected: string[] = [];
      page.on("request", (r) => {
        if (["xhr", "fetch"].includes(r.resourceType()))
          unexpected.push(r.url());
      });
      page.on("pageerror", (e) => unexpected.push(e.message));
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/");
      const fit = async () =>
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
        ).toBeLessThanOrEqual(width);
      await expect(
        page.getByRole("button", { name: /Open trace file/ }),
      ).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({
        path: "../.local/platform/dashboard-" + width + ".png",
        fullPage: true,
      });
      await fit();
      await audit(page);
      await page.getByRole("link", { name: "Set up an agent" }).click();
      const modal = page.getByRole("dialog");
      await expect(modal).toContainText(
        "git+https://github.com/devyansh7887/Verdikt.git@",
      );
      await expect(modal).not.toContainText("SDK_REF");
      expect(
        await modal.evaluate((m) => m.scrollWidth <= m.clientWidth),
      ).toBeTruthy();
      await audit(page);
      await page.keyboard.press("Escape");
      await page.getByRole("link", { name: "Paste JSON" }).click();
      await page
        .getByRole("textbox", { name: "OTLP JSON" })
        .fill('{"secret":"sensitive"}');
      await page.getByRole("button", { name: "Analyse trace" }).click();
      await expect(page.getByRole("alert")).toContainText("Cannot read");
      await expect(page.getByRole("alert")).not.toContainText("sensitive");
      await page.keyboard.press("Escape");
      await page.getByLabel("OTLP JSON file").setInputFiles(starter);
      await expect(
        page.getByRole("heading", { name: /Suspected step · lookup/ }),
      ).toBeVisible();
      await expect(page.getByLabel("Selected step")).toContainText(
        "LookupError",
      );
      await expect(page.getByLabel("Selected step")).toContainText(
        "sdk/starter.py:10",
      );
      await fit();
      await audit(page);
      await page.screenshot({
        path: "../.local/platform/investigation-" + width + ".png",
        fullPage: true,
      });
      await page.getByRole("link", { name: "All investigations" }).click();
      expect(
        await page.evaluate(() => localStorage.getItem("verdikt.history.v1")),
      ).toBeNull();
      await page.getByLabel(/Remember the last/).check();
      await page.getByLabel(/Check sanitised/).check();
      await page
        .getByLabel("OTLP JSON file")
        .setInputFiles("../sdk_examples/silent-scale.json");
      await expect(
        page.getByRole("heading", { name: /Suspected step · scale/ }),
      ).toBeVisible();
      await expect(page.getByLabel("Selected step")).toContainText("rounding");
      await expect(page.getByLabel("Selected step")).toContainText("numerator");
      const saved = page.waitForEvent("download");
      await page.getByRole("button", { name: "Download report" }).click();
      const raw = readFileSync(await (await saved).path(), "utf8");
      expect(raw).not.toMatch(/numerator|"input"|"output"/);
      expect(JSON.parse(raw).candidate).toBe("0000000000000002");
      await page.reload();
      await expect(page.getByLabel("Selected step")).not.toContainText(
        "numerator",
      );
      await expect(
        page.getByRole("heading", { name: /Suspected step · scale/ }),
      ).toBeVisible();
      await page.getByRole("link", { name: "All investigations" }).click();
      await expect(page.locator(".vd-records a")).toHaveCount(2);
      await fit();
      await page.getByRole("button", { name: "Study" }).click();
      await expect(modal).toContainText("432/576");
      await expect(modal).toContainText("302/485");
      await expect(modal).toContainText("29/60");
      await audit(page);
      await page.keyboard.press("Escape");
      await page.getByRole("link", { name: "Inspect example" }).click();
      await expect(page.locator("mark")).toContainText([
        "Edit only a.py",
        "b.py",
      ]);
      expect(unexpected).toEqual([]);
    },
  );
test("GitHub onboarding and commit links", async ({ page }) => {
  if (!live)
    await page.route("https://api.github.com/**", (r) =>
      r.fulfill({
        json: r.request().url().includes("/git/trees/")
          ? { tree: [{ type: "blob", path: "sdk/pyproject.toml" }] }
          : {
              full_name: "devyansh7887/Verdikt",
              private: false,
              language: "Python",
            },
      }),
    );
  await page.goto("/#github");
  await page
    .getByLabel("Public GitHub repository")
    .fill("https://github.com/devyansh7887/Verdikt");
  await page.getByRole("button", { name: "Connect repository" }).click();
  await expect(page.getByRole("dialog")).toContainText("sdk/pyproject.toml", {
    timeout: 16000,
  });
  await page.getByRole("link", { name: "Return to import" }).click();
  await page.getByLabel("OTLP JSON file").setInputFiles(starter);
  await expect(
    page.getByRole("link", { name: /sdk\/starter.py:10/ }),
  ).toHaveAttribute(
    "href",
    /^https:\/\/github.com\/devyansh7887\/Verdikt\/blob\/[0-9a-f]{40}\/sdk\/starter.py#L10$/,
  );
});
test("key isolation, encrypted backup and restore between sessions", async ({
  page,
}) => {
  const storage = new Map<string, string>();
  const requests: string[] = [];
  page.on("dialog", (d) => d.accept());
  if (!live)
    await page.route("**/api/vault", async (r) => {
      const req = r.request(),
        key = req.headers().authorization;
      if (req.method() === "PUT") storage.set(key, req.postData()!);
      else if (req.method() === "DELETE") storage.delete(key);
      else
        return r.fulfill(
          storage.has(key)
            ? { json: JSON.parse(storage.get(key)!) }
            : { status: 404, json: {} },
        );
      await r.fulfill({ json: { ok: true } });
    });
  page.on("request", (r) => {
    if (r.url().endsWith("/api/vault")) requests.push(r.postData() || "");
  });
  await page.goto("/");
  await page.getByLabel("OTLP JSON file").setInputFiles(starter);
  await page.getByRole("link", { name: "All investigations" }).click();
  await page.getByRole("link", { name: "Encrypted backup" }).click();
  await page.getByRole("button", { name: "Generate key" }).click();
  const key = await page.getByLabel("Workspace key").inputValue();
  await page.getByRole("button", { name: "Save backup" }).click();
  const status = page.getByRole("status");
  await expect(status).toContainText("backup saved", { timeout: 17000 });
  expect(requests.join("")).not.toMatch(/catalogue|LookupError|starter.py/);
  expect(requests.join("").includes(key)).toBeFalsy();
  await page.reload();
  await expect(page.getByLabel("Workspace key")).toHaveValue("");
  await page.getByRole("button", { name: "Generate key" }).click();
  await page.getByRole("button", { name: "Restore" }).click();
  await expect(status).toContainText("No backup", { timeout: 17000 });
  await page.getByLabel("Workspace key").fill(key);
  await page.getByRole("button", { name: "Restore" }).click();
  await expect(status).toContainText("Restored 1", { timeout: 17000 });
  await expect(page.locator(".vd-records a")).toHaveCount(1);
  await page.getByRole("button", { name: "Delete backup" }).click();
  await expect(status).toContainText("removed", { timeout: 17000 });
  await page.getByRole("button", { name: "Restore" }).click();
  await expect(status).toContainText("No backup", { timeout: 17000 });
});

test("personal runs and examples with the same trace ID remain separate", async ({
  page,
}) => {
  const doc = JSON.parse(readFileSync("../fixtures/wrong-target.json", "utf8"));
  const spans = doc.resourceSpans[0].scopeSpans[0].spans;
  for (const span of spans)
    for (const attr of span.attributes) {
      if (span.name === "edit" && attr.key === "gen_ai.tool.call.arguments")
        attr.value.stringValue = JSON.stringify({ path: "my-own-file.py" });
      if (attr.key === "verdikt.task_id")
        attr.value.stringValue = "personal-run";
    }
  await page.goto("/");
  await page.getByRole("link", { name: "Paste JSON" }).click();
  await page
    .getByRole("textbox", { name: "OTLP JSON" })
    .fill(JSON.stringify(doc));
  await page
    .getByRole("dialog")
    .getByLabel(/Check sanitised/)
    .check();
  await page.getByRole("button", { name: "Analyse trace" }).click();
  await expect(page.getByLabel("Selected step")).toContainText(
    "my-own-file.py",
  );
  await expect(page.locator(".vd-list")).toContainText("Recovered");
  await expect(
    page.getByRole("heading", { name: "personal-run" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "All investigations" }).click();
  await page.getByRole("link", { name: "Inspect example" }).click();
  await expect(page.locator("mark")).toContainText(["Edit only a.py", "b.py"]);
  await page.getByRole("link", { name: "All traces" }).click();
  await page.locator(".vd-records a").first().click();
  await expect(page.getByLabel("Selected step")).toContainText(
    "my-own-file.py",
  );
});
