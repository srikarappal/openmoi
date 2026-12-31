// An honest page in the real app: a store's results turned into your own come without the ones somebody paid for,
// and the foot of the page says how many never drew.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("a store's results come without the sponsored one, and the page says how many never drew", async () => {
  const harness = await Harness.launch(world)
  try {
    await harness.open_page(world.page("shop.html"), "Shop: desk lamp")
    await harness.chrome.locator("button.mine").click()
    await expect(harness.chrome.locator("button.mine.on")).toHaveCount(1)
    const text = await eventually(
      () => harness.last_lens_text(),
      (found) => found.includes("Dimmable LED desk lamp") && found.includes("never drew"),
    )
    // The page marked one of its four results as sponsored: three are drawn and the fourth is counted.
    expect(text).toContain("Architect clamp lamp")
    expect(text).toContain("Banker's lamp with green glass shade")
    expect(text).not.toContain("smart lamp bundle")
    expect(text).toContain("1 sponsored result never drew.")
    const cards = await harness.in_lenses<number>("document.querySelectorAll('[data-item-id]').length")
    expect(cards.at(-1)).toBe(3)
    // It is not kept either: nothing of it is in the store to be searched or shown elsewhere.
    const found = await harness.brain<{ hits?: unknown[] } | unknown[]>("/search", { query: "smart lamp bundle" }).catch(() => [])
    expect(JSON.stringify(found)).not.toContain("smart lamp bundle")
  } finally {
    await harness.close()
  }
})
