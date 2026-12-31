// The lock in the real app: openMoi held to one view until this Mac's owner opens it. Nothing changes the view or
// leads out of it, its time for the day cannot be stretched, and quitting and opening again changes none of that.
import { mkdtempSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

const FAKE_HELPER = path.resolve(__dirname, "..", "..", "..", "fixtures", "fake_mac_helper.py")

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

// The fake Mac: who is at it ("yes" its owner, "no" someone else, "none" a Mac that cannot ask) is kept in a file.
function mac(owner: string): string {
  const file = path.join(mkdtempSync(path.join(tmpdir(), "moi-lock-")), "apps.json")
  writeFileSync(file, JSON.stringify({ owner }))
  return file
}

function views(): Record<string, string> {
  return {
    feed: `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/news.xml\n`,
    kids: `# Kids\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Time\n* A visit lasts 1 minute.\n`,
  }
}

async function said(harness: Harness, command: string, expected: string): Promise<void> {
  const replies = harness.chrome.locator(".message.moi", { hasText: expected })
  const before = await replies.count()
  await harness.chat(command)
  await expect(replies).toHaveCount(before + 1, { timeout: 30_000 })
}

test("a lock holds openMoi to a view through its day's time and a restart, and opens only for the Mac's owner", async () => {
  test.setTimeout(180_000)
  const owner = mac("no")
  // A minute is twelve seconds here, so the one minute visit ends while the test watches.
  const env = { MOI_MAC_HELPER: FAKE_HELPER, MOI_FAKE_APPS: owner, MOI_MINUTE_MS: "12000" }
  const first = await Harness.launch(world, { views: views(), env })
  try {
    await first.chrome.locator(".choice", { hasText: "Kids" }).click()
    await eventually(() => first.lens_text(), (text) => text.includes("New laptop chip"))
    await said(first, "/lock", "openMoi is locked to Kids.")
    // Only the locked view is offered: no other view, no new one, no address to type.
    await expect(first.chrome.locator(".tab.view")).toHaveText(["Kids"])
    await expect(first.chrome.locator(".tab.add_view")).toHaveCount(0)
    await expect(first.chrome.locator(".address")).toHaveCount(0)
    await expect(first.chrome.locator(".lock_chip")).toContainText("Locked to Kids")
    // What would change the view is refused, in the chat and in the file.
    const refused = first.chrome.locator(".notice", { hasText: "Kids is locked: that needs this Mac's owner." })
    await first.chrome.locator(".composer input").fill("more cartoons, no science")
    await first.chrome.locator(".composer input").press("Enter")
    await expect(refused).toHaveCount(1)
    await first.chrome.locator(".composer input").fill("/file")
    await first.chrome.locator(".composer input").press("Enter")
    await expect(first.chrome.locator(".file_sheet")).toHaveCount(0)
    expect(first.file("views/kids.md")).toBe(views().kids)
    // Someone who is not the owner asks to unlock: it stays locked.
    await first.chrome.locator(".lock_chip button").click()
    await expect(first.chrome.locator(".message.moi", { hasText: "Kids stays locked: this Mac's owner did not say yes." })).toHaveCount(1, { timeout: 30_000 })
    await expect(first.chrome.locator(".lock_chip")).toHaveCount(1)
    // The minute ends: the stop screen holds, with no way on but the owner.
    await expect(first.chrome.locator(".stop h1")).toContainText("Your 1 minute in Kids is up.", { timeout: 60_000 })
    await expect(first.chrome.locator(".stop_actions button")).toHaveText(["Unlock"])
  } finally {
    await first.close(true)
  }
  // Quit and opened again the same day: still locked to Kids, and the day's time is still used.
  const again = await Harness.launch(world, { root: first.root, env })
  try {
    await expect(again.chrome.locator(".stop h1")).toContainText("Your 1 minute in Kids is up.", { timeout: 45_000 })
    await expect(again.chrome.locator(".tab.view")).toHaveText(["Kids"])
    await expect(again.chrome.locator(".gate")).toHaveCount(0)
    // The owner is at the Mac now: the lock opens and everything is back.
    writeFileSync(owner, JSON.stringify({ owner: "yes" }))
    await again.chrome.locator(".stop_actions button", { hasText: "Unlock" }).click()
    await expect(again.chrome.locator(".message.moi", { hasText: "Kids is unlocked." })).toHaveCount(1, { timeout: 30_000 })
    await expect(again.chrome.locator(".lock_chip")).toHaveCount(0)
    await expect(again.chrome.locator(".tab.view")).toHaveText(["Feed", "Kids"])
    await expect(again.chrome.locator(".address")).toHaveCount(1)
    await expect(again.chrome.locator(".stop")).toHaveCount(0)
    expect(again.files_in(".moi")).not.toContain("lock.json")
  } finally {
    await again.close()
  }
})

test("openMoi makes no lock on a Mac that could not open it again", async () => {
  const harness = await Harness.launch(world, { views: { feed: views().feed }, env: { MOI_MAC_HELPER: FAKE_HELPER, MOI_FAKE_APPS: mac("none") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("Local bakery wins national prize"))
    await said(harness, "/lock", "openMoi will not make a lock it cannot open")
    await expect(harness.chrome.locator(".lock_chip")).toHaveCount(0)
    expect(harness.files_in(".moi")).not.toContain("lock.json")
  } finally {
    await harness.close()
  }
})
