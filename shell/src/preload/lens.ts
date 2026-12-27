// Preload for lens views: exposes the moi helper, the only thing a lens can call.
import { contextBridge, ipcRenderer } from "electron"
import type { HostToLens, LensToHost, ViewItem } from "../shared/types"

type Listener = (items: ViewItem[], cursor: string | null, note: string | null, title?: string, scene?: HostToLens["scene"]) => void

const listeners: Record<HostToLens["type"], Listener[]> = { render: [], append: [], update: [] }

// The same viewport logic serves both the default layout and saved user layouts.
let available_cursor: string | null = null
let requested_cursor: string | null = null
let frame_pending = false

function request_more(cursor: string): void {
  if (requested_cursor === cursor) return
  requested_cursor = cursor
  send({ type: "more", cursor })
}

function check_buffer(): void {
  frame_pending = false
  const root = document.scrollingElement
  if (!root || !available_cursor || document.hidden || !window.innerHeight) return
  // Keep two screens ahead. Only request a remote continuation after the user scrolls.
  if (available_cursor === "deeper" && !root.scrollTop) return
  const remaining = root.scrollHeight - root.scrollTop - window.innerHeight
  if (remaining <= 2 * window.innerHeight) request_more(available_cursor)
}

function schedule_buffer(): void {
  if (frame_pending || !available_cursor || requested_cursor) return
  frame_pending = true
  requestAnimationFrame(check_buffer)
}

window.addEventListener("scroll", schedule_buffer, { passive: true })
window.addEventListener("resize", schedule_buffer)
document.addEventListener("visibilitychange", schedule_buffer)

interface Anchor {
  id: string
  top: number
}

function visible_anchor(): Anchor | null {
  if (!window.scrollY) return null
  for (const card of document.querySelectorAll<HTMLElement>("[data-item-id]")) {
    const rect = card.getBoundingClientRect()
    if (rect.bottom > 0 && rect.top < window.innerHeight && card.dataset.itemId) return { id: card.dataset.itemId, top: rect.top }
  }
  return null
}

function restore_anchor(anchor: Anchor): void {
  const card = document.querySelector(`[data-item-id="${CSS.escape(anchor.id)}"]`)
  if (card) window.scrollBy({ top: card.getBoundingClientRect().top - anchor.top, behavior: "instant" })
}

// A render is timed until its items are in the page and laid out, however the lens spreads its work over frames.
const SETTLE_LIMIT_MS = 2_000

function report_timing(type: string, count: number, started: number): void {
  ipcRenderer.send("moi:lens_timing", { type, count, ms: performance.now() - started })
}

function report_when_shown(type: string, count: number, started: number): void {
  if (document.querySelectorAll("[data-item-id]").length >= count || performance.now() - started > SETTLE_LIMIT_MS) {
    document.body?.getBoundingClientRect()
    report_timing(type, count, started)
  } else {
    requestAnimationFrame(() => report_when_shown(type, count, started))
  }
}

// How long the lens took to handle each message, for the test gate's speed check.
ipcRenderer.on("moi:lens", (_event, message: HostToLens) => {
  const started = performance.now()
  const anchor = message.type === "render" ? visible_anchor() : null
  if (message.type === "render" || message.type === "append") {
    requested_cursor = null
    available_cursor = message.cursor === "more" || message.cursor === "deeper" ? message.cursor : null
  }
  const count = Array.isArray(message.items) ? message.items.length : 0
  try {
    for (const listener of listeners[message.type] ?? []) listener(message.items, message.cursor, message.note ?? null, message.title, message.scene)
  } finally {
    if (anchor) restore_anchor(anchor)
    schedule_buffer()
    if (message.type === "render" && count > 0) report_when_shown(message.type, count, started)
    else report_timing(message.type, count, started)
  }
})

function send(message: LensToHost): void {
  ipcRenderer.send("moi:lens_event", message)
}

// Opening an item or asking for less like it takes your click or key press: a lens script calling these on its
// own (say for every item as it renders) is ignored.
function by_you(): boolean {
  return navigator.userActivation?.isActive ?? false
}

contextBridge.exposeInMainWorld("moi", {
  on_render: (listener: Listener) => listeners.render.push(listener),
  on_append: (listener: Listener) => listeners.append.push(listener),
  on_update: (listener: Listener) => listeners.update.push(listener),
  ready: () => send({ type: "ready" }),
  open: (item_id: string) => {
    if (by_you()) send({ type: "open", item_id: String(item_id) })
  },
  more: (cursor: string) => request_more(String(cursor)),
  seen: (item_ids: string[]) => send({ type: "seen", item_ids: Array.from(item_ids, String) }),
  less_like_this: (item_id: string) => {
    if (by_you()) send({ type: "less_like_this", item_id: String(item_id) })
  },
  play: (item_id: string) => {
    if (by_you()) send({ type: "play", item_id: String(item_id) })
  },
  save: (item_id: string, collection = "read_later") => {
    if (by_you()) send({ type: "save", item_id: String(item_id), collection: String(collection) })
  },
  unsave: (item_id: string, collection = "read_later") => {
    if (by_you()) send({ type: "unsave", item_id: String(item_id), collection: String(collection) })
  },
  // Asks openMoi to act on the site for you (like, follow, reply, add to cart); the gate decides, on your click only.
  act: (item_id: string, action: string, text = "") => {
    if (by_you()) send({ type: "act", item_id: String(item_id), action: String(action), text: String(text) })
  },
  // Looks up a name a post mentions in the view's store: one search page, on your click only.
  lookup: (item_id: string, entity: string) => {
    if (by_you()) send({ type: "lookup", item_id: String(item_id), entity: String(entity) })
  },
  highlight: (item_id: string, quote = "", note = "") => {
    if (by_you()) send({ type: "highlight", item_id: String(item_id), quote: String(quote), note: String(note) })
  },
})
