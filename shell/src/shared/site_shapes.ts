// Readers for sites whose own JSON holds your feed with no link in each post (Instagram, TikTok, YouTube, LinkedIn).
// A post is found by the fields the site gives it, wherever it sits in the JSON, and its link is made from its id the
// way the site itself makes it. A site not named here is read by the general rule in json_items.ts.
import type { RawRecord } from "./types"

type Node = Record<string, unknown>

const MAX_DEPTH = 60
const MAX_NODES = 300_000
const MAX_TEXT = 4000
const NEAR_DEPTH = 10
const PAID = "Sponsored"

interface Shape {
  hosts: string[]
  // The record of a node that is one of the site's posts; null for any other node.
  read(node: Node): RawRecord | null
  // A key under which the site keeps what it was paid to show.
  paid_key(key: string): boolean
}

function is_node(value: unknown): value is Node {
  return typeof value === "object" && value !== null && !Array.isArray(value)
}

function word(value: unknown): string {
  return typeof value === "string" ? value.trim() : typeof value === "number" && Number.isFinite(value) ? String(value) : ""
}

function child(node: Node, ...keys: string[]): Node | null {
  let found: unknown = node
  for (const key of keys) {
    if (Array.isArray(found) && /^\d+$/.test(key)) found = found[Number(key)]
    else if (is_node(found)) found = found[key]
    else return null
  }
  return is_node(found) ? found : null
}

// Text as these sites wrap it: plain, {text}, {simpleText}, {content} or {runs: [{text}]}.
function text_of(value: unknown): string {
  if (typeof value === "string") return value.trim()
  if (!is_node(value)) return ""
  for (const key of ["simpleText", "content", "text"]) if (typeof value[key] === "string") return (value[key] as string).trim()
  // Runs are pieces of one line: joined as they are, their own spaces kept.
  if (Array.isArray(value.runs)) return value.runs.map((run) => (is_node(run) && typeof run.text === "string" ? run.text : "")).join("").trim()
  return is_node(value.text) ? text_of(value.text) : ""
}

// Seconds since 1970, as a number or as digits, to a moment; nothing for what is no time.
function moment(value: unknown): string {
  const seconds = Number(value)
  if (!value || !Number.isFinite(seconds) || seconds < 946_684_800 || seconds > 4_102_444_800) return ""
  return new Date(seconds * 1000).toISOString()
}

function last_url(list: unknown): string {
  if (!Array.isArray(list)) return ""
  const urls = list.map((entry) => (is_node(entry) ? word(entry.url) : "")).filter(Boolean)
  return urls.at(-1) ?? ""
}

// The first string kept under a key anywhere below a node, a few levels down at most.
function string_under(node: unknown, key: string, depth = 0): string {
  if (depth > NEAR_DEPTH || typeof node !== "object" || node === null) return ""
  if (is_node(node) && typeof node[key] === "string") return node[key] as string
  for (const value of Object.values(node)) {
    const found = string_under(value, key, depth + 1)
    if (found) return found
  }
  return ""
}

function record(fields: Record<string, string>): RawRecord {
  return Object.fromEntries(Object.entries(fields).filter(([, value]) => value).map(([key, value]) => [key, value.slice(0, MAX_TEXT)]))
}

function instagram_post(node: Node): RawRecord | null {
  const user = child(node, "user") ?? child(node, "owner")
  const code = word(node.code) || word(node.shortcode)
  const handle = user ? word(user.username) : ""
  if (!code || !handle) return null
  const caption = text_of(node.caption) || text_of(child(node, "edge_media_to_caption", "edges", "0", "node"))
  const video = node.media_type === 2 || node.is_video === true
  const image = word(child(node, "image_versions2", "candidates", "0")?.url) || word(child(node, "carousel_media", "0", "image_versions2", "candidates", "0")?.url) || word(node.display_url)
  return record({
    native_id: code,
    url: `https://www.instagram.com/p/${encodeURIComponent(code)}/`,
    text: caption || `${video ? "A video" : "A photo"} by ${word(user?.full_name) || handle}`,
    author_name: word(user?.full_name),
    author_handle: handle,
    published_at: moment(node.taken_at ?? node.taken_at_timestamp),
    image_url: image,
    media_kind: video ? "video" : "image",
    "extra.avatar_url": word(user?.profile_pic_url),
    "extra.likes": word(node.like_count),
    "extra.sponsored": node.is_paid_partnership === true ? "Paid partnership" : "",
  })
}

function tiktok_post(node: Node): RawRecord | null {
  const author = child(node, "author")
  const handle = author ? word(author.uniqueId) : ""
  const id = word(node.id)
  if (!id || !handle || !child(node, "video") || typeof node.desc !== "string") return null
  const stats = child(node, "stats") ?? child(node, "statsV2")
  return record({
    native_id: id,
    url: `https://www.tiktok.com/@${encodeURIComponent(handle)}/video/${encodeURIComponent(id)}`,
    text: node.desc.trim() || `A video by ${word(author?.nickname) || handle}`,
    author_name: word(author?.nickname),
    author_handle: handle,
    published_at: moment(node.createTime),
    image_url: word(child(node, "video")?.cover) || word(child(node, "video")?.originCover),
    media_kind: "video",
    "extra.avatar_url": word(author?.avatarThumb),
    "extra.likes": word(stats?.diggCount),
    "extra.plays": word(stats?.playCount),
    "extra.sponsored": node.isAd === true ? PAID : "",
  })
}

