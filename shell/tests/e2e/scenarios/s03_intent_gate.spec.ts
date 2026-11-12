// Scenario 3, Intent gate: openMoi asks why you are here; a short break ends with a stop screen listing what you
// read, research gets a list without a clock, friends gets only people you know.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "../harness"
import { Recorder } from "../recorder"
import { site } from "./kit"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("scenario 3: openMoi asks why you are here, ends a break on time and shows friends only people you know", async () => {
  test.setTimeout(240_000)
  const views = {
    break: `# Break\n\n## Sources\n* Page: ${site(world, "x")}\n* Page: ${site(world, "instagram")}\n\n## Rules\n* No sponsored.\n* No crypto.\n\n## Time\n* A visit lasts 1 minute.\n`,
    research: `# Research\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n`,
    friends: `# Friends\n\n## Sources\n* Page: ${site(world, "x")}\n* Page: ${site(world, "linkedin")}\n\n## Rules\n* Only people I know.\n`,
  }
  const files = { "memory/people.md": "# people\n\n* Maya Kim: x @maya\n* Priya Shah: x @priya, linkedin @priya-shah\n* Lena Park: x @lena, linkedin @lena-park\n" }
  // A minute is ten seconds here, so the one minute break ends while you watch.
  const harness = await Harness.launch(world, { views, files, env: { MOI_MINUTE_MS: "10000" } })
  const recorder = new Recorder(harness, "03_intent_gate", "3. Intent gate")
  try {
    await expect(harness.chrome.locator(".gate h1")).toHaveText("Why are you here?")
    await recorder.say("openMoi opens with a question, not a feed.")
    await recorder.still("03_a_gate.png")
    await harness.chrome.locator(".choice", { hasText: "Break" }).click()
    await recorder.say("A break: a one minute visit (a minute is ten seconds in this recording).")
    await eventually(() => harness.lens_text(), (text) => text.includes("bakery opens Saturday"), 60_000)
    await harness.in_lenses(`window.scrollTo({ top: 600, behavior: "smooth" })`)
    await expect(harness.chrome.locator(".stop h1")).toHaveText("Your 1 minute in Break is up.", { timeout: 40_000 })
    await recorder.say("Time is up: a stop screen with what you read, not one more post.")
    await expect(harness.chrome.locator(".read li").first()).toBeVisible()
    await recorder.still("03_b_stop.png")
    await harness.chrome.locator(".stop_actions .primary").click()
    await expect(harness.chrome.locator(".gate h1")).toBeVisible()
    await harness.chrome.locator(".choice", { hasText: "Friends" }).click()
    await recorder.say("Friends: only the people in your people file, across X and LinkedIn.")
    const text = await eventually(() => harness.last_lens_text(), (found) => found.includes("Northwind") && found.includes("bakery opens Saturday"), 60_000)
    for (const stranger of ["Crypto Whale", "Daily Outrage", "Growth Guru", "Tom Becker"]) expect(text).not.toContain(stranger)
    await recorder.still("03_c_friends.png")
    await recorder.look()
  } finally {
    await recorder.save()
    await harness.close()
  }
})
