// Records a scenario in the real app as an mp4: the window is put together from its parts (the chrome page and each
// visible view) a few times a second, with a caption saying what is happening. scripts/compose_video.py makes the mp4.
// The videos go to recordings/scenarios at the repo root; MOI_RECORD=0 turns recording off.
import { execFileSync } from "node:child_process"
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { sleep } from "../../src/shared/timing"
import { REPO_DIR, type Harness } from "./harness"

const CAPTURE_EVERY_MS = 250
const READ_MS = 1_800
const VIDEO_DIR = path.join(REPO_DIR, "recordings", "scenarios")

interface Layer {
  jpeg: string
  x: number
  y: number
  width: number
  height: number
}

interface Capture {
  at: number
  caption: string
  fast: boolean
  layers: Array<Omit<Layer, "jpeg"> & { file: string }>
}

export class Recorder {
  private readonly folder = mkdtempSync(path.join(tmpdir(), "moi_rec_"))
  private readonly captures: Capture[] = []
  private readonly started = Date.now()
  private caption = ""
  private fast = false
  private running = true
  private size = { width: 0, height: 0 }
  private readonly loop: Promise<void>

  constructor(
    private readonly harness: Harness,
    private readonly name: string,
    private readonly title: string,
    private readonly on = process.env.MOI_RECORD !== "0",
  ) {
    this.loop = this.on ? this.run() : Promise.resolve()
  }

  // Says what happens next, under the window, and leaves a moment to read it.
  async say(caption: string): Promise<void> {
    this.caption = caption
    if (this.on) await sleep(READ_MS)
  }

  // A wait nobody needs to watch in full (a read in the background, an edition coming due): played ten times faster.
  async quickly<T>(work: () => Promise<T>): Promise<T> {
    this.fast = true
    try {
      return await work()
    } finally {
      this.fast = false
    }
  }

  // A pause for the viewer to take in what the window shows now.
  async look(ms = READ_MS): Promise<void> {
    if (this.on) await sleep(ms)
  }

  // One still of the window as it is now, as a PNG file, for looking at closely.
  async still(file: string): Promise<string> {
    const layers = await this.layers()
    const target = path.join(VIDEO_DIR, "stills", file)
    mkdirSync(path.dirname(target), { recursive: true })
    const folder = mkdtempSync(path.join(tmpdir(), "moi_still_"))
    const capture = this.stored(folder, 0, layers)
    writeFileSync(path.join(folder, "manifest.json"), JSON.stringify({ title: this.title, ...this.size, captures: [capture] }))
    execFileSync("python3", [path.join(REPO_DIR, "scripts", "compose_video.py"), folder, target, "--still"])
    rmSync(folder, { recursive: true, force: true })
    return target
  }

  private async layers(): Promise<Layer[]> {
    const found = await this.harness.app.evaluate(async ({ BrowserWindow }) => {
      const window = BrowserWindow.getAllWindows().find((candidate) => candidate.webContents.getURL().endsWith("ui/index.html"))
      if (!window) return null
      const [width, height] = window.getContentSize()
      const shot = async (contents: Electron.WebContents, wide: number) => {
        const image = await contents.capturePage()
        return image.isEmpty() ? "" : image.resize({ width: wide }).toJPEG(88).toString("base64")
      }
      const layers = [{ jpeg: await shot(window.webContents, width), x: 0, y: 0, width, height }]
      for (const view of window.contentView.children as Electron.WebContentsView[]) {
        if (!view.getVisible() || !view.webContents || view.webContents.isDestroyed()) continue
        const bounds = view.getBounds()
        layers.push({ jpeg: await shot(view.webContents, bounds.width), ...bounds })
      }
      return { width, height, layers }
    })
    if (!found) return []
    this.size = { width: found.width, height: found.height }
    return found.layers.filter((layer) => layer.jpeg)
  }

  private stored(folder: string, number: number, layers: Layer[]): Capture {
    const files = layers.map((layer, index) => {
      const file = `c${String(number).padStart(5, "0")}_${index}.jpg`
      writeFileSync(path.join(folder, file), Buffer.from(layer.jpeg, "base64"))
      return { file, x: layer.x, y: layer.y, width: layer.width, height: layer.height }
    })
    return { at: (Date.now() - this.started) / 1000, caption: this.caption, fast: this.fast, layers: files }
  }

  private async run(): Promise<void> {
    while (this.running) {
      const began = Date.now()
      const layers = await this.layers().catch(() => [])
      if (layers.length) this.captures.push(this.stored(this.folder, this.captures.length, layers))
      await sleep(Math.max(CAPTURE_EVERY_MS - (Date.now() - began), 20))
    }
  }

  // Ends the recording and writes the mp4; call before the app closes. Returns where the video is.
  async save(): Promise<string | null> {
    this.running = false
    await this.loop
    if (!this.on || !this.captures.length) return null
    const target = path.join(VIDEO_DIR, `${this.name}.mp4`)
    writeFileSync(path.join(this.folder, "manifest.json"), JSON.stringify({ title: this.title, ...this.size, captures: this.captures }))
    execFileSync("python3", [path.join(REPO_DIR, "scripts", "compose_video.py"), this.folder, target])
    rmSync(this.folder, { recursive: true, force: true })
    return target
  }
}
