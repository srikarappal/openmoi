// Records a scenario in the real app as an mp4. The app photographs its own window a few times a second (the chrome
// page and each visible view, at the screen's sharpness) while the test goes on; the test adds marks: a caption, a
// place for the camera to move in on, where the pointer goes and clicks, waits to play fast. scripts/compose_video.py
// turns the captures and marks into the film. Videos go to recordings/scenarios at the repo root; MOI_RECORD=0 turns
// recording off.
import { execFileSync } from "node:child_process"
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import type { ElectronApplication, Locator } from "@playwright/test"
import { sleep } from "../../src/shared/timing"
import { REPO_DIR } from "./harness"

const CAPTURE_EVERY_MS = 130
const READ_MS = 2_200
const MOVE_MS = 550
const VIDEO_DIR = path.join(REPO_DIR, "recordings", "scenarios")

export interface Rect {
  x: number
  y: number
  width: number
  height: number
  // Room to leave around the place when the camera moves in on it.
  pad?: number
}

interface Capture {
  at: number
  width: number
  height: number
  layers: Array<Rect & { file: string; pixel_width: number }>
}

type Mark =
  | { at: number; kind: "caption"; text: string }
  | { at: number; kind: "zoom"; rect: Rect | null }
  | { at: number; kind: "cursor"; x: number; y: number }
  | { at: number; kind: "click"; x: number; y: number }
  | { at: number; kind: "fast"; on: boolean }
  | { at: number; kind: "still"; file: string }

interface RecorderHost {
  app: ElectronApplication
}

export class Recorder {
  private readonly folder = mkdtempSync(path.join(tmpdir(), "moi_rec_"))
  private readonly marks: Mark[] = []
  private readonly started = Date.now()
  private readonly ready: Promise<void>

  constructor(
    private readonly host: RecorderHost,
    private readonly name: string,
    private readonly title: string,
    private readonly on = process.env.MOI_RECORD !== "0",
  ) {
    this.ready = this.on ? this.start() : Promise.resolve()
  }

  private now(): number {
    return (Date.now() - this.started) / 1000
  }

  // The app photographs itself: a loop in its main process writes each layer of the window to the folder.
  private async start(): Promise<void> {
    await this.host.app.evaluate(
      async ({ BrowserWindow }, { folder, every_ms }) => {
        const fs = process.getBuiltinModule("node:fs")
        const state = { running: true, busy: Promise.resolve(), captures: [] as unknown[] }
        ;(globalThis as Record<string, unknown>).moi_recording = state
        const shoot = async (): Promise<void> => {
          const window = BrowserWindow.getAllWindows().find((candidate) => candidate.webContents.getURL().endsWith("ui/index.html"))
          if (!window) return
          const [width, height] = window.getContentSize()
          const number = state.captures.length
          const at = Date.now()
          const layers: unknown[] = []
          const parts = [{ contents: window.webContents, bounds: { x: 0, y: 0, width, height } }]
          for (const view of window.contentView.children as Electron.WebContentsView[]) {
            if (view.getVisible() && view.webContents && !view.webContents.isDestroyed()) parts.push({ contents: view.webContents, bounds: view.getBounds() })
          }
          for (const [index, part] of parts.entries()) {
            const image = await part.contents.capturePage()
            if (image.isEmpty()) continue
            const file = `c${String(number).padStart(5, "0")}_${index}.jpg`
            fs.writeFileSync(`${folder}/${file}`, image.toJPEG(90))
            layers.push({ file, ...part.bounds, pixel_width: image.getSize().width })
          }
          if (layers.length) state.captures.push({ at, width, height, layers })
        }
        const loop = async (): Promise<void> => {
          while (state.running) {
            const began = Date.now()
            await shoot().catch(() => undefined)
            await new Promise((resolve) => setTimeout(resolve, Math.max(every_ms - (Date.now() - began), 15)))
          }
        }
        state.busy = loop()
      },
      { folder: this.folder, every_ms: CAPTURE_EVERY_MS },
    )
  }

