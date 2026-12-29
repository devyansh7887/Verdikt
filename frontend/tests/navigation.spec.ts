import { test, expect } from "@playwright/test";

test("import a synthetic trace twice and inspect the first linked mistake", async ({
  page,
}) => {
  await page.goto("/#runs");
  for (let n = 0; n < 2; n++) {
    await page.getByRole("button", { name: "Import trace" }).click();
    await page
      .locator("input[type=file]")
      .setInputFiles("../fixtures/wrong-target.json");
    await page.getByText("Include synthetic content").click();
    await page.getByRole("button", { name: "Import", exact: true }).click();
    if (n)
      await expect(page.getByRole("dialog").getByRole("status")).toContainText(
        "5 duplicate",
      );
    await page.getByRole("link", { name: "Open run" }).click();
    await expect(
      page.getByRole("heading", { name: /Wrong target/ }),
    ).toBeVisible();
  }
  await expect(page.getByText("Candidate · Tool misuse")).toBeVisible({
    timeout: 25000,
  });
  await expect(page.getByText("Recovered", { exact: true })).toBeVisible();
  await expect(page.locator("mark")).toContainText(["Edit only a.py", "b.py"]);
  await page.screenshot({ path: "../.local/synthetic.png", fullPage: true });
  await page.getByRole("link", { name: /agent \/ task/ }).click();
  await expect(page).toHaveURL(/0000000000000001\?revision=1$/);
  await expect(page.getByRole("heading", { name: "agent" })).toBeVisible();
  await page.goBack();
  await expect(page.getByText("Path to output")).toBeVisible();
  await page.getByRole("navigation").getByText("Runs").click();
  await page.getByLabel("Source", { exact: true }).selectOption("Synthetic");
  await page.getByLabel("Search runs").fill("wrong target");
  await expect(page.locator(".columns[href]")).toHaveCount(1);
  await page.getByLabel("Search runs").fill("does not exist");
  await expect(page.getByText("No matching runs.")).toBeVisible();
});
test("offline error is recoverable", async ({ page }) => {
  await page.route("**/api/runs?*", (route) => route.abort());
  await page.goto("/#runs");
  await expect(page.getByRole("alert")).toContainText("Could not load traces");
  await page.unrouteAll();
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("searchbox")).toBeVisible();
});
test("mobile keyboard navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/#run/00000000000000000000000000000001");
  await expect(page.getByText("Candidate · Tool misuse")).toBeVisible({
    timeout: 25000,
  });
  await page.getByText("Steps", { exact: true }).click();
  const step = page.locator(".tree a").filter({ hasText: "edit" });
  await step.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText("Span evidence", { exact: false })).toBeVisible();
  await expect(page.getByText("Path to output")).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
});
