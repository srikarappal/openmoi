// Words written for what a view shows, in the real app: a view in another language (/as Spanish), a rule that
// headlines say what happened. The cards take the new words in place, a few at a time, each says it was rewritten and
// keeps the site's own words one click away; /as cards gives them back.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

const OWN_WORDS = "Array.from(document.querySelectorAll('details.own_words .own'), (node) => node.textContent).join('|')"
const TITLES = "Array.from(document.querySelectorAll('[data-item-id] .title'), (node) => node.textContent).join('|')"
let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function said(harness: Harness, text: string | RegExp) {
  return harness.chrome.locator(".message.moi", { hasText: text })
}

function titles(harness: Harness): Promise<string> {
  return harness.in_lenses<string>(TITLES).then((found) => found.join("|"))
}

async function words_written(): Promise<number> {
  return (await world.model_calls("write")).length
}

test("/as Spanish puts the cards into Spanish in place, each with the site's own words a click away, and /as cards gives them back", async () => {
  const harness = await Harness.launch(world)
  try {
    await eventually(() => titles(harness), (text) => text.includes("New laptop chip"))
    const cards = (await titles(harness)).split("|").length
    const before = await words_written()
    await harness.chat("/as Spanish")
    await expect(said(harness, /is shown in Spanish now, a few cards at a time\. \/as cards goes back\./)).toHaveCount(1, { timeout: 30_000 })
    const spanish = await eventually(() => titles(harness), (text) => text.split("|").every((title) => title.startsWith("[Spanish] ")), 60_000)
    // The same cards, where they were: nothing was added, dropped or drawn again from the top.
    expect(spanish.split("|")).toHaveLength(cards)
    expect(spanish).toContain("[Spanish] New laptop chip")
    const own = await harness.in_lenses<string>(OWN_WORDS).then((found) => found.join("|"))
    expect(own).toContain("New laptop chip")
    expect(own).not.toContain("[Spanish]")
    // A few cards a call, never one call a card.
    const calls = (await words_written()) - before
    expect(calls).toBeGreaterThan(0)
    expect(calls).toBeLessThan(cards)

    await harness.chat("/as cards")
    await expect(said(harness, /is back to its cards, in its own words\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(() => titles(harness), (text) => !text.includes("[Spanish]") && text.includes("New laptop chip"))
    expect(await harness.in_lenses<string>(OWN_WORDS).then((found) => found.join(""))).toBe("")
    // Asked again, the words are there already: whatever arrived meanwhile is written, and nothing a second time.
    await harness.chat("/as Spanish")
    await eventually(() => titles(harness), (text) => text.includes("[Spanish] New laptop chip"))
    const written = (await world.model_calls("write")).flatMap((call) => (JSON.parse(call.payload.messages[1].content) as { items: Array<{ item_id: string }> }).items.map((item) => item.item_id))
    expect(new Set(written).size).toBe(written.length)
  } finally {
    await harness.close()
  }
})

test("a rule that headlines say what happened rewrites them, then again from the article once it was read", async () => {
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Rules\n* Headlines say what happened.\n`
  const harness = await Harness.launch(world, { views: { feed }, env: { MOI_MINUTE_MS: "1500" } })
  try {
    const first = await eventually(() => titles(harness), (text) => text.includes("New laptop chip"))
    // From the card alone at first, or already from the article when it was read by then.
    await eventually(() => titles(harness), (text) => /(Plainly: New laptop chip|Read: Summary of)/.test(text), 60_000)
    expect(await harness.in_lenses<string>(OWN_WORDS).then((found) => found.join("|"))).toContain("New laptop chip")
    const read = await eventually(() => titles(harness), (text) => text.includes("Read: Summary of /articles/"), 90_000)
    expect(read.split("|")).toHaveLength(first.split("|").length)
  } finally {
    await harness.close()
  }
})

test("a view whose file says In Spanish opens in Spanish", async () => {
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Rules\n\n## Form\n* In Spanish\n`
  const harness = await Harness.launch(world, { views: { feed } })
  try {
    await eventually(() => titles(harness), (text) => text.includes("[Spanish] New laptop chip"), 60_000)
    await harness.chat("/as cards")
    await expect(said(harness, /is back to its cards, in its own words\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(() => titles(harness), (text) => !text.includes("[Spanish]") && text.includes("New laptop chip"))
  } finally {
    await harness.close()
  }
})
