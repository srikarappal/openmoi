// The library in the real app: browse files other people wrote, take one rule or a whole file, and be told when a
// file you took has changed. Nothing of yours changes before you confirm.
import { writeFileSync } from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

const QUIET = "# Quiet\n\n## Rules\n* Hide politics.\n* Less bragging.\n"
const INDEX = JSON.stringify({ entries: [{ name: "quiet", title: "Quiet", by: "a friend", about: "Less noise.", file: "quiet.md" }] })
const POLITICS = "Senate debates the election budget"

function feed(): string {
  return `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n* RSS: ${world.base_url}/rss/news.xml\n`
}

// Sends a command and gives the reply once it holds the words expected of it.
async function ask(harness: Harness, command: string, expected: string): Promise<string> {
  const replies = harness.chrome.locator(".message.moi", { hasText: expected })
  const before = await replies.count()
  await harness.chat(command)
  await expect(replies).toHaveCount(before + 1, { timeout: 30_000 })
  return replies.last().innerText()
}

async function confirm(harness: Harness): Promise<void> {
  await harness.chrome.locator(".proposal_actions .confirm").last().click()
}

test("one rule is taken out of a library file into the view you are on, and its cards go once you confirm", async () => {
  const harness = await Harness.launch(world, { views: { feed: feed() }, assets: { "library/index.json": INDEX, "library/quiet.md": QUIET } })
  try {
    await eventually(() => harness.lens_text(), (text) => text.includes("New laptop chip") && text.includes(POLITICS))
    const listed = await ask(harness, "/library", "The library, files other people wrote")
    expect(listed).toContain("quiet: Quiet, by a friend. Less noise.")
    const rules = await ask(harness, "/library rules quiet", "Quiet has 2 rules:")
    expect(rules).toContain("1. Hide politics.")
    await ask(harness, "/library rule quiet 1", '"Hide politics." from Quiet to the rules of Feed.')
    // Nothing is written yet: the change waits for you.
    expect(harness.file("views/feed.md")).toBe(feed())
    await confirm(harness)
    await eventually(() => harness.lens_text(), (text) => !text.includes(POLITICS) && text.includes("New laptop chip"))
    expect(harness.file("views/feed.md")).toContain("## Rules\n* Hide politics.")
    expect(harness.file("views/feed.md")).not.toContain("Less bragging")
  } finally {
    await harness.close()
  }
})

test("a file taken whole becomes a view, and a change by its writer is said and shown as a change to confirm", async () => {
  const first = await Harness.launch(world, { views: { feed: feed() }, assets: { "library/index.json": INDEX, "library/quiet.md": QUIET } })
  try {
    await eventually(() => first.lens_text(), (text) => text.includes("New laptop chip"))
    await ask(first, "/library take quiet", "Quiet as a new view, quiet.")
    await confirm(first)
    await expect(first.chrome.locator(".tab.view", { hasText: "Quiet" })).toHaveCount(1, { timeout: 30_000 })
    expect(first.file("views/quiet.md")).toBe(QUIET)
    expect(await ask(first, "/library", "The library, files other people wrote")).toContain("Yours as quiet, unchanged since you took it.")
  } finally {
    await first.close(true)
  }
  // Its writer adds a rule and takes one out; openMoi is opened again.
  writeFileSync(path.join(first.root, "assets", "library", "quiet.md"), "# Quiet\n\n## Rules\n* Hide politics.\n* No outrage.\n")
  const harness = await Harness.launch(world, { root: first.root })
  try {
    const notice = harness.chrome.locator(".notice", { hasText: "Quiet changed in the library since you took it: 1 rule added, 1 taken out." })
    await expect(notice).toHaveCount(1, { timeout: 45_000 })
    // Nothing of yours changed by itself.
    expect(harness.file("views/quiet.md")).toBe(QUIET)
    const offers = harness.chrome.locator(".message.moi", { hasText: "what changed in Quiet to Quiet: 1 rule added, 1 taken out." })
    await notice.getByRole("button", { name: "See what changed" }).click()
    await expect(offers).toHaveCount(1, { timeout: 30_000 })
    await confirm(harness)
    await eventually(async () => harness.file("views/quiet.md"), (text) => text.includes("* No outrage."))
    expect(harness.file("views/quiet.md")).toBe("# Quiet\n\n## Rules\n* Hide politics.\n* No outrage.\n")
    expect(await ask(harness, "/library", "The library, files other people wrote")).toContain("Yours as quiet, unchanged since you took it.")
  } finally {
    await harness.close()
  }
})
