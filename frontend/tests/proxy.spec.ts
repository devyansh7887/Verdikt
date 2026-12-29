import { expect, test } from "@playwright/test";

test("web proxy preserves local host and authorizes private reads", async ({
  request,
  baseURL,
}) => {
  const ready = await request.get("/readyz");
  expect(ready.status()).toBe(200);
  expect(await ready.json()).toMatchObject({ database: "ready", judge: "off" });
  expect((await request.get("/api/runs")).status()).toBe(401);
  const login = await request.post("/api/session", {
    headers: { "X-Verdikt": "1", Origin: new URL(baseURL!).origin },
  });
  expect(login.status()).toBe(200);
  expect((await request.get("/api/runs")).status()).toBe(200);
});
