// M1 exit criteria in the real app: one Feed from X, YouTube and RSS; open original; events recorded.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"

interface Debug {
  store: { items: Record<string, number>; events: Record<string, number> }
  sources: Record<string, string>
}

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("feed merges X, YouTube and RSS, opens originals and records events", async () => {
  const harness = await Harness.launch(world)
  try {
    await expect(harness.chrome.locator("button.tab.view.active")).toHaveText("Feed")
    const started = Date.now()
    const text = await eventually(
      () => harness.lens_text(),
      (value) => ["New laptop chip", "Why the sky is blue", "Post number 0 from maya"].every((needle) => value.includes(needle)),
    )
    expect(text).toContain("New laptop chip doubles battery life")
    expect(text).toContain("Why the sky is blue, really")
    expect(text).toContain("Post number 0 from maya")
    console.log(`all three sources visible after ${Date.now() - started} ms`)

    const debug = await eventually(
      () => harness.brain<Debug>("/debug"),
      (value) => (value.store.items.x ?? 0) >= 15,
      20_000,
    )
    expect(debug.store.items.x).toBeGreaterThanOrEqual(15)
    expect(debug.store.items["rss:tech"]).toBe(5)
    expect(debug.store.items["youtube:veritasium"]).toBe(3)

    const seen = await eventually(
      () => harness.brain<Debug>("/debug"),
      (value) => (value.store.events.seen ?? 0) > 0,
      15_000,
    )
    expect(seen.store.events.seen).toBeGreaterThan(0)

    const unclicked = await harness.in_lenses<number>(`(() => { moi.open(document.querySelector("[data-item-id]").dataset.itemId); return 1 })()`)
    expect(unclicked).toEqual([1])
    await expect(harness.chrome.locator(".tab.web")).toHaveCount(0)
    const clicked = await harness.click_lens(`[...document.querySelectorAll("[data-item-id]")].find((node) => node.innerText.includes("New laptop chip"))`)
    expect(clicked).toMatch(/^[0-9a-f]{32}$/)
    await expect(harness.chrome.locator(".tab.web.active")).toHaveCount(1)
    await expect(harness.chrome.locator(".address input")).toHaveValue(new RegExp(`${world.base_url}/articles/tech1`))
    const opened = await eventually(
      () => harness.brain<Debug>("/debug"),
      (value) => value.store.events.open === 1,
    )
    expect(opened.store.events.open).toBe(1)

    await harness.chrome.locator("button.close").click()
    await expect(harness.chrome.locator(".tab.web")).toHaveCount(0)
    await expect(harness.chrome.locator("button.tab.view.active")).toHaveText("Feed")
  } finally {
    await harness.close()
  }
})

test("a login wall stops reading X and asks you, while other sources still load", async () => {
  const harness = await Harness.launch(world, { x_page: "x_login.html" })
  try {
    await expect(harness.chrome.locator(".notice").first()).toContainText("X needs you", { timeout: 45_000 })
    const text = await eventually(
      () => harness.lens_text(),
      (value) => value.includes("New laptop chip"),
    )
    expect(text).not.toContain("Post number")
    await harness.in_lenses("window.scrollTo(0, document.body.scrollHeight)")
    await expect.poll(() => harness.lens_text()).toContain("Sign in to X")
    await expect(harness.chrome.locator(".status.idle")).toBeVisible()
    await expect(harness.chrome.locator(".notice_actions").first()).toBeInViewport({ ratio: 1 })

    await harness.chat("/help")
    await harness.chat("/help")
    const messages = harness.chrome.locator(".messages")
    expect(await messages.evaluate(list => list.scrollHeight > list.clientHeight)).toBe(true)
    await messages.evaluate(list => { list.scrollTop = 50 })
    const heading = harness.chrome.locator(".chat_heading")
    const composer = harness.chrome.locator(".composer")
    const idle_heading = await heading.boundingBox()
    const idle_composer = await composer.boundingBox()
    await harness.chrome.locator(".refresh").click()
    await expect(harness.chrome.locator(".activity", { hasText: "Reading X" })).toBeInViewport({ ratio: 1 })
    await expect(harness.chrome.locator(".activity", { hasText: "Updating Feed" })).toBeInViewport({ ratio: 1 })
    await expect(harness.chrome.locator(".notice_actions").first()).toBeInViewport({ ratio: 1 })
    expect(await heading.boundingBox()).toEqual(idle_heading)
    expect(await composer.boundingBox()).toEqual(idle_composer)
    await expect(harness.chrome.locator(".status.idle")).toBeVisible({ timeout: 45_000 })
    expect(await heading.boundingBox()).toEqual(idle_heading)
    expect(await composer.boundingBox()).toEqual(idle_composer)
    expect(await messages.evaluate(list => list.scrollTop)).toBe(50)
    await harness.chrome.locator(".notice button", { hasText: "Sign in here" }).click()
    await expect(harness.chrome.locator(".tab.web.active")).toHaveCount(1)
    await expect(harness.chrome.locator(".address input")).toHaveValue(/x_login\.html/)
  } finally {
    await harness.close()
  }
})

