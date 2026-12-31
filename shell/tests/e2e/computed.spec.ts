// What is worked out for an item beyond what it states, in the real app: the minutes from where it is to a place of
// yours (asked of the Mac helper, a stand in here) and the day something is due. The card shows it, the view is
// ordered by it, and a place nobody told openMoi about is asked for once.
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

const FAKE_HELPER = path.resolve(__dirname, "..", "..", "..", "fixtures", "fake_mac_helper.py")
const DESK = "525 Market St, San Francisco"
// Each card's title and its details line, in the order shown.
const CARDS = "Array.from(document.querySelectorAll('[data-item-id]'), (node) => [node.querySelector('.title')?.textContent ?? '', node.querySelector('.details')?.textContent ?? ''].join(' => ')).join('|')"
let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function apps_world(): string {
  const file = path.join(mkdtempSync(path.join(tmpdir(), "moi_apps_")), "apps.json")
  writeFileSync(file, JSON.stringify({ status: {}, grant: {} }))
  return file
}

function cards(harness: Harness): Promise<string> {
  return harness.in_lenses<string>(CARDS).then((found) => found.join("|"))
}

function record(native_id: string, title: string, minutes_ago: number) {
  return { native_id, url: `${world.base_url}/articles/${native_id}`, title, published_at: new Date(Date.now() - minutes_ago * 60_000).toISOString() }
}

function day(away: number): string {
  const found = new Date(Date.now() + away * 86_400_000)
  return `${found.getFullYear()}-${String(found.getMonth() + 1).padStart(2, "0")}-${String(found.getDate()).padStart(2, "0")}`
}

test("the commute to your desk is on each card and orders the view, once you say where the desk is", async () => {
  const apps = apps_world()
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Rules\n* Add the commute to my desk, shortest first.\n`
  const harness = await Harness.launch(world, { views: { feed }, env: { MOI_MAC_HELPER: FAKE_HELPER, MOI_FAKE_APPS: apps } })
  try {
    await eventually(() => cards(harness), (text) => text.includes("New laptop chip"))
    await expect(harness.chrome.locator(".notice", { hasText: 'openMoi does not know where "my desk" is. Say it once: /place desk' })).toHaveCount(1, { timeout: 30_000 })
    await harness.brain("/ingest", { source_id: "rss:tech", records: [record("f1", "Sunny flat in Mission District", 1), record("f2", "Loft in Noe Valley", 2)] })
    await harness.chat(`/place desk ${DESK}`)
    await expect(harness.chrome.locator(".message.moi", { hasText: `desk is ${DESK}. Rules may name it now` })).toHaveCount(1, { timeout: 30_000 })
    // The minutes are worked out in the background; a refresh then draws the view in the order the rule asks.
    const near = "Loft in Noe Valley".length - "Loft in ".length + DESK.length
    const far = "Sunny flat in Mission District".length - "Sunny flat in ".length + DESK.length
    await eventually(
      async () => {
        await harness.chrome.locator(".refresh").click()
        await harness.chrome.waitForTimeout(800)
        return cards(harness)
      },
      (text) => text.includes(`commute ${near} min`) && text.includes(`commute ${far} min`),
      60_000,
    )
    const shown = (await cards(harness)).split("|")
    expect(shown.slice(0, 2)).toEqual([`Loft in Noe Valley => commute ${near} min`, `Sunny flat in Mission District => commute ${far} min`])
    // What names no place keeps its card, after the rest, with nothing made up.
    expect(shown.slice(2).every((card) => !card.includes("commute"))).toBe(true)
    expect(shown.length).toBeGreaterThan(4)
    await expect(harness.chrome.locator(".notice", { hasText: "does not know where" })).toHaveCount(0)
    // Only the two places went to the map, and nothing but travel was asked of the helper.
    const asked = readFileSync(`${apps}.log`, "utf-8").trim().split("\n").map((line) => JSON.parse(line) as { command: string; args: Record<string, string> })
    const travels = asked.filter((call) => call.command === "travel")
    expect(travels.map((call) => call.args.from).sort()).toEqual(["Mission District", "Noe Valley"])
    expect(travels.every((call) => call.args.to === DESK && Object.keys(call.args).sort().join() === "by,from,to")).toBe(true)
    expect(harness.file("memory/places.md")).toContain(`* desk: ${DESK}`)
  } finally {
    await harness.close()
  }
})

test("the day something is due is on its card, soonest first, and what is far off is hidden", async () => {
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Rules\n* Show when it is due, soonest first.\n* Hide what is due in more than 30 days.\n`
  const harness = await Harness.launch(world, { views: { feed } })
  try {
    await eventually(() => cards(harness), (text) => text.includes("New laptop chip"))
    await harness.brain("/ingest", {
      source_id: "rss:tech",
      records: [record("b1", `Water bill, pay by ${day(12)}`, 1), record("b2", `Tax form, file by ${day(3)}`, 2), record("b3", `Passport, renew by ${day(200)}`, 3)],
    })
    const text = await eventually(
      async () => {
        await harness.chrome.locator(".refresh").click()
        await harness.chrome.waitForTimeout(800)
        return cards(harness)
      },
      (found) => found.includes("in 3 days") && found.includes("in 12 days"),
      60_000,
    )
    const shown = text.split("|")
    expect(shown[0]).toMatch(/^Tax form, file by \d{4}-\d{2}-\d{2} => due [A-Z][a-z]{2} \d{1,2}, in 3 days$/)
    expect(shown[1]).toMatch(/^Water bill, pay by \d{4}-\d{2}-\d{2} => due [A-Z][a-z]{2} \d{1,2}, in 12 days$/)
    expect(text).not.toContain("Passport")
    expect(text).toContain("New laptop chip")
  } finally {
    await harness.close()
  }
})
