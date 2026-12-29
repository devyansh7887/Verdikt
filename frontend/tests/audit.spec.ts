import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";
for (const width of [1440, 390]) {
  test(
    "Accessible explorer, import and sign-in at " + width,
    async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/#runs");
      await page
        .getByLabel("Source", { exact: true })
        .selectOption("Synthetic");
      await expect(page.locator(".columns[href]").first()).toBeVisible();
      await audit(page);
      await page.getByRole("button", { name: "Import trace" }).click();
      await expect(page.getByRole("dialog")).toBeVisible();
      await audit(page);
      await page.goto("/#review");
      await expect(page.getByLabel("Reviewer code")).toBeVisible();
      await audit(page);
    },
  );
}
