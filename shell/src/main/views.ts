// Feed style views: render from cache, refresh sources, append new items, re-render after edits, forward lens events.
// Page sources read ahead of you: as you near the end of what is shown, their reader tabs scroll further, enough to
// refill the view after your rules hide some, so the feed goes on like the site's own until a source ends.
import { site_domain } from "../shared/address"
import { source_name } from "../shared/names"
import { sleep } from "../shared/timing"
import type { CollectionInfo, ContentWanted, Item, LensToHost, Notice, PageSource, RawRecord, ViewItem, ViewPage, WatchAlert } from "../shared/types"
import type { SiteRead } from "../shared/sites"
import type { Track } from "./activity"
import type { BrainClient } from "./brain"
import type { DriverKind } from "./drivers"
import type { LensContext, LensManager } from "./lenses"
import type { ReaderPool } from "./readers"

// The most cards a lookup's in place update covers: every card shown, up to the brain's own limit.
const MAX_UPDATE = 500
// How long a view on show is followed while words are written for its cards.
const WRITING_MS = 10 * 60_000
const MAX_WAIT_MS = 30_000
// How long cards a new rule takes stay struck through before the view is drawn without them.
// Long enough to see which cards a rule took (their fade takes 300 ms), no longer.
const STRIKE_MS = 650
const SETTLE_MS = 30_000
const MORE_CURSOR = "more"
// Past the stored items the lens may ask for more: the reader tabs then scroll their sources further.
const DEEPER_CURSOR = "deeper"
// Fewer than READ_AHEAD_ITEMS filtered items left below the furthest one you saw: top the view up to BUFFER_ITEMS.
const READ_AHEAD_ITEMS = 20
const BUFFER_ITEMS = 30
const FIRST_FILL_RECORDS = 30
const MAX_FILL_RECORDS = 120
// A source whose items your rules almost all hide is still read at most ten raw items for each one wanted.
const MIN_KEEP_RATE = 0.1
// A read for an edition goes deeper than a look: it is the only read the edition gets.
const EDITION_RECORDS = 120
// A list of the accounts you follow is read to its end, within the daily budget.
const FOLLOW_RECORDS = 2000
const MAX_TITLE = 80

export interface ViewHooks {
  open_original(url: string): void
  // Plays a video item in the host's player; false when it cannot (not a YouTube video).
  play(item: Item): boolean
  // An item went into a collection or came out of it.
  saved(info: CollectionInfo, saved: boolean): void
  // You asked openMoi to act on the site for an item; the gate decides.
  act(item: Item, action: string, text: string): Promise<void>
  notify(text: string, url?: string, tag?: string, action?: Notice["action"]): void
  retract(tag: string): void
  echo(text: string): void
  less_like_this(view_id: string, item: Item): void
  lens_stale(view_id: string, layout_hash: string): void
  // The view's Form section names a form (a digest, audio, a video): it comes that way besides its cards.
  form?(view_id: string, words: string): void
  // The view's Form section names any other form (a newspaper) and no lens is written for it yet.
  open_form?(view_id: string, words: string, made_for: string): void
  // What you asked the view to be drawn as (/as), when you did: its lens is loaded as that.
  drawn_as?(view_id: string): string | undefined
  // The view was drawn from the top: a form's lens may be owed what was written for it.
  painted?(view_id: string): void
  // One item is to be made into a form (a digest, audio, a video, a poster), as the words say.
  make_of?(view_id: string, item: Item, words: string): void
  // A watched page changed in a way a view keeps.
  alert(alert: WatchAlert): void
  track: Track
  ready_for_sources?(): Promise<void>
}

export function view_lens_key(view_id: string): string {
  return `view:${view_id}`
}

// openMoi reads in its own session: you sign in to a site once, in a tab here, and it stays signed in.
function challenge_text(source_id: string, driver: DriverKind): string {
  const name = source_name(source_id)
  if (driver === "chrome") return `${name} needs you in Chrome: sign in or finish the check there, then refresh.`
  return `${name} needs you to sign in once, here inside openMoi: another browser does not count. Use ${name}'s own password, Google's sign in is refused in here.`
}

