import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./e2e",
  use: {
    actionTimeout: 7500,
    baseURL: process.env.PW_BASE_URL || "http://127.0.0.1:5173",
    channel: process.env.PW_CHANNEL,
  },
  workers: 1,
  timeout: 60000,
});
