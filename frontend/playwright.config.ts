import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:5173",
    channel: process.env.USE_CHROMIUM ? "chromium" : "chrome",
    reducedMotion: "reduce",
  },
  outputDir: "../.local/playwright",
});
