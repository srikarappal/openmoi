// Any form you can name, in the real app. /as a newspaper has the model write a lens for that form once; every gate
// tests it, the brain keeps it for the view and the view is drawn by it. Asking again loads what was kept, with no
// model. /as cards goes back. A view whose own file names a form opens that way.
import { existsSync, readFileSync } from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually, fixture_view } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

async function feed_loaded(harness: Harness): Promise<void> {
  await eventually(
    () => harness.lens_text(),
    (text) => text.includes("New laptop chip"),
  )
}

async function forms_written(): Promise<number> {
  return (await world.model_calls("form_lens")).length
}

function said(harness: Harness, text: string | RegExp) {
  return harness.chrome.locator(".message.moi", { hasText: text })
}

test("/as a newspaper writes the form once, draws the view by it, opens at once the next time and /as cards goes back", async () => {
  const harness = await Harness.launch(world, { vision: true })
  try {
    await feed_loaded(harness)
    const before = await forms_written()
    await harness.chat("/as a newspaper")
    await expect(said(harness, "Drawing feed as a newspaper: the model writes that form once")).toHaveCount(1, { timeout: 30_000 })
    await expect(said(harness, /is drawn as a newspaper now\. \/as cards goes back\./)).toHaveCount(1, { timeout: 60_000 })
    // The same items, drawn by the lens written for the form.
    await eventually(
      () => harness.lens_text(),
      (text) => text.includes("Form: a newspaper") && text.includes("New laptop chip"),
    )
    expect(await forms_written()).toBe(before + 1)
    // Kept for the view, beside its own look, which nobody touched.
    const folder = path.join(harness.home, ".moi", "lenses", "feed@as_newspaper")
    expect(existsSync(path.join(folder, "v1.html"))).toBe(true)
    expect(JSON.parse(readFileSync(path.join(folder, "current.json"), "utf-8"))).toMatchObject({ version: 1, layout_hash: expect.stringMatching(/^[0-9a-f]{16}$/) })
    expect(existsSync(path.join(harness.home, ".moi", "lenses", "feed", "v1.html"))).toBe(false)

    await harness.chat("/as cards")
    await expect(said(harness, /is back to its cards\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(
      () => harness.lens_text(),
      (text) => !text.includes("Form:") && text.includes("New laptop chip"),
    )
    await harness.chat("/as cards")
    await expect(said(harness, /shows its cards already\./)).toHaveCount(1, { timeout: 30_000 })

    // The same form in other words: it opens from what was kept, and no model hears of it.
    await harness.chat("/as Newspaper")
    await expect(said(harness, /is drawn as Newspaper now\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(
      () => harness.lens_text(),
      (text) => text.includes("Form: a newspaper") && text.includes("New laptop chip"),
    )
    expect(await forms_written()).toBe(before + 1)
    await expect(said(harness, /^Drawing feed as/)).toHaveCount(1)
    // Nothing the chat heard counts seconds.
    expect((await harness.chrome.locator(".message.moi").allTextContents()).join(" ")).not.toMatch(/\d+ (s|min)\b/)
  } finally {
    await harness.close()
  }
})

test("a form that never passes its tests leaves the view as it was and says why", async () => {
  const harness = await Harness.launch(world)
  try {
    await feed_loaded(harness)
    await harness.chat("/as a BROKEN comic")
    await expect(said(harness, /^feed as a BROKEN comic did not work after 3 tries \(.+\)\. It stays as it is\./)).toHaveCount(1, { timeout: 90_000 })
    const text = await harness.lens_text()
    expect(text).toContain("New laptop chip")
    expect(text).not.toContain("Form:")
    expect(existsSync(path.join(harness.home, ".moi", "lenses", "feed@as_broken_comic"))).toBe(false)
  } finally {
    await harness.close()
  }
})

test("a view whose own file names a form is drawn that way, and still is after a restart with no model asked", async () => {
  const feed = `${fixture_view("feed", world.base_url).trimEnd()}\n\n## Form\n* A newspaper\n`
  const first = await Harness.launch(world, { views: { feed } })
  const root = first.root
  let before = 0
  try {
    await expect(said(first, /is drawn as A newspaper now\./)).toHaveCount(1, { timeout: 90_000 })
    await eventually(
      () => first.lens_text(),
      (text) => text.includes("Form: A newspaper") && text.includes("New laptop chip"),
    )
    before = await forms_written()
  } finally {
    await first.close(true)
  }
  const again = await Harness.launch(world, { root })
  try {
    await eventually(
      () => again.lens_text(),
      (text) => text.includes("Form: A newspaper") && text.includes("New laptop chip"),
    )
    expect(await forms_written()).toBe(before)
    await expect(said(again, /^Drawing feed as/)).toHaveCount(0)
    // Your ask wins over the file for as long as openMoi runs.
    await again.chat("/as cards")
    await expect(said(again, /is back to its cards\./)).toHaveCount(1, { timeout: 30_000 })
    await eventually(
      () => again.lens_text(),
      (text) => !text.includes("Form:") && text.includes("New laptop chip"),
    )
  } finally {
    await again.close()
  }
})
