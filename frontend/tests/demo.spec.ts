import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";
test.skip(!process.env.WITH_DEMO, "requires standalone static build");
for (const width of [1440, 390, 320]) {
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
    await expect(
      page.getByRole("heading", { name: "Trace library" }),
    ).toBeVisible();
    await expect(page.locator(".sample-list a")).toHaveCount(6);
    await expect(page.locator("h1")).toContainText("Find the first");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../.local/home-" + width + ".png",
      fullPage: true,
    });
    await audit(page);
    await page.getByRole("link", { name: "Inspect example" }).click();
    await expect(page.locator("mark")).toContainText([
      "Edit only a.py",
      "b.py",
    ]);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({
      path: "../.local/replay-" + width + ".png",
      fullPage: true,
    });
    const studyButton = page.getByRole("button", { name: "Study" });
    await studyButton.click();
    const panel = page.getByRole("dialog", { name: "Paired lookup study" });
    await expect(panel).toBeVisible();
    await expect(panel).toContainText("+51.7 percentage points");
    await expect(panel).toContainText(
      "They do not measure whether Verdikt identified the right step",
    );
    await audit(page);
    await page.screenshot({ path: "../.local/study-" + width + ".png" });
    await panel.getByRole("button", { name: "Close study" }).click();
    await expect(studyButton).toBeFocused();
    const cases = page.locator("#case");
    await cases.focus();
    await page.keyboard.press("m");
    await expect(
      page.getByText("Insufficient evidence", { exact: true }),
    ).toBeVisible();
    for (let i = 0; i < 6; i++) {
      await cases.selectOption(String(i));
      if (i === 4)
        await expect(page.locator(".guide p")).toContainText("attempt limit");
      if (i === 5)
        await expect(page.locator(".guide p")).toContainText(
          "outcome is unknown",
        );
      await expect(page.locator("h1")).toContainText(
        await page.locator("option:checked").innerText(),
      );
      await audit(page);
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBeLessThanOrEqual(width);
    }
    await page.getByRole("link", { name: "All traces" }).click();
    await expect(page.locator(".sample-list a")).toHaveCount(6);
    await page.locator(".sample-list a").nth(3).click();
    await expect(page.locator("h1")).toContainText("Recovered error");
    expect(requests).toEqual([]);
    expect(errors).toEqual([]);
  });
}

test("timing trial suppresses walkthrough and locks one case", async ({
  page,
}) => {
  const id = "00000000000000000000000000000006";
  await page.goto("http://127.0.0.1:5175/?trial=" + id);
  await expect(page.locator("h1")).toContainText("Investigation");
  await expect(
    page.locator(".guide, #case, .cmd, .study-link, .study"),
  ).toHaveCount(0);
  await expect(page).toHaveTitle("Investigation · Verdikt replay");
  await expect(page.getByRole("heading", { name: /Candidate/ })).toBeVisible();
  await audit(page);
  await page.goto(
    "http://127.0.0.1:5175/?trial=" +
      id +
      "#run/00000000000000000000000000000001",
  );
  await expect(page.locator("h1")).toContainText("Investigation");
  await expect(page.locator('a[href^="#run/"]').first()).toHaveAttribute(
    "href",
    new RegExp(id),
  );
  await page.goto("http://127.0.0.1:5175/?trial=invalid");
  await expect(page.getByText("Unknown trial.")).toBeVisible();
});

test("command palette and timeline navigate by keyboard", async ({ page }) => {
  await page.goto("http://127.0.0.1:5175/");
  await page.getByRole("button", { name: "Commands" }).click();
  const filter = page.getByRole("combobox", { name: "Find command" });
  await expect(filter).toBeFocused();
  await filter.fill("replay");
  await page.keyboard.press("ArrowDown");
  await expect(
    page.getByRole("listbox").getByRole("option", { selected: true }),
  ).toContainText("replay 2");
  await audit(page);
  await page.keyboard.press("Enter");
  await expect(page.locator("#case")).toHaveValue("1");
  await page.keyboard.press("Control+k");
  await filter.fill("nonexistent");
  await expect(page.getByRole("dialog")).toContainText("No matching commands");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Previous case" }).click();
  await expect(page.locator("#case")).toHaveValue("0");
  const spans = page.locator(".tree a");
  await spans.first().focus();
  await page.keyboard.press("End");
  await expect(spans.last()).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(spans.last()).toHaveAttribute("aria-current", "true");
});
