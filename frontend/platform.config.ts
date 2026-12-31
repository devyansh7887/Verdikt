import { defineConfig } from "@playwright/test";
const live = process.env.VERDIKT_LIVE === "1";
export default defineConfig({
  workers: 1,
  testDir: "tests",
  testMatch: /\/(platform|engine|parity|private-repo|cloud)\.spec\.ts$/,
  use: {
    baseURL: live ? "https://verdikkt.vercel.app/" : "http://127.0.0.1:5186/",
    reducedMotion: "reduce",
  },
  outputDir: "../.local/platform/tests",
  webServer: live
    ? undefined
    : {
        command: "node ../hosted/test/server.mjs",
        url: "http://127.0.0.1:5186/",
        timeout: 10000,
        gracefulShutdown: { signal: "SIGTERM", timeout: 5000 },
      },
});
