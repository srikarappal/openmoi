// Scenario recordings on real sites through your own Chrome (tests/real). Not part of the test suite: they need your
// Chrome with the openMoi extension paired, real models, and they read whatever your accounts show today.
//   npx playwright test -c playwright.real.config.ts tests/real/s01_editions.spec.ts
import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "tests/real",
  timeout: 45 * 60_000,
  workers: 1,
  reporter: "list",
})