// An address without what follows ? or #: the same page whatever it was asked with.
function page_of(url: string): string {
  return url.split(/[?#]/)[0]
}

// A page where a site asks who you are: while you are on one, you are not signed in yet.
const SIGN_IN_PAGE = /[/._-](log|sign)[-_]?in\b|\/i\/flow\/|\/oauth|\/sso\b|^https:\/\/accounts\./i
// After you leave a sign in page, the site gets this long to finish before its source is read again.
const SIGNED_IN_SETTLE_MS = 2_500
// A source that still hits the wall is not read again by itself more often than this, wherever you go on its site.
const READ_AGAIN_EVERY_MS = 30_000

function ignore(): void {}

// A time of day as your clock shows it, such as 7:00 AM.
export function clock_time(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
}

// A moment as your clock shows it, with the day when it is not today.
function moment_text(iso: string): string {
  const moment = new Date(iso)
  if (moment.toDateString() === new Date().toDateString()) return clock_time(iso)
  return moment.toLocaleString([], { weekday: "short", hour: "numeric", minute: "2-digit" })
}

function and_list(parts: string[]): string {
  return parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}` : parts.join("")
}

// What a lens shows changes with its files and, for a view in editions, with the edition on show.
function render_version(page: ViewPage): string {
  return `${page.version}@${page.edition ?? ""}`
}

// What a view's rules did today, in one line for its top; empty when it read nothing today or hides nothing.
export function receipt_line(page: ViewPage): string {
  const today = page.today
  const hidden = (page.hidden ?? []).filter((taken) => taken.count > 0)
  if (!today?.listed || !hidden.length) return ""
  return `${today.passed} of ${today.listed} passed your rules today. Hidden: ${hidden.map((taken) => `${taken.count} by ${taken.rule}`).join(", ")}.`
}

function label_of(item: Item): string {
  return item.title || item.text?.slice(0, MAX_TITLE) || item.url
}

// What a finished read says about its site; a read that was skipped or stopped by you says nothing new.
const READ_STATES: Record<string, SiteRead["state"] | undefined> = { read: "read", ended: "read", complete: "read", exhausted: "limit", challenge: "sign_in", failed: "failed" }

export function source_tag(source_id: string): string {
  return `source:${source_id}`
}

function warning_tag(warning: string): string {
  return `warning:${warning}`
}

export class ViewController {
  private readonly saves = new Map<string, { item_id: string; name: string; saved: boolean; confirmed: boolean; tail: Promise<void> }>()
  private readonly titles = new Map<string, string>()
  private readonly reading_edition = new Map<string, string>()
  private readonly versions = new Map<string, string>()
  private readonly summaries = new Map<string, string>()
  private readonly reported = new Set<string>()
  private readonly warned = new Map<string, string[]>()
  // Sources that hit a sign in wall in openMoi's own session: read again once you signed in (or Chrome connects).
  // wall is the page the site sent the reader to, where the tab you sign in on opens.
  private readonly waiting_for_chrome = new Map<string, { view_id: string; source: PageSource; wall?: string }>()
  // What the last read of each site came to since openMoi opened: the sign in sheet is drawn from it.
  readonly site_reads = new Map<string, SiteRead>()
  private readonly reading_again = new Set<string>()
  private readonly read_again_at = new Map<string, number>()
  private readonly page_sources = new Map<string, PageSource[]>()
  private readonly keep_rates = new Map<string, Record<string, number>>()
  // Each stopped source can explain why the view has no more items.
  private readonly finished = new Map<string, Map<string, string>>()
  private readonly stalled = new Set<string>()
  private readonly feedback = new Map<string, "pending" | "recorded">()
  // Per lens, the position of the furthest item you have seen, in the order the lens shows them.
  private readonly furthest = new Map<string, number>()
  private readonly reading = new Map<string, Promise<void>>()
  // Views that come out in editions: what they show is fixed until the next one, so they never read ahead.
  private readonly editioned = new Set<string>()
  private readonly edition_told = new Set<string>()
  // What you saw in each view and when, for the end of a visit.
  private readonly seen_log = new Map<string, Array<{ at: number; label: string }>>()
  // Per view, the newest first sources whose reader got back to what was read before, with since when.
  private readonly complete = new Map<string, Map<string, string | null>>()
  private readonly complete_told = new Set<string>()
  private readonly own_forms = new Map<string, string>()
  private readonly languages = new Map<string, string>()
  private readonly writing = new Set<string>()

  constructor(
    private readonly brain: BrainClient,
    private readonly lenses: LensManager,
    private readonly readers: ReaderPool,
    private readonly hooks: ViewHooks,
  ) {}

  // Opens the view's lens, or re-renders an open one whose files changed since it last rendered.
  async show(view_id: string): Promise<LensContext> {
    const existing = this.lenses.get(view_lens_key(view_id))
    if (!existing) return this.lenses.open(view_lens_key(view_id), view_id, await this.brain.lens(view_id, "feed", this.hooks.drawn_as?.(view_id)))
    await existing.serial(async () => {
      const page = await this.brain.view_page(view_id, [])
      if (render_version(page) !== this.versions.get(view_id)) this.paint(existing, page)
    })
    return existing
  }

  owns(context: LensContext): boolean {
    return context.key === view_lens_key(context.view_id)
  }

  on_ready(context: LensContext): void {
    context
      .serial(() => this.render(context))
      .then(() => this.refresh(context, false))
      .catch((error) => this.hooks.notify(`${this.title(context.view_id)} could not load: ${error}`))
  }

  private async render(context: LensContext): Promise<ViewPage> {
    const page = await this.brain.view_page(context.view_id, [])
    this.paint(context, page)
    return page
  }

  // Draws an open view again from what the brain has now: what it is shown as changed (its language), not its files.
  async redraw(view_id: string): Promise<void> {
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await context.serial(() => this.render(context))
  }

  // A rule you just wrote takes cards you are looking at: they are struck through for a moment, so you see what
  // the rule did, before the view is drawn again without them.
  private async strike(context: LensContext): Promise<void> {
    const shown = [...context.rendered.values()]
    if (!shown.length) return
    // The whole view, not as many cards as are shown: a rule taken out brings cards back, and a card they only
    // push further down was taken by no rule.
    const page = await this.brain.view_page(context.view_id, [], MAX_UPDATE)
    // Only what a rule takes: a view still reading or tagging says nothing sure about what stays.
    if (page.refreshing) return
    const staying = new Set(page.items.map((view_item) => view_item.item.item_id))
    const taken = shown.filter((item) => !staying.has(item.item_id))
    if (!taken.length || taken.length === shown.length) return
    context.send({ type: "update", items: taken.map((item) => ({ item, reasons: [], gone: true })), cursor: null })
    await sleep(STRIKE_MS)
  }

  private async recheck_writing(context: LensContext): Promise<void> {
    const page = await context.serial(() => this.brain.view_page(context.view_id, [], Math.min(Math.max(context.rendered.size, 1), MAX_UPDATE)))
    await this.follow_writing(context, page)
  }

  // Starts following a page that says words are on their way. A follower that fails says so: silence would leave
  // cards in the site's words with nobody knowing why.
  private watch_writing(context: LensContext, page: ViewPage): void {
    void this.follow_writing(context, page).catch((error) => this.hooks.notify(`Could not follow the new words for ${this.title(context.view_id)}: ${error instanceof Error ? error.message : String(error)}`))
  }

  // Words still being written for cards on show (a translation, a plain headline): each card takes them in place
  // as they come, and nothing moves. One follower a view; it ends when the page says all is written.
  private async follow_writing(context: LensContext, page: ViewPage): Promise<void> {
    if (!page.writing || this.writing.has(context.key)) return
    this.writing.add(context.key)
    try {
      await this.hooks.track(page.language ? `Putting ${this.title(context.view_id)} into ${page.language}` : `Rewriting ${this.title(context.view_id)}`, async () => {
        const deadline = Date.now() + WRITING_MS
        let current = page
        while (current.writing && (await this.changed(current, deadline))) {
          current = await context.serial(async () => {
            const next = await this.brain.view_page(context.view_id, [], Math.min(Math.max(context.rendered.size, 1), MAX_UPDATE))
            const shown = next.items.filter((view_item) => context.rendered.has(view_item.item.item_id))
            if (shown.length) context.send({ type: "update", items: shown, cursor: null })
            return next
          })
        }
      })
    } finally {
      this.writing.delete(context.key)
    }
  }

  private paint(context: LensContext, page: ViewPage): void {
    this.furthest.delete(context.key)
    context.send({ type: "render", title: this.title(context.view_id), items: page.items, ...this.footer(page), about: { receipt: receipt_line(page), piled: page.piled ?? "" } })
    this.versions.set(context.view_id, render_version(page))
    const previous = this.summaries.get(context.view_id)
    if (previous !== undefined && previous !== page.summary) this.hooks.echo(`I understood: ${page.summary}`)
    this.summaries.set(context.view_id, page.summary)
    this.report(page)
    this.edition_end(page)
    if (page.lens_stale) this.hooks.lens_stale(context.view_id, page.layout_hash)
    this.offer_form(context, page)
    this.watch_writing(context, page)
    this.hooks.painted?.(context.view_id)
  }

  // A view whose Form section names a form comes that way too, once it has something to be made from. Any other
  // form it names is how the view is drawn: its lens is written the first time.
  private offer_form(context: LensContext, page: ViewPage): void {
    if (page.form && context.rendered.size) this.hooks.form?.(context.view_id, page.form)
    this.own_forms.set(context.view_id, page.open_form ?? "")
    this.languages.set(context.view_id, page.language ?? "")
    if (page.open_form && page.open_form_stale) this.hooks.open_form?.(context.view_id, page.open_form, page.open_form_hash ?? "")
  }

  // The open form the view's own file names, as last read; empty when it names none.
  own_form(view_id: string): string {
    return this.own_forms.get(view_id) ?? ""
  }

  // The lens an open view is drawn in, for what is sent to it besides items.
  context(view_id: string): LensContext | undefined {
    return this.lenses.get(view_lens_key(view_id))
  }

  // The language the view was last shown in, when not its own.
  language(view_id: string): string {
    return this.languages.get(view_id) ?? ""
  }

  // A visible footer immediately requests any cursor it receives, including in saved custom lenses.
  private footer(page: ViewPage): { cursor: string | null; note: string | null } {
    const { view_id } = page
    if (page.title) this.titles.set(view_id, page.title)
    if (page.edition) this.editioned.add(view_id)
    else this.editioned.delete(view_id)
    if (page.has_more) return { cursor: MORE_CURSOR, note: null }
    if (page.edition) return { cursor: null, note: this.edition_note(page) }
    const sources = this.open_sources(view_id)
    if (this.reading.has(view_id) && sources.length) return { cursor: null, note: this.reading_note(sources) }
    if (!sources.length) {
      const notes = this.finished.get(view_id)?.values() ?? []
      return { cursor: null, note: [...notes].find(Boolean) ?? null }
    }
    if (this.stalled.has(view_id)) return { cursor: null, note: "No more matching items right now. Refresh to check again." }
    return { cursor: DEEPER_CURSOR, note: null }
  }

  private reading_note(sources: PageSource[]): string {
    const target = sources.length === 1 ? source_name(sources[0].source_id) : `${sources.length} sources`
    return `Checking ${target} for more items…`
  }

  // The names of your views, as the shell lists them, so the first thing openMoi says about a view uses its name.
  name_views(views: Array<{ view_id: string; title: string }>): void {
    for (const view of views) this.titles.set(view.view_id, view.title)
  }

  // The view's name as you wrote it, once a page of it was seen; its file name until then.
  title(view_id: string): string {
    return this.titles.get(view_id) ?? view_id
  }

  private edition_note(page: ViewPage): string | null {
    if (!page.edition || !page.next_edition) return null
    const reading = this.reading_edition.get(page.view_id)
    if (reading) {
      const when = clock_time(reading)
      return Date.parse(reading) > Date.now() ? `The ${when} edition is being read now. It comes out at ${when}.` : `The ${when} edition is being read now.`
    }
    return `That is all of the ${clock_time(page.edition)} edition. The next one comes out at ${clock_time(page.next_edition)}.`
  }

  // Once you have read all of an edition, say so once and when the next one comes out.
  private edition_end(page: ViewPage): void {
    if (!page.caught_up || !page.edition || !page.next_edition) return
    const key = `${page.view_id}@${page.edition}`
    if (this.edition_told.has(key)) return
    this.edition_told.add(key)
    this.hooks.notify(
      `That is all of the ${clock_time(page.edition)} edition of ${this.title(page.view_id)}. The next one comes out at ${clock_time(page.next_edition)}.`,
      undefined,
      `edition:${page.view_id}`,
      { label: "Open anyway", command: { type: "open_early", view_id: page.view_id } },
    )
  }

  // Caught up, with every newest first source read back to where an earlier read was: say once that nothing was missed.
  private completeness(page: ViewPage): void {
    const ordered = (this.page_sources.get(page.view_id) ?? []).filter((source) => source.chronological)
    const complete = this.complete.get(page.view_id) ?? new Map<string, string | null>()
    if (!page.caught_up || !ordered.length || this.complete_told.has(page.view_id) || ordered.some((source) => !complete.has(source.source_id))) return
    this.complete_told.add(page.view_id)
    const parts = ordered.map((source) => {
      const since = complete.get(source.source_id)
      return `${source_name(source.source_id)}${since ? ` since ${moment_text(since)}` : ""}`
    })
    this.hooks.notify(`Nothing missed: everything new on ${and_list(parts)} is in this view.`, undefined, `complete:${page.view_id}`)
  }

  // Labels of the items you saw in a view since a moment, oldest first and each once.
  seen_since(view_id: string, since: number): string[] {
    return [...new Set((this.seen_log.get(view_id) ?? []).filter((entry) => entry.at >= since).map((entry) => entry.label))]
  }

  // A page source that offers a feed: say once that the feed reads without a tab.
  offer_feeds(source: PageSource, feeds: Array<{ title: string; url: string }>): void {
    const [feed] = feeds
    this.hooks.notify(`${source.start_url} also offers a feed${feed.title ? `, ${feed.title}` : ""}: add "RSS: ${feed.url}" to Sources to read it without a tab.`, feed.url, `feed:${source.source_id}`)
  }

  // Feed sources that may still give more; following lists and watched pages are looked at, never read ahead.
  private open_sources(view_id: string): PageSource[] {
    const finished = this.finished.get(view_id)
    return (this.page_sources.get(view_id) ?? []).filter((source) => (source.purpose ?? "items") === "items" && !finished?.has(source.source_id))
  }

  // Keeps what a read of a site came to, for the sign in sheet; a read that says nothing new leaves it as it was.
  private note_read(source: PageSource, state: SiteRead["state"] | undefined): void {
    if (state && (!source.purpose || source.purpose === "items")) this.site_reads.set(source.source_id, { state, at: Date.now() })
  }

  private finish_source(view_id: string, source: PageSource, note = ""): void {
    if (source.purpose && source.purpose !== "items") return
    const finished = this.finished.get(view_id) ?? new Map<string, string>()
    finished.set(source.source_id, note)
    this.finished.set(view_id, finished)
  }

  // One look at a watched page: its text goes to the brain, which says whether it changed and whether a view keeps the
  // change; an open lens shows it and the shell is told so it can alert you.
  async check_watch(source: PageSource, force: boolean): Promise<void> {
    const tag = source_tag(source.source_id)
    const outcome = await this.hooks.track(`Looking at ${source.start_url}`, () => this.readers.read_text(source, force))
    if (outcome.status === "skipped") return
    if (outcome.status === "challenge") {
      this.hooks.notify(challenge_text(source.source_id, outcome.driver), outcome.url, tag)
      return
    }
    if (outcome.status === "failed") {
      this.hooks.notify(`${source.start_url} could not be looked at: ${outcome.error}`, undefined, tag)
      return
    }
    this.hooks.retract(tag)
    const report = await this.brain.watch_report(source.start_url, outcome.page.title, outcome.page.text)
    if (!report.changed) return
    for (const context of this.lenses_reading(source.source_id)) await this.append_next(context)
    if (report.alert) this.hooks.alert(report.alert)
  }

  // An item a summarize rule wants: read in full, then summarized by the brain onto its card for the next time it shows.
  // What any lens, a view's or Mine's, may ask about one item it shows: save it, act on it or keep a passage of it.
  // False for anything else.
  async item_event(item: Item, message: LensToHost): Promise<boolean> {
    if (message.type === "save" || message.type === "unsave") {
      await this.save(item.item_id, message.collection, message.type === "save")
    } else if (message.type === "act") {
      await this.hooks.act(item, message.action, message.text)
    } else if (message.type === "highlight") {
      this.hooks.echo(`Kept in memory/highlights.md: ${await this.brain.highlight(item.item_id, message.quote, message.note)}`)
    } else {
      return false
    }
    return true
  }

  // Look up on a name a post mentions: the brain adds its store's search page to the view's page sources, which are
  // read now (only the ones not read lately), and the view shows what was found.
  private async look_up(context: LensContext, item: Item, entity: string): Promise<void> {
    try {
      const started = await this.brain.lookup(context.view_id, item.item_id, entity)
      this.hooks.notify(`Looking up "${started.entity}" on ${started.site}.`)
    } catch (error) {
      this.hooks.notify(`Could not look it up: ${error instanceof Error ? error.message : String(error)}`)
      return
    }
    await this.refresh(context, false)
    // Cards already shown learn in place what was found, without the view starting over.
    await context.serial(async () => {
      const page = await this.brain.view_page(context.view_id, [], Math.min(Math.max(context.rendered.size, 1), MAX_UPDATE))
      const shown = page.items.filter((view_item) => context.rendered.has(view_item.item.item_id))
      if (shown.length) context.send({ type: "update", items: shown, cursor: null })
    })
  }

  // An item an action changed (liked, followed) shows its new state in every lens showing it.
  item_changed(item: Item): void {
    for (const context of this.lenses.all()) {
      if (!context.rendered.has(item.item_id)) continue
      context.send({ type: "update", items: [{ item, reasons: [], collections: context.collections.get(item.item_id) }], cursor: null })
    }
  }

  pending_changed(item_id: string): void {
    for (const context of this.lenses.all()) {
      const item = context.rendered.get(item_id)
      if (item) context.send({ type: "update", items: [{ item, reasons: [], collections: context.collections.get(item_id) }], cursor: null })
    }
  }

  // Keep a refresh or a Mine render from erasing a click that is still being written.
  with_pending(entry: ViewItem, pending_actions: string[]): ViewItem {
    let collections = entry.collections
    for (const change of this.saves.values()) {
      if (change.item_id !== entry.item.item_id) continue
      collections = (collections ?? []).filter((name) => name !== change.name)
      if (change.saved) collections.push(change.name)
    }
    const feedback = this.feedback.get(entry.item.item_id)
    return feedback ? { ...entry, collections, pending_actions, feedback } : { ...entry, collections, pending_actions }
  }

  // Show each click immediately. Persist toggles in order so a failed last click restores the last successful one.
  private async save(item_id: string, collection: string, saved: boolean): Promise<void> {
    const name = collection.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40)
    const key = JSON.stringify([item_id, name])
    const state = this.saves.get(key) ?? {
      item_id, name, saved,
      confirmed: this.lenses.all().some((context) => context.collections.get(item_id)?.includes(name) === true),
      tail: Promise.resolve(),
    }
    state.saved = saved
    this.mark_saved(item_id, name, saved)
    const write = state.tail.then(() => this.brain.save_item(collection, item_id, saved))
    const tail = write.then(() => { state.confirmed = saved }, ignore)
    state.tail = tail
    this.saves.set(key, state)
    try {
      const info = await write
      // A collection can change without changing its view file. Refresh its cached list on the next visit.
      for (const view_id of info.views) this.versions.delete(view_id)
      if (state.tail === tail) this.hooks.saved(info, saved)
    } finally {
      if (state.tail === tail) {
        this.saves.delete(key)
        this.mark_saved(item_id, name, state.confirmed)
      }
    }
  }

  // Every open lens showing an item learns which collections it is in now, so its Save button says so.
  private mark_saved(item_id: string, name: string, saved: boolean): void {
    for (const context of this.lenses.all()) {
      const shown = context.rendered.get(item_id)
      const current = context.collections.get(item_id) ?? []
      if (!shown || current.includes(name) === saved) continue
      const collections = current.filter((each) => each !== name)
      if (saved) collections.push(name)
      context.collections.set(item_id, collections)
      context.send({ type: "update", items: [{ item: shown, reasons: [], collections }], cursor: null })
    }
  }

  async summarize(wanted: ContentWanted): Promise<void> {
    const offline = wanted.purpose === "offline"
    const label = offline ? `Keeping a copy of ${wanted.url} to read offline` : `Reading ${wanted.url} in full`
    const outcome = await this.hooks.track(label, () => this.readers.read_content(wanted.url, wanted.video))
    if (outcome.status === "failed" && outcome.budget) return
    const content = outcome.status === "read" ? outcome.content : { title: "", text: "", caption_url: null }
    const result = await this.brain.add_content(wanted.item_id, offline ? "offline" : "summary", content.title, content.text, content.caption_url)
    if (!result.item) return
    for (const context of this.lenses.all()) {
      if (!context.rendered.has(wanted.item_id)) continue
      context.send({ type: "update", items: [{ item: result.item, reasons: [] }], cursor: null })
      // A headline rewritten from the card alone is written again now that its article was read.
      if (!offline && this.owns(context)) void this.recheck_writing(context).catch((error) => this.hooks.notify(`Could not look for new words for ${this.title(context.view_id)}: ${error instanceof Error ? error.message : String(error)}`))
    }
  }

  // An item you opened that a note rule covers: read in full and noted in today's journal.
  private async take_note(item: Item): Promise<void> {
    const outcome = await this.readers.read_content(item.url, false)
    if (outcome.status !== "read") return
    await this.brain.add_content(item.item_id, "note", outcome.content.title || label_of(item), outcome.content.text, outcome.content.caption_url)
  }

  // Open view lenses whose sources include this one.
  private lenses_reading(source_id: string): LensContext[] {
    const found: LensContext[] = []
    for (const [view_id, sources] of this.page_sources) {
      const context = this.lenses.get(view_lens_key(view_id))
      if (context && sources.some((source) => source.source_id === source_id)) found.push(context)
    }
    return found
  }

  private wanted_first(sources: PageSource[], records: number): Map<string, number> {
    return new Map(sources.map((source) => [source.source_id, source.purpose === "follows" ? FOLLOW_RECORDS : records]))
  }

  // Each warning shows once per view and version, so a notice you dismissed stays dismissed; one that no longer holds goes away
  // and shows again if it comes back.
  private report(page: ViewPage): void {
    for (const warning of this.warned.get(page.view_id) ?? []) {
      if (page.warnings.includes(warning)) continue
      this.hooks.retract(warning_tag(warning))
      for (const key of this.reported) if (key.startsWith(`${page.view_id}\0`) && key.endsWith(`\0${warning}`)) this.reported.delete(key)
    }
    this.warned.set(page.view_id, page.warnings)
    for (const warning of page.warnings) {
      const key = `${page.view_id}\0${page.version}\0${warning}`
      if (this.reported.has(key)) continue
      this.reported.add(key)
      this.hooks.notify(warning, undefined, warning_tag(warning))
    }
  }

  async refresh_feeds(context: LensContext): Promise<void> {
    const view_id = context.view_id
    if (this.editioned.has(view_id)) return
    await this.brain.refresh(view_id, false)
    await this.settle(context)
  }

  // The brain's feeds show as they arrive while page sources load in your session, which may wait for Chrome.
  // An edition opened by itself reads nothing: what it shows was read for it on schedule.
  async refresh(context: LensContext, force: boolean): Promise<void> {
    await this.hooks.track(`Updating ${this.title(context.view_id)}`, async () => {
      if (this.hooks.ready_for_sources) await this.hooks.ready_for_sources()
      const { page_sources } = await this.brain.refresh(context.view_id, force)
      this.page_sources.set(context.view_id, page_sources)
      this.finished.delete(context.view_id)
      this.stalled.delete(context.view_id)
      this.complete.delete(context.view_id)
      if (this.complete_told.delete(context.view_id)) this.hooks.retract(`complete:${context.view_id}`)
      const reads = this.editioned.has(context.view_id) && !force ? page_sources.filter((source) => source.purpose === "follows") : page_sources
      const wanted = this.wanted_first(reads, FIRST_FILL_RECORDS)
      const shown = context.rendered.size
      await Promise.all([this.settle(context), this.read_and_settle(context, reads, force, wanted, true)])
      // Keep enough of the ranked page for the preload to restore the current card. Very deep lists stay appended.
      if (force && shown > 0 && context.rendered.size <= MAX_UPDATE) {
        await context.serial(async () => {
          const page = await this.brain.view_page(context.view_id, [], Math.max(1, context.rendered.size))
          this.paint(context, page)
        })
      }
    })
  }

  // A scheduled read for an edition: the brain's feeds, then every page source from the top and deeper than a look.
  // It needs no open lens; it ends once the brain has fetched its feeds, so the edition can be marked read.
  async read_for_edition(view_id: string, edition = "", label = `Reading for the next ${this.title(view_id)} edition`): Promise<void> {
    if (edition) this.reading_edition.set(view_id, edition)
    try {
      await this.hooks.track(label, async () => {
        const { page_sources } = await this.brain.refresh(view_id, true)
        const wanted = this.wanted_first(page_sources, EDITION_RECORDS)
        // Not forced: a source read minutes ago, or resting after a sign in check, is not read again for the edition.
        await this.queued(view_id, () => this.read_sources(view_id, page_sources, false, wanted, true))
        await this.feeds_fetched(view_id)
      })
    } finally {
      this.reading_edition.delete(view_id)
    }
  }

  private async feeds_fetched(view_id: string): Promise<void> {
    const deadline = Date.now() + SETTLE_MS
    let page = await this.brain.view_page(view_id, [])
    while (page.reading && await this.changed(page, deadline)) page = await this.brain.view_page(view_id, [])
  }

  // After a model change: follow the brain while it retries tagging, so warnings that no longer hold go away.
  async recheck(view_id: string): Promise<void> {
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await this.hooks.track(`Checking ${this.title(view_id)} with the new model`, () => this.settle(context))
  }

  // Chrome connected after a read had to use openMoi's own session: read those sources again in Chrome.
  async chrome_connected(): Promise<void> {
    const waiting = [...this.waiting_for_chrome.values()]
    this.waiting_for_chrome.clear()
    for (const { view_id, source } of waiting) await this.read_again(view_id, source)
  }

  // A source that was waiting for you, read from its top as if you had asked.
  private async read_again(view_id: string, source: PageSource): Promise<void> {
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await this.read_and_settle(context, [source], true, new Map([[source.source_id, FIRST_FILL_RECORDS]]), true)
    else await this.queued(view_id, () => this.read_sources(view_id, [source], true, new Map([[source.source_id, FIRST_FILL_RECORDS]]), true))
  }

  // You went to a page in a tab of openMoi. If a source of that site was waiting for you to sign in and this is no
  // sign in page any more, you are in: the source is read again a moment later, without a Refresh from you.
  site_visited(url: string): void {
    if (SIGN_IN_PAGE.test(url)) return
    const site = site_domain(url)
    for (const [key, waiting] of this.waiting_for_chrome) {
      // The wall itself is where the tab opens and what the site redraws while you are still out: no sign of being in.
      if (site_domain(waiting.source.start_url) !== site || waiting.wall === page_of(url) || this.reading_again.has(key)) continue
      if (Date.now() - (this.read_again_at.get(key) ?? 0) < READ_AGAIN_EVERY_MS) continue
      this.read_again_at.set(key, Date.now())
      this.reading_again.add(key)
      setTimeout(() => {
        this.reading_again.delete(key)
        if (!this.waiting_for_chrome.delete(key)) return
        this.read_again(waiting.view_id, waiting.source).catch((error) => this.hooks.notify(`${source_name(waiting.source.source_id)} could not be read: ${error}`))
      }, SIGNED_IN_SETTLE_MS)
    }
  }

  // You are near the end of what is shown (or at it, when the lens asks for more): top the view up from the sources
  // that have more, asking each for enough raw items to fill the buffer after your rules hide some of them.
  // A read already going will append what it finds, so this one waits its turn rather than starting another.
  private async read_ahead(context: LensContext, at_end: boolean): Promise<void> {
    const view_id = context.view_id
    const sources = this.open_sources(view_id)
    if (context.cached_pages || !sources.length || this.stalled.has(view_id) || this.editioned.has(view_id)) return
    if (at_end) context.send({ type: "append", items: [], cursor: null, note: this.reading_note(sources) })
    if (this.reading.has(view_id)) return
    const below = at_end ? 0 : context.rendered.size - 1 - (this.furthest.get(context.key) ?? -1)
    if (below >= READ_AHEAD_ITEMS) return
    const per_source = Math.ceil((BUFFER_ITEMS - below) / sources.length)
    const rates = this.keep_rates.get(view_id) ?? {}
    const wanted = new Map(sources.map((source) => [source.source_id, Math.min(MAX_FILL_RECORDS, Math.ceil(per_source / Math.max(rates[source.source_id] ?? 1, MIN_KEEP_RATE)))]))
    await this.hooks.track(`Reading ahead for ${this.title(view_id)}`, () => this.read_and_settle(context, sources, true, wanted, false))
  }

  private async read_and_settle(context: LensContext, sources: PageSource[], force: boolean, wanted: Map<string, number>, from_top: boolean): Promise<void> {
    if (!sources.length) return
    const view_id = context.view_id
    try {
      await this.queued(view_id, async () => {
        const before = context.rendered.size
        await this.read_sources(view_id, sources, force, wanted, from_top)
        // A whole read can consist of duplicates or filtered items. Wait for new results before asking again.
        if (!from_top && context.rendered.size === before) this.stalled.add(view_id)
        else this.stalled.delete(view_id)
      })
      // Publish the next cursor only after the reader is free to service it.
      await this.settle(context)
    } catch (error) {
      context.send({ type: "append", items: [], cursor: null, note: "Could not load more items. Refresh to retry." })
      throw error
    }
  }

  // One read of a view's page sources at a time: a refresh during a read ahead or a scheduled read waits for it,
  // so two reads never scroll your Chrome at once.
  private queued(view_id: string, work: () => Promise<void>): Promise<void> {
    const run = (this.reading.get(view_id) ?? Promise.resolve()).catch(ignore).then(work)
    this.reading.set(view_id, run)
    return run.finally(() => {
      if (this.reading.get(view_id) === run) this.reading.delete(view_id)
    })
  }

  // A page read only while you browse it yourself: nothing to scroll; it needs a spec, which Mine in Chrome makes once.
  private assist(view_id: string, source: PageSource): void {
    this.finish_source(view_id, source)
    const tag = source_tag(source.source_id)
    if (source.spec) {
      this.hooks.retract(tag)
      return
    }
    this.hooks.notify(
      `${source.start_url} is read only while you browse it yourself: open it in Chrome and press Mine once, so openMoi learns the page.`,
      source.start_url,
      tag,
    )
  }

  // A notice about a source is replaced by its latest read, so one that worked leaves nothing behind.
  private async read_sources(view_id: string, sources: PageSource[], force: boolean, wanted: Map<string, number>, from_top: boolean): Promise<void> {
    const results = await Promise.allSettled(sources.map(source => this.read_source(view_id, source, force, wanted, from_top)))
    const failed = results.find(result => result.status === "rejected")
    if (failed) throw failed.reason
  }

  private async read_source(view_id: string, source: PageSource, force: boolean, wanted: Map<string, number>, from_top: boolean): Promise<void> {
    if (source.purpose === "watch") {
      await this.check_watch(source, force)
      return
    }
    if (source.mode === "assist") {
      this.assist(view_id, source)
      return
    }
    const tag = source_tag(source.source_id)
    const outcome = await this.hooks.track(`Reading ${source_name(source.source_id)}`, () =>
      this.readers.fill(
        source,
        wanted.get(source.source_id) ?? FIRST_FILL_RECORDS,
        (records) => {
          // Items came: openMoi is past any wall, long before the read itself ends.
          this.hooks.retract(tag)
          this.note_read(source, "read")
          return source.purpose === "follows" ? this.store_follows(view_id, source, records) : this.ingest_batch(view_id, source, records)
        },
        force,
        from_top,
      ),
    )
    const name = source_name(source.source_id)
    const sign_in = `Sign in to ${name} here in openMoi to continue.`
    this.note_read(source, READ_STATES[outcome.status])
    if (outcome.status === "skipped") {
      if (outcome.failed) this.finish_source(view_id, source, `Could not read ${name}. Refresh to retry.`)
      if (outcome.resting) this.finish_source(view_id, source, sign_in)
      return
    }
    this.waiting_for_chrome.delete(`${view_id}\0${source.source_id}`)
    if (outcome.status !== "challenge" && outcome.status !== "failed") {
      this.hooks.retract(tag)
      this.finished.get(view_id)?.delete(source.source_id)
    }
    if (outcome.status === "ended" || outcome.status === "exhausted" || outcome.status === "complete") {
      this.finish_source(view_id, source, outcome.status === "exhausted" ? `Daily reading limit reached for ${name}.` : "")
      if (outcome.status === "complete") this.complete.set(view_id, (this.complete.get(view_id) ?? new Map<string, string | null>()).set(source.source_id, outcome.since))
    } else if (outcome.status === "challenge") {
      this.finish_source(view_id, source, sign_in)
      if (outcome.driver === "openmoi") {
        // openMoi reads in its own session, so that is where you sign in: the button opens a tab here, never your
        // other browser, where being signed in changes nothing for openMoi.
        this.waiting_for_chrome.set(`${view_id}\0${source.source_id}`, { view_id, source, wall: page_of(outcome.url) })
        this.hooks.notify(challenge_text(source.source_id, outcome.driver), undefined, tag, { label: "Sign in here", command: { type: "open_tab", url: outcome.url } })
      } else this.hooks.notify(challenge_text(source.source_id, outcome.driver), outcome.url, tag)
    } else if (outcome.status === "failed") {
      this.finish_source(view_id, source, `Could not read ${name}. Refresh to retry.`)
      this.hooks.notify(`${name} could not be read: ${outcome.error}`, undefined, tag)
    }
  }

  // Wait outside the lens queue so a slow source never blocks navigation or paging.
  private async changed(page: ViewPage, deadline: number): Promise<boolean> {
    while (Date.now() < deadline) {
      // The brain sleeps on one call no longer than this; a later deadline is waited out in turns.
      const remaining = Math.max(1, Math.min(deadline - Date.now(), MAX_WAIT_MS))
      if (await this.brain.wait_for_change(page.revision, remaining) !== page.revision) return true
    }
    return false
  }

  private async settle(context: LensContext, initial?: ViewPage): Promise<void> {
    const deadline = Date.now() + SETTLE_MS
    let page = initial ?? await this.append_next(context)
    while (page.refreshing && await this.changed(page, deadline)) page = await this.append_next(context)
  }

  // After an edit: re-render now, then once more if the brain was still retagging items for new rules.
  async after_edit(view_id: string): Promise<void> {
    const context = this.lenses.get(view_lens_key(view_id))
    if (!context) return
    await this.hooks.track(`Updating ${this.title(view_id)} with your change`, async () => {
      await this.strike(context)
      const page = await context.serial(() => this.render(context))
      if (!page.refreshing) return
      await this.settle(context, page)
      await context.serial(() => this.render(context))
    })
  }

  // Loads the view's current lens HTML; the lens announces ready and gets a fresh render.
  async reload_lens(view_id: string): Promise<void> {
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await this.lenses.load(context, await this.brain.lens(view_id, "feed", this.hooks.drawn_as?.(view_id)))
  }

  // Who you follow changes who counts as a stranger, so an open lens shows the view again by the new circles.
  private async store_follows(view_id: string, source: PageSource, records: RawRecord[]): Promise<number[]> {
    await this.brain.follows(source.start_url, records)
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await context.serial(() => this.render(context))
    return []
  }

  // A lens open now (or opened during a scheduled read) gets what each batch adds. The reader learns which records the
  // brain had before, so a newest first page stops where an earlier read was.
  private async ingest_batch(view_id: string, source: PageSource, records: RawRecord[]): Promise<number[]> {
    const result = await this.brain.ingest(source.source_id, records, source.start_url)
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await this.append_next(context)
    return result?.already ?? []
  }

  private append_next(context: LensContext): Promise<ViewPage> {
    return context.serial(async () => {
      const page = await this.brain.view_page(context.view_id, [...context.rendered.keys()])
      if (page.keep_rate) this.keep_rates.set(context.view_id, page.keep_rate)
      if (page.items.length) this.stalled.delete(context.view_id)
      if (page.items.length || !page.has_more) context.send({ type: "append", items: page.items, ...this.footer(page) })
      this.offer_form(context, page)
      this.watch_writing(context, page)
      this.report(page)
      this.edition_end(page)
      this.completeness(page)
      return page
    })
  }

  async on_event(context: LensContext, message: LensToHost): Promise<void> {
    const item = "item_id" in message ? context.rendered.get(message.item_id) : undefined
    const related = message.type === "open" && !item ? context.related.get(message.item_id) : undefined
    if (message.type === "open" && related) {
      this.hooks.open_original(related)
      await this.brain.events([{ view_id: context.view_id, item_id: message.item_id, event_kind: "open" }])
    } else if (message.type === "lookup" && item) {
      await this.look_up(context, item, message.entity)
    } else if (message.type === "open" && item) {
      this.hooks.open_original(item.url)
      const recorded = await this.brain.events([{ view_id: context.view_id, item_id: item.item_id, event_kind: "open" }])
      if (recorded?.notes?.includes(item.item_id)) this.take_note(item).catch((error) => this.hooks.notify(`No note was taken: ${error}`))
    } else if (message.type === "play" && item) {
      if (!this.hooks.play(item)) this.hooks.open_original(item.url)
      await this.brain.events([{ view_id: context.view_id, item_id: item.item_id, event_kind: "open" }])
    } else if (message.type === "pile") {
      // Piled another way at a touch: the brain remembers how while openMoi runs and the view is drawn again.
      await this.brain.pile(context.view_id, message.by)
      await context.serial(() => this.render(context))
    } else if (message.type === "make" && item) {
      this.hooks.make_of?.(context.view_id, item, message.words)
    } else if (item && (await this.item_event(item, message))) {
      return
    } else if (message.type === "less_like_this" && item) {
      if (this.feedback.get(item.item_id) === "pending") return
      this.feedback.set(item.item_id, "pending")
      this.pending_changed(item.item_id)
      try {
        this.hooks.less_like_this(context.view_id, item)
        await this.brain.events([{ view_id: context.view_id, item_id: item.item_id, event_kind: "less_like_this" }])
        this.feedback.set(item.item_id, "recorded")
      } catch (error) {
        this.feedback.delete(item.item_id)
        throw error
      } finally {
        this.pending_changed(item.item_id)
      }
    } else if (message.type === "more" && message.cursor === DEEPER_CURSOR) {
      await this.read_ahead(context, true)
    } else if (message.type === "more") {
      await this.append_next(context)
    } else if (message.type === "seen") {
      const known = message.item_ids.filter((item_id) => context.rendered.has(item_id))
      if (!known.length) return
      const log = this.seen_log.get(context.view_id) ?? []
      for (const item_id of known) log.push({ at: Date.now(), label: label_of(context.rendered.get(item_id) as Item) })
      this.seen_log.set(context.view_id, log)
      const order = [...context.rendered.keys()]
      this.furthest.set(context.key, Math.max(this.furthest.get(context.key) ?? -1, ...known.map((item_id) => order.indexOf(item_id))))
      await Promise.all([
        this.read_ahead(context, false),
        this.brain.events(known.map(item_id => ({ view_id: context.view_id, item_id, event_kind: "seen" }))),
      ])
    }
  }
}
