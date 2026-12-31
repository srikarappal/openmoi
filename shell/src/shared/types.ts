// Shapes shared by the main process, preloads and the chrome UI. They mirror the brain's pydantic models.

import type { FileSheet } from "./file_sheet"
import type { SetupState } from "./onboarding"

export type ItemKind = "post" | "article" | "video" | "product" | "link"

export interface Item {
  item_id: string
  source_id: string
  native_id: string
  kind: ItemKind
  url: string
  title: string | null
  text: string | null
  author_name: string | null
  author_handle: string | null
  image_url: string | null
  media_kind: string | null
  published_at: string | null
  fetched_at: string
  topics: string[]
  tagged: boolean
  available_actions: string[]
  extra: Record<string, string>
}

export interface OmniHit {
  label: string
  detail: string
  target: { kind: "view"; view_id: string } | { kind: "link"; url: string }
}

export interface Omnibox {
  query: string
  hits: OmniHit[]
}

export interface PlayerInfo {
  item_id: string
  title: string
  url: string
  // Set when what plays is a file openMoi made (a digest, audio, a video, a poster) and not a site's video.
  file?: string
}

// One part of a script: what is said, the few words shown with it and the items it is about.
export interface ScriptScene {
  heading: string
  narration: string
  points: string[]
  item_ids: string[]
}

// What every form of a view is made from.
export interface Script {
  title: string
  scenes: ScriptScene[]
}

// What openMoi wrote for the lens of an open form that asked for it; no script when the lens draws from the items alone.
export interface Sheet {
  script: Script | null
}

// What a scene's page is told besides its heading and items: where it is in the script and the lines to show.
export interface SceneInfo {
  index: number
  total: number
  view: string
  points: string[]
  // How the page draws it: whole (a poster), one picture alone for the camera to move over (plate), the words alone
  // on nothing to lay over the pictures (words), or the card that closes a film (credits).
  layer?: "whole" | "plate" | "words" | "credits"
  // Whose words a scene of a film is from: a name, then where it was read.
  by?: string[]
  // The lines of the closing card.
  credits?: string[]
}

// One scene as the lens engine draws it and the file its picture goes to.
export interface SceneCard extends SceneInfo {
  heading: string
  items: ViewItem[]
  file: string
}

export interface Drawing {
  lens: string
  width: number
  height: number
  scenes: SceneCard[]
}

// A tool a form needs that is not on this Mac: what it is for and how to get it.
export interface ToolNeed {
  name: string
  what_for: string
  install: string
  can_install: boolean
}

// A view made into another form, a step at a time: the brain names each step and who does it.
export interface Rendition {
  rendition_id: string
  view_id: string
  title: string
  form: string
  label: string
  words: string
  status: "working" | "ready" | "failed"
  step: string | null
  where: "brain" | "shell" | null
  doing: string
  script: Script | null
  drawing: Drawing | null
  file: string
  media_type: string
  seconds: number
  // Something spoken: when each scene starts, in seconds, and how loud the voice is along the way (0 to 100).
  starts?: number[]
  wave?: number[]
  made_at: string
  reused: boolean
  problem: string
  missing: ToolNeed | null
}

export interface LensVerdict {
  verdict: "matches" | "differs" | "skipped"
  problem: string
}

export interface SearchHit {
  item: Item
  score: number
}

// Another item a recipe shows with a card: a copy of the same story, the same product in another store, what a post
// mentions, a review video. Opening it opens its own original.
export interface Related {
  item_id: string
  source_id: string
  title: string
  url: string
  price_text: string
  label: string
}

// Something a post names that a mentions recipe looks up.
export interface Mention {
  entity: string
  status: "found" | "possible" | "looking" | "not_found" | "unresolved"
  can_look_up: boolean
}

