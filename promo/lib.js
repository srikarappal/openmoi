// The film's clock and tools. Nothing here plays by itself: every shot is a function of time, so any frame can be
// drawn alone and the same frame is always the same picture. Time is counted in beats (120 a minute) so cuts land on
// the music.
const ASKED = new URLSearchParams(location.search)
const FPS = Number(ASKED.get("fps") || 60)
// How strong the film grain is (0 for none) and how many frames one pattern of it stays.
const GRAIN = Number(ASKED.get("grain") ?? 0.16)
const GRAIN_HOLD = Number(ASKED.get("hold") ?? 2)
const BEAT = 0.5
const PAPER = "#fcf8ef"
const INK = "#1c211e"
const RUST = "#b5401b"
const stage = document.getElementById("stage")
const FILM = { shots: [], events: [], flashes: [], cursor: 0, now: 0 }

function clamp(value, low = 0, high = 1) {
  return Math.min(high, Math.max(low, value))
}

// How far along something is that starts at start and takes length, from 0 to 1.
function ramp(time, start, length) {
  return clamp((time - start) / length)
}

function mix(from, to, amount) {
  return from + (to - from) * amount
}

const EASE = {
  out3: (p) => 1 - (1 - p) ** 3,
  out5: (p) => 1 - (1 - p) ** 5,
  expo: (p) => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)),
  in3: (p) => p ** 3,
  in5: (p) => p ** 5,
  io3: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
  back: (p) => 1 + 2.4 * (p - 1) ** 3 + 1.4 * (p - 1) ** 2,
}

function el(tag, class_name, text) {
  const node = document.createElement(tag)
  if (class_name) node.className = class_name
  if (text !== undefined) node.textContent = text
  return node
}

function html(tag, class_name, markup) {
  const node = el(tag, class_name)
  node.innerHTML = markup
  return node
}

// The same numbers every run: nothing in the film is left to chance.
function prng(seed) {
  let state = seed >>> 0
  return () => {
    state = (state + 0x6d2b79f5) >>> 0
    let mixed = Math.imul(state ^ (state >>> 15), 1 | state)
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296
  }
}

// A sound the score should make, at a beat counted from the start of the shot being built.
function note(beat_in_shot, kind, power = 1) {
  FILM.events.push({ time: Number(((FILM.now + beat_in_shot) * BEAT).toFixed(4)), kind, power })
}

// One tick of a key per letter typed.
function note_typing(beat_in_shot, text, per_second) {
  Array.from(text).forEach((letter, index) => {
    if (letter !== " ") note(beat_in_shot + index / per_second / BEAT, "key", 0.6)
  })
}

function flash(beat_in_shot, color = "#fff", length = 0.1, strength = 1) {
  FILM.flashes.push({ time: (FILM.now + beat_in_shot) * BEAT, color, length, strength })
}

// A shot: a full frame section shown for its beats. build fills it and returns how to draw it at a time.
function add_shot(name, beats, build, sound = "cut") {
  const root = el("section", `shot ${name.split(":")[0]}`)
  root.style.display = "none"
  stage.append(root)
  FILM.now = FILM.cursor
  const start = FILM.cursor * BEAT
  if (sound) note(0, sound)
  const update = build(root, beats * BEAT) || null
  FILM.shots.push({ name, root, start, end: start + beats * BEAT, update, on: false })
  FILM.cursor += beats
}

// A layer under or over several shots, placed by beat instead of in line.
function add_layer(name, start_beat, beats, build) {
  const root = el("section", `shot layer ${name}`)
  root.style.display = "none"
  stage.append(root)
  FILM.now = start_beat
  const update = build(root, beats * BEAT) || null
  FILM.shots.push({ name, root, start: start_beat * BEAT, end: (start_beat + beats) * BEAT, update, on: false })
}

// Words that come up from behind a line, one after another.
function split_words(target, text) {
  const parts = []
  text.split(" ").forEach((word, index, all) => {
    const mask = el("span", "mask")
    const inner = el("span", "rise", word)
    mask.append(inner)
    target.append(mask)
    if (index < all.length - 1) target.append(" ")
    parts.push(inner)
  })
  return parts
}

function rise(parts, time, start = 0, stagger = 0.05, length = 0.6) {
  parts.forEach((part, index) => {
    const amount = EASE.expo(ramp(time, start + index * stagger, length))
    part.style.transform = `translateY(${((1 - amount) * 112).toFixed(2)}%)`
  })
}

