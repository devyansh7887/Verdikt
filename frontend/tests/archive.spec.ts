import { test, expect } from "@playwright/test";
test.skip(
  !process.env.WITH_ARCHIVE,
  "Requires the local pinned Groundwork checkout and imported archive",
);
for (const width of [1440, 390]) {
  test("recorded evidence at " + width, async ({ page }) => {
    const mobile = width === 390;
    await page.setViewportSize({ width, height: mobile ? 844 : 990 });
    await page.goto("/");
    await expect(page.getByText("Insufficient evidence")).toBeVisible({
      timeout: 30000,
    });
    await expect(
      page.getByRole("heading", { name: /Sphinx #8452/ }),
    ).toBeVisible();
    await expect(page.locator(".vector").last()).toContainText("17 / 18");
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../.local/" + (mobile ? "mobile" : "desktop") + ".png",
      fullPage: true,
    });
    if (mobile) await page.getByText("Steps", { exact: true }).click();
    await page.locator(".tree a").filter({ hasText: "checks.apply" }).click();
    await expect(page.getByText("applied", { exact: true })).toBeVisible();
    await page.getByText("View recorded fields").click();
    await expect(page.locator("details pre")).toContainText("local_outcome");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.getByText(/Paired run/).click();
    await expect(page.getByText(/Qwen2.5 Coder 1.5B/)).toBeVisible();
    await page.getByRole("navigation").getByText("Runs").click();
    await page.getByLabel("Model", { exact: true }).selectOption("7B");
    await page.getByRole("searchbox").fill("sympy-12096");
    await page.locator(".columns[href]").click();
    await expect(page.locator(".vector").last()).toContainText("44 / 44");
    await expect(page.getByText("Verified", { exact: true })).toBeVisible();
    await page.getByRole("navigation").getByText("Runs").click();
    await page.getByLabel("Model", { exact: true }).selectOption("1.5B");
    await page.getByRole("searchbox").fill("sphinx-8269");
    await page.locator(".columns[href]").click();
    await expect(
      page.getByText("Preflight failed", { exact: true }),
    ).toBeVisible();
    if (mobile) await page.getByText("Steps", { exact: true }).click();
    await page.locator(".tree a").filter({ hasText: "Recovered" }).click();
    await expect(page.locator(".inspection")).toContainText("Recovery");
  });
}
test("replaying the pinned archive keeps the solver count stable", async ({
  page,
}) => {
  await page.goto("/#runs");
  await page.getByLabel("Source", { exact: true }).selectOption("Historical");
  await expect(page.locator(".columns[href]")).toHaveCount(50);
  await page.getByRole("button", { name: "Import trace" }).click();
  await page.getByRole("button", { name: "Groundwork" }).click();
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(page.getByRole("dialog").getByRole("status")).toHaveText(
    "50 runs · 502 solver spans · 49 runtime events",
  );
  await page.keyboard.press("Escape");
  await expect(page.locator(".columns[href]")).toHaveCount(50);
});