export interface ViewItem {
  pending_actions?: string[]
  feedback?: "pending" | "recorded"
  item: Item
  reasons: string[]
  related?: Related[]
  mentions?: Mention[]
  // The value a group_by rule groups this item under; the lens heads each run of one group.
  group?: string | null
  // A summarize_only rule matched: the card shows the summary in place of the item's own text.
  summary_only?: boolean
  // The site's own words for each part of the item (title, text) shown rewritten or in another language.
  rewritten?: Record<string, string>
  // What your show rules put on the card, in their order ("commute", "34 min").
  details?: Array<{ label: string; value: string }>
  // A rule you just wrote takes this card: it is struck through for a moment before the view is drawn again.
  gone?: boolean
  // On the first card of a group: what the group holds ("3 posts from 3 sites"), for its heading.
  group_note?: string
  // The collections you keep this item in, such as read_later.
  collections?: string[]
}

export type RawRecord = Record<string, string>

export interface FieldRule {
  select: string
  take: string
  transform?: string | null
  optional?: boolean
  nth?: number
  // Tried when this rule finds nothing: a post's picture may be a photo, a video's poster or a link card's image.
  otherwise?: FieldRule | null
}

export interface ExtractorSpec {
  domain: string
  path_pattern: string
  page_type: string
  version: number
  start_url?: string | null
  item_root: string
  native_id?: FieldRule | null
  fields: Record<string, FieldRule>
  pagination: { kind: "none" | "scroll"; step_px: number }
}

export interface PilotBudget {
  page_loads: number
  scroll_steps: number
  min_step_interval_ms: number
  // How far a source may be scrolled in a day, over all its reads.
  daily_steps?: number
}

export interface PageSource {
  source_id: string
  page_type: string
  start_url: string
  // null until a spec for this page exists; the reader makes one from the page the first time.
  spec: ExtractorSpec | null
  budget: PilotBudget
  // Posts come newest first: reaching what was read before means nothing newer was missed.
  chronological?: boolean
  // "follows": a page listing the accounts you follow, read into who you know rather than into items.
  // "watch": a page whose text is compared with its last look.
  purpose?: "items" | "follows" | "watch"
  // "assist": read only while you browse the page yourself in Chrome, never by a reader tab (the site's policy or its line).
  mode?: "pilot" | "assist"
  // Also read the JSON the page fetches by itself, in openMoi's own session (the site's policy).
  capture?: boolean
}

// What asking for a view in some form (/as) comes to: its cards, a form openMoi makes by its own steps (a video, a
// digest) or an open form (a newspaper, a table), drawn by a lens written for it once.
export interface FormAsk {
  kind: "cards" | "made" | "open"
  words: string
  // The language the ask names ("in Spanish"), as said back; empty when it names none.
  language: string
  // An open form: the fingerprint of the ask and whether its lens is still to be written for this view.
  made_for: string
  stale: boolean
}

export interface ViewPage {
  // The words of the view's Form section when it names a form openMoi makes ("A two minute video").
  form?: string
  // The words of the view's Form section when it names any other form ("A newspaper"): the view is drawn that way.
  // Stale says the lens for it is still to be written.
  open_form?: string
  open_form_hash?: string
  open_form_stale?: boolean
  // Words are still being written for items on this page (a rewritten headline, a translation).
  writing?: boolean
  // Today, for this view: how many items its sources showed, how many passed its rules and what each hide rule took.
  today?: { listed: number; passed: number }
  hidden?: Array<{ rule: string; count: number }>
  // How the view is piled now, when you asked at a touch: "topic" or "person".
  piled?: string
  // The language the view is shown in, when it is not its own.
  language?: string
  revision: number
  view_id: string
  // The view's name as you wrote it (its # heading).
  title?: string
  items: ViewItem[]
  has_more: boolean
  refreshing: boolean
  caught_up: boolean
  summary: string
  warnings: string[]
  version: string
  layout_hash: string
  lens_stale: boolean
  // Per source, the share of its items the view's rules let through.
  keep_rate?: Record<string, number>
  // Feeds still being fetched for this view, apart from tagging.
  reading?: boolean
  // A view with editions: when the one on show came out and when the next comes out.
  edition?: string | null
  next_edition?: string | null
}

