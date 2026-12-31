// Any view in any form, in the real app: the brain writes one script from what a view shows and its tools make a
// digest, audio, a video or a poster; the lens engine draws the scenes; the stage plays the file.
import { existsSync, mkdtempSync, readFileSync, readdirSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, REPO_DIR, eventually } from "./harness"

const FAKE_TOOLS = path.join(REPO_DIR, "fixtures", "fake_tools")
const REAL_FFMPEG = ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"].find((file) => existsSync(file))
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

// Waits until a view has stopped getting items: the same items twice in a row with nothing being read or tagged.
async function settled(harness: Harness, view_id = "feed"): Promise<void> {
  let last = ""
  await eventually(
    async () => {
      const page = await harness.brain<{ items: Array<{ item: { item_id: string } }>; refreshing: boolean; reading: boolean }>(`/view/${view_id}`, { limit: 100 })
      const now = page.refreshing || page.reading ? "" : page.items.map((entry) => entry.item.item_id).sort().join(",")
      const same = now !== "" && now === last
      last = now
      await harness.chrome.waitForTimeout(700)
      return same
    },
    (same) => same,
    60_000,
  )
}

// What a view was made into, by file name, without the notes beside the files.
function made(harness: Harness, view_id = "feed"): string[] {
  const folder = path.join(harness.home, "renditions", view_id)
  return existsSync(folder) ? readdirSync(folder).filter((name) => !name.endsWith(".json")).sort() : []
}

function stage_address(harness: Harness): Promise<string | undefined> {
  return harness.app.evaluate(({ webContents }) => webContents.getAllWebContents().map((contents) => contents.getURL()).find((url) => url.startsWith("moi-stage://")))
}

test("/as a digest: the view to read, on the stage and as a file of yours", async () => {
  const harness = await Harness.launch(world)
  try {
    await feed_loaded(harness)
    await settled(harness)
    const scripts = (await world.model_calls("script")).length
    // Another form is offered where you change a view, so it is found without knowing the command.
    await harness.chrome.locator(".customize button", { hasText: "Hear or watch it" }).click()
    await expect(harness.chrome.locator(".composer input")).toHaveValue("/as ")
    await harness.chat("/as a digest")
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("The digest of Feed is ready. The file is renditions/feed/")
    await expect(harness.chrome.locator(".player_bar .player_title")).toHaveText("Digest of Feed")
    const text = await eventually(
      () => harness.in_stage<string>("document.body.innerText"),
      (found) => Boolean(found?.includes("Feed in brief")),
    )
    // It starts with what the view has on top.
    const top = await harness.brain<{ items: Array<{ item: { title: string | null; text: string | null } }> }>("/view/feed", { limit: 1 })
    expect(text).toContain((top.items[0].item.title || top.items[0].item.text || "").slice(0, 40))
    expect(await harness.in_stage("document.querySelectorAll('video, audio, img, script').length")).toBe(0)
    const [file] = made(harness)
    expect(file).toMatch(/^\d{8}_\d{6}_digest\.md$/)
    expect(harness.file(`renditions/feed/${file}`)).toContain("# Feed in brief")
    // The cards are still there under the stage and closing the stage brings them back.
    await harness.chrome.locator(".close_player").click()
    await expect(harness.chrome.locator(".player_bar")).toHaveCount(0)
    expect(await stage_address(harness)).toBeUndefined()
    // Asked again with nothing changed: the same file, no second script.
    await harness.chat("/as a digest")
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("Nothing in the view changed since it was made, so this is the same one.")
    expect(made(harness)).toEqual([file])
    expect((await world.model_calls("script")).length).toBe(scripts + 1)
  } finally {
    await harness.close()
  }
})