  // Says what happens next, under the window, and leaves a moment to read it.
  async say(text: string): Promise<void> {
    this.marks.push({ at: this.now(), kind: "caption", text })
    if (this.on) await sleep(READ_MS)
  }

  // A pause for the viewer to take in what the window shows now.
  async look(ms = READ_MS): Promise<void> {
    if (this.on) await sleep(ms)
  }

  // Moves the camera in on a part of the window (in window coordinates), and waits for it to get there.
  async zoom(rect: Rect): Promise<void> {
    this.marks.push({ at: this.now(), kind: "zoom", rect })
    if (this.on) await sleep(900)
  }

  // Moves the camera back out to the whole window.
  async wide(): Promise<void> {
    this.marks.push({ at: this.now(), kind: "zoom", rect: null })
    if (this.on) await sleep(900)
  }

  // Glides the pointer to a place and waits for it to arrive.
  async point(x: number, y: number): Promise<void> {
    this.marks.push({ at: this.now(), kind: "cursor", x, y })
    if (this.on) await sleep(MOVE_MS)
  }

  // Marks a click where the pointer is (the test does the real click).
  press(x: number, y: number): void {
    this.marks.push({ at: this.now(), kind: "click", x, y })
  }

  // Points at something in the chrome page, clicks it for real and shows the click.
  async click(target: Locator): Promise<void> {
    const box = await target.boundingBox()
    if (box) {
      const [x, y] = [box.x + box.width / 2, box.y + box.height / 2]
      await this.point(x, y)
      this.press(x, y)
    }
    await target.click()
    if (this.on) await sleep(350)
  }

  // Types into a field of the chrome page the way a person does, with the camera on it.
  async type(target: Locator, text: string, around?: Rect): Promise<void> {
    const box = await target.boundingBox()
    if (box) {
      await this.point(box.x + 24, box.y + box.height / 2)
      await this.zoom(around ?? { ...box, pad: 90 })
    }
    await target.click()
    await target.pressSequentially(text, { delay: this.on ? 38 : 0 })
    if (this.on) await sleep(500)
  }

  // A wait nobody needs to watch in full (a read in the background, an edition coming due): played fast.
  async quickly<T>(work: () => Promise<T>): Promise<T> {
    this.marks.push({ at: this.now(), kind: "fast", on: true })
    try {
      return await work()
    } finally {
      this.marks.push({ at: this.now(), kind: "fast", on: false })
    }
  }

  // The film's frame at this moment, written as a PNG next to the videos when the film is made: for looking closely.
  async still(file: string): Promise<string> {
    if (this.on) await sleep(250)
    this.marks.push({ at: this.now(), kind: "still", file })
    if (this.on) await sleep(250)
    return path.join(VIDEO_DIR, "stills", file)
  }

  // Ends the recording and writes the mp4; call before the app closes. Returns where the video is.
  async save(): Promise<string | null> {
    if (!this.on) return null
    await this.ready
    const captures = await this.host.app.evaluate(async () => {
      const state = (globalThis as Record<string, unknown>).moi_recording as { running: boolean; busy: Promise<void>; captures: Capture[] } | undefined
      if (!state) return []
      state.running = false
      await state.busy
      return state.captures
    })
    if (!captures.length) return null
    const first = captures[0].at
    const base = (first - this.started) / 1000
    const target = path.join(VIDEO_DIR, `${this.name}.mp4`)
    mkdirSync(VIDEO_DIR, { recursive: true })
    const manifest = {
      title: this.title,
      width: captures[0].width,
      height: captures[0].height,
      captures: captures.map((capture) => ({ ...capture, at: (capture.at - first) / 1000 })),
      marks: this.marks.map((mark) => ({ ...mark, at: Math.max(mark.at - base, 0) })),
    }
    writeFileSync(path.join(this.folder, "manifest.json"), JSON.stringify(manifest))
    execFileSync("python3", [path.join(REPO_DIR, "scripts", "compose_video.py"), this.folder, target], { stdio: "inherit" })
    rmSync(this.folder, { recursive: true, force: true })
    return target
  }
}