// A view with a Time section: its editions, a read due now and how long one visit lasts.
export interface ViewSchedule {
  view_id: string
  title: string
  edition: string | null
  next_edition: string | null
  read_for: string | null
  visit_minutes: number | null
  // A form the view makes ahead by itself ("A podcast, ready Friday at 8"): its words, and the ready time whose
  // making is due now.
  form?: string
  form_due?: string | null
}

// What a source showed you lately and what passed your rules, from the brain's mirror.
export interface SourceMirror {
  source_id: string
  listed: number
  kept: number
  seen: number
  opened: number
  strangers: number | null
  judged: Record<string, number>
}

export interface ViewMirror {
  view_id: string
  visits: number
  extended: number
  early: number
}

export interface Mirror {
  days: number
  since: string
  sources: SourceMirror[]
  views: ViewMirror[]
  // Today alone, across every source: how many items they showed and how many passed your rules.
  today?: { listed: number; kept: number }
  // What each view's hide rules took today, by rule, in the rule's own few words.
  hidden?: Array<{ view_id: string; rule: string; count: number }>
}

export type MomentKind = "visit" | "extended" | "early"

// One answer to "why are you here?": a view, how long a visit lasts and when its next edition comes out.
export interface GateChoice {
  view_id: string
  title: string
  visit_minutes: number | null
  next_edition: string | null
}

// Shown when a visit's time is up, in place of the view.
export interface StopScreen {
  view_id: string
  title: string
  minutes: number
  read: string[]
  next_edition: string | null
}

export interface IngestResult {
  items: Item[]
  // Positions of records the source had stored before.
  already?: number[]
  view_items: ViewItem[]
  // A page you turned into your own: what it pushed that was left out, in one line; empty when nothing was.
  note?: string
  lens_stale: boolean
  layout_hash: string
}

export interface ViewInfo {
  view_id: string
  title: string
}

export type EventKind = "open" | "seen" | "less_like_this"

export interface BrainEvent {
  view_id: string
  item_id: string | null
  event_kind: EventKind
}

export type LensKind = "feed" | "article" | "listing"

// update: items already shown, with new fields (a summary); a lens refreshes them in place and keeps your place.
export interface HostToLens {
  title?: string
  // For the page that draws one scene of a video or a poster.
  scene?: SceneInfo
  type: "render" | "append" | "update"
  items: ViewItem[]
  cursor: string | null
  // A line for the end of the list when the host has something to say there: an edition ended, one is being read.
  note?: string | null
  // About the view as a whole, for its top: what your rules did today in one line ("12 of 600 passed your rules
  // today. Hidden: ...") and how it is piled now ("topic", "person" or nothing, as it comes).
  about?: ViewAbout
}

export interface ViewAbout {
  receipt?: string
  piled?: string
}

export type LensToHost =
  | { type: "ready" }
  | { type: "open"; item_id: string }
  | { type: "more"; cursor: string }
  | { type: "seen"; item_ids: string[] }
  | { type: "less_like_this"; item_id: string }
  | { type: "play"; item_id: string }
  | { type: "save"; item_id: string; collection: string }
  | { type: "unsave"; item_id: string; collection: string }
  | { type: "highlight"; item_id: string; quote: string; note: string }
  | { type: "act"; item_id: string; action: string; text: string }
  | { type: "lookup"; item_id: string; entity: string }
  // One item made into a form (a digest, audio, a video, a poster), as the words say.
  | { type: "make"; item_id: string; words: string }
  // The view piled another way at a touch: by topic, by person or as it comes. Nothing is written to its file.
  | { type: "pile"; by: "topic" | "person" | "" }

