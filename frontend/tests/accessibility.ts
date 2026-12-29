import { expect, type Page } from "@playwright/test";
import axe from "axe-core";

// Execute the pinned scanner in the browser process, even on the CSP-locked replay.
// Keep all page text, raw HTML and report data out of diagnostic output.
export async function audit(page: Page) {
  await page.evaluate(() => document.fonts.ready);
  if (!(await page.evaluate(() => "axe" in window))) {
    await page.evaluate(axe.source);
  }
  const failures = await page.evaluate(async () => {
    const scanner = (window as Window & { axe?: typeof axe }).axe;
    if (!scanner) throw new Error("axe failed to load");
    const result = await scanner.run(document, {
      runOnly: {
        type: "tag",
        values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
      },
      resultTypes: ["violations"],
    });
    return result.violations.map(({ id, nodes }) => ({
      id,
      count: nodes.length,
      selectors: nodes.slice(0, 3).map((node) => node.target),
    }));
  });
  expect.soft(failures).toEqual([]);
}
