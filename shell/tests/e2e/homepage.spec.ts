import { expect, test } from "@playwright/test"
import { FakeWorld, Harness } from "./harness"

test("an existing shopping list keeps the complete thumbnail and fits multiple prices", async () => {
  const world = await FakeWorld.start()
  const views = { feed: "# Feed\n", shop: "# My shortlist\n\n## Sources\n* RSS: " + world.base_url + "/rss/tech.xml\n" }
  const files = {
    ".moi/lenses/shop/v1.html": '<body data-layout="list">',
    ".moi/lenses/shop/current.json": JSON.stringify({ version: 1, layout_hash: null }),
  }
  const app = await Harness.launch(world, { views, files })
  try {
    const records = ["Work laptop", "Travel laptop", "Studio laptop"].map((title, index) => ({
      title, kind: "product", url: world.page("product" + index), image_url: world.base_url + "/images/art/gadgets.png",
      "extra.price_text": "$" + (800 + index * 100),
    }))
    await app.brain("/ingest", { source_id: "rss:tech", records })
    await app.chrome.locator(".tab.view", { hasText: "My shortlist" }).click()
    await expect.poll(() => app.lens_text()).toContain("Travel laptop")
    await expect.poll(() => app.in_lenses(`document.querySelector(".masthead h1")?.textContent`)).toContain("My shortlist")
    await expect.poll(() => app.in_lenses(`[...document.querySelectorAll(".price")].filter(price => price.getBoundingClientRect().bottom <= innerHeight).length >= 2`))
      .toContain(true)
    await expect.poll(() => app.in_lenses(`
      [...document.querySelectorAll(".product .thumb")].filter(image =>
        image.naturalWidth > 0 && getComputedStyle(image).objectFit === "contain" && image.width <= 224 && image.height <= 156
      ).length
    `)).toContain(3)
  } finally {
    await app.close()
    world.stop()
  }
})