export type PageOp = "info" | "challenge" | "extract" | "scroll" | "skeleton" | "readability" | "text" | "transcript" | "structured"

// What a page says about itself (rung 2): its kind, the items its structured data names and the feeds it offers.
export interface StructuredPage {
  page_type: "video" | "product" | "search" | "profile" | "thread" | "article" | "feed" | "listing"
  records: RawRecord[]
  feeds: Array<{ title: string; url: string }>
}

// One run of a spec for its health check: how many records, how many lacked each field, a few samples.
export interface RunReport {
  domain: string
  path_pattern: string
  version: number
  count: number
  missing: Record<string, number>
  samples: Array<{ title: string; url: string }>
  // The page it ran on: usual counts are kept per page.
  page: string
}

export interface HealthVerdict {
  healthy: boolean
  status: "candidate" | "active" | "failing"
  problem: string
}

// What a video page says about its captions, read by the "transcript" page operation; the brain fetches the captions.
export interface TranscriptSource {
  title: string
  description: string
  caption_url: string | null
}

// An item a summarize rule wants read in full.
export interface ContentWanted {
  item_id: string
  url: string
  video: boolean
  // A summary for a summarize rule, or an offline copy of an article saved to Read later.
  purpose?: "summary" | "offline"
}

export interface Citation {
  number: number
  item_id: string
  title: string
  url: string
  // Where it was read, as people call it ("Ars Technica"), and the day it was published or read.
  site?: string
  date?: string
}

export interface Answer {
  answer: string
  citations: Citation[]
  // How many things are kept on this Mac to answer from.
  kept?: number
}

export interface ActionAnchor {
  // The item's own part of its page (the post itself, not a reply under it); actions look only inside it.
  within: string | null
  select: string
  active_state: string | null
  changed: string | null
  input: string | null
  submit: string | null
}

// The gate's answer to an action you asked for: allowed or why not, and how it goes on.
export interface ActionDecision {
  request_id: string
  action: string
  label: string
  tier: 0 | 1 | 2 | 3
  allowed: boolean
  confirm: boolean
  undo_seconds: number
  reason: string
  url: string
  title: string
  site: string
  text: string
  anchor: ActionAnchor | null
  // Your click, or an agent's plan you approved.
  origin: "gesture" | "plan"
  plan_id: string | null
}

export type AgentKind = "digest" | "shop" | "research" | "cleanup" | "watch"

export interface PlanStep {
  tool: string
  args: Record<string, unknown>
  why: string
}

export interface TraceEntry {
  step: number
  tool: string
  ok: boolean
  outcome: string
  seconds: number
}

// A task an agent planned for you: approved, it runs within its budget and leaves a trace.
export interface AgentRun {
  plan_id: string
  kind: AgentKind
  request: string
  summary: string
  steps: PlanStep[]
  budget: { max_steps: number; max_seconds: number; max_cost_usd: number }
  created_at: string
  expires_at: string
  status: "proposed" | "running" | "paused" | "done" | "stopped" | "failed" | "declined"
  reason: string
  trace: TraceEntry[]
  result: { answer: string; citations: Citation[]; shortlist: Array<{ item_id: string; title: string; url: string; why: string }> } | null
  question: string
  answer: string
  action_ids: string[]
  proposal_ids: string[]
  notices: string[]
  cost_usd: number
  next_run_at: string | null
  runs: number
}

export interface ShopStart {
  view_id: string
  query: string
  created: boolean
}

// What macOS lets openMoi read on this Mac, per app ("allowed", "not_asked", "denied"), and what a request found.
export interface AppAccess {
  status: Record<string, string>
  message: string
}

export interface LookupStart {
  view_id: string
  entity: string
  site: string
}

// Accounts on different sites that look like one person, as a change to people.md for you to confirm.
export interface PeopleReply {
  proposal: Proposal | null
  suggestion: { name: string; accounts: Array<[string, string]>; items: number } | null
  more: number
}

