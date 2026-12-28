// Not a scenario: the app as you run it, on your real Mail, the real X and your real model, each in a scratch home.
// It prints counts and timings only, never a subject, a sender or a line of a message. The Mail run keeps your
// mail's words from the hosted model and removes its home when done. Your own openMoi may stay open: this one
// listens on another port and keeps its own browser session.
//   npm run build && npx playwright test -c playwright.real.config.ts tests/real/real_use.spec.ts
import { mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { sleep } from "../../src/shared/timing"
import type { ViewPage } from "../../src/shared/types"
import { Harness, REPO_DIR, eventually, free_port } from "../e2e/harness"

const HOMES = path.join(REPO_DIR, "recordings", "homes")
const STILLS = path.join(REPO_DIR, "recordings", "real_use")
const YOUR_CONFIG = path.join(homedir(), "openMoi", ".moi", "config.json")
const MEDIA = `(() => { const media = document.querySelector("video, audio"); return media ? { ready: media.readyState, seconds: media.duration || 0, width: media.videoWidth || 0, height: media.videoHeight || 0 } : { ready: 0, seconds: 0, width: 0, height: 0 } })()`

interface Media {
  ready: number
  seconds: number
  width: number
  height: number
}

// A fresh home with one view and your model settings; the window is shown, as when you start openMoi yourself.
async function open(name: string, view_id: string, view: string, config: Record<string, unknown>, files: Record<string, string> = {}): Promise<Harness> {
  const home = path.join(HOMES, name)
  rmSync(home, { recursive: true, force: true })
  mkdirSync(path.join(home, "views"), { recursive: true })
  mkdirSync(path.join(home, ".moi", "extractors"), { recursive: true })
  mkdirSync(STILLS, { recursive: true })
  writeFileSync(path.join(home, "views", `${view_id}.md`), view)
  writeFileSync(path.join(home, ".moi", "config.json"), JSON.stringify({ ...JSON.parse(readFileSync(YOUR_CONFIG, "utf-8")), ...config }))
  for (const [relative, text] of Object.entries(files)) writeFileSync(path.join(home, relative), text)
  return Harness.launch_real(home, { MOI_HEADLESS: "", MOI_RELAY_PORT: String(await free_port()) })
}

// The lens as drawn (it is a view of its own, not part of the window's page), kept as a still.
async function still(harness: Harness, name: string): Promise<void> {
  await harness.app.evaluate(async ({ webContents }, file) => {
    const lens = webContents.getAllWebContents().filter((contents) => contents.getURL().startsWith("data:text/html")).at(-1)
    if (lens) process.getBuiltinModule("node:fs").writeFileSync(file, (await lens.capturePage()).toPNG())
  }, path.join(STILLS, `${name}.png`))
}

// The stock X extractor pointed at one public profile, which X shows without a sign in: the same page parts as a
// home timeline, so the extractor is tried on the real site with nobody's account.
function x_profile_spec(profile: string): string {
  const spec = JSON.parse(readFileSync(path.join(REPO_DIR, "extractors", "x_home_timeline.json"), "utf-8"))
  return JSON.stringify({ ...spec, path_pattern: `/${profile}`, start_url: `https://x.com/${profile}`, page_type: "listing", version: 9 })
}

function seconds(since: number): string {
  return `${((Date.now() - since) / 1000).toFixed(1)} s`
}

function cards(harness: Harness): Promise<number> {
  return harness.in_lenses<number>(`document.querySelectorAll("[data-item-id]").length`).then((counts) => Math.max(0, ...counts))
}

async function from_source(harness: Harness, view_id: string, source_id: string): Promise<ViewPage["items"]> {
  return (await harness.brain<ViewPage>(`/view/${view_id}`, { limit: 100 })).items.filter((entry) => entry.item.source_id === source_id)
}

// The count once it has stopped changing for a while.
async function settled(count: () => Promise<number>, quiet_ms = 8_000, timeout_ms = 120_000): Promise<number> {
  const deadline = Date.now() + timeout_ms
  let last = await count()
  let since = Date.now()
  while (Date.now() - since < quiet_ms && Date.now() < deadline) {
    await sleep(500)
    const now = await count()
    if (now !== last) since = Date.now()
    last = now
  }
  return last
}

test("your Mail shows its latest within seconds and X asks you to sign in inside openMoi", async () => {
  const feed = "# Feed\n\n## Sources\n* Mail: inbox\n* X home timeline\n"
  const started = Date.now()
  const harness = await open("real_mail", "feed", feed, { allow_content_to_hosted: false }, { ".moi/apps.json": JSON.stringify({ inbox: true }) })
  try {
    const window_after = seconds(started)
    await eventually(async () => (await from_source(harness, "feed", "app:inbox")).length, (count) => count > 0, 120_000)
    const stored_after = seconds(started)
    await eventually(() => cards(harness), (count) => count > 0, 60_000)
    const shown_after = seconds(started)
    const stored = await settled(async () => (await from_source(harness, "feed", "app:inbox")).length)
    const mail = await from_source(harness, "feed", "app:inbox")
    const untitled = mail.filter((entry) => !(entry.item.title ?? "").trim()).length
    const wordless = mail.filter((entry) => !(entry.item.text ?? "").trim()).length
    const newest = mail.map((entry) => String(entry.item.published_at ?? "").slice(0, 10)).sort().at(-1)
    console.log(`MAIL  window after ${window_after}; first message stored after ${stored_after}, on screen after ${shown_after}`)
    console.log(`MAIL  ${stored} messages in the Feed, ${await cards(harness)} cards drawn, ${untitled} without a subject, ${wordless} without words, newest dated ${newest}`)
    expect(stored).toBeGreaterThan(0)

    const wall = harness.chrome.locator(".notice", { hasText: "X needs you to sign in once, here inside openMoi" })
    const x_posts = async () => (await from_source(harness, "feed", "x")).length
    await eventually(async () => (await wall.count()) > 0 || (await x_posts()) > 0, Boolean, 180_000)
    if ((await x_posts()) > 0) {
      console.log(`X     this session is signed in: ${await settled(x_posts)} posts in the Feed`)
      return
    }
    console.log(`X     sign in notice after ${seconds(started)}, with ${await wall.getByRole("button").count()} buttons: ${(await wall.getByRole("button").allInnerTexts()).join(" | ")}`)
    await harness.chrome.screenshot({ path: path.join(STILLS, "x_notice.png") })
    // Every page any tab or reader goes to from here on, to see what follows the press.
    await harness.app.evaluate(({ app }) => {
      const went: string[] = []
      Object.assign(globalThis, { went })
      app.on("web-contents-created", (_event, contents) => {
        contents.on("did-navigate", (_navigated, url) => went.push(`${contents.id} load ${url.split("?")[0]}`))
        contents.on("did-navigate-in-page", (_navigated, url, main_frame) => main_frame && went.push(`${contents.id} page ${url.split("?")[0]}`))
      })
    })
    await wall.getByRole("button", { name: "Sign in here" }).click()
    await expect(harness.chrome.locator(".tab.web.active")).toHaveCount(1)
    // While you are on X's sign in page, X is not read again and again behind you.
    let reads = 0
    const visited = new Set<string>()
    for (let tick = 0; tick < 40; tick++) {
      await sleep(500)
      visited.add((await harness.chrome.locator(".address input").inputValue()).split("?")[0])
      reads += await harness.chrome.locator(".activity", { hasText: "Reading X" }).count()
    }
    const address = await harness.chrome.locator(".address input").inputValue()
    await harness.app.evaluate(async ({ webContents }, [url, file]) => {
      const tab = webContents.getAllWebContents().find((contents) => contents.getURL() === url)
      if (tab) process.getBuiltinModule("node:fs").writeFileSync(file, (await tab.capturePage()).toPNG())
    }, [address, path.join(STILLS, "x_sign_in_tab.png")] as const)
    console.log(`X     Sign in here opened a tab of openMoi at ${[...visited].join(" -> ")}; sightings of "Reading X" in the next 20 s: ${reads}; notices still up: ${await wall.count()}`)
    console.log(`X     went: ${(await harness.app.evaluate(() => (globalThis as unknown as { went: string[] }).went)).join(", ")}`)
    expect(address).toMatch(/^https:\/\/(x|twitter)\.com\//)
  } finally {
    await harness.close()
    rmSync(path.join(HOMES, "real_mail"), { recursive: true, force: true })
  }
})

test("real news becomes audio and a video with your real model, the Mac's voice and ffmpeg", async () => {
  const news = "# News\n\n## Sources\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n"
  const started = Date.now()
  const harness = await open("real_forms", "news", news, {})
  const folder = path.join(harness.home, "renditions", "news")
  try {
    await eventually(() => cards(harness), (count) => count > 0, 120_000)
    console.log(`NEWS  first card on screen after ${seconds(started)}, ${await cards(harness)} cards`)
    for (const form of ["audio", "video"]) {
      const asked = Date.now()
      await harness.chrome.locator(".composer input").fill(`/as a 30 second ${form}`)
      await harness.chrome.locator(".composer input").press("Enter")
      const ready = harness.chrome.locator(".message.moi", { hasText: `The ${form} of News is ready` })
      const failed = harness.chrome.locator(".notice", { hasText: /could not be made|needs|install/i })
      await eventually(async () => (await ready.count()) > 0 || (await failed.count()) > 0, Boolean, 420_000)
      if ((await ready.count()) === 0) {
        // Public news only in this home, so what openMoi said may be shown.
        console.log(`${form.toUpperCase()} not made after ${seconds(asked)}:\n${(await harness.chrome.locator(".notice").allInnerTexts()).join("\n")}\n${(await harness.chrome.locator(".message.moi").allInnerTexts()).slice(-3).join("\n")}`)
      }
      expect(await ready.count()).toBe(1)
      const made_after = seconds(asked)
      const media = await eventually(() => harness.in_stage<Media>(MEDIA), (found) => (found?.ready ?? 0) >= 1 && (found?.seconds ?? 0) > 0, 60_000)
      const file = readdirSync(folder).filter((name) => name.includes(`_${form}.`) && !name.endsWith(".json")).sort().at(-1) ?? ""
      const script = JSON.parse(readFileSync(path.join(folder, `${file}.json`), "utf-8")).script ?? {}
      console.log(`${form.toUpperCase()} ready after ${made_after}: ${file}, ${Math.round(statSync(path.join(folder, file)).size / 1024)} KB, plays ${media?.seconds.toFixed(1)} s${media?.width ? ` at ${media.width}x${media.height}` : ""}; script "${script.title ?? ""}" in ${(script.scenes ?? []).length} scenes`)
      expect(media?.seconds).toBeGreaterThan(3)
    }
    console.log(`FILES ${folder}`)
  } finally {
    await harness.close()
  }
})

test("public X posts come with faces, times and pictures; less like this names a kind and fades what is like it", async () => {
  const view = "# Sky\n\n## Sources\n* Page: https://x.com/NASA\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n\n## Rules\n"
  const harness = await open("real_less", "sky", view, {}, { ".moi/extractors/x.com__NASA.v9.json": x_profile_spec("NASA") })
  const lessened = () => harness.in_lenses<number>(`document.querySelectorAll("[data-lessened]").length`).then((counts) => Math.max(0, ...counts))
  try {
    const posts = await eventually(() => from_source(harness, "sky", "page:x.com/NASA"), (found) => found.length >= 3, 120_000)
    const have = (key: "author_name" | "author_handle" | "published_at" | "image_url") => posts.filter((entry) => Boolean(entry.item[key])).length
    console.log(`X     ${posts.length} public posts: name ${have("author_name")}, handle ${have("author_handle")}, time ${have("published_at")}, picture ${have("image_url")}, face ${posts.filter((entry) => entry.item.extra?.avatar_url).length}`)
    expect(have("published_at")).toBe(posts.length)
    await eventually(() => cards(harness), (count) => count >= 10, 60_000)
    await sleep(6_000)
    await still(harness, "cards_list")
    const before = (await harness.brain<ViewPage>("/view/sky", { limit: 100 })).items.length
    // Press less like this on a story about space, as you would, with the mouse.
    const story = `[...document.querySelectorAll("[data-item-id]")].find((node) => /rocket|spacecraft|spaceflight|launch|orbit/i.test(node.querySelector(".title")?.textContent || ""))`
    const pressed = await harness.in_lenses<string>(`(${story})?.querySelector(".title")?.textContent || ""`).then((found) => found.find(Boolean) ?? "")
    await harness.click_lens(`(${story} || document.querySelector("[data-item-id]")).querySelector(".less")`)
    await eventually(lessened, (count) => count === 1, 5_000)
    const asked = Date.now()
    const diff = harness.chrome.locator(".message.moi .diff").last()
    await expect(diff).toContainText("+* Less", { timeout: 180_000 })
    const added = (await diff.innerText()).split("\n").filter((line) => line.startsWith("+") && !line.startsWith("+++"))
    console.log(`LESS  pressed on "${pressed}" -> proposed after ${seconds(asked)}: ${JSON.stringify(added)}`)
    expect(added).toHaveLength(1)
    await harness.chrome.screenshot({ path: path.join(STILLS, "less_proposal.png") })
    await harness.chrome.locator(".proposal_actions .confirm").last().click()
    const confirmed = Date.now()
    // The model now judges every item the view shows by that line: the ones like it get the reason, fade and sink.
    const shown = async () => (await harness.brain<ViewPage>("/view/sky", { limit: 100 })).items
    const answered = (items: ViewPage["items"]) => items.filter((entry) => Object.keys(entry.item.extra ?? {}).some((key) => key.startsWith("judged:less_"))).length
    const all = await eventually(shown, (items) => items.length >= before && answered(items) === items.length, 300_000).catch(shown)
    const marked = all.filter((entry) => entry.reasons.some((reason) => reason.startsWith("less:")))
    console.log(`LESS  ${seconds(confirmed)} after confirming: the model answered for ${answered(all)} of ${all.length} items and judged ${marked.length} that kind; ${await lessened()} faded on screen`)
    for (const entry of marked) console.log(`LESS    of that kind: ${entry.item.title ?? entry.item.text?.slice(0, 70)}`)
    console.log(`LESS  the last ${marked.length} items in the view are ${all.slice(-marked.length).every((entry) => marked.includes(entry)) ? "exactly those" : "not all those"}`)
    await harness.chat("/layout grid")
    await harness.chrome.locator(".proposal_actions .confirm").last().click()
    await eventually(() => harness.in_lenses<boolean>(`Boolean(document.querySelector("main.grid"))`).then((found) => found.some(Boolean)), Boolean, 30_000)
    await sleep(5_000)
    await still(harness, "cards_grid")
    // Where what is like it ends up: at the end, faded.
    await harness.in_lenses(`document.querySelector("[data-lessened]")?.scrollIntoView({ block: "start" })`)
    await sleep(3_000)
    await still(harness, "cards_faded")
    expect(marked.length).toBeGreaterThan(0)
  } finally {
    await harness.close()
  }
})
