// The extension's service worker: keeps the relay connected, answers openMoi's calls and forwards what you browse.
import type { ExtractorSpec } from "../shared/types"
import { ChromeCommands } from "./commands"
import { RelayClient, type RelayState, type SecretStore, type SocketLike } from "./relay_client"

const DEFAULT_RELAY_URL = "ws://127.0.0.1:47321/relay"
const RECONNECT_ALARM = "moi_reconnect"
const RECONNECT_MS = 3_000
const BADGES: Record<RelayState, string> = { connected: "", waiting_for_approval: "?", offline: "off", unrecognized: "!" }
const SECRET_KEY = "relay_secret"

interface Settings {
  relay_url: string
  passive_enabled: boolean
}

interface MoiPage {
  moi_watch?: (source_id: string, url_prefix: string, spec: ExtractorSpec) => void
}

function ignore(): void {}

// Runs inside the page, next to the injected content script.
function start_watch(source_id: string, url_prefix: string, spec: ExtractorSpec): void {
  ;(globalThis as MoiPage).moi_watch?.(source_id, url_prefix, spec)
}

function open_socket(url: string): SocketLike {
  return new WebSocket(url) as unknown as SocketLike
}

async function settings(): Promise<Settings> {
  const stored = await chrome.storage.local.get(["relay_url", "passive_enabled"])
  return { relay_url: String(stored.relay_url || DEFAULT_RELAY_URL), passive_enabled: stored.passive_enabled !== false }
}

// When openMoi went away (you quit it) its reading tabs have no one to read for: after a minute they close.
const GONE_MS = 60_000
let offline_since: number | null = null

function on_relay_change(state: RelayState): void {
  chrome.action.setBadgeText({ text: BADGES[state] }).catch(ignore)
  offline_since = state === "offline" ? (offline_since ?? Date.now()) : null
  if (state === "offline") setTimeout(() => ensure_connected().catch(ignore), RECONNECT_MS)
}

// The pairing secret openMoi gave this browser, in extension storage that pages and other extensions cannot read.
const secrets: SecretStore = {
  load: async () => {
    const stored = await chrome.storage.local.get(SECRET_KEY)
    return typeof stored[SECRET_KEY] === "string" ? stored[SECRET_KEY] : null
  },
  save: (secret) => chrome.storage.local.set({ [SECRET_KEY]: secret }),
}

const TABS_KEY = "moi_tabs"
const tab_memory = {
  load: async () => ((await chrome.storage.session.get(TABS_KEY))[TABS_KEY] as { opened?: number[]; chosen?: number[] } | undefined) ?? {},
  save: (tabs: { opened: number[]; chosen: number[] }) => chrome.storage.session.set({ [TABS_KEY]: tabs }),
}
const commands = new ChromeCommands(chrome, tab_memory)
const relay = new RelayClient(commands, open_socket, on_relay_change, secrets)

// Whether openMoi is running: its relay answers any plain request. A WebSocket opened while it is not running is
// written to Chrome's list of extension errors on every retry; a failed fetch that is caught is not.
async function relay_is_up(url: string): Promise<boolean> {
  try {
    await fetch(url.replace(/^ws/, "http"), { mode: "no-cors", cache: "no-store" })
    return true
  } catch {
    return false
  }
}

// An extension loaded from a folder (openMoi's own build) keeps running the code it started with after that folder
// is rebuilt. While it has nothing to do, it looks at its own file and starts again when the file has changed.
let own_code: string | null = null

async function restart_if_rebuilt(): Promise<void> {
  const code = await (await fetch(chrome.runtime.getURL("background.js"), { cache: "no-store" })).text()
  if (own_code !== null && code !== own_code && relay.state !== "connected") chrome.runtime.reload()
  own_code ??= code
}

async function ensure_connected(): Promise<void> {
  await restart_if_rebuilt().catch(ignore)
  if (offline_since !== null && Date.now() - offline_since > GONE_MS) await commands.close_opened()
  const url = (await settings()).relay_url
  if (relay.state === "connected" || (await relay_is_up(url))) relay.connect(url)
}

async function reconnect(): Promise<void> {
  relay.disconnect()
  await ensure_connected()
}

// You reset openMoi (or it lost its files): forget the old secret so the next connection asks to be allowed again.
async function pair_again(): Promise<void> {
  await chrome.storage.local.remove(SECRET_KEY)
  relay.state = "offline"
  await reconnect()
}

// A source page you opened yourself (not one openMoi opened) gets the passive watcher.
async function watch_if_passive(tab_id: number, url: string): Promise<void> {
  const source = relay.passive_source_for(url)
  if (!source || commands.opened.has(tab_id) || !(await settings()).passive_enabled) return
  await commands.inject(tab_id)
  await chrome.scripting.executeScript({ target: { tabId: tab_id }, func: start_watch, args: [source.source_id, source.url_prefix, source.spec] })
}

// Pressing Mine is what lets openMoi read one of your own tabs; it never reads the others.
export function mine_tab(tab: chrome.tabs.Tab): boolean {
  if (tab.id === undefined || !tab.url) return false
  const sent = relay.send_event({ event: "mine", handle: String(tab.id), url: tab.url, title: tab.title ?? "" })
  if (sent) commands.choose(tab.id)
  return sent
}

async function handle_message(message: Record<string, unknown>, sender: chrome.runtime.MessageSender): Promise<unknown> {
  if (message.type === "status") return { state: relay.state, ...(await settings()) }
  if (message.type === "mine") return { sent: mine_tab(await chrome.tabs.get(Number(message.tab_id))) }
  if (message.type === "pair_again") {
    await pair_again()
    return { state: relay.state }
  }
  const tab_id = sender.tab?.id
  if (message.type === "passive_records" && tab_id !== undefined && !commands.opened.has(tab_id)) {
    return { sent: relay.send_event({ event: "passive_records", source_id: message.source_id, page_url: message.page_url, records: message.records }) }
  }
  return {}
}

chrome.runtime.onMessage.addListener((message, sender, send_response) => {
  handle_message(message, sender).then(send_response, (error) => send_response({ error: String(error) }))
  return true
})
// A source page reached by a load, or by the site changing its own address (x.com becomes x.com/home without one).
chrome.tabs.onUpdated.addListener((tab_id, change, tab) => {
  if ((change.status === "complete" || (change.url && tab.status === "complete")) && tab.url) watch_if_passive(tab_id, tab.url).catch(ignore)
})
chrome.tabs.onRemoved.addListener((tab_id) => commands.forget(tab_id))
chrome.storage.onChanged.addListener((changes) => {
  if (changes.relay_url) reconnect().catch(ignore)
})
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === RECONNECT_ALARM) ensure_connected().catch(ignore)
})
chrome.alarms.create(RECONNECT_ALARM, { periodInMinutes: 0.5 }).catch(ignore)
commands
  .restore()
  .then(() => ensure_connected())
  .catch(ignore)

// A handle for debugging from the service worker console (and for the end to end tests).
Object.assign(globalThis, { moi_relay: { relay, commands, mine_tab, pair_again } })
