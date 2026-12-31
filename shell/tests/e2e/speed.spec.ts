// How long the app's main waits take, measured in the real app on the stand in world. Each wait has a ceiling
// several times what it measures on a laptop, so a change that makes one of them slow fails here; the numbers
// themselves are printed for reading.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

const POLITICS = "Senate debates the election budget"

test("opening, switching views, commands and a saved rule all answer within their ceilings", async () => {
  test.setTimeout(240_000)
  const world = await FakeWorld.start()
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n`
  const tech = `# Tech\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n`
  const took: Array<{ what: string; ms: number; ceiling_ms: number }> = []
  const timed = async (what: string, ceiling_ms: number, work: () => Promise<unknown>) => {
    const began = Date.now()
    await work()
    took.push({ what, ms: Date.now() - began, ceiling_ms })
  }
  let harness!: Harness
  await timed("launch to first cards", 15_000, async () => {
    harness = await Harness.launch(world, { views: { feed, tech } })
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip"))
  })
  try {
    await timed("first open of a second view to its cards", 5_000, async () => {
      await harness.chrome.locator(".tab.view", { hasText: "Tech" }).click()
      await eventually(() => harness.last_lens_text(), (text) => text.includes("Tech") && text.includes("New laptop chip"))
    })
    for (const title of ["Feed", "Tech", "Feed"]) {
      await timed(`back to ${title}, already open`, 1_500, async () => {
        await harness.chrome.locator(".tab.view", { hasText: title }).click()
        await harness.chrome.locator(".tab.view.active", { hasText: title }).waitFor()
      })
    }
    for (const [command, words] of [["/sites", "No view reads a site as you yet"], ["/library", "The library"], ["/help", "/library"]]) {
      await timed(`${command} to its reply`, 3_000, async () => {
        const replies = harness.chrome.locator(".message.moi", { hasText: words })
        const before = await replies.count()
        await harness.chrome.locator(".composer input").fill(command)
        await harness.chrome.locator(".composer input").press("Enter")
        await expect(replies).toHaveCount(before + 1)
      })
    }
    await timed("/file to the editor", 2_000, async () => {
      await harness.chrome.locator(".composer input").fill("/file")
      await harness.chrome.locator(".composer input").press("Enter")
      await harness.chrome.locator(".file_sheet textarea").waitFor()
    })
    await timed("a rule saved in the editor to its cards gone", 5_000, async () => {
      await harness.chrome.locator(".file_sheet textarea").fill(`${feed}\n## Rules\n* Hide politics.\n`)
      await harness.chrome.locator(".file_actions button", { hasText: "Save" }).click()
      await eventually(() => harness.lens_text(), (text) => !text.includes(POLITICS))
    })
    await timed("a rule cut out by another editor to its cards back", 3_000, async () => {
      harness.write("views/feed.md", feed)
      await eventually(() => harness.lens_text(), (text) => text.includes(POLITICS))
    })
  } finally {
    await harness.close()
    world.stop()
  }
  console.log(`How long each wait took:\n${took.map((entry) => `  ${entry.what}: ${entry.ms} ms`).join("\n")}`)
  expect(took.filter((entry) => entry.ms > entry.ceiling_ms)).toEqual([])
})