// The fake X shows its timeline only to a browser holding its session cookie, as the real one does.
async function x_session(harness: Harness, signed_in: boolean): Promise<void> {
  await harness.app.evaluate(async ({ session }, [url, keep]) => {
    const cookies = session.fromPartition("persist:web").cookies
    if (keep) await cookies.set({ url, name: "moi_session", value: "1" })
    else await cookies.remove(url, "moi_session")
  }, [world.base_url, signed_in] as const)
}

test("you sign in to X in a tab of openMoi, where it reads: X is then read by itself, with no other browser and no Refresh", async () => {
  // openMoi reads in its own session here, the way it runs for you.
  const harness = await Harness.launch(world, { x_page: "x_home_signed_in.html", env: { MOI_READ_WITH: "" } })
  try {
    await x_session(harness, false)
    const wall = harness.chrome.locator(".notice", { hasText: "X needs you to sign in once, here inside openMoi" })
    await expect(wall).toContainText("Being signed in in another browser does not count.", { timeout: 45_000 })
    expect(await harness.lens_text()).not.toContain("Post number")
    // The button opens the sign in page in a tab of openMoi itself.
    await wall.getByRole("button", { name: "Sign in here" }).click()
    await expect(harness.chrome.locator(".tab.web.active")).toHaveCount(1)
    await expect(harness.chrome.locator(".address input")).toHaveValue(/x_login\.html/)
    // You sign in there: the site sets its session and takes you to your timeline.
    await x_session(harness, true)
    await harness.app.evaluate(({ webContents }, home) => webContents.getAllWebContents().find((contents) => contents.getURL().includes("x_login.html"))?.loadURL(home), world.page("x_home_signed_in.html"))
    await expect(harness.chrome.locator(".address input")).toHaveValue(/x_home_signed_in\.html/)
    // Nothing else is asked of you: the Feed gets X's posts and the notice goes.
    await harness.chrome.locator(".tab.view").first().click()
    await eventually(
      () => harness.lens_text(),
      (text) => text.includes("Post number"),
      45_000,
    )
    await expect(wall).toHaveCount(0)
  } finally {
    await x_session(harness, false).catch(() => undefined)
    await harness.close()
  }
})

test("a second view file becomes a second tab with its own sources", async () => {
  const harness = await Harness.launch(world, {
    views: {
      feed: `# Feed\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n`,
      tech: `# Local\n## Sources\n* RSS: ${world.base_url}/rss/news.xml\n`,
    },
  })
  try {
    await expect(harness.chrome.locator("button.tab.view")).toHaveText(["Feed", "Local"])
    await eventually(
      () => harness.lens_text(),
      (value) => value.includes("New laptop chip"),
    )
    await harness.chrome.locator("button.tab.view", { hasText: "Local" }).click()
    await expect(harness.chrome.locator("button.tab.view.active")).toHaveText("Local")
    const texts = await eventually(
      () => harness.in_lenses<string>("document.body.innerText"),
      (values) => values.length === 2 && values[1].includes("Local bakery"),
    )
    expect(texts[1]).toContain("Local bakery wins national prize")
    expect(texts[1]).not.toContain("space telescope")

    // Switching between views whose lenses are open takes under 100 ms: from the click to the chrome UI marking the
    // view active, which the shell does only after the lens is in front.
    const switches: number[] = []
    for (const title of ["Feed", "Local", "Feed", "Local", "Feed", "Local"]) {
      switches.push(
        await harness.chrome.evaluate(
          (name) =>
            new Promise<number>((resolve) => {
              const button = [...document.querySelectorAll<HTMLButtonElement>("button.tab.view")].find((candidate) => candidate.textContent === name)
              const at = performance.now()
              const observer = new MutationObserver(() => {
                if (document.querySelector("button.tab.view.active")?.textContent !== name) return
                observer.disconnect()
                resolve(performance.now() - at)
              })
              observer.observe(document.body, { subtree: true, attributes: true, childList: true })
              button?.click()
            }),
          title,
        ),
      )
    }
    const median = [...switches].sort((first, second) => first - second)[Math.floor(switches.length / 2)]
    console.log(`lens switches took ${switches.map(Math.round).join(", ")} ms`)
    expect(median).toBeLessThan(100)
  } finally {
    await harness.close()
  }
})
