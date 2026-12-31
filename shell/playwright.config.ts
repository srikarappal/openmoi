import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 120_000,
  // Every test has a home, a brain and ports of its own, so files run side by side. Two at once: with three, tests
  // that wait on a settled view time out now and then.
  workers: 2,
  // A scenario that waits on real timers can lose a race when two apps share the machine: it is run once more by
  // itself and has to pass then. One that fails twice is a failure.
  retries: 1,
  reporter: "list",
})
