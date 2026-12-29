import { expect, test } from "@playwright/test";
import { audit } from "./accessibility";

const trace = "00000000000000000000000000000001";
const recovered = "00000000000000000000000000000002";

test("compare recovered and failed replays without API calls", async ({
  page,
}) => {
  test.skip(!process.env.WITH_DEMO, "Requires public replay");
  const requests: string[] = [];
  page.on("request", (r) => {
    if (["xhr", "fetch"].includes(r.resourceType())) requests.push(r.url());
  });
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto("http://127.0.0.1:5175/#run/" + trace);
  const trigger = page.getByRole("button", {
    name: "Compare traces",
    exact: true,
  });
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Compare traces" });
  await expect(dialog.getByRole("combobox")).toHaveValue(recovered);
  await expect(dialog).toContainText("Different cases");
  await expect(dialog).toContainText("Recovered");
  await expect(dialog).toContainText("Suspected cause");
  await expect(dialog).toContainText("Input · differs");
  expect(await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(
    true,
  );
  await audit(page);
  await dialog.getByLabel("Differences only").check();
  await expect(dialog.locator(".tc-rows")).not.toContainText("read ·");
  await dialog
    .getByRole("combobox")
    .selectOption("00000000000000000000000000000004");
  await expect(dialog).toContainText("No matching step");
  await page.keyboard.press("Escape");
  await expect(trigger).toBeFocused();
  await page.keyboard.press("Control+c");
  await expect(dialog).toHaveCount(0);
  await page.keyboard.press("c");
  await dialog.getByRole("combobox").selectOption(recovered);
  await dialog
    .locator('a[href^="#run/' + recovered + '/"]')
    .first()
    .click();
  await expect(page).toHaveURL(
    new RegExp(recovered + "/[0-9a-f]{16}\\?revision=1$"),
  );
  await expect(dialog).toHaveCount(0);
  expect(requests).toEqual([]);
});

test("local comparison can recover after a revision fetch fails", async ({
  page,
}) => {
  test.skip(!!process.env.WITH_DEMO, "Uses local API");
  await page.goto("/#run/" + trace);
  const trigger = page.getByRole("button", {
    name: "Compare traces",
    exact: true,
  });
  await expect(trigger).toBeVisible();
  await page.route(
    "**/api/runs/" + recovered + "?revision=1",
    (route) => route.abort(),
    { times: 1 },
  );
  await trigger.click();
  const dialog = page.getByRole("dialog", { name: "Compare traces" });
  await expect(dialog.getByRole("alert")).toContainText("could not be loaded");
  await dialog.getByRole("button", { name: "retry" }).click();
  await expect(dialog).toContainText("Recovered error");
  await expect(dialog.locator(".tc-overview")).toContainText("Wrong target");
  await dialog.getByRole("button", { name: "Close comparison" }).click();
  await expect(dialog).toHaveCount(0);
});
