import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";

test.skip(!process.env.WITH_DEMO, "Requires static replay");

const home = "http://127.0.0.1:5175/";
for (const width of [1440, 390, 320]) {
  test(
    "silent failures show contract evidence at " + width,
    async ({ page }) => {
      const unexpected: string[] = [];
      page.on("request", (request) => {
        if (
          !request.url().startsWith(home) ||
          request.method() !== "GET" ||
          ["fetch", "xhr"].includes(request.resourceType())
        )
          unexpected.push(request.url());
      });
      await page.setViewportSize({ width, height: 860 });
      await page.goto(home);
      const panel = page.getByRole("region", { name: "Silent failures" });
      await expect(panel).toContainText("Synthetic replay");
      const choices = panel
        .getByRole("group", { name: "Tool examples" })
        .getByRole("button");
      await expect(choices).toHaveCount(3);
      const seen = new Set<string>();
      for (let index = 0; index < 3; index++) {
        await choices.nth(index).focus();
        await page.keyboard.press("Enter");
        await expect(choices.nth(index)).toHaveAttribute(
          "aria-pressed",
          "true",
        );
        await expect(panel).toContainText("Execution OK");
        await expect(panel).toContainText("Contract violated");
        const fields = panel.locator("dd");
        const [input, observed, expected] = await fields.allTextContents();
        expect(input).toBeTruthy();
        expect(expected).toBeTruthy();
        expect(observed).toBeTruthy();
        expect(observed).not.toEqual(expected);
        seen.add(input);
        await panel
          .getByRole("button", { name: "Show corrected output" })
          .focus();
        await page.keyboard.press("Space");
        await expect(panel).toContainText("Contract satisfied");
        await expect(panel).toContainText("Execution OK");
        await expect(fields).toHaveText([input, expected, expected]);
        await expect(
          panel.getByRole("button", { name: "Restore faulty output" }),
        ).toBeFocused();
        if (!index) await audit(page);
        await page.keyboard.press("Enter");
        await expect(fields).toHaveText([input, observed, expected]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth),
        ).toBeLessThanOrEqual(width);
        await panel
          .getByRole("button", { name: "Show corrected output" })
          .click();
      }
      expect(seen.size).toBe(3);
      await expect(
        panel.getByRole("link", { name: "How we tested" }),
      ).toHaveAttribute("href", /eval\/semantic-transfer\.md$/);
      await page.goto(home + "?trial=00000000000000000000000000000001");
      await expect(page.locator("h1")).toContainText("Investigation");
      await expect(panel).toHaveCount(0);
      expect(unexpected).toEqual([]);
    },
  );
}