// A video as YouTube lists it: the older renderer (videoId, title, ownerText) or the newer lockup (contentId, metadata).
function youtube_video(node: Node): RawRecord | null {
  const lockup = child(node, "metadata", "lockupMetadataViewModel")
  if (lockup && word(node.contentId) && /VIDEO/.test(word(node.contentType))) {
    const rows = child(lockup, "metadata", "contentMetadataViewModel")?.metadataRows
    // Each part in full words where the site gives them ("137 thousand views" for "137K"): that says which part is which.
    const parts = (Array.isArray(rows) ? rows : [])
      .flatMap((row) => (is_node(row) && Array.isArray(row.metadataParts) ? row.metadataParts : []))
      .map((part) => (is_node(part) ? word(part.accessibilityLabel) || text_of(part.text) : ""))
      .filter(Boolean)
    const views = parts.find((part) => /\bviews?\b|\bwatching\b/i.test(part)) ?? ""
    const posted = parts.find((part) => /\bago\b/i.test(part)) ?? ""
    const base = string_under(child(lockup, "image"), "canonicalBaseUrl")
    return record({
      native_id: word(node.contentId),
      url: `https://www.youtube.com/watch?v=${encodeURIComponent(word(node.contentId))}`,
      title: text_of(lockup.title),
      // A channel's own page names no channel beside each video: there the parts are only numbers and times.
      author_name: parts.find((part) => part !== views && part !== posted) ?? "",
      author_handle: base.startsWith("/@") ? base.slice(2) : "",
      image_url: last_url(child(node, "contentImage", "thumbnailViewModel", "image")?.sources),
      media_kind: "video",
      "extra.views": views,
      "extra.posted": posted,
    })
  }
  const id = word(node.videoId)
  const title = text_of(node.title) || text_of(node.headline)
  if (!id || !title || !child(node, "thumbnail")) return null
  const owner = child(node, "ownerText") ?? child(node, "longBylineText") ?? child(node, "shortBylineText")
  const base = word(child(owner ?? {}, "runs", "0", "navigationEndpoint", "browseEndpoint")?.canonicalBaseUrl)
  return record({
    native_id: id,
    url: `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`,
    title,
    text: text_of(node.descriptionSnippet),
    author_name: text_of(owner),
    author_handle: base.startsWith("/@") ? base.slice(2) : "",
    image_url: last_url(child(node, "thumbnail")?.thumbnails),
    media_kind: "video",
    "extra.views": text_of(node.viewCountText) || text_of(node.shortViewCountText),
    "extra.posted": text_of(node.publishedTimeText),
    "extra.length": text_of(node.lengthText),
  })
}

function linkedin_post(node: Node): RawRecord | null {
  const actor = child(node, "actor")
  const text = text_of(child(node, "commentary")?.text)
  if (!actor || !text) return null
  const urn = /urn:li:(?:activity|ugcPost|share):\d+/.exec(`${word(child(node, "metadata")?.backendUrn)} ${word(node.entityUrn)} ${word(node.updateUrn)}`)?.[0] ?? ""
  const shared = word(child(node, "socialContent")?.shareUrl)
  if (!urn && !shared) return null
  const profile = /linkedin\.com\/(?:in|company|school)\/([^/?#]+)/.exec(word(child(actor, "navigationContext")?.actionTarget))?.[1] ?? ""
  return record({
    native_id: urn || shared,
    url: shared || `https://www.linkedin.com/feed/update/${urn}/`,
    text,
    author_name: text_of(actor.name),
    author_handle: profile,
    "extra.headline": text_of(actor.description),
    "extra.sponsored": /promoted|sponsored/i.test(text_of(actor.subDescription)) ? PAID : "",
  })
}

const SHAPES: Shape[] = [
  { hosts: ["instagram.com"], read: instagram_post, paid_key: (key) => key === "ad" || key.startsWith("ad_") },
  { hosts: ["tiktok.com"], read: tiktok_post, paid_key: () => false },
  { hosts: ["youtube.com"], read: youtube_video, paid_key: (key) => /^ad[A-Z]|Ad[A-Z]|[Pp]romoted/.test(key) },
  { hosts: ["linkedin.com"], read: linkedin_post, paid_key: () => false },
]

function shape_for(page_url: string): Shape | null {
  try {
    const host = new URL(page_url).hostname.toLowerCase()
    return SHAPES.find((shape) => shape.hosts.some((name) => host === name || host.endsWith(`.${name}`))) ?? null
  } catch {
    return null
  }
}

// Whether the page is on a site with a reader of its own here.
export function has_shape(page_url: string): boolean {
  return shape_for(page_url) !== null
}

// The site's posts found anywhere in its JSON, each link once and in the order met; null for a site with no reader
// of its own. What sits under a key the site keeps its paid posts in is marked as sponsored.
export function shaped_records(value: unknown, page_url: string): RawRecord[] | null {
  const shape = shape_for(page_url)
  if (!shape) return null
  const found = new Map<string, RawRecord>()
  const waiting: Array<{ value: unknown; depth: number; paid: boolean }> = [{ value, depth: 0, paid: false }]
  let seen = 0
  while (waiting.length && seen < MAX_NODES) {
    const { value: current, depth, paid } = waiting.pop() as { value: unknown; depth: number; paid: boolean }
    seen += 1
    if (depth > MAX_DEPTH) continue
    if (Array.isArray(current)) {
      // Pushed last first, so the list is walked in its own order.
      for (let index = current.length - 1; index >= 0; index -= 1) waiting.push({ value: current[index], depth: depth + 1, paid })
      continue
    }
    if (!is_node(current)) continue
    const post = shape.read(current)
    if (post) {
      if (!found.has(post.url)) found.set(post.url, paid && !post["extra.sponsored"] ? { ...post, "extra.sponsored": PAID } : post)
      continue
    }
    const entries = Object.entries(current)
    for (let index = entries.length - 1; index >= 0; index -= 1) waiting.push({ value: entries[index][1], depth: depth + 1, paid: paid || shape.paid_key(entries[index][0]) })
  }
  return [...found.values()]
}
