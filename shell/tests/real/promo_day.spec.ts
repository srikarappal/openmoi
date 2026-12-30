// Not a scenario: makes the launch film's "my day" video and audio with openMoi itself. The posts are the film's
// invented ones, put into a scratch home as if five sources had been read, each with a free photograph served from
// this Mac; your linked model writes the script, a voice on this Mac speaks it and ffmpeg makes the files. Nothing
// of yours is read: no site is opened (reads are left to a Chrome that is not connected) and Mail is not a source.
// PROMO_SAY names the speaking command (one that takes what the Mac's say takes: -o <wav> --data-format=... -f
// <text file>), for instance a neural voice run on this Mac; without it the Mac's Ava (Premium) voice speaks.
//   npm run build && npx playwright test -c playwright.real.config.ts tests/real/promo_day.spec.ts
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from "node:fs"
import { type Server, createServer } from "node:http"
import type { AddressInfo } from "node:net"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { Harness, REPO_DIR, eventually, free_port } from "../e2e/harness"

const HOME = path.join(REPO_DIR, "recordings", "homes", "promo_day")
const MADE = path.join(REPO_DIR, "recordings", "promo", "cut3", "made")
const PICTURES = path.join(REPO_DIR, "promo", "cut3", "assets", "img", "day")
const YOUR_CONFIG = path.join(homedir(), "openMoi", ".moi", "config.json")
const VOICE = "Ava (Premium)"
const VIEW = `# My day

## Sources
* X home timeline
* Page: https://www.linkedin.com/feed/
* Page: https://www.instagram.com/
* YouTube: @openmoi_promo_nobody
* RSS: https://lena.example/feed

## Rules
`
const TODAY = new Date().toISOString()
type Batch = { source_id: string; records: Array<Record<string, string>> }

// The film's posts; a post's picture is one of the photographs in PICTURES, served from this Mac at `pictures`.
function posts(pictures: string): Batch[] {
  return [
    { source_id: "page:linkedin.com/feed", records: [{ native_id: "l1", url: "https://www.linkedin.com/posts/mayaokafor_1", author_name: "Maya Okafor", text: "First week at the tide lab. My microscope is older than I am, and I already love it here.", image_url: `${pictures}/tidepool.jpg`, published_at: TODAY }] },
    {
      source_id: "x",
      records: [
        { native_id: "x1", url: "https://x.com/mayaokafor/status/1", author_name: "Maya Okafor", author_handle: "mayaokafor", text: "Low tide at 6:40 tomorrow. Bring boots.", published_at: TODAY },
        { native_id: "x2", url: "https://x.com/devp/status/2", author_name: "Dev Patel", author_handle: "devp", text: "The new chip does in 9 watts what took 40 last year.", image_url: `${pictures}/chip.jpg`, published_at: TODAY },
      ],
    },
    { source_id: "page:instagram.com", records: [{ native_id: "i1", url: "https://www.instagram.com/p/anemones1/", author_name: "Maya Okafor", text: "Anemones, wide awake at dawn.", image_url: `${pictures}/anemones.jpg`, published_at: TODAY }] },
    { source_id: "youtube:openmoi_promo_nobody", records: [{ native_id: "y1", url: "https://www.youtube.com/watch?v=promo0000001", author_name: "Dev Patel", title: "I ran the new chip for a week", text: "A week of real work on the new chip: battery, heat and what surprised me.", published_at: TODAY }] },
    {
      source_id: "rss:lena",
      records: [
        { native_id: "r1", url: "https://lena.example/week-9", author_name: "Lena Fischer", title: "Marathon training, week 9", text: "Twenty miles on Sunday and still smiling. Race day is in three weeks.", image_url: `${pictures}/jog.jpg`, published_at: TODAY },
        { native_id: "r2", url: "https://lena.example/race-day-plan", author_name: "Lena Fischer", title: "Race day plan", text: "Who is driving on Sunday? We leave at six.", published_at: TODAY },
      ],
    },
  ]
}

// Serves the photographs to the app's own picture fetcher, on this Mac only.
function serve_pictures(): Promise<Server> {
  const server = createServer((request, reply) => {
    const file = path.join(PICTURES, path.basename(request.url ?? ""))
    if (!existsSync(file)) return reply.writeHead(404).end()
    reply.writeHead(200, { "content-type": "image/jpeg" }).end(readFileSync(file))
  })
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)))
}

