// The stage's page: what a view was made into (a digest, audio, a video, a poster), written by the host from the
// rendition and its script. The page loads nothing but the file itself, from its own address. Something spoken runs
// one script, the host's own, so the words show as they are said; anything else runs none.
import type { Rendition } from "./types"

export const STAGE_SCHEME = "moi-stage"
export const STAGE_CSP = "default-src 'none'; media-src 'self'; img-src 'self'; style-src 'unsafe-inline'"
// The one script the stage ever runs: the same for every rendition, let through by its hash and by nothing else.
// It reads the times the page was written with and moves with the player; no word of an item or a model is in it.
export const STAGE_SCRIPT = [
  "(() => {",
  "  const media = document.querySelector('audio, video')",
  "  const parts = Array.from(document.querySelectorAll('section[data-start]'))",
  "  const bars = Array.from(document.querySelectorAll('.wave i'))",
  "  if (!media || !parts.length) return",
  "  const starts = parts.map((part) => Number(part.dataset.start))",
  "  const follow = () => {",
  "    const now = media.currentTime",
  "    const total = media.duration || Number(document.body.dataset.seconds) || 1",
  "    let at = 0",
  "    for (let index = 0; index < starts.length; index++) if (starts[index] <= now) at = index",
  "    const end = at + 1 < starts.length ? starts[at + 1] : total",
  "    parts.forEach((part, index) => part.classList.toggle('now', index === at))",
  "    const said = Math.floor(((now - starts[at]) / Math.max(end - starts[at], 0.1)) * (parts[at].querySelectorAll('p span').length + 1))",
  "    parts.forEach((part, index) => part.querySelectorAll('p span').forEach((word, place) => word.classList.toggle('said', index === at && place < said)))",
  "    bars.forEach((bar, index) => bar.classList.toggle('played', index / bars.length < now / total))",
  "  }",
  "  media.addEventListener('timeupdate', follow)",
  "  media.addEventListener('seeked', follow)",
  "  parts.forEach((part, index) => part.addEventListener('click', () => { media.currentTime = starts[index]; media.play() }))",
  "  const wave = document.querySelector('.wave')",
  "  if (wave) wave.addEventListener('click', (event) => { const box = wave.getBoundingClientRect(); media.currentTime = ((event.clientX - box.left) / box.width) * (media.duration || 0) })",
  "  follow()",
  "})()",
].join("\n")
// The SHA-256 of STAGE_SCRIPT, as a content security policy names it. A test works it out again: a script changed
// without its hash is a script that does not run.
export const STAGE_SCRIPT_HASH = "sha256-jQoia2dVinJDz78Gx9O0Wa7GCiXJO/LEN09SfseEBLU="
export const SPOKEN_CSP = `${STAGE_CSP}; script-src '${STAGE_SCRIPT_HASH}'`
// The most of a file sent for one request: a player asks for the rest as it goes.
export const MAX_RANGE_BYTES = 4 * 1024 * 1024

export function stage_url(rendition_id: string): string {
  return `${STAGE_SCHEME}://rendition/${encodeURIComponent(rendition_id)}/`
}

