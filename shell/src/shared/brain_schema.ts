// Made by `uv run python -m moi_brain.schema_ts` from the brain's models; do not edit by hand.

export interface ActionAnchor {
  select: string
  within: string | null
  active_state: string | null
  changed: string | null
  input: string | null
  submit: string | null
}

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
  origin: "gesture" | "plan"
  plan_id: string | null
}

export interface AgentResult {
  answer: string
  citations: Array<Citation>
  shortlist: Array<ShortlistEntry>
}

export interface AgentRun {
  plan_id: string
  kind: "digest" | "shop" | "research" | "cleanup" | "watch"
  request: string
  summary: string
  steps: Array<PlanStep>
  budget: Budget
  created_at: string
  expires_at: string
  status: "proposed" | "running" | "paused" | "done" | "stopped" | "failed" | "declined"
  reason: string
  trace: Array<TraceEntry>
  result: AgentResult | null
  refs: Array<string>
  question: string
  answer: string
  action_ids: Array<string>
  proposal_ids: Array<string>
  cost_usd: number
  notices: Array<string>
  next_run_at: string | null
  runs: number
  cloud: boolean
}

export interface AppAccess {
  status: Record<string, string>
  message: string
}

export interface Budget {
  max_steps: number
  max_seconds: number
  max_cost_usd: number
}

export interface Change {
  file: string
  old_text: string
  new_text: string
  diff: string
}

export interface Citation {
  number: number
  item_id: string
  title: string
  url: string
  site: string
  date: string
}

export interface CollectionInfo {
  name: string
  title: string
  count: number
  views: Array<string>
}

export interface DayCount {
  listed: number
  kept: number
  passed: number
}

export interface Detail {
  label: string
  value: string
}

export interface Drawing {
  lens: string
  width: number
  height: number
  scenes: Array<SceneCard>
}

export interface FormAsk {
  kind: "cards" | "made" | "open"
  words: string
  language: string
  made_for: string
  stale: boolean
}

export interface HiddenCount {
  rule: string
  count: number
  view_id: string
}

export interface Item {
  item_id: string
  source_id: string
  native_id: string
  kind: "post" | "article" | "video" | "product" | "link"
  url: string
  title: string | null
  text: string | null
  author_name: string | null
  author_handle: string | null
  image_url: string | null
  media_kind: string | null
  published_at: string | null
  fetched_at: string
  topics: Array<string>
  tagged: boolean
  available_actions: Array<string>
  extra: Record<string, string>
}

export interface KeepChoice {
  days: 90 | 60 | 30 | 7 | null
  settles_at: number
  removes: number
}

export interface Kept {
  removed: number
  report: StorageReport
}

export interface LookupStart {
  view_id: string
  entity: string
  site: string
}

export interface Mention {
  entity: string
  status: "found" | "possible" | "looking" | "not_found" | "unresolved"
  can_look_up: boolean
}

export interface PeopleReply {
  proposal: Proposal | null
  suggestion: PeopleSuggestion | null
  more: number
}

export interface PeopleSuggestion {
  name: string
  accounts: Array<[string, string]>
  items: number
}

export interface PlanStep {
  tool: "search_store" | "read_item" | "build_view" | "open_source_page" | "propose_action" | "propose_memory_edit" | "notify" | "ask_user"
  args: Record<string, unknown>
  why: string
}

export interface Proposal {
  proposal_id: string
  view_id: string
  changes: Array<Change>
  stock_layout: "list" | "grid" | null
  lens_action: "rollback" | null
  reply: string
}

export interface Related {
  item_id: string
  source_id: string
  title: string
  url: string
  price_text: string
  label: string
}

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
  starts: Array<number>
  wave: Array<number>
  made_at: string
  made_from: string
  reused: boolean
  problem: string
  missing: ToolNeed | null
}

export interface Scene {
  heading: string
  narration: string
  points: Array<string>
  items: Array<number>
  item_ids: Array<string>
}

export interface SceneCard {
  index: number
  total: number
  view: string
  heading: string
  points: Array<string>
  items: Array<ViewItem>
  file: string
  layer: "whole" | "plate" | "words" | "credits"
  by: Array<string>
  credits: Array<string>
}

export interface Script {
  title: string
  scenes: Array<Scene>
}

export interface SearchHit {
  item: Item
  score: number
}

export interface Sheet {
  script: Script | null
}

export interface ShopStart {
  view_id: string
  query: string
  created: boolean
}

export interface ShortlistEntry {
  item_id: string
  title: string
  url: string
  why: string
}

export interface StorageReport {
  keep_days: 90 | 60 | 30 | 7 | null
  read_bytes: number
  made_bytes: number
  other_bytes: number
  items: number
  held: number
  oldest: string | null
  bytes_a_day: number
  choices: Array<KeepChoice>
}

export interface ToolNeed {
  name: string
  what_for: string
  install: string
  can_install: boolean
}

export interface TraceEntry {
  step: number
  tool: string
  args: Record<string, unknown>
  ok: boolean
  outcome: string
  seconds: number
}

export interface ViewItem {
  item: Item
  reasons: Array<string>
  related: Array<Related>
  mentions: Array<Mention>
  group: string | null
  summary_only: boolean
  rewritten: Record<string, string>
  details: Array<Detail>
  group_note: string
  collections: Array<string>
}

export interface ViewPage {
  revision: number
  view_id: string
  title: string
  items: Array<ViewItem>
  has_more: boolean
  refreshing: boolean
  caught_up: boolean
  summary: string
  warnings: Array<string>
  version: string
  layout_hash: string
  lens_stale: boolean
  form: string
  open_form: string
  open_form_hash: string
  open_form_stale: boolean
  writing: boolean
  today: DayCount
  hidden: Array<HiddenCount>
  piled: string
  language: string
  keep_rate: Record<string, number>
  reading: boolean
  edition: string | null
  next_edition: string | null
}

export interface ViewSchedule {
  view_id: string
  title: string
  edition: string | null
  next_edition: string | null
  read_for: string | null
  visit_minutes: number | null
  form: string
  form_due: string | null
}