test("the film's day, made into a video and audio by openMoi", async () => {
  test.skip(!existsSync(YOUR_CONFIG), "no linked model on this Mac")
  rmSync(HOME, { recursive: true, force: true })
  mkdirSync(path.join(HOME, "views"), { recursive: true })
  mkdirSync(path.join(HOME, ".moi"), { recursive: true })
  mkdirSync(MADE, { recursive: true })
  writeFileSync(path.join(HOME, "views", "my_day.md"), VIEW)
  writeFileSync(path.join(HOME, ".moi", "config.json"), readFileSync(YOUR_CONFIG, "utf-8"))
  // The product speaks with the Mac's system voice; this run names the voice so the system setting is left alone.
  const say = process.env.PROMO_SAY ?? path.join(HOME, "say_ava.sh")
  if (!process.env.PROMO_SAY) {
    writeFileSync(say, `#!/bin/sh\nexec /usr/bin/say -v "${VOICE}" "$@"\n`)
    chmodSync(say, 0o755)
  }
  const pictures = await serve_pictures()
  const harness = await Harness.launch_real(HOME, { MOI_RELAY_PORT: String(await free_port()), MOI_READ_WITH: "chrome", MOI_SAY: say, MOI_MEDIA_LOOPBACK: "1" })
  const folder = path.join(HOME, "renditions", "my_day")
  try {
    await harness.chrome.locator("button.tab.view", { hasText: "My day" }).click({ timeout: 60_000 })
    await harness.chrome.locator("button.tab.view.active", { hasText: "My day" }).waitFor()
    for (const batch of posts(`http://127.0.0.1:${(pictures.address() as AddressInfo).port}`)) await harness.brain("/ingest", batch)
    // openMoi shows one card a story, so two posts about the same thing count once.
    const page = await harness.brain<{ items: Array<{ item: { source_id: string } }> }>("/view/my_day", { limit: 50 })
    const sources = new Set(page.items.map((entry) => entry.item.source_id))
    console.log(`ITEMS ${page.items.length} in the view from ${sources.size} sources: ${[...sources].join(", ")}`)
    expect(sources.size).toBe(5)
    for (const [form, asked_as] of [["video", "/as a 20 second video of my day"], ["audio", "/as a 30 second audio of my day"]] as const) {
      const asked = Date.now()
      await harness.chrome.locator(".composer input").fill(asked_as)
      await harness.chrome.locator(".composer input").press("Enter")
      const ready = harness.chrome.locator(".message.moi", { hasText: `The ${form} of My day is ready` })
      const failed = harness.chrome.locator(".notice", { hasText: /could not be made|did not work|not on this Mac/i })
      await eventually(async () => (await ready.count()) > 0 || (await failed.count()) > 0, Boolean, 420_000)
      if ((await ready.count()) === 0) console.log(`${form} was not made:\n${(await harness.chrome.locator(".notice").allInnerTexts()).join("\n")}`)
      expect(await ready.count()).toBe(1)
      const file = readdirSync(folder).filter((name) => name.includes(`_${form}.`) && !name.endsWith(".json")).sort().at(-1) ?? ""
      const script = JSON.parse(readFileSync(path.join(folder, `${file}.json`), "utf-8")).script ?? {}
      copyFileSync(path.join(folder, file), path.join(MADE, `my_day_${form}${path.extname(file)}`))
      writeFileSync(path.join(MADE, `my_day_${form}.json`), JSON.stringify(script, null, 2))
      console.log(`${form.toUpperCase()} ready after ${((Date.now() - asked) / 1000).toFixed(0)} s: ${Math.round(statSync(path.join(folder, file)).size / 1024)} KB, ${script.scenes?.length ?? 0} scenes, "${script.title ?? ""}"`)
      for (const scene of script.scenes ?? []) console.log(`  ${String(scene.narration ?? "").slice(0, 150)}`)
    }
  } finally {
    await harness.close()
    pictures.close()
    rmSync(HOME, { recursive: true, force: true })
  }
})