export function escape_html(text: string): string {
  return text.replace(/[&<>"']/g, (character) => `&#${character.charCodeAt(0)};`)
}

// A length as people read it: 1:52.
export function clock(seconds: number): string {
  const whole = Math.max(0, Math.round(seconds))
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`
}

// A rendition by its form alone, without the article: "video", "digest".
export function form_noun(rendition: Rendition): string {
  return rendition.label.replace(/^an? /, "")
}

// How you would call it: "Video of Morning".
export function rendition_title(rendition: Rendition): string {
  const noun = form_noun(rendition)
  return `${noun.charAt(0).toUpperCase()}${noun.slice(1)} of ${rendition.title || rendition.view_id}`
}

function player(rendition: Rendition): string {
  if (rendition.media_type.startsWith("video/")) return `<video controls autoplay playsinline src="media"></video>`
  if (rendition.media_type.startsWith("audio/")) return `<audio controls autoplay src="media"></audio>`
  if (rendition.media_type.startsWith("image/")) return `<img alt="" src="media">`
  return ""
}

const STYLE = `
  html { background: var(--bg, #fcf8ef); color: var(--text, #232720); font-family: var(--font, sans-serif); }
  body { margin: 0 auto; max-width: 860px; padding: 28px 28px 64px; }
  header small { color: var(--accent, #b5401b); font-size: 12px; font-weight: 600; letter-spacing: 0.12em; text-transform: uppercase; }
  h1 { font: 400 34px/1.15 var(--font-reader, Georgia, serif); letter-spacing: -0.02em; margin: 6px 0 20px; }
  video, img { display: block; width: 100%; border-radius: 12px; background: #000; box-shadow: var(--shadow, none); }
  img { background: none; }
  audio { display: block; width: 100%; }
  .wave { display: flex; align-items: center; gap: 2px; height: 72px; margin: 2px 0 14px; cursor: pointer; }
  .wave i { flex: 1; min-height: 3px; border-radius: 2px; background: var(--line, #ded9c9); }
  .wave i.played { background: var(--accent, #b5401b); }
  section[data-start] { cursor: pointer; }
  section.now h2 { color: var(--accent, #b5401b); }
  section.now p span { color: var(--muted, #646458); transition: color .25s; }
  section.now p span.said { color: var(--text, #232720); }
  section { border-top: 1px solid var(--line, #ded9c9); margin-top: 22px; padding-top: 16px; }
  h2 { font: 400 22px/1.2 var(--font-reader, Georgia, serif); margin: 0 0 8px; }
  p { font-size: 16px; line-height: 1.6; margin: 0 0 8px; color: var(--text, #232720); }
  li { font-size: 14px; line-height: 1.5; color: var(--muted, #646458); }
  ul { margin: 0; padding-left: 18px; }
`

// Something spoken whose scenes have their times: the page can show the words as they are said.
export function is_spoken(rendition: Rendition): boolean {
  const timed = rendition.media_type.startsWith("audio/") || rendition.media_type.startsWith("video/")
  return timed && (rendition.starts?.length ?? 0) > 0 && rendition.starts?.length === rendition.script?.scenes.length
}

// The voice's wave, for something to listen to: one bar for each number, as tall as the voice is loud there.
function wave(rendition: Rendition): string {
  if (!rendition.media_type.startsWith("audio/") || !rendition.wave?.length) return ""
  const bars = rendition.wave.map((height) => `<i style="height:${Math.min(100, Math.max(4, Math.round(Number(height) || 0)))}%"></i>`).join("")
  return `<div class="wave" aria-hidden="true">${bars}</div>`
}

// The whole page for one rendition. tokens are the shared design tokens (the host's own CSS), put before the styles.
export function stage_html(rendition: Rendition, tokens = ""): string {
  const about = [rendition.seconds && !rendition.media_type.startsWith("text/") && !rendition.media_type.startsWith("image/") ? clock(rendition.seconds) : "", rendition.reused ? "unchanged since it was made" : ""]
  const spoken = is_spoken(rendition)
  const scenes = (rendition.script?.scenes ?? [])
    .map((scene, index) => {
      const points = scene.points.length ? `<ul>${scene.points.map((point) => `<li>${escape_html(point)}</li>`).join("")}</ul>` : ""
      // Each word in an element of its own, so the one script can light them as the voice reaches them.
      const said = spoken ? scene.narration.split(/\s+/).filter(Boolean).map((word) => `<span>${escape_html(word)}</span>`).join(" ") : escape_html(scene.narration)
      const start = spoken ? ` data-start="${Number(rendition.starts?.[index]) || 0}"` : ""
      return `<section${start}>${scene.heading ? `<h2>${escape_html(scene.heading)}</h2>` : ""}<p>${said}</p>${points}</section>`
    })
    .join("")
  const kicker = [rendition_title(rendition), ...about.filter(Boolean)].map(escape_html).join(" · ")
  return (
    `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${spoken ? SPOKEN_CSP : STAGE_CSP}">` +
    `<title>${escape_html(rendition_title(rendition))}</title><style>${tokens.replace(/<\//g, "<\\/")}</style><style>${STYLE}</style></head>` +
    `<body data-seconds="${Number(rendition.seconds) || 0}"><header><small>${kicker}</small><h1>${escape_html(rendition.script?.title || rendition.title)}</h1></header>${wave(rendition)}${player(rendition)}${scenes}` +
    `${spoken ? `<script>${STAGE_SCRIPT}</script>` : ""}</body></html>`
  )
}

// The part of a file a Range header asks for, at most MAX_RANGE_BYTES of it; null for a range that cannot be given.
export function byte_range(header: string | null, size: number): { start: number; end: number } | null {
  if (size <= 0) return null
  if (!header) return { start: 0, end: Math.min(size, MAX_RANGE_BYTES) - 1 }
  const found = /^bytes=(\d*)-(\d*)$/.exec(header.trim())
  if (!found || (!found[1] && !found[2])) return null
  const start = found[1] ? Number(found[1]) : Math.max(size - Number(found[2]), 0)
  const last = found[1] && found[2] ? Number(found[2]) : size - 1
  if (start >= size || last < start) return null
  return { start, end: Math.min(last, size - 1, start + MAX_RANGE_BYTES - 1) }
}
