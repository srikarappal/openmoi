// Forms beyond a whole view's cards, in the real app: a form whose lens asks for words of its own (flashcards get a
// question and an answer written from the items), a form of a page you turned into your own (a listing as a digest
// or a table, one article as flashcards) and a form of one item from its card.
import { existsSync, readdirSync } from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

const PARTS = "Array.from(document.querySelectorAll('.sheet .sheet_part'), (node) => node.textContent).join('|')"
let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function said(harness: Harness, text: string | RegExp) {
  return harness.chrome.locator(".message.moi", { hasText: text })
}

async function mine_on(harness: Harness): Promise<void> {
  await harness.chrome.locator("button.mine").click()
  await expect(harness.chrome.locator("button.mine.on")).toHaveCount(1)
}

// The scripts written for a form's own words (not the ones a video or a digest is made from).
async function sheets_written(): Promise<number> {
  return (await world.model_calls("script")).filter((call) => call.payload.messages[1].content.includes('"needs"')).length
}

function parts(harness: Harness): Promise<string> {
  return harness.in_lenses<string>(PARTS).then((found) => found.filter(Boolean).join("|"))
}

function made(harness: Harness, view_id: string): string[] {
  const folder = path.join(harness.home, "renditions", view_id)
  return existsSync(folder) ? readdirSync(folder).filter((name) => !name.endsWith(".json")).sort() : []
}

test("/as flashcards: the form's lens asks for a question and an answer, openMoi writes them once and the lens draws them", async () => {
  const harness = await Harness.launch(world)
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip"))
    const before = await sheets_written()
    await harness.chat("/as flashcards")
    await expect(said(harness, /is drawn as flashcards now\./)).toHaveCount(1, { timeout: 60_000 })
    const drawn = await eventually(() => parts(harness), (text) => text.split("|").length === 4, 60_000)
    expect(drawn).toMatch(/^What about .+\? From .+/)
    // The items are still on the page under what was written from them.
    expect(await harness.lens_text()).toContain("New laptop chip")
    expect(await sheets_written()).toBe(before + 1)
    // Back and forth: the same words are handed over again and no model is asked.
    await harness.chat("/as cards")
    await expect(said(harness, /is back to its cards\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(() => parts(harness), (text) => text === "")
    await harness.chat("/as flashcards")
    await eventually(() => parts(harness), (text) => text === drawn, 30_000)
    expect(await sheets_written()).toBe(before + 1)
  } finally {
    await harness.close()
  }
})

test("a listing you turned into your own becomes a digest of its items and one honest table", async () => {
  const harness = await Harness.launch(world)
  try {
    await harness.open_page(world.page("shop.html"), "Shop: desk lamp")
    await mine_on(harness)
    await eventually(() => harness.last_lens_text(), (text) => text.includes("Dimmable LED desk lamp"))
    await harness.chat("/as a digest")
    await expect(said(harness, /^The digest of 127\.0\.0\.1 is ready\./)).toHaveCount(1, { timeout: 60_000 })
    const [file] = made(harness, "site_127.0.0.1")
    expect(file).toMatch(/_digest\.md$/)
    // Made from what that page shows and nothing else.
    const digest = harness.file(`renditions/site_127.0.0.1/${file}`)
    expect(digest).toContain("Dimmable LED desk lamp")
    expect(digest).not.toContain("New laptop chip")
    await harness.chrome.locator(".close_player").click()

    await harness.chat("/as one honest table")
    await expect(said(harness, /is drawn as one honest table now\./)).toHaveCount(1, { timeout: 60_000 })
    const text = await eventually(() => harness.last_lens_text(), (found) => found.includes("Form: one honest table") && found.includes("Dimmable LED desk lamp"))
    expect(text).toContain("Architect clamp lamp")
    // Kept for that site's listings, beside its own look.
    expect(existsSync(path.join(harness.home, ".moi", "lenses", "site_127.0.0.1@listing@as_one_honest_table", "v1.html"))).toBe(true)
    await harness.chat("/as cards")
    await expect(said(harness, /is back to its cards\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(() => harness.last_lens_text(), (found) => !found.includes("Form:") && found.includes("Dimmable LED desk lamp"))
  } finally {
    await harness.close()
  }
})

test("one article you opened becomes flashcards written from the whole of it", async () => {
  const harness = await Harness.launch(world)
  try {
    await harness.open_page(world.page("article.html"), "How solar panels got cheap")
    await mine_on(harness)
    await eventually(() => harness.last_lens_text(), (text) => text.includes("The panel did not change much."))
    await harness.chat("/as flashcards")
    await expect(said(harness, /is drawn as flashcards now\./)).toHaveCount(1, { timeout: 60_000 })
    const drawn = await eventually(() => parts(harness), (text) => text.split("|").length >= 2, 60_000)
    // One item alone gives many parts, each from a sentence of the article and not from its headline.
    expect(drawn).toMatch(/^Part 1 of How solar panels got cheap\? /)
    expect(drawn).toContain("Part 2 of How solar panels got cheap?")
    expect(drawn).toContain("Twenty years ago a solar panel was an expensive curiosity")
    expect(drawn.split("|")).toHaveLength(4)
  } finally {
    await harness.close()
  }
})

test("a card's As menu makes that one item into a digest, and choosing does not open the item", async () => {
  const harness = await Harness.launch(world)
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip"))
    const opened = await harness.brain<{ items: unknown[] }>("/view/feed", { limit: 1 })
    expect(opened.items).toHaveLength(1)
    // Open the menu of the card about the laptop chip, then choose A digest.
    const card = `Array.from(document.querySelectorAll("[data-item-id]")).find((node) => node.textContent.includes("New laptop chip"))`
    expect(await harness.click_lens(`${card}.querySelector("details.make summary")`)).not.toBeNull()
    expect(await harness.click_lens(`${card}.querySelector("details.make button")`)).not.toBeNull()
    await expect(said(harness, /^The digest of Feed is ready\./)).toHaveCount(1, { timeout: 60_000 })
    const [file] = made(harness, "feed")
    const digest = harness.file(`renditions/feed/${file}`)
    expect(digest).toContain("New laptop chip")
    expect(digest).not.toContain("Senate debates")
    expect(digest).not.toContain("solar panels")
    // Nothing was opened: no event says so and the lens is still the view's.
    expect(await harness.lens_text()).toContain("New laptop chip")
  } finally {
    await harness.close()
  }
})