export interface CollectionInfo {
  name: string
  title: string
  count: number
  views: string[]
}

// What reading an item in full found: its title and text, and for a video where its captions are.
export interface ItemContent {
  title: string
  text: string
  caption_url: string | null
}

// A watched page's text, read by the "text" page operation.
export interface PageText {
  title: string
  text: string
}

// A watched page changed in a way a view's rules keep.
export interface WatchAlert {
  view_id: string
  title: string
  text: string
}

export interface WatchReport {
  changed: boolean
  alert: WatchAlert | null
}

export interface PageRequest {
  request_id: number
  op: PageOp
  args: Record<string, unknown>
}

export interface PageResponse {
  request_id: number
  result?: unknown
  error?: string
}

export interface Change {
  file: string
  diff: string
}

export interface Proposal {
  stock_layout?: "list" | "grid" | null
  proposal_id: string
  view_id: string
  changes: Change[]
  lens_action: "rollback" | null
  reply: string
}

export type EditScope = "any" | "memory" | "rules" | "sources" | "layout" | "time" | "view"

export type PrivacyMode = "local" | "hybrid" | "cloud"
export type CloudFeature = "summaries" | "agents" | "answers" | "tagging" | "edits"

export interface ModelChange {
  slot?: "fast" | "smart" | "both"
  provider?: "openrouter" | "ollama" | "openai"
  model?: string
  allow_content_to_hosted?: boolean
  privacy_mode?: PrivacyMode
  cloud_features?: CloudFeature[]
}

export interface SlotInfo {
  provider: string
  model: string
  base_url: string
  local: boolean
  key_ready: boolean
}

export interface ModelInfo {
  fast: SlotInfo
  smart: SlotInfo
  allow_content_to_hosted: boolean
  privacy_mode: PrivacyMode
  cloud_features: CloudFeature[]
}

// How long what openMoi read is kept: forever (null) unless you choose one of these numbers of days.
export type KeepDays = 90 | 60 | 30 | 7

export interface KeepChoice {
  days: KeepDays | null
  // About what the items take with this choice: a year from now when nothing is deleted, else once the days are full.
  settles_at: number
  // Items choosing it deletes right away.
  removes: number
}

export interface StorageReport {
  keep_days: KeepDays | null
  read_bytes: number
  made_bytes: number
  other_bytes: number
  items: number
  held: number
  oldest: string | null
  bytes_a_day: number
  choices: KeepChoice[]
}

// What changing the Keep setting did: how many items it deleted there and then, and the report after.
export interface Kept {
  removed: number
  report: StorageReport
}

// The Keep setting while it is open: the brain's report, what the built in browser's own cache takes and the stop
// the slider starts on.
export interface StorageSheet {
  report: StorageReport
  browser_bytes: number
  pick: KeepDays | null
}

export interface Overview {
  home: string
  view_id: string
  view_file: string
  sections: Record<string, string>
  memory: Record<string, string>
  model: ModelInfo
  relay: { connected: boolean }
  storage: StorageReport
}

export interface ChatEntry {
  announcement?: boolean
  entry_id: number
  role: "you" | "moi"
  text: string
  proposal?: Proposal
  status?: "pending" | "applying" | "applied" | "discarded"
  // A plan an agent made, for you to approve, then its run as it goes.
  plan?: AgentRun
}

export interface TabInfo {
  tab_id: number
  title: string
  url: string
  mine: boolean
}

export type ActiveTarget = { kind: "view"; view_id: string } | { kind: "tab"; tab_id: number } | { kind: "chrome"; page_id: number }

// A view's own file as the brain reads it from disk.
export type ViewFile = FileSheet

// A site a view reads as you, in openMoi's own session: what it is called and the page it is read at.
export interface SiteInfo {
  source_id: string
  name: string
  start_url: string
}

