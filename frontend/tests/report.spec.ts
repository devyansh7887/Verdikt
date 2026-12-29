import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";
test.skip(process.env.WITH_REPORTS !== "1", "Requires collected local cohorts");
for (const width of [1440, 390]) {
  test("frozen report and paired evidence at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await page.getByRole("link", { name: "Reports" }).click();
    await expect(
      page.getByRole("heading", { name: "Pilot · All · 24 runs" }),
    ).toBeVisible();
    await expect(page.locator(".pair-list button")).toHaveCount(12);
    await expect(page.locator(".stage-block").first()).toBeVisible();
    await audit(page);
    await page.screenshot({
      path: "../.local/report-" + width + ".png",
      fullPage: true,
    });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.getByLabel("Manifest").selectOption("study");
    await page.getByRole("button", { name: "Compare", exact: true }).click();
    await expect(page.locator(".pair-list button")).toHaveCount(60);
    for (const name of ["JSON", "Markdown"]) {
      const download = page.waitForEvent("download");
      await page.getByRole("button", { name, exact: true }).click();
      expect((await download).suggestedFilename()).toMatch(
        /verdikt-.*\.(json|md)/,
      );
    }
    await page.getByRole("button", { name: "Scorecard" }).click();
    await expect(
      page.getByRole("table", { name: "Localisation methods" }),
    ).toBeVisible();
    await page
      .getByRole("combobox", { name: "Method", exact: true })
      .selectOption("hybrid");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await audit(page);
    await page.getByRole("button", { name: "Drift" }).click();
    await expect(
      page.getByText("Not enough history for drift analysis"),
    ).toBeVisible();
    await audit(page);
    await page.reload();
    await expect(page.locator(".pair-list button")).toHaveCount(60);
    await page.locator(".pair-list button").nth(1).click();
    await page.locator(".stage-block a").first().click();
    await expect(page).toHaveURL(/#run\/\w+\/\w+\?revision=\d+$/);
  });
}

test("extended development reports expose both drift windows per service", async ({
  page,
}) => {
  test.skip(process.env.WITH_EXTENDED !== "1", "Run make extended-study first");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#reports");
  await expect(
    page.getByRole("heading", { name: "Pilot · All · 24 runs" }),
  ).toBeVisible();
  await page.getByLabel("Manifest").selectOption("extended");
  await page.getByRole("button", { name: "Compare", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Extended · All · 660 runs" }),
  ).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: "Drift" }).click();
  await expect(
    page.getByRole("table", { name: "PSI contributions" }),
  ).toHaveCount(2);
  await expect(page.locator(".stratum")).toHaveCount(2);
  for (const group of await page.locator(".stratum").all()) {
    await expect(group).toContainText("330 runs");
    await expect(group).toContainText("Arrival 300");
    await expect(group).toContainText("Arrival 325");
  }
  await audit(page);
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