// A line of big words in a block, split for rising; markup may hold <i> and <b> for emphasis.
function lines(target, texts, class_name = "") {
  const parts = []
  for (const text of texts) {
    const line = el("div", `line ${class_name}`)
    for (const piece of text.split(/(<i>.*?<\/i>|<b>.*?<\/b>)/).filter(Boolean)) {
      const tagged = /^<([ib])>(.*)<\/\1>$/.exec(piece)
      const holder = tagged ? el(tagged[1]) : line
      if (tagged) line.append(holder)
      parts.push(...split_words(holder, (tagged ? tagged[2] : piece).trim()))
      line.append(" ")
    }
    target.append(line)
  }
  return parts
}

// Text as far as it has been typed.
function typed(target, text, time, start, per_second) {
  const count = clamp(Math.floor((time - start) * per_second), 0, text.length)
  if (target.dataset.count !== String(count)) {
    target.textContent = text.slice(0, count)
    target.dataset.count = String(count)
  }
  return count
}

// The caret: steady while typing, on for the first half of every second otherwise.
function caret_on(time, typing) {
  return typing || time % 1 < 0.5
}

// A slow move toward the picture, so nothing ever stands still.
function push(node, time, length, from = 1, to = 1.04, origin = "50% 50%") {
  node.style.transformOrigin = origin
  node.style.transform = `scale(${mix(from, to, time / length).toFixed(5)})`
}

// The largest size at which text fits a width, measured once.
const measurer = document.createElement("canvas").getContext("2d")
function fit_size(text, family, weight, width, tracking = 0) {
  measurer.font = `${weight} 100px ${family}`
  const measured = measurer.measureText(text).width + tracking * 100 * text.length
  return (width / measured) * 100
}

// Film grain: a few tiles of specks made once, moved to a new place every frame.
function make_grain() {
  const size = 256
  const canvas = document.createElement("canvas")
  canvas.width = canvas.height = size
  const context = canvas.getContext("2d")
  const pixels = context.createImageData(size, size)
  const random = prng(7)
  for (let index = 0; index < size * size; index++) {
    const light = random() < 0.5 ? 0 : 255
    pixels.data.set([light, light, light, Math.floor(random() * 26)], index * 4)
  }
  context.putImageData(pixels, 0, 0)
  const grain = el("div", "grain")
  grain.style.backgroundImage = `url(${canvas.toDataURL()})`
  return grain
}

const grain = make_grain()
const flasher = el("div", "flasher")
const strip = document.getElementById("strip")
for (let bit = 0; bit < 16; bit++) strip.append(el("i"))

function draw_overlays(time, frame) {
  const random = prng(Math.floor(frame / GRAIN_HOLD) * 7919 + 13)
  grain.style.backgroundPosition = `${Math.floor(random() * 256)}px ${Math.floor(random() * 256)}px`
  grain.style.opacity = GRAIN
  let strongest = 0
  let color = "#fff"
  for (const one of FILM.flashes) {
    const amount = time >= one.time ? (1 - ramp(time, one.time, one.length)) * one.strength : 0
    if (amount > strongest) [strongest, color] = [amount, one.color]
  }
  flasher.style.opacity = strongest.toFixed(3)
  flasher.style.background = color
  for (let bit = 0; bit < 16; bit++) strip.children[bit].style.background = (frame >> bit) & 1 ? "#fff" : "#000"
}

window.seek = (frame) => {
  const time = frame / FPS
  for (const shot of FILM.shots) {
    const active = time >= shot.start - 1e-6 && time < shot.end - 1e-6
    if (active !== shot.on) {
      shot.root.style.display = active ? "block" : "none"
      shot.on = active
    }
    if (active && shot.update) shot.update(time - shot.start, shot.end - shot.start)
  }
  draw_overlays(time, frame)
  return new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
}

// What the score and the cutter need to know: how long, where each shot is, what should sound when.
window.film_plan = () =>
  JSON.stringify({
    fps: FPS,
    beat: BEAT,
    seconds: FILM.cursor * BEAT,
    shots: FILM.shots.map((shot) => ({ name: shot.name, start: shot.start, end: shot.end })),
    events: FILM.events.slice().sort((first, second) => first.time - second.time),
  })
