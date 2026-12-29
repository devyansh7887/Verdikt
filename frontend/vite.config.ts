import { defineConfig } from "vite";
const target = process.env.VERDIKT_API || "http://127.0.0.1:8010";
export default defineConfig({
  server: {
    host: "127.0.0.1",
    proxy: {
      "^/api/session$": {
        changeOrigin: false,
        target,
        headers: {
          Authorization: "Bearer " + (process.env.REVIEW_TOKEN || ""),
        },
      },
      "/api": { target, changeOrigin: false },
      "/readyz": { target, changeOrigin: false },
    },
  },
});