test("/as a video: the lens engine draws each scene, the brain's tools make the film, the stage plays the file", async () => {
  const harness = await Harness.launch(world)
  try {
    await feed_loaded(harness)
    await harness.chat("/as a one minute video")
    await expect(harness.chrome.locator(".message.moi").last()).toContainText(/The video of Feed is ready \(\d:\d\d\)\. The file is renditions\/feed\//)
    await expect(harness.chrome.locator(".player_bar .player_title")).toHaveText("Video of Feed")
    expect(await eventually(() => harness.in_stage<string>("document.querySelector('video')?.getAttribute('src') ?? ''"), (src) => src === "media")).toBe("media")
    expect(await harness.in_stage<string>("document.body.innerText")).toContain("Feed in brief")
    const [film] = made(harness)
    expect(film).toMatch(/_video\.mp4$/)
    // The stand in for ffmpeg wrote what it was asked: three scenes, each with its pictures as shots the camera
    // moves over, its words drawn on nothing and laid on top and its spoken clip; then the closing card.
    const asked = JSON.parse(harness.file(`renditions/feed/${film}`)) as { inputs: string[]; graph: string }
    const scenes = asked.inputs.filter((name) => /^scene_\d\d\.png$/.test(name))
    expect(scenes).toEqual(["scene_00.png", "scene_01.png", "scene_02.png"])
    expect(asked.inputs.filter((name) => name.endsWith(".wav"))).toEqual(["clip_00.wav", "clip_01.wav", "clip_02.wav"])
    for (const number of ["00", "01", "02"]) {
      const at = asked.inputs.indexOf(`scene_${number}.png`)
      expect(asked.inputs[at - 1]).toMatch(new RegExp(`^plate_${number}_\\d\\.png$`))
      expect(asked.inputs[at + 1]).toBe(`clip_${number}.wav`)
    }
    expect(asked.inputs.at(-1)).toBe("credits.png")
    expect(asked.graph).toContain("zoompan")
    expect(asked.graph).toContain("overlay=0:0")
    // The file reaches the stage from its own address, a part at a time as a player asks and nothing else does.
    const address = (await stage_address(harness)) as string
    const served = await harness.app.evaluate(async ({ session }, url) => {
      const player = session.fromPartition("player")
      const part = await player.fetch(`${url}media`, { headers: { range: "bytes=0-9" } })
      const other = await player.fetch(`${url}../../etc/passwd`)
      const unknown = await player.fetch("moi-stage://rendition/nope/media")
      return { status: part.status, range: part.headers.get("content-range"), text: await part.text(), other: other.status, unknown: unknown.status }
    }, address)
    expect(served.status).toBe(206)
    expect(served.range).toMatch(/^bytes 0-9\/\d+$/)
    expect(served.text).toBe('{"fake_ffm')
    expect([served.other, served.unknown]).toEqual([404, 404])
  } finally {
    await harness.close()
  }
})

test("/as a poster: one scene drawn by the lens engine and kept as a picture", async () => {
  const harness = await Harness.launch(world)
  try {
    await feed_loaded(harness)
    await harness.chat("/as a poster")
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("The poster of Feed is ready.")
    expect(await eventually(() => harness.in_stage<number>("document.querySelector('img')?.naturalWidth ?? 0"), (width) => (width ?? 0) > 0)).toBeGreaterThanOrEqual(1280)
    const [poster] = made(harness)
    const picture = readFileSync(path.join(harness.home, "renditions", "feed", poster))
    expect(picture.subarray(1, 4).toString()).toBe("PNG")
    // A 16:9 page, photographed at the screen's sharpness.
    const [width, height] = [picture.readUInt32BE(16), picture.readUInt32BE(20)]
    expect(width / height).toBeCloseTo(16 / 9, 2)
    expect(picture.length).toBeGreaterThan(8_000)
    if (process.env.MOI_KEEP_POSTER) await harness.app.evaluate(({}, [from, to]) => process.getBuiltinModule("node:fs").copyFileSync(from, to), [path.join(harness.home, "renditions", "feed", poster), process.env.MOI_KEEP_POSTER])
  } finally {
    await harness.close()
  }
})

test("a missing tool is a prompt to install it; nothing is installed until you say yes", async () => {
  const missing = path.join(mkdtempSync(path.join(tmpdir(), "moi_tools_")), "ffmpeg")
  const harness = await Harness.launch(world, { env: { MOI_FFMPEG: missing, MOI_BREW: path.join(FAKE_TOOLS, "brew"), MOI_FAKE_BREW_TARGET: missing } })
  try {
    await feed_loaded(harness)
    const scripts = (await world.model_calls("script")).length
    await harness.chrome.locator(".composer input").fill("/as audio")
    await harness.chrome.locator(".composer input").press("Enter")
    const prompt = harness.chrome.locator(".notice", { hasText: "needs ffmpeg" })
    await expect(prompt).toContainText('Audio needs ffmpeg, which puts pictures and sound together as a video or an audio file. It is not on this Mac yet. openMoi can install it for you: it would run "brew install ffmpeg".')
    expect(existsSync(missing)).toBe(false)
    expect(made(harness)).toEqual([])
    expect((await world.model_calls("script")).length).toBe(scripts)
    await prompt.getByRole("button", { name: "Install ffmpeg" }).click()
    await expect(harness.chrome.locator(".message.moi", { hasText: "ffmpeg is installed." })).toBeVisible({ timeout: 30_000 })
    await expect(harness.chrome.locator(".message.moi").last()).toContainText("The audio of Feed is ready", { timeout: 30_000 })
    await expect(prompt).toHaveCount(0)
    expect(await eventually(() => harness.in_stage<string>("document.querySelector('audio')?.getAttribute('src') ?? ''"), (src) => src === "media")).toBe("media")
    expect(made(harness)[0]).toMatch(/_audio\.m4a$/)
  } finally {
    await harness.close()
  }
})

test("a view with a Form section comes that way by itself: offered with a button, not put in front of you", async () => {
  const feed = `# Feed\n\n## Sources\n* RSS: ${world.base_url}/rss/tech.xml\n\n## Form\n* A digest for the morning\n`
  const harness = await Harness.launch(world, { views: { feed } })
  try {
    await feed_loaded(harness)
    const offer = harness.chrome.locator(".notice", { hasText: "The digest of Feed is ready." })
    await expect(offer).toBeVisible({ timeout: 30_000 })
    expect(await stage_address(harness)).toBeUndefined()
    const sent = (await world.model_calls("script")).at(-1)?.payload.messages[1].content ?? ""
    expect(JSON.parse(sent).asked_for).toBe("A digest for the morning")
    await offer.getByRole("button", { name: "Open" }).click()
    await expect(harness.chrome.locator(".player_bar .player_title")).toHaveText("Digest of Feed")
    // Coming back to the view does not make or announce it again.
    await harness.chrome.locator("button.action", { hasText: "Refresh" }).click()
    await harness.chrome.waitForTimeout(1_500)
    expect(made(harness).length).toBe(1)
  } finally {
    await harness.close()
  }
})

test("with the real voice and the real ffmpeg, a view becomes a video that plays", async () => {
  test.skip(!REAL_FFMPEG || !existsSync("/usr/bin/say"), "needs the Mac's say and ffmpeg")
  const harness = await Harness.launch(world, { env: { MOI_SAY: "", MOI_FFMPEG: "" } })
  try {
    await feed_loaded(harness)
    await harness.chrome.locator(".composer input").fill("/as a 30 second video")
    await harness.chrome.locator(".composer input").press("Enter")
    await expect(harness.chrome.locator(".message.moi", { hasText: "The video of Feed is ready" })).toBeVisible({ timeout: 120_000 })
    // A real film: the player has read it through the stage's address and knows its size and length.
    const film = await eventually(
      () => harness.in_stage<{ ready: number; seconds: number; width: number; height: number }>(
        "(() => { const video = document.querySelector('video'); return video ? { ready: video.readyState, seconds: video.duration || 0, width: video.videoWidth, height: video.videoHeight } : { ready: 0, seconds: 0, width: 0, height: 0 } })()",
      ),
      (found) => (found?.ready ?? 0) >= 1 && (found?.seconds ?? 0) > 0,
      60_000,
    )
    expect([film?.width, film?.height]).toEqual([1920, 1080])
    expect(film?.seconds).toBeGreaterThan(3)
    if (process.env.MOI_KEEP_FILM) await harness.app.evaluate(({}, [from, to]) => process.getBuiltinModule("node:fs").copyFileSync(from, to), [path.join(harness.home, "renditions", "feed", made(harness)[0]), process.env.MOI_KEEP_FILM])
  } finally {
    await harness.close()
  }
})

test("with the real voice, audio plays on a stage that draws its wave and lights the words as they are said", async () => {
  test.skip(!REAL_FFMPEG || !existsSync("/usr/bin/say"), "needs the Mac's say and ffmpeg")
  const harness = await Harness.launch(world, { env: { MOI_SAY: "", MOI_FFMPEG: "" } })
  try {
    await feed_loaded(harness)
    await harness.chrome.locator(".composer input").fill("/as a 20 second audio")
    await harness.chrome.locator(".composer input").press("Enter")
    await expect(harness.chrome.locator(".message.moi", { hasText: "The audio of Feed is ready" })).toBeVisible({ timeout: 120_000 })
    // The wave of the voice is drawn from the file itself: a bar for each stretch, some tall, some flat.
    const bars = await eventually(
      () => harness.in_stage<number[]>("Array.from(document.querySelectorAll('.wave i'), (bar) => parseInt(bar.style.height, 10))"),
      (found) => (found?.length ?? 0) > 100,
      30_000,
    )
    expect(Math.max(...(bars ?? []))).toBe(100)
    expect((bars ?? []).filter((height) => height <= 10).length).toBeGreaterThan(3)
    // It plays, and the one script the stage runs follows it: words light up, the scene is marked, the wave fills.
    const followed = await eventually(
      () =>
        harness.in_stage<{ said: number; now: number; played: number; scripts: number; time: number }>(
          "(() => ({ said: document.querySelectorAll('p span.said').length, now: document.querySelectorAll('section.now').length, played: document.querySelectorAll('.wave i.played').length, scripts: document.scripts.length, time: document.querySelector('audio').currentTime }))()",
        ),
      (found) => (found?.said ?? 0) > 2 && (found?.played ?? 0) > 2,
      60_000,
    )
    expect(followed).toMatchObject({ now: 1, scripts: 1 })
    expect(followed?.time).toBeGreaterThan(0.5)
  } finally {
    await harness.close()
  }
})
