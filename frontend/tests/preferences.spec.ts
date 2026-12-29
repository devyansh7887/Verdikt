import { test, expect } from "@playwright/test";
import { audit } from "./accessibility";

test.skip(!process.env.WITH_DEMO, "requires standalone static build");
const base = "http://127.0.0.1:5175/";
const run = base + "#run/00000000000000000000000000000001";

test("shortcut reference, accessible themes, persistent palette and isolated trial", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto(run);
  const help = page.getByRole("button", { name: "Shortcuts & theme" });
  const dialog = page.getByRole("dialog", { name: "Shortcuts & theme" });
  const doc = page.locator("html");
  await expect(help).toBeVisible();
  await page.keyboard.press("?");
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText("Compare traces");
  await expect(dialog).toContainText("Jump to suspected failure");
  await page.keyboard.press("Control+k");
  await expect(page.getByRole("dialog", { name: "Commands" })).toHaveCount(0);
  for (const theme of ["Mint", "Amber", "Ice"]) {
    const button = dialog.getByRole("button", { name: theme });
    await button.click();
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await expect(doc).toHaveAttribute("data-theme", theme);
    await audit(page);
  }
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await audit(page);
  await page.reload();
  await expect(doc).toHaveAttribute("data-theme", "Ice");
  await page.keyboard.press("Control+k");
  await page
    .getByRole("combobox", { name: "Find command" })
    .fill("theme amber");
  await page.keyboard.press("Enter");
  await expect(doc).toHaveAttribute("data-theme", "Amber");
  await audit(page);
  await page.goto(base + "?trial=00000000000000000000000000000006");
  await expect(page.locator("h1")).toContainText("Investigation");
  await page.keyboard.press("?");
  await expect(help).toHaveCount(0);
  await expect(dialog).toHaveCount(0);
  await expect(doc).not.toHaveAttribute("data-theme", /.+/);
});

test("settings work when browser storage is unavailable", async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new Error("disabled");
      },
    }),
  );
  await page.goto(run);
  const trigger = page.getByRole("button", { name: "Shortcuts & theme" });
  await trigger.click();
  await page.getByRole("button", { name: "Amber" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "Amber");
  await expect(page.getByRole("dialog")).toContainText("Storage unavailable");
  await page.getByRole("button", { name: "Close shortcuts" }).click();
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Control+k");
  await page.getByRole("combobox", { name: "Find command" }).fill("shortcuts");
  await page.keyboard.press("Enter");
  await expect(
    page.getByRole("dialog", { name: "Shortcuts & theme" }),
  ).toBeVisible();
});

test("single-key shortcuts can be disabled without losing the controls", async ({
  page,
}) => {
  await page.goto(run);
  await expect(
    page.getByRole("button", { name: "Shortcuts & theme" }),
  ).toBeVisible();
  await page.keyboard.press("?");
  const toggle = page.getByRole("checkbox", { name: /single-key/ });
  await toggle.uncheck();
  await page.keyboard.press("Escape");
  for (const reload of [false, true]) {
    if (reload) await page.reload();
    await expect(
      page.getByRole("button", { name: "Jump to suspect" }),
    ).toBeVisible();
    for (const key of ["f", "c", "?"]) await page.keyboard.press(key);
    await expect(page).toHaveURL(run);
    await expect(page.getByRole("dialog")).toHaveCount(0);
  }
  await page.getByRole("button", { name: "Shortcuts & theme" }).click();
  await expect(toggle).not.toBeChecked();
  await toggle.check();
  await page.keyboard.press("Escape");
  await page.keyboard.press("c");
  await expect(
    page.getByRole("dialog", { name: "Compare traces" }),
  ).toBeVisible();
});
