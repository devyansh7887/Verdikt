// Acceptance. Verify private GitHub access using only intercepted synthetic
// requests. Credentials may travel to the GitHub API in Authorization only.
// Reject untrusted endpoints, wrong visibility and expired grants, clear the
// field immediately, never retain it, and preserve anonymous discovery.
import { test, expect, type Page } from "@playwright/test";
import { audit } from "./accessibility";

test.skip(process.env.WITH_PLATFORM !== "1", "Requires developer workspace");
const repo = "example/forecast";
const endpoint = "https://api.github.com/repos/" + repo;
const tree = endpoint + "/git/trees/HEAD?recursive=1";
const secret = ["github", "pat", "synthetic"].join("_") + "_".repeat(35);

async function form(page: Page) {
  await page.goto("/#github");
  await page.getByRole("button", { name: "Private", exact: true }).click();
  const input = page.getByLabel("Fine-grained GitHub token");
  await page.getByLabel("Private GitHub repository").fill(repo);
  await input.fill(secret);
  return input;
}

test("private GitHub reads only verified metadata and forgets the token", async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 844 });
  const requests: string[] = [];
  const leaks: string[] = [];
  page.on("request", (r) => {
    if (
      r.url().includes(secret) ||
      r.postData()?.includes(secret) ||
      (r.headers().authorization?.includes(secret) &&
        ![endpoint, tree].includes(r.url()))
    )
      leaks.push("unexpected credential");
  });
  await page.route("https://api.github.com/**", async (r) => {
    const req = r.request();
    if (req.method() === "OPTIONS")
      return r.fulfill({
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Headers": "authorization",
          "Access-Control-Allow-Methods": "GET",
        },
      });
    requests.push(req.url());
    expect(req.method()).toBe("GET");
    expect(req.headers().authorization === "Bearer " + secret).toBe(true);
    expect(req.headers().referer).toBeUndefined();
    expect(req.headers().cookie).toBeUndefined();
    await r.fulfill({
      json:
        req.url() === endpoint
          ? { private: true, full_name: repo, language: "Python" }
          : {
              tree: [
                { type: "blob", path: "agent.py" },
                { type: "blob", path: "langgraph.json" },
              ],
            },
    });
  });
  const input = await form(page);
  await audit(page);
  const panel = page.getByRole("dialog");
  expect(
    await panel.evaluate((d) => d.scrollWidth <= d.clientWidth),
  ).toBeTruthy();
  await page.getByRole("button", { name: "Connect repository" }).click();
  await expect(panel).toContainText("Private repository verified");
  await expect(panel).toContainText("LangGraph");
  await expect(panel).toContainText(
    'repository="https://github.com/' + repo + '"',
  );
  await expect(panel).toContainText("VERDIKT_STREAM_KEY");
  await expect(
    panel.getByRole("link", { name: "Open live workspace" }),
  ).toHaveAttribute("href", "#cloud");
  await expect(input).toHaveCount(0);
  await expect(panel).not.toContainText(secret);
  await panel.getByRole("link", { name: "Return to import" }).click();
  await expect(page.getByText("Disconnect", { exact: true })).toBeVisible();
  await page.getByRole("link", { name: "Connect GitHub" }).click();
  await page.getByRole("button", { name: "Private", exact: true }).click();
  await expect(input).toHaveValue("");
  await expect(page.getByLabel("Private GitHub repository")).toHaveValue("");
  expect(requests).toEqual([endpoint, tree]);
  expect(leaks).toEqual([]);
  expect(
    await page.evaluate(
      (s) =>
        [
          JSON.stringify(localStorage),
          JSON.stringify(sessionStorage),
          document.cookie,
          location.href,
        ].some((v) => v.includes(s)),
      secret,
    ),
  ).toBe(false);
});

test("no token echo after rejection and no credentials on public requests", async ({
  page,
}) => {
  let count = 0;
  await page.route("https://api.github.com/**", async (r) => {
    count++;
    if (count === 1)
      return r.fulfill({ status: 401, json: { message: secret } });
    expect(r.request().headers().authorization).toBeUndefined();
    return r.fulfill({
      json:
        count === 2
          ? { private: false, full_name: repo, language: "Python" }
          : { tree: [] },
    });
  });
  const input = await form(page);
  await page.getByRole("button", { name: "Connect repository" }).click();
  await expect(page.getByRole("alert")).toContainText("token");
  await expect(page.getByRole("alert")).not.toContainText(secret);
  await expect(input).toHaveValue("");
  await page.getByRole("button", { name: "Public", exact: true }).click();
  await page.getByLabel("Public GitHub repository").fill(repo);
  await page.getByRole("button", { name: "Connect repository" }).click();
  await expect(page.getByRole("dialog")).toContainText("Connected");
  expect(count).toBe(3);
});

test("wrong visibility or a mismatched repository blocks the file tree", async ({
  page,
}) => {
  let count = 0;
  await page.route("https://api.github.com/**", (r) => {
    count++;
    return r.fulfill({
      json:
        count === 1
          ? { private: false, full_name: repo }
          : { private: true, full_name: "other/project" },
    });
  });
  const input = await form(page);
  const submit = page.getByRole("button", { name: "Connect repository" });
  await page
    .getByLabel("Private GitHub repository")
    .fill("https://github.com.example/example/forecast");
  await submit.click();
  await expect(input).toHaveValue("");
  await expect(page.getByRole("alert")).toContainText("owner/repo");
  await page.getByLabel("Private GitHub repository").fill(repo);
  await input.fill("not-a-token");
  await submit.click();
  await expect(page.getByRole("alert")).toContainText("fine-grained");
  await expect(input).toHaveValue("");
  expect(count).toBe(0);
  for (let i = 1; i <= 2; i++) {
    await input.fill(secret);
    await submit.click();
    await expect(page.getByRole("alert")).toContainText("verify");
    await expect(input).toHaveValue("");
    expect(count).toBe(i);
  }
});
