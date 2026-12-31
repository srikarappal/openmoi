// The lens engine as the brain's drawing tool: each scene of a video or a poster is drawn by the scene page in a
// hidden window, with the same walls as any lens (no network, pictures only through the media proxy), then
// photographed into the file the brain named.
import { writeFileSync } from "node:fs"
import path from "node:path"
import { BrowserWindow } from "electron"
import { lens_data_url, with_media } from "../shared/lens_doc"
import { sleep, with_timeout } from "../shared/timing"
import type { Drawing, HostToLens } from "../shared/types"
import { forget_media, media_url } from "./media"
import { forget_lens, lens_preferences } from "./sessions"
import { Signal, is_ready, render_ms } from "./smoke"

const READY_TIMEOUT_MS = 8_000
const RENDER_TIMEOUT_MS = 5_000
const PICTURE_TIMEOUT_MS = 6_000
const SETTLE_MS = 250
// A scene's words (or a poster), one of its pictures, or the card that closes a film.
const SCENE_FILE = /^(scene_\d{2,3}|plate_\d{2,3}_\d|credits)\.png$/
// Resolves once every picture of the scene has loaded or failed.
const PICTURES_SETTLED = `Promise.all(Array.from(document.images, (image) => image.complete ? null : new Promise((done) => {
  image.addEventListener("load", done, { once: true })
  image.addEventListener("error", done, { once: true })
}))).then(() => true)`

function ignore(): void {}

export interface Studio {
  draw(drawing: Drawing): Promise<string[]>
}

export class SceneStudio implements Studio {
  constructor(
    private readonly lens_preload: string,
    private readonly lens_tokens = "",
  ) {}

  // Draws every scene and writes each picture where the brain asked; the names of the files it wrote.
  async draw(drawing: Drawing): Promise<string[]> {
    if (drawing.scenes.some((scene) => !path.isAbsolute(scene.file) || !SCENE_FILE.test(path.basename(scene.file)))) throw new Error("a scene has no proper file to go to")
    // See through, with no frame: a scene's words are photographed on nothing, to be laid over its moving pictures.
    const window = new BrowserWindow({
      show: false,
      width: drawing.width,
      height: drawing.height,
      useContentSize: true,
      transparent: true,
      frame: false,
      webPreferences: { ...lens_preferences(this.lens_preload), backgroundThrottling: false },
    })
    const contents = window.webContents
    contents.on("will-navigate", (event) => event.preventDefault())
    contents.setWindowOpenHandler(() => ({ action: "deny" }))
    const ready = new Signal("moi:lens_event", contents.id, is_ready, READY_TIMEOUT_MS)
    try {
      await contents.loadURL(lens_data_url(drawing.lens, this.lens_tokens))
      if (!(await ready.promise)) throw new Error("the scene page never got ready")
      const drawn: string[] = []
      for (const scene of drawing.scenes) {
        const timing = new Signal("moi:lens_timing", contents.id, render_ms, RENDER_TIMEOUT_MS)
        forget_media(contents.id)
        const message: HostToLens = {
          type: "render",
          title: scene.heading,
          items: with_media(scene.items, (url) => media_url(contents.id, url)),
          cursor: null,
          scene: { index: scene.index, total: scene.total, view: scene.view, points: scene.points, layer: scene.layer ?? "whole", by: scene.by ?? [], credits: scene.credits ?? [] },
        }
        contents.send("moi:lens", message)
        await timing.promise
        await with_timeout(contents.executeJavaScript(PICTURES_SETTLED), PICTURE_TIMEOUT_MS, "the scene's pictures").catch(ignore)
        await sleep(SETTLE_MS)
        const picture = await contents.capturePage()
        if (picture.isEmpty()) throw new Error(`scene ${scene.index + 1} could not be photographed`)
        writeFileSync(scene.file, picture.toPNG())
        drawn.push(path.basename(scene.file))
      }
      return drawn
    } finally {
      ready.finish(null)
      forget_lens(contents.id)
      window.destroy()
    }
  }
}
