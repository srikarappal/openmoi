// The sign in sheet in the real app: every site a view reads as you, what its last read came to and where to sign in.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "./harness"
import { site } from "./scenarios/kit"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

// The fake X shows its timeline only to a browser holding its session cookie, as the real one does.
async function x_session(harness: Harness, signed_in: boolean): Promise<void> {
  await harness.app.evaluate(async ({ session }, [url, keep]) => {
    const cookies = session.fromPartition("persist:web").cookies
    if (keep) await cookies.set({ url, name: "moi_session", value: "1" })
    else await cookies.remove(url, "moi_session")
  }, [world.base_url, signed_in] as const)
}

// Asks for the sheet and waits for it: the reply is a placeholder until the answer is there.
async function sheet(harness: Harness): Promise<string> {
  const sheets = harness.chrome.locator(".message.moi", { hasText: "The sites openMoi reads as you:" })
  const before = await sheets.count()
  await harness.chat("/sites")
  await expect(sheets).toHaveCount(before + 1, { timeout: 30_000 })
  return sheets.last().innerText()
}

test("/sites says which site needs you, and that it reads once you have signed in here", async () => {
  // openMoi reads in its own session here, the way it runs for you.
  const harness = await Harness.launch(world, { x_page: "x_home_signed_in.html", env: { MOI_READ_WITH: "" } })
  try {
    await x_session(harness, false)
    const wall = harness.chrome.locator(".notice", { hasText: "X needs you to sign in once, here inside openMoi" })
    await expect(wall).toHaveCount(1, { timeout: 45_000 })
    const before = await sheet(harness)
    expect(before).toContain("The sites openMoi reads as you:")
    expect(before).toContain("X: needs you to sign in")
    expect(before).toContain("1 needs you: sign in here in openMoi, another browser does not count.")
    // The wall's own notice stays, with its button: the sheet adds no second one for the same site.
    await expect(harness.chrome.locator(".notice button", { hasText: "Sign in here" })).toHaveCount(1)
    await wall.getByRole("button", { name: "Sign in here" }).click()
    await expect(harness.chrome.locator(".address input")).toHaveValue(/x_login\.html/)
    // You sign in there: the site sets its session and takes you to your timeline.
    await x_session(harness, true)
    await harness.chrome.locator(".address input").fill(world.page("x_home_signed_in.html"))
    await harness.chrome.locator(".address input").press("Enter")
    await harness.chrome.locator(".tab.view").first().click()
    await eventually(() => harness.lens_text(), (text) => text.includes("Post number"), 45_000)
    await expect(wall).toHaveCount(0)
    const after = await sheet(harness)
    expect(after).toMatch(/X: read (just now|\d+ minutes? ago)/)
    expect(after).toContain("None needs you.")
    await expect(harness.chrome.locator(".notice button", { hasText: "Sign in here" })).toHaveCount(0)
  } finally {
    await x_session(harness, false).catch(() => undefined)
    await harness.close()
  }
})

test("/sites lists every site your views read, once each, with what its read came to", async () => {
  const views = {
    social: `# Social\n\n## Sources\n* Page: ${site(world, "instagram")}\n* Page: ${site(world, "linkedin")}\n* RSS: ${world.base_url}/rss/tech.xml\n`,
    friends: `# Friends\n\n## Sources\n* Page: ${site(world, "instagram")}\n`,
  }
  const harness = await Harness.launch(world, { views })
  try {
    // A view's sites are read when it is opened: both views are, one after the other.
    await eventually(() => harness.lens_text(), (text) => text.includes("First batch out of the new oven"), 60_000)
    const early = (await sheet(harness)).split("\n")
    expect(early.find((line) => line.startsWith("instagram.localhost"))).toMatch(/: read (just now|\d+ minutes? ago)$/)
    await harness.chrome.locator(".tab.view", { hasText: "Social" }).click()
    await eventually(() => harness.lens_text(), (text) => text.includes("linkedin.localhost"), 60_000)
    const said = await sheet(harness)
    expect(said.match(/: read (just now|\d+ minutes? ago)/g)).toHaveLength(2)
    const lines = said.split("\n")
    // One line a site, by name; a feed is no site you sign in to.
    expect(lines.filter((line) => line.startsWith("instagram.localhost"))).toHaveLength(1)
    expect(lines.filter((line) => line.startsWith("linkedin.localhost"))).toHaveLength(1)
    expect(said).not.toContain("rss")
    expect(lines.at(-1)).toBe("None needs you.")
  } finally {
    await harness.close()
  }
})
