// The receipt in the real app: a view says at its top what its rules did today, in counts; /mirror says the same for
// the day across sources; and a rule you just wrote strikes through the cards it takes before they go.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function feed(rules: string): string {
  return `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n\n## Rules\n${rules}\n`
}

function receipt(harness: Harness): Promise<string> {
  return harness.in_lenses<string>("document.querySelector('.masthead .receipt')?.textContent ?? ''").then((found) => found.join(""))
}

test("a view says at its top what its rules did today, and /mirror gives the day in counts", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("* Hide politics.") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip") && text.includes("Local bakery wins national prize"))
    // Counts, not shares, and the rule in its own few words. A refresh draws the view with the day so far.
    const line = await eventually(
      async () => {
        await harness.chrome.locator(".refresh").click()
        await harness.chrome.waitForTimeout(600)
        return receipt(harness)
      },
      (text) => /^\d+ of \d+ passed your rules today\. Hidden: \d+ by topic politics\.$/.test(text),
      45_000,
    )
    const [passed, listed, hidden] = (line.match(/\d+/g) ?? []).map(Number)
    expect(hidden).toBeGreaterThanOrEqual(2)
    expect(passed).toBe(listed - hidden)
    expect(await harness.lens_text()).not.toContain("Senate debates the election budget")
    await harness.chat("/mirror")
    const reply = harness.chrome.locator(".message.moi", { hasText: "Today your sources showed you" })
    await expect(reply).toHaveCount(1, { timeout: 30_000 })
    const said = await reply.innerText()
    expect(said).toMatch(/^Today your sources showed you \d+ items\. \d+ passed your rules\./)
    expect(said).toContain("What your rules hid today:")
    expect(said).toMatch(new RegExp(`\\* feed: ${hidden} by topic politics`))
  } finally {
    await harness.close()
  }
})

test("a rule you just wrote strikes through the cards it takes, then they are gone", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("Senate debates the election budget") && text.includes("New laptop chip"))
    expect(await receipt(harness)).toBe("")
    await harness.chat("Hide politics")
    await expect(harness.chrome.locator(".message.moi .diff").first()).toContainText("+* Hide politics.")
    await harness.chrome.locator(".proposal_actions .confirm").click()
    // For a moment the cards the rule takes are still there, struck through.
    const struck = await eventually(
      () => harness.in_lenses<string>("Array.from(document.querySelectorAll('.card.gone .title'), (node) => node.textContent).join('|')").then((found) => found.join("|")),
      (text) => text.length > 0,
      20_000,
    )
    expect(struck).toContain("Senate debates the election budget")
    expect(struck).not.toContain("New laptop chip")
    const text = await eventually(() => harness.lens_text(), (found) => !found.includes("Senate debates the election budget"))
    expect(text).toContain("New laptop chip")
    expect(await harness.in_lenses<number>("document.querySelectorAll('.card.gone').length")).toEqual([0])
  } finally {
    await harness.close()
  }
})

test("a view is piled by topic or by person at a touch, each pile saying what it holds, with its file untouched", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("Senate debates the election budget") && text.includes("New laptop chip"))
    const before = harness.file("views/feed.md")
    const headings = () => harness.in_lenses<string>("Array.from(document.querySelectorAll('h2.group'), (heading) => heading.textContent).join('|')").then((found) => found.join("|"))
    expect(await headings()).toBe("")
    expect(await harness.click_lens('document.querySelector(".piles button[data-pile=topic]")')).not.toBeNull()
    const by_topic = await eventually(headings, (text) => /\d+ posts? from \d+ sites?/.test(text), 30_000)
    // The two feeds both carry politics: one pile, counted across both.
    expect(by_topic).toMatch(/politics\d+ posts from 2 sites/i)
    expect(await harness.in_lenses<string>("document.querySelector('.piles button[aria-pressed=true]')?.textContent ?? ''")).toEqual(["By topic"])
    await harness.chrome.waitForTimeout(500)
    expect(await harness.click_lens('document.querySelector(".piles button[data-pile=\'\']")')).not.toBeNull()
    await eventually(headings, (text) => text === "", 30_000)
    expect(await harness.lens_text()).toContain("New laptop chip")
    expect(harness.file("views/feed.md")).toBe(before)
  } finally {
    await harness.close()
  }
})
