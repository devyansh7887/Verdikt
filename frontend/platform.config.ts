import { defineConfig } from "@playwright/test";
const live = process.env.VERDIKT_LIVE === "1";
export default defineConfig({
  workers: 1,
  testDir: "tests",
  testMatch: /\/(platform|engine|parity)\.spec\.ts$/,
  use: {
    baseURL: live ? "https://verdikkt.vercel.app/" : "http://127.0.0.1:5186/",
    reducedMotion: "reduce",
  },
  outputDir: "../.local/platform/tests",
  webServer: live
    ? undefined
    : {
        command:
          "../.venv/bin/python -m http.server 5186 --bind 127.0.0.1 --directory ../.local/platform/web",
        url: "http://127.0.0.1:5186/",
        timeout: 10000,
      },
});
