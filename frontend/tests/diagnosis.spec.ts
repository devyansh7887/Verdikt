import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";

test.skip(!process.env.WITH_DEMO, "Requires the static replay");
const replay = "http://127.0.0.1:5175/";
const trace = "00000000000000000000000000000001";
const root = replay + "#run/" + trace + "/0000000000000001?revision=1";

for (const width of [1440, 320]) {
  test(
    "Jump to suspect from another span with pinned evidence at " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: 870 });
      await page.goto(root);
      await expect(
        page.getByRole("heading", { name: "agent", exact: true }),
      ).toBeVisible();
      await expect(page.locator("h1 .badge")).toContainText("Run failed");
      const pin = page.getByRole("group", { name: "Pinned evidence" });
      await expect(pin.locator("mark")).toHaveText(["Edit only a.py", "b.py"]);
      if (width === 320)
        await page.getByRole("button", { name: "Steps", exact: true }).click();
      await expect(
        page
          .locator(".tree a")
          .filter({ hasText: "read" })
          .filter({ hasText: "Recovered" }),
      ).toHaveCount(1);
      await expect(
        page.locator(".tree a").filter({ hasText: "edit" }),
      ).toContainText("Suspected");
      await page.getByRole("button", { name: "Jump to suspect" }).click();
      await expect(page).toHaveURL(/\/0000000000000003\?revision=1$/);
      await expect(
        page.getByRole("region", { name: "Selected step" }),
      ).toBeFocused();
      await expect(
        page.getByRole("heading", { name: "edit", exact: true }),
      ).toBeVisible();
      await expect(page.locator("mark")).toHaveText(["Edit only a.py", "b.py"]);
      await pin.getByRole("link", { name: /agent \/ task/ }).click();
      await expect(page).toHaveURL(root);
      await page.keyboard.press("f");
      await expect(page).toHaveURL(/\/0000000000000003\?revision=1$/);
      await expect(
        page.getByRole("region", { name: "Selected step" }),
      ).toBeFocused();
    },
  );
}
test("Copy summary excludes task and tool data", async ({ page, context }) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"], {
    origin: new URL(replay).origin,
  });
  await page.goto(root);
  await page.getByRole("button", { name: "Copy summary" }).click();
  await expect(page.getByText("Copied", { exact: true })).toBeVisible();
  const summary = await page.evaluate(() => navigator.clipboard.readText());
  expect(summary).toContain("Tool misuse");
  expect(summary).toContain("0003 → 0004");
  expect(summary).toContain("Causality is unconfirmed");
  expect(summary).not.toMatch(/a\.py|b\.py|Edit only|0000000000000003/);
});
test("Denied clipboard offers manual copy and preserves uncertainty", async ({
  page,
}) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "clipboard", { value: undefined }),
  );
  await page.goto(replay + "#run/00000000000000000000000000000004");
  await expect(
    page.getByRole("heading", { name: "Ambiguous", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Jump to suspect" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Copy summary" }).click();
  const field = page.getByRole("textbox", { name: "Diagnostic summary" });
  await expect(field).toBeFocused();
  await expect(field).toHaveValue(/No unique first step/);
  await audit(page);
  await page.keyboard.press("Escape");
  await expect(field).not.toBeVisible();
});
test("Timing trials hide extra controls and ignore jump shortcut", async ({
  page,
}) => {
  const url = replay + "?trial=" + trace;
  await page.goto(url);
  await expect(
    page.getByRole("heading", { name: /Investigation/ }),
  ).toBeVisible();
  await expect(page.locator(".diagnosis-bar,.pinned-evidence")).toHaveCount(0);
  await page.keyboard.press("f");
  await expect(page).toHaveURL(url);
});
