// Draws the film frame by frame and hands the frames to ffmpeg. The page is stepped, never played: seek(frame) sets
// everything for that instant, the frame is read back as raw pixels and a strip of marks under the picture proves each
// frame read is the frame asked for. Run with Electron:
//   electron promo/render.js --page=film.html --from=0 --to=600 --fps=60 --scale=2 --out=part.mp4
const { app, BrowserWindow } = require("electron")
const { spawn } = require("node:child_process")
const path = require("node:path")

const args = Object.fromEntries(process.argv.slice(2).filter((arg) => arg.startsWith("--")).map((arg) => arg.slice(2).split("=")))
const SCALE = Number(args.scale ?? 2)
const FPS = Number(args.fps ?? 60)
const FROM = Number(args.from ?? 0)
const TO = Number(args.to ?? 60)
// Take every Nth frame only (stills for a look, a rough cut): the film's own clock is unchanged.
const STEP = Number(args.step ?? 1)
const WIDTH = 1920
const HEIGHT = 1080
// The strip under the picture: sixteen squares, one per bit of the frame number.
const STRIP = 8
const BITS = 16
const FFMPEG = process.env.MOI_FFMPEG || "ffmpeg"
const STILLS = args.stills

// The surface is drawn at one device pixel per pixel and the page is zoomed by SCALE, so 1920 wide layouts fill 3840.
app.commandLine.appendSwitch("force-device-scale-factor", "1")
app.commandLine.appendSwitch("force-color-profile", "srgb")

function marked_frame(bitmap, row_bytes) {
  const row = Math.round((HEIGHT + STRIP / 2) * SCALE)
  let frame = 0
  for (let bit = 0; bit < BITS; bit++) {
    const column = Math.round((bit * STRIP + STRIP / 2) * SCALE)
    if (bitmap[row * row_bytes + column * 4 + 1] > 127) frame |= 1 << bit
  }
  return frame
}

function encoder(out) {
  const size = `${WIDTH * SCALE}x${HEIGHT * SCALE}`
  const picture = ["-f", "rawvideo", "-pix_fmt", "bgra", "-s", size, "-r", String(FPS / STEP), "-i", "-"]
  const color = ["-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
  const codec = ["-c:v", "libx264", "-preset", args.preset ?? "medium", "-crf", args.crf ?? "15", "-g", String(FPS), "-bf", "2"]
  return spawn(FFMPEG, ["-loglevel", "error", "-y", ...picture, ...color, ...codec, out], { stdio: ["pipe", "inherit", "inherit"] })
}

function still_writer(folder, frame) {
  const size = `${WIDTH * SCALE}x${HEIGHT * SCALE}`
  const name = path.join(folder, `f${String(frame).padStart(5, "0")}.jpg`)
  return spawn(FFMPEG, ["-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", size, "-i", "-", "-frames:v", "1", "-q:v", "3", name], { stdio: ["pipe", "inherit", "inherit"] })
}

function written(stream, bytes) {
  return new Promise((resolve) => (stream.write(bytes) ? resolve() : stream.once("drain", resolve)))
}

function closed(child) {
  return new Promise((resolve) => {
    child.on("close", resolve)
    child.stdin.end()
  })
}

async function frame_pixels(contents, frame) {
  const row_bytes = WIDTH * SCALE * 4
  for (let attempt = 0; attempt < 40; attempt++) {
    await contents.executeJavaScript(`window.seek(${frame})`)
    const image = await contents.capturePage()
    const bitmap = image.toBitmap()
    if (args.trace && attempt < 2) console.log(`frame ${frame} try ${attempt}: image ${JSON.stringify(image.getSize())}, scale factors ${image.getScaleFactors()}, bytes ${bitmap.length}, wanted ${row_bytes * (HEIGHT + STRIP) * SCALE}, mark ${marked_frame(bitmap, row_bytes)}`)
    if (bitmap.length >= row_bytes * (HEIGHT + STRIP) * SCALE && marked_frame(bitmap, row_bytes) === frame % (1 << BITS)) return bitmap.subarray(0, row_bytes * HEIGHT * SCALE)
  }
  throw new Error(`frame ${frame} never arrived`)
}

async function render() {
  const window = new BrowserWindow({ width: WIDTH * SCALE, height: (HEIGHT + STRIP) * SCALE, show: false, useContentSize: true, enableLargerThanScreen: true, webPreferences: { offscreen: true, backgroundThrottling: false, zoomFactor: SCALE } })
  const contents = window.webContents
  contents.setFrameRate(60)
  const query = { fps: String(FPS) }
  for (const name of ["grain", "hold"]) if (args[name] !== undefined) query[name] = args[name]
  await window.loadFile(path.join(__dirname, args.page ?? "film.html"), { query })
  contents.setZoomFactor(SCALE)
  await contents.executeJavaScript("window.ready")
  if (args.plan) {
    // Only the plan is wanted: where each shot is and what should sound when.
    require("node:fs").writeFileSync(args.plan, await contents.executeJavaScript("window.film_plan()"))
    return
  }
  const frames = args.frames ? args.frames.split(",").map(Number) : Array.from({ length: Math.ceil((TO - FROM) / STEP) }, (_, index) => FROM + index * STEP)
  const video = STILLS ? null : encoder(args.out ?? "part.mp4")
  const started = Date.now()
  for (const [index, frame] of frames.entries()) {
    const pixels = await frame_pixels(contents, frame)
    if (video) await written(video.stdin, pixels)
    else {
      const still = still_writer(STILLS, frame)
      await written(still.stdin, pixels)
      await closed(still)
    }
    if (index % 120 === 119) console.log(`${args.out ?? STILLS}: ${index + 1}/${frames.length} frames, ${((index + 1) / ((Date.now() - started) / 1000)).toFixed(1)} a second`)
  }
  if (video) await closed(video)
  console.log(`${args.out ?? STILLS}: ${frames.length} frames in ${((Date.now() - started) / 1000).toFixed(1)} s`)
}

app.whenReady().then(render).then(
  () => app.quit(),
  (error) => {
    console.error(error)
    app.exit(1)
  },
)
