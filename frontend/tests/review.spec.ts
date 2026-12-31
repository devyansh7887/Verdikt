import { test, expect, type Page } from "@playwright/test";
import { audit } from "./accessibility";
const url = "http://127.0.0.1:5174/#review";
test.skip(
  process.env.REVIEW_E2E !== "1" ||
    process.env.REVIEW_URL !== "http://127.0.0.1:5174",
  "Requires isolated synthetic schema",
);
test("blind assignments remain separate through closure", async ({
  page,
  browser,
}) => {
  const leaks: string[] = [];
  async function enter(p: Page, code: string) {
    p.on("request", (r) => {
      if (r.url().includes("/api/") && !r.url().includes("/api/reviews"))
        leaks.push(r.url());
    });
    await p.goto(url);
    await p.getByLabel("Reviewer code").fill(code);
    await p.getByText("Open assignment").click();
    await expect(p.locator(".decisions button")).toHaveCount(4);
    await audit(p);
  }
  await enter(page, process.env.REVIEW_CODE_ONE!);
  const click = (name: string) =>
    page.getByRole("button", { name, exact: true }).click();
  await click("Pass");
  await click("Cite status");
  await page.getByLabel("Step reason").fill("Synthetic interaction test");
  await click("Save draft");
  await expect(page.getByText("Draft saved")).toBeVisible();
  await page.reload();
  await expect(page.locator(".decisions button").first()).toContainText("Pass");
  await page.screenshot({ path: "../.local/blind-review.png", fullPage: true });
  for (let i = 1; i < 4; i++) {
    await page.locator(".decisions button").nth(i).click();
    await click("Insufficient data");
    await page.getByLabel("Step reason").fill("Synthetic abstention test");
  }
  await click("Lock & reveal");
  await page
    .locator("select:has(option[value=unresolved])")
    .selectOption("unresolved");
  await page.getByLabel("Run rationale").fill("Synthetic workflow test only");
  await audit(page);
  await click("Submit review");
  await expect(page.getByText("Results are sealed")).toBeVisible();
  const second = await browser.newPage({
    viewport: { width: 390, height: 844 },
  });
  await enter(second, process.env.REVIEW_CODE_TWO!);
  expect(
    await second.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await second.screenshot({
    path: "../.local/blind-mobile.png",
    fullPage: true,
  });
  await second.getByText("Skip", { exact: true }).click();
  await second.getByLabel("Reason for skipping").fill("Synthetic skip test");
  await second.getByText("Confirm permanent skip").click();
  await expect(second.getByText("Closed round comparison")).toBeVisible();
  await click("Check round");
  await expect(page.getByText("Prediction", { exact: true })).toBeVisible();
  expect(leaks).toEqual([]);
  await second.close();
});

test("isolated import links a successful tool's mismatch to its revision", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("http://127.0.0.1:5174/#runs");
  await page.getByRole("button", { name: "Import trace" }).click();
  await page
    .locator("input[type=file]")
    .setInputFiles("../sdk_examples/silent-scale.json");
  await page.getByText("Include synthetic content").click();
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await page.getByRole("link", { name: "Open run" }).click();
  const finding = page.getByRole("region", { name: "Tool contract checks" });
  await expect(finding).toContainText("rounding half up");
  await finding.getByRole("link", { name: /Inspect scale/ }).click();
  await expect(page).toHaveURL(/0000000000000002\?revision=1$/);
  await expect(
    page.getByRole("heading", { name: "scale", level: 2, exact: true }),
  ).toBeVisible();
  await expect(page.getByText("Execution OK")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await audit(page);
});
