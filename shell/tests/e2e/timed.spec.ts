// Rules and time in the real app: a rule that ends by itself gets its end written into the view's file, a hold keeps
// young stories back, and a form with a ready time is made ahead by the schedule and offered, not put in front of you.
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, REPO_DIR, eventually } from "./harness"

const FAKE_TOOLS = path.join(REPO_DIR, "fixtures", "fake_tools")
let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function feed(rules: string, form = ""): string {
  const form_section = form ? `\n## Form\n* ${form}\n` : ""
  return `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n\n## Rules\n${rules}\n${form_section}`
}

// A time on your clock, some minutes from now, as a Form section writes it.
function clock_in(minutes: number): string {
  const moment = new Date(Date.now() + minutes * 60_000)
  return `${String(moment.getHours()).padStart(2, "0")}:${String(moment.getMinutes()).padStart(2, "0")}`
}

test("a rule for tonight hides what it says and has its end written into the file", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("* No politics tonight.") } })
  try {
    const text = await eventually(
      () => harness.lens_text(),
      (found) => found.includes("New laptop chip") && found.includes("Local bakery wins national prize"),
    )
    expect(text).not.toContain("Senate debates the election budget")
    expect(text).not.toContain("Election results shake up tech policy")
    // The words "tonight" became a moment anybody can read, in your own file.
    expect(harness.file("views/feed.md")).toMatch(/\* No politics \(until \d{4}-\d{2}-\d{2} 06:00\)\.\n/)
    expect(harness.file("views/feed.md")).not.toContain("tonight")
    // What openMoi understood says when the rule stops.
    const page = await harness.brain<{ summary: string }>("/view/feed", {})
    expect(page.summary).toMatch(/until [A-Z][a-z]{2} \d{1,2}, 06:00/)
  } finally {
    await harness.close()
  }
})

test("a hold keeps young stories back and says so on the ones it lets through", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("* Hold the news for 6 hours.") } })
  try {
    const text = await eventually(
      () => harness.lens_text(),
      (found) => found.includes("Local bakery wins national prize"),
    )
    // Eight hours old: through, and it says it was held. An hour or two old: not yet.
    expect(text).toContain("held 6 hours")
    expect(text).not.toContain("Senate debates the election budget")
    expect(text).not.toContain("New laptop chip doubles battery life")
  } finally {
    await harness.close()
  }
})

test("a form with a ready time is made ahead by the schedule, once, and offered with a button", async () => {
  const form = `A 30 second audio, ready at ${clock_in(5)}`
  const harness = await Harness.launch(world, {
    views: { feed: feed("", form) },
    env: { MOI_SAY: path.join(FAKE_TOOLS, "say"), MOI_FFMPEG: path.join(FAKE_TOOLS, "ffmpeg"), MOI_MINUTE_MS: "1500" },
  })
  try {
    // Nobody asked: the schedule saw the time coming, read the view and made the audio.
    const notice = harness.chrome.locator(".notice", { hasText: "The audio of Feed is ready" })
    await expect(notice).toHaveCount(1, { timeout: 90_000 })
    await expect(harness.chrome.locator(".player_bar")).toHaveCount(0)
    const scripts = (await world.model_calls("script")).length
    expect(scripts).toBeGreaterThan(0)
    // More looks at the schedule go by: that ready time is done, nothing is made again.
    await harness.chrome.waitForTimeout(5000)
    expect((await world.model_calls("script")).length).toBe(scripts)
    await expect(notice).toHaveCount(1)
    await notice.locator("button", { hasText: "Play" }).click()
    await expect(harness.chrome.locator(".player_bar .player_title")).toHaveText("Audio of Feed")
    expect(JSON.parse(harness.file(".moi/forms_made.json"))).toMatchObject({ feed: expect.stringMatching(/^\d{4}-\d{2}-\d{2}T/) })
  } finally {
    await harness.close()
  }
})
