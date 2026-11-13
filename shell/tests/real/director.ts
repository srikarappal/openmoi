// Directs a recording of the real app on real sites: prepares a home with your models and Chrome pairing, launches
// the app, and gives the scenario the moves a film needs: say, point and click, type in the chat, move the camera in
// on a card or the side panel and back out, wait fast for slow things.
import { cpSync, existsSync, mkdirSync, rmSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import type { Locator, Page } from "@playwright/test"
import { sleep } from "../../src/shared/timing"
import { Harness, REPO_DIR, eventually } from "../e2e/harness"
import { Recorder, type Rect } from "../e2e/recorder"

const YOUR_HOME = path.join(homedir(), "openMoi")
const HOMES = path.join(REPO_DIR, "recordings", "homes")
const TOP_BAR = 48

export interface Scene {
  name: string
  title: string
  views: Record<string, string>
  files?: Record<string, string>
  env?: Record<string, string>
}

export class Director {
  private constructor(
    readonly harness: Harness,
    readonly film: Recorder,
  ) {}

  get chrome(): Page {
    return this.harness.chrome
  }

  // A fresh home for the scene with your model settings and your Chrome pairing copied in, then the app on it.
  static async open(scene: Scene): Promise<Director> {
    const home = path.join(HOMES, scene.name)
    rmSync(home, { recursive: true, force: true })
    mkdirSync(path.join(home, "views"), { recursive: true })
    mkdirSync(path.join(home, ".moi"), { recursive: true })
    for (const file of ["config.json", "relay_trusted.json"]) {
      const source = path.join(YOUR_HOME, ".moi", file)
      if (!existsSync(source)) throw new Error(`${source} is missing: start openMoi once and pair Chrome first`)
      cpSync(source, path.join(home, ".moi", file))
    }
    for (const [view_id, text] of Object.entries(scene.views)) writeFileSync(path.join(home, "views", `${view_id}.md`), text)
    for (const [relative, text] of Object.entries(scene.files ?? {})) {
      mkdirSync(path.dirname(path.join(home, relative)), { recursive: true })
      writeFileSync(path.join(home, relative), text)
    }
    const harness = await Harness.launch_real(home, scene.env)
    return new Director(harness, new Recorder(harness, scene.name, scene.title))
  }

  // Waits, fast in the film, until your Chrome is connected: reads then go through your own sessions.
  async chrome_connected(): Promise<void> {
    await this.film.quickly(() => this.chrome.locator(".relay.on").waitFor({ timeout: 120_000 }))
  }

  say(text: string): Promise<void> {
    return this.film.say(text)
  }

  // How many cards the lens shows now.
  cards(): Promise<number> {
    return this.harness.in_lenses<number>(`document.querySelectorAll("[data-item-id]").length`).then((counts) => Math.max(0, ...counts))
  }

  lens_text(): Promise<string> {
    return this.harness.last_lens_text()
  }

  // Where something in the lens is, in window coordinates; it is scrolled into view first unless told not to.
  async lens_rect(find: string, scroll = true): Promise<Rect | null> {
    const script = `(() => { const node = ${find}; if (!node) return null; ${scroll ? `node.scrollIntoView({ block: "center" });` : ""} const box = node.getBoundingClientRect(); return { x: box.left, y: box.top, width: box.width, height: box.height } })()`
    const found = (await this.harness.in_lenses<Rect | null>(script)).filter(Boolean).at(-1)
    return found ? { ...found, y: found.y + TOP_BAR } : null
  }

  // The side panel (activity, notices and the chat).
  async panel(): Promise<Rect> {
    const size = this.chrome.viewportSize() ?? { width: 1280, height: 832 }
    return { x: size.width - 340, y: TOP_BAR, width: 340, height: size.height - TOP_BAR, pad: 0 }
  }

  async zoom_lens(find: string, pad = 40): Promise<void> {
    const rect = await this.lens_rect(find)
    if (rect) await this.film.zoom({ ...rect, pad })
  }

  async zoom_on(target: Locator, pad = 60): Promise<void> {
    const box = await target.boundingBox()
    if (box) await this.film.zoom({ ...box, pad })
  }

  wide(): Promise<void> {
    return this.film.wide()
  }

  // Points at something in the lens and clicks it with real input.
  async click_lens(find: string): Promise<void> {
    const rect = await this.lens_rect(find)
    if (!rect) throw new Error(`nothing in the lens matches ${find}`)
    const [x, y] = [rect.x + Math.min(rect.width / 2, 24), rect.y + Math.min(rect.height / 2, 12)]
    await this.film.point(x, y)
    this.film.press(x, y)
    await this.harness.click_lens(find, true)
    await sleep(350)
  }

  // Scrolls the lens smoothly by a number of pixels, as a reader does.
  async scroll(pixels: number): Promise<void> {
    await this.harness.in_lenses(`window.scrollBy({ top: ${pixels}, behavior: "smooth" })`)
    await sleep(1_200)
  }

  // Types a message in the chat with the camera on it, sends it and waits for openMoi's answer.
  async chat(text: string, answer_timeout = 300_000): Promise<void> {
    const input = this.chrome.locator(".composer input")
    const before = await this.chrome.locator(".message.moi").count()
    await this.film.type(input, text, await this.panel())
    await input.press("Enter")
    await this.film.quickly(() => this.chrome.locator(".message.moi").nth(before).waitFor({ timeout: answer_timeout }))
  }

  // The side panel's notices and running work, as text: what openMoi says is going on.
  async said(): Promise<string> {
    return (await this.chrome.locator("aside.side").innerText()).trim()
  }

  // A slow thing nobody needs to watch in full: said in the caption, played fast.
  async wait_for<T>(caption: string, probe: () => Promise<T>, done: (value: T) => boolean, timeout_ms = 600_000): Promise<T> {
    await this.film.say(caption)
    return this.film.quickly(() => eventually(probe, done, timeout_ms))
  }

  // Ends the film and the app; the home stays in recordings/homes for looking at.
  async close(): Promise<void> {
    await this.film.save().catch((error) => console.error(`the film could not be written: ${error}`))
    await this.harness.close()
  }
}
