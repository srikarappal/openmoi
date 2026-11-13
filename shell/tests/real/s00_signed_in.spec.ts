// Not a scenario: shows whether openMoi's own session is signed in to X and Reddit, by reading a screen of each.
import { test } from "@playwright/test"
import { sleep } from "../../src/shared/timing"
import { Director } from "./director"

test("openMoi's own session reads X and Reddit", async () => {
  const check = "# Check\n\n## Sources\n* X home timeline\n* Page: https://www.reddit.com/\n"
  const director = await Director.open({ name: "00_signed_in", title: "check", views: { check } })
  try {
    await sleep(Number(process.env.MOI_CHECK_MS ?? 90_000))
    console.log(`cards: ${await director.cards()}\nside panel:\n${await director.said()}`)
  } finally {
    await director.harness.close()
  }
})