export interface Notice {
  notice_id: number
  text: string
  url?: string
  action?: { label: string; command: ShellCommand }
  // Notices with a tag are withdrawn together once what they asked for has happened.
  tag?: string
}

// A page in your Chrome shown here as Mine.
export interface ChromePageInfo {
  page_id: number
  title: string
  url: string
}

export interface RelayInfo {
  connected: boolean
  waiting_for_approval: string | null
  // An extension was approved before, so Chrome is expected back even while it is not connected.
  paired: boolean
  // The extension holds a secret from an earlier openMoi: it has to Pair again before Allow can work.
  unrecognized?: string | null
}

export interface MineRequestEvent {
  event: "mine"
  handle: string
  url: string
  title: string
}

export interface RelayPoll {
  revision: number
  status: RelayInfo & { extension_id: string | null; passive_batches: number }
  events: MineRequestEvent[]
}

export interface Activity {
  activity_id: number
  label: string
  started_at: number
}

export interface ShellState {
  setup?: SetupState
  draft_command?: string
  views: ViewInfo[]
  tabs: TabInfo[]
  active: ActiveTarget
  address: string
  notices: Notice[]
  chat: ChatEntry[]
  chat_view: string
  thinking: boolean
  activities: Activity[]
  chrome_pages: ChromePageInfo[]
  relay: RelayInfo
  gate: GateChoice[] | null
  stop: StopScreen | null
  player: PlayerInfo | null
  omnibox: Omnibox | null
  // An action waiting for you to confirm the exact text, target and site.
  confirm: ActionDecision | null
  // The Keep setting, while it is open.
  storage: StorageSheet | null
  // A view's own file, while it is open for reading and editing.
  file: FileSheet | null
  // The view openMoi is locked to, while it is: only this Mac's owner opens it.
  lock: { view_id: string; title: string } | null
}

export type ShellCommand =
  | { type: "setup" }
  | { type: "play_rendition"; rendition_id: string }
  | { type: "install_tool"; tool: string; view_id: string; words: string }
  | { type: "reveal_rendition" }
  | { type: "open_view"; view_id: string }
  | { type: "open_tab"; url: string }
  | { type: "open_link"; url: string }
  | { type: "close_player" }
  | { type: "open_storage" }
  | { type: "close_storage" }
  | { type: "unlock" }
  | { type: "open_file" }
  | { type: "close_file" }
  | { type: "save_file"; view_id: string; text: string }
  | { type: "reveal_file" }
  | { type: "keep_for"; days: KeepDays | null }
  | { type: "omnibox"; text: string }
  | { type: "confirm_action"; request_id: string }
  | { type: "decline_action"; request_id: string }
  | { type: "undo_action"; request_id: string }
  | { type: "approve_plan"; plan_id: string; cloud?: boolean }
  | { type: "decline_plan"; plan_id: string }
  | { type: "stop_plan"; plan_id: string }
  | { type: "answer_plan"; plan_id: string; answer: string }
  | { type: "collection_view"; name: string }
  | { type: "select_tab"; tab_id: number }
  | { type: "close_tab"; tab_id: number }
  | { type: "navigate"; url: string }
  | { type: "refresh" }
  | { type: "open_notice"; notice_id: number }
  | { type: "dismiss_notice"; notice_id: number }
  | { type: "chat_send"; text: string }
  | { type: "proposal_apply"; proposal_id: string }
  | { type: "proposal_discard"; proposal_id: string }
  | { type: "toggle_mine" }
  | { type: "select_chrome_page"; page_id: number }
  | { type: "close_chrome_page"; page_id: number }
  | { type: "relay_trust"; extension_id: string }
  | { type: "choose_view"; view_id: string }
  | { type: "extend_visit" }
  | { type: "open_early"; view_id: string }
  | { type: "import_view"; name: string; text: string }
  | { type: "import_history"; name: string; text: string }
  | { type: "end_visit" }
