import { test, expect } from "@playwright/test";
test.skip(!process.env.WITH_DEMO, "requires standalone static build");
for (const width of [1440, 390]) {
  test("read-only keyboard replay " + width, async ({ page }) => {
    const requests: string[] = [];
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (r) => {
      const u = new URL(r.request().url());
      if (
        u.origin !== "http://127.0.0.1:5175" ||
        u.pathname.startsWith("/api") ||
        r.request().method() !== "GET"
      ) {
        requests.push(u.href);
        return r.abort();
      }
      return r.continue();
    });
    await page.setViewportSize({ width, height: 920 });
    await page.goto("http://127.0.0.1:5175/");
    await expect(page.locator("mark")).toContainText([
      "Edit only a.py",
      "b.py",
    ]);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../.local/replay-" + width + ".png",
      fullPage: true,
    });
    const cases = page.locator("#case");
    await cases.focus();
    await page.keyboard.press("m");
    await expect(
      page.getByText("Insufficient evidence", { exact: true }),
    ).toBeVisible();
    for (let i = 0; i < 6; i++) {
      await cases.selectOption(String(i));
      if (i === 4) await expect(page.locator(".guide p")).toContainText("attempt limit");
      if (i === 5) await expect(page.locator(".guide p")).toContainText("outcome is unknown");
      await expect(page.locator("h1")).toContainText(
        await page.locator("option:checked").innerText(),
      );
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
    }
    expect(requests).toEqual([]);
    expect(errors).toEqual([]);
  });
}
