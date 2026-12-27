import { expect, test } from "@playwright/test"
import { FakeWorld, Harness } from "./harness"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("first launch tests a model, previews an RSS rule and opens the saved grid", async () => {
  let app = await Harness.launch(world, { views: {} })
  const page = app.chrome
  try {
    await expect(page.getByText("your internet?")).toBeVisible()
    await page.getByText("See an example").click()
    // The first sample is a mailbox: its rule keeps what people wrote, so the promotion shows only on the site's side.
    const promotion = page.getByText("48 hours only: everything 30% off")
    await expect(promotion).toHaveCount(1)
    await page.getByRole("checkbox").uncheck()
    await expect(promotion).toHaveCount(2)
    // Every sample is drawn the same way: a feed, a timeline and a store search are one click apart.
    const samples = page.getByRole("group", { name: "Sample pages" })
    await expect(samples.getByRole("button")).toHaveText(["Mail", "Facebook", "X", "Instagram", "Shopping"])
    await samples.getByRole("button", { name: "Instagram" }).click()
    await page.getByRole("checkbox").check()
    await expect(page.getByText("Wait for the ending")).toHaveCount(1)
    await expect(page.getByText("First ride on the cargo bike")).toHaveCount(2)
    await samples.getByRole("button", { name: "Shopping" }).click()
    await expect(page.getByText("Orbit Pro 16")).toHaveCount(1)
    await page.getByText("Get started").click()
    await page.getByText("Test and connect").click()
    await expect(page.getByText("RSS feed", { exact: true })).toBeVisible({ timeout: 5000 })
    const calls = await world.model_calls("connection_test")
    expect(calls.at(-1)?.payload.messages).toEqual([{ role: "user", content: "Reply with the word ready." }])
    await page.getByText("RSS feed", { exact: true }).click()
    await page.getByLabel("Source address").fill(world.base_url + "/rss/tech.xml")
    await page.getByText("Read feed").click()
    await expect(page.locator(".result_items")).toContainText("New laptop chip")
    await page.getByRole("button", { name: "Personalize" }).click()
    await page.getByLabel("Word or phrase").fill("election")
    await page.getByText("Preview rule").click()
    await page.getByText("See 1 hidden").click()
    await expect(page.locator(".result_items")).toContainText("Election results")
    await page.getByText("Undo").click()
    await expect(page.getByText("See 1 hidden")).toHaveCount(0)
    await page.getByLabel("Word or phrase").fill("election")
    await page.getByText("Preview rule").click()
    await expect(page.getByText("Keep rule")).toBeVisible()
    await page.getByText("Keep rule").click()
    await page.getByLabel("View name").fill("My reading room")
    await page.getByText("Grid").click()
    await page.getByText("Save view").click()
    await expect(page.getByText("Open view")).toBeVisible()
    await page.getByText("Open view").click()
    await expect(page.locator(".tab.view.active")).toHaveText("My reading room")
    await expect.poll(() => app.lens_text()).toContain("New laptop chip")
    expect(await app.lens_text()).not.toContain("Election results")
    expect(await app.in_lenses("document.body.dataset.layout")).toContain("grid")
    expect(app.file("views/feed.md")).toContain('Hide items containing "election"')
    expect(await app.brain("/setup")).toBe(false)
    await app.close(true)
    app = await Harness.launch(world, { root: app.root })
    await expect(app.chrome.locator(".tab.view.active")).toHaveText("My reading room")
    await expect.poll(() => app.lens_text()).toContain("New laptop chip")
    expect(await app.lens_text()).not.toContain("Election results")
    expect(await app.in_lenses("document.body.dataset.layout")).toContain("grid")
  } finally {
    await app.close()
  }
})

