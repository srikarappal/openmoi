// The mark of each site on its cards, and an answer that says where and when each source was read, in the real app.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("a card carries the mark of its site, fetched once with no cookies", async () => {
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n`
  const harness = await Harness.launch(world, { views: { feed }, env: { MOI_MEDIA_LOOPBACK: "1" } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip") && text.includes("Local bakery wins national prize"))
    // Every card of a site on the web has its mark, drawn from the site's own icon through the media proxy.
    const marks = await eventually(
      () => harness.in_lenses<Array<{ src: string; drawn: boolean }>>("Array.from(document.querySelectorAll('.meta img.mark'), (mark) => ({ src: mark.src, drawn: mark.naturalWidth > 0 }))").then((found) => found.flat()),
      (found) => found.length > 3 && found.every((mark) => mark.drawn),
      30_000,
    )
    expect(marks.every((mark) => mark.src.startsWith("moi-media://"))).toBe(true)
    const cards = await harness.in_lenses<number>("document.querySelectorAll('[data-item-id]').length")
    expect(marks.length).toBe(cards.at(-1))
    // One fetch for the site, however many of its cards show, and nothing that says who is asking.
    const asked = await world.hits("/favicon.ico")
    expect(asked).toHaveLength(1)
    expect(Object.keys(asked[0].headers).map((name) => name.toLowerCase())).not.toContain("cookie")
  } finally {
    await harness.close()
  }
})

test("/ask says where and when each source was read, and how much is kept to answer from", async () => {
  const harness = await Harness.launch(world)
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip"))
    await harness.chat("/ask what did I read about the laptop chip?")
    const reply = harness.chrome.locator(".message.moi", { hasText: "kept on your Mac" })
    await expect(reply).toHaveCount(1, { timeout: 30_000 })
    const said = await reply.innerText()
    // A source line: its number, its title, then where it was read and the day, then its address.
    expect(said).toMatch(/\[1\] New laptop chip doubles battery life \([^,()]+, \d{1,2} [A-Z][a-z]+(?: \d{4})?\)/)
    expect(said).toMatch(/\d[\d,]* things kept on your Mac\.$/)
  } finally {
    await harness.close()
  }
})
