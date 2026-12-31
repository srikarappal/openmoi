// A site with a reader of its own, in the real app: its feed is JSON its page fetches, no post has a link in the page,
// and openMoi reads it as you would see it, with no model asked how the page is built.
import { readFileSync } from "node:fs"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

// The site policy as openMoi ships it: it says which sites are read from the JSON their own pages fetch.
const SHIPPED_POLICY = readFileSync(path.resolve(__dirname, "..", "..", "..", "policy", "sites.json"), "utf-8")

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("a video site's Following page is read from the JSON it fetches, each post with a link the site would give it", async () => {
  const port = new URL(world.base_url).port
  // The site's name leads to the fake world on this machine: nothing leaves it.
  const switches = ["--host-resolver-rules=MAP www.tiktok.com 127.0.0.1"]
  const clips = `# Clips\n\n## Sources\n* Page: http://www.tiktok.com:${port}/following\n`
  const harness = await Harness.launch(world, { views: { clips }, switches, assets: { "policy/sites.json": SHIPPED_POLICY }, env: { MOI_MEDIA_LOOPBACK: "1", MOI_READ_WITH: "" } })
  try {
    // The first fetch holds four posts; the rest come as openMoi scrolls the page.
    const text = await eventually(() => harness.lens_text(), (found) => found.includes("Clip number 0") && found.includes("Clip number 11"), 90_000)
    expect(text).toContain("Maker 1")
    const stored = await harness.brain<{ items: Array<{ item: { url: string; author_handle: string | null; extra: Record<string, string> } }> }>("/view/clips", { exclude_ids: [], limit: 40 })
    const urls = stored.items.map((entry) => entry.item.url)
    expect(urls).toHaveLength(12)
    // No post has a link in the page or in the JSON: each is made from the maker and the id, as the site makes it.
    expect(urls).toContain("https://www.tiktok.com/@maker0/video/7300000000000000000")
    expect(new Set(urls).size).toBe(12)
    // What the site was paid to show says so.
    expect(stored.items.filter((entry) => entry.item.extra.sponsored === "Sponsored").map((entry) => entry.item.url)).toEqual(["https://www.tiktok.com/@maker1/video/7300000000000000001"])
    // No model was asked how the page is built, and none to check such an answer.
    expect(await world.model_calls("extractor")).toEqual([])
    expect(await world.model_calls("oracle")).toEqual([])
    // The page was opened once and its JSON fetched by the page itself, three times for twelve posts.
    expect((await world.hits("/api/following/item_list")).length).toBe(3)
  } finally {
    await harness.close()
  }
})
