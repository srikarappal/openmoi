// A view's own file in the real app: shown and edited in the side panel, and followed as it is saved from anywhere.
import { renameSync, writeFileSync } from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

function feed(rules: string): string {
  return `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n\n## Rules\n${rules}`
}

const POLITICS = "Senate debates the election budget"

test("/file shows the view's own file; a rule typed there and saved takes its cards, with no Refresh", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip") && text.includes(POLITICS))
    await harness.chat("/file")
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("The file of Feed is open above")
    const editor = harness.chrome.locator(".file_sheet textarea")
    await expect(editor).toHaveValue(feed(""))
    await expect(harness.chrome.locator(".file_actions button", { hasText: "Save" })).toBeDisabled()
    // A rule is typed into the file and saved.
    await editor.fill(feed("* Hide politics.\n"))
    await expect(harness.chrome.locator(".file_note")).toHaveText("Edited, not saved yet.")
    await harness.chrome.locator(".file_actions button", { hasText: "Save" }).click()
    await eventually(() => harness.lens_text(), (text) => !text.includes(POLITICS) && text.includes("New laptop chip"))
    expect(harness.file("views/feed.md")).toBe(feed("* Hide politics.\n"))
    await expect(harness.chrome.locator(".file_note")).toContainText("Saved.")
    await expect(harness.chrome.locator(".file_actions button", { hasText: "Save" })).toBeDisabled()
    // Nothing is left beside the file, and no Refresh was pressed.
    expect(harness.files_in("views")).toEqual(["feed.md"])
  } finally {
    await harness.close()
  }
})

test("a view's file saved from another editor is followed as it is saved, and the open editor shows it", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed("* Hide politics.\n") } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip") && !text.includes(POLITICS))
    await harness.chat("/file")
    const editor = harness.chrome.locator(".file_sheet textarea")
    await expect(editor).toHaveValue(feed("* Hide politics.\n"))
    // Another editor writes into the file: the rule is cut out of it.
    harness.write("views/feed.md", feed(""))
    await eventually(() => harness.lens_text(), (text) => text.includes(POLITICS))
    await expect(editor).toHaveValue(feed(""))
    // An editor that saves by putting a new file in the old one's place is followed just the same, and again after it.
    const temporary = path.join(harness.home, "views", ".feed.md.swap")
    writeFileSync(temporary, feed("* Hide politics.\n"))
    renameSync(temporary, path.join(harness.home, "views", "feed.md"))
    await eventually(() => harness.lens_text(), (text) => !text.includes(POLITICS) && text.includes("New laptop chip"))
    await expect(editor).toHaveValue(feed("* Hide politics.\n"))
    harness.write("views/feed.md", feed(""))
    await eventually(() => harness.lens_text(), (text) => text.includes(POLITICS))
    // While you are typing, a save from elsewhere never takes your words: it is said, and Load takes the file's text.
    await editor.fill(feed("* More science.\n"))
    harness.write("views/feed.md", feed("* Hide politics.\n"))
    await expect(harness.chrome.locator(".file_note")).toContainText("changed on disk", { timeout: 20_000 })
    await expect(editor).toHaveValue(feed("* More science.\n"))
    await harness.chrome.locator(".file_actions button", { hasText: "Load" }).click()
    await expect(editor).toHaveValue(feed("* Hide politics.\n"))
  } finally {
    await harness.close()
  }
})