test("existing workspace can add a page and return to the original without changing Feed", async () => {
  const app = await Harness.launch(world)
  const page = app.chrome
  try {
    await page.getByLabel("Set up a view").click()
    await page.getByText("Get started").click()
    await page.getByText("Set up later").click()
    await page.getByLabel("Source address").fill(world.page("x_login.html"))
    await page.getByText("Open site").click()
    await page.getByText("Use this page").click()
    await expect(page.getByRole("alert")).toContainText("Finish signing in")
    await page.getByText("Back").click()
    await page.getByLabel("Source address").fill(world.page("listing.html"))
    await page.getByText("Open site").click()
    await page.getByText("Use this page").click()
    await expect(page.locator(".result_items")).toContainText("SQLite")
    await page.getByText("View original").click()
    await page.locator(".site_reader").getByRole("button", { name: "Back" }).click()
    await page.getByText("Personalize", { exact: true }).click()
    await page.getByText("Keep all").click()
    await page.getByLabel("View name").fill("Bookmarks")
    await page.getByText("Save view").click()
    await page.getByText("Add another source").click()
    await expect(page.locator(".tab.view.active")).toHaveText("Bookmarks")
    await expect(page.locator(".composer input")).toHaveValue("/sources ")
    expect(app.file("views/feed.md")).toContain("# Feed")
  } finally {
    await app.close()
  }
})

test("compare prices on a listing and cancel without saving the draft", async () => {
  const app = await Harness.launch(world)
  const page = app.chrome
  try {
    await page.getByLabel("Set up a view").click()
    await page.getByText("Get started").click()
    await page.getByText("Test and connect").click()
    await page.getByLabel("Source address").fill(world.page("shop.html"))
    await page.getByText("Open site").click()
    await page.getByText("Use this page").click()
    await expect(page.locator(".result_items")).toContainText("$52.10")
    await page.getByRole("button", { name: "Personalize" }).click()
    await page.getByLabel("Maximum price in dollars").fill("40")
    await page.getByText("Preview rule").click()
    await expect(page.getByText("Keep rule")).toBeVisible()
    await expect(page.locator(".result_items")).not.toContainText("$52.10")
    await expect(page.locator(".result_items")).toContainText("$39.00")
    await page.getByText("Cancel").click()
    await expect(page.locator(".tab.view")).toHaveText("Feed")
  } finally {
    await app.close()
  }
})

test("a forum's posts are offered a score filter and show their score on each card", async () => {
  const app = await Harness.launch(world)
  const page = app.chrome
  try {
    await page.getByLabel("Set up a view").click()
    await page.getByText("Get started").click()
    await page.getByText("Set up later").click()
    await page.getByLabel("Source address").fill(world.page("forum.html"))
    await page.getByText("Open site").click()
    await page.getByText("Use this page").click()
    await expect(page.locator(".result_items")).toContainText("my first sourdough loaf")
    await page.getByRole("button", { name: "Personalize" }).click()
    // What these posts state decides what is offered: a score and a comment count, no price.
    await expect(page.locator("select option")).toHaveText(["Hide items containing", "Hide scores below", "Hide comment counts below"])
    await expect(page.locator("select")).toHaveValue("score:below")
    await page.getByLabel("Minimum score").fill("100")
    await page.getByText("Preview rule").click()
    await expect(page.getByText("Keep rule")).toBeVisible()
    await expect(page.locator(".result_items")).not.toContainText("Is this crumb normal?")
    await expect(page.locator(".result_items")).toContainText("A rye starter")
    await page.getByText("Keep rule").click()
    await expect(page.getByText("Show comment count on each card")).toBeVisible()
    await page.getByLabel("Show score on each card").check()
    await expect(page.locator(".result_items")).toContainText("512 points")
    await page.getByLabel("View name").fill("Bakers")
    await page.getByText("Save view").click()
    await page.getByText("Open view").click()
    await expect(page.locator(".tab.view.active")).toHaveText("Bakers")
    await expect.poll(() => app.lens_text()).toContain("512 points")
    expect(await app.lens_text()).not.toContain("Is this crumb normal?")
    expect(await app.in_lenses("document.body.dataset.details")).toContain("score=points")
    expect(app.file("views/my_bakers.md")).toContain("Hide scores below 100")
    expect(app.file("views/my_bakers.md")).toContain("List with score on each card")
  } finally {
    await app.close()
  }
})
