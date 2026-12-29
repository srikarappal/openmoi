// The Keep setting in the real app: nothing openMoi read is deleted until you choose a number of days on the slider
// and press its button. What you opened is never taken.
import { execFileSync } from "node:child_process"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

interface Report {
  keep_days: number | null
}

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

// Makes stored items look as if no source had listed them for some days, the way they would be after that long.
function age(harness: Harness, item_ids: string[], days: number): void {
  const then = new Date(Date.now() - days * 86_400_000).toISOString().replace("Z", "+00:00")
  const ids = item_ids.map((item_id) => `'${item_id}'`).join(", ")
  execFileSync("/usr/bin/sqlite3", [path.join(harness.home, ".moi", "openmoi.db"), `UPDATE items SET fetched_at = '${then}', listed_at = '${then}' WHERE item_id IN (${ids})`])
}

async function found(harness: Harness, words: string): Promise<number> {
  return (await harness.brain<unknown[]>(`/search?q=${encodeURIComponent(words)}`)).length
}

test("what was read is kept forever until you choose days on the slider and press its button", async () => {
  const harness = await Harness.launch(world)
  const sheet = harness.chrome.locator(".keep_sheet")
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip"))
    const records = [
      { native_id: "tide", url: "https://x.com/z/status/901", text: "An ancient post about tidepools" },
      { native_id: "moss", url: "https://x.com/z/status/902", text: "An ancient post about mosses, which you opened" },
    ]
    const { items } = await harness.brain<{ items: Array<{ item_id: string }> }>("/ingest", { source_id: "x", records })
    const [tide, moss] = items.map((item) => item.item_id)
    await harness.brain("/events", { events: [{ view_id: "feed", item_id: moss, event_kind: "open" }] })
    age(harness, [tide, moss], 45)

    // Forever is how openMoi starts: a refresh takes nothing, however old.
    await harness.chrome.locator("button.action.refresh").click()
    await harness.chat("/keep")
    await expect(sheet.locator("h2")).toHaveText("Forever")
    await expect(sheet.locator(".keep_now")).toHaveText("This is what openMoi does now.")
    await expect(sheet.locator(".keep_sizes .total dt")).toHaveText("On this Mac now")
    expect(await found(harness, "tidepools")).toBe(1)
    const before = await harness.brain<Report>("/storage")
    expect(before.keep_days).toBeNull()

    // The slider only shows what a choice would mean: three stops along is 30 days, with what would go.
    const slider = sheet.locator('input[type="range"]')
    await slider.focus()
    for (const _ of [90, 60, 30]) await slider.press("ArrowRight")
    await expect(sheet.locator("h2")).toHaveText("30 days")
    await expect(slider).toHaveAttribute("aria-valuetext", "30 days")
    await expect(sheet.locator(".keep_effects li").first()).toHaveText("Whatever no site has listed for 30 days is deleted for good. It cannot be brought back.")
    await expect(sheet.locator(".keep_now")).toHaveText("1 item older than that goes now.")
    expect(await found(harness, "tidepools")).toBe(1)
    expect((await harness.brain<Report>("/storage")).keep_days).toBeNull()

    // The button is what deletes: the post never opened goes, the one you opened stays.
    await sheet.locator(".keep_apply.deletes").click()
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("Deleted 1 item older than 30 days.")
    await expect(sheet.locator(".keep_now")).toHaveText("This is what openMoi does now.")
    expect(await found(harness, "tidepools")).toBe(0)
    expect(await found(harness, "mosses")).toBe(1)
    expect((await harness.brain<Report>("/storage")).keep_days).toBe(30)
    expect(JSON.parse(harness.file(".moi/config.json")).keep_days).toBe(30)

    // Back to forever with one press; the sheet closes.
    await slider.press("Home")
    await expect(sheet.locator("h2")).toHaveText("Forever")
    await sheet.locator(".keep_apply").click()
    await expect(harness.chrome.locator(".message.moi").last()).toHaveText("Kept forever from here on: nothing openMoi reads is deleted.")
    expect(JSON.parse(harness.file(".moi/config.json")).keep_days).toBeNull()
    await sheet.locator(".keep_heading button").click()
    await expect(sheet).toHaveCount(0)
  } finally {
    await harness.close()
  }
})
