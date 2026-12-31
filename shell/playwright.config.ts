import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 120_000,
  // Every test has a home, a brain and ports of its own, so files run side by side: three at once is a third of the wait.
  workers: 3,
  reporter: "list",
})
