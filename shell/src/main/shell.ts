// The window: chrome UI on top and on the right, one content area showing a lens or a web tab.
import { readFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import type { SetupRequest } from "../shared/onboarding"
import { Onboarding } from "./onboarding"
import { pathToFileURL } from "node:url"
import { app, BrowserWindow, ipcMain, Menu, nativeImage, Notification, powerMonitor, session, shell as desktop, systemPreferences, Tray, type WebContentsView } from "electron"
import { is_search, is_web_url, site_domain } from "../shared/address"
import type {
  ActiveTarget,
  ChromePageInfo,
  CollectionInfo,
  OmniHit,
  Omnibox,
  GateChoice,
  Item,
  KeepDays,
  LensKind,
  LensToHost,
  MineRequestEvent,
  MomentKind,
  Notice,
  Proposal,
  RelayInfo,
  ShellCommand,
  ShellState,
  StopScreen,
  StorageSheet,
  ViewInfo,
  SiteInfo,
  ViewSchedule,
  WatchAlert,
} from "../shared/types"
import type { BrainClient } from "./brain"
import { format_mirror } from "../shared/commands"
import { keep_done } from "../shared/storage"
import { ChatController, explain } from "./chat"
import { ElectronDriver } from "./drivers"
import type { ViewHost } from "./host"
import { LensGenerator, view_label } from "./lens_gen"
import { LensManager, type LensContext } from "./lenses"
import { MineController, chrome_mine_key, tab_mine_key } from "./mine"
import { ActivityTracker } from "./activity"
import { RelayLink } from "./relay_link"
import { ActionController, TabPage, loaded, type ActionPage } from "./actions"
import { AgentWatcher } from "./agent_watch"
import { Player } from "./player"
import { OpenForms } from "./open_forms"
import { RenditionMaker } from "./renditions"
import { SceneStudio } from "./scenes"
import { SmokeTester } from "./smoke"
import { configure_stage } from "./stage"
import { ReaderPool } from "./readers"
import { Scheduler } from "./scheduler"
import { tidy, type FileSheet } from "../shared/file_sheet"
import { changed_words } from "../shared/library"
import { NO_OWNER_CHECK, allowed_when_locked, day_of, locked_words, minutes_left, refused_words, unlock_reason, type Lock } from "../shared/lock"
import { site_rows, sites_sheet } from "../shared/sites"
import { LENS_PARTITION, PLAYER_PARTITION, WEB_PARTITION } from "./sessions"
import { TabManager, type Tab } from "./tabs"
import { wait_for } from "../shared/timing"
import { ViewFileWatcher } from "./view_files"
import { ViewController, clock_time, source_tag, view_lens_key } from "./views"

function ignore(): void {}

// openMoi reads in its own session unless told to use your Chrome; what Chrome is for then is said as it connects.
const READS_IN_CHROME = process.env.MOI_READ_WITH === "chrome"
const CHROME_HELPS = "Chrome is connected: Mine this page works there and source pages you scroll in Chrome yourself reach openMoi. Everything else is read in openMoi's own window, where you sign in to a site once."

const TOP_BAR_HEIGHT = 64
const SIDE_PANEL_WIDTH = 340
const MAX_NOTICES = 6
// How long a fresh start waits for the new brain.
const START_OVER_MS = 60_000
// An item from an app on this Mac (an event, a message, a note, a file) says where it is instead of opening.
const APP_ITEM = /^moi-app:\/\/(calendar|mail|notes|files)\//
const APP_NAMES: Record<string, string> = { calendar: "Calendar", mail: "Mail", notes: "Notes", files: "your files" }
const MIN_OMNIBOX = 2
const OMNIBOX_HITS = 6
const OMNIBOX_LABEL = 90
const UNRECOGNIZED_TAG = "relay:unrecognized"
// Tests run time faster; a minute is a minute otherwise.
const MINUTE_MS = Number(process.env.MOI_MINUTE_MS) || 60_000
const EXTRA_MINUTES = 5
// A visit that ran out while you were elsewhere still ends at the stop screen if you come back this soon.
const OVERDUE_MINUTES = 30

interface Visit {
  view_id: string
  minutes: number
  started_at: number
  timer: ReturnType<typeof setTimeout>
}

// The shared design tokens; a build without them still runs, with lenses on their own styles.
function read_tokens(file: string): string {
  try {
    const tokens = readFileSync(file, "utf-8")
    const art = nativeImage.createFromPath(path.join(path.dirname(file), "ui", "morning.png"))
    if (art.isEmpty()) return tokens
    const landscape = art.resize({ width: 840 }).toJPEG(85).toString("base64")
    return tokens + `\n:root { --morning: url("data:image/jpeg;base64,${landscape}"); }`
  } catch {
    return ""
  }
}

export class Shell implements ViewHost {
  readonly window: BrowserWindow
  readonly page_preload: string
  readonly lens_preload: string
  readonly lens_tokens: string
  readonly tabs: TabManager
  readonly lenses: LensManager
  readonly readers: ReaderPool
  readonly views: ViewController
  readonly mine: MineController
  readonly chat: ChatController
  readonly lens_gen: LensGenerator
  readonly player: Player
  // Makes a view into another form (a digest, audio, a video, a poster) and puts it on the stage.
  readonly renditions: RenditionMaker
  readonly forms: OpenForms
  readonly actions: ActionController
  readonly agents: AgentWatcher
  private omnibox: Omnibox | null = null
  private storage: StorageSheet | null = null
  // A view's own file while it is open in the app, and each file's text as openMoi last saw it: a save that changes
  // nothing (openMoi's own, an editor's touch) is then no news.
  private file: FileSheet | null = null
  private readonly file_texts = new Map<string, string>()
  // The view openMoi is locked to, while it is, and the clock that writes down the day's time used in it.
  private lock: Lock | null = null
  private lock_clock: ReturnType<typeof setInterval> | null = null
  private readonly view_files = new ViewFileWatcher(path.join(process.env.MOI_HOME || path.join(homedir(), "openMoi"), "views"), (view_id) => {
    this.file_saved(view_id).catch((error) => this.notify(`${view_id}.md was saved but could not be followed: ${explain(error)}`))
  })
  private omnibox_ticket = 0
  readonly electron: ElectronDriver
  readonly relay: RelayLink
  readonly scheduler: Scheduler
  readonly activity = new ActivityTracker(() => this.push_state())
  // Views of pages being read, attached under everything else.
  private readonly readers_behind = new Set<WebContentsView>()
  // Set once you quit, so closing the window then really closes it.
  quitting = false
  private tray: Tray | null = null
  private background = false
  private gate: GateChoice[] | null = null
  private stop: StopScreen | null = null
  private visit: Visit | null = null
  private overdue: (Visit & { ended_at: number }) | null = null
  private readonly chrome_pages = new Map<number, ChromePageInfo>()
  private next_chrome_page = 1
  private active: ActiveTarget = { kind: "view", view_id: "feed" }
  private activations = 0
  private chat_view_id = "feed"
  private readonly setup: Onboarding
  private draft_command?: string
  private view_infos: ViewInfo[] = []
  private notices: Notice[] = []
  private next_notice_id = 1

  constructor(
    private readonly brain: BrainClient,
    private readonly dist_dir: string,
    private readonly headless: boolean,
    start_hidden = false,
  ) {
    this.page_preload = path.join(dist_dir, "preload_page.js")
    this.lens_preload = path.join(dist_dir, "preload_lens.js")
    this.lens_tokens = read_tokens(path.join(dist_dir, "lens_tokens.css"))
    this.window = new BrowserWindow({
      width: 1280,
      height: 860,
      show: !headless && !start_hidden,
      title: "openMoi",
      webPreferences: { preload: path.join(dist_dir, "preload_chrome.js"), sandbox: true, contextIsolation: true },
    })
    this.tabs = new TabManager(this, {
      changed: () => this.push_state(),
      opened: (tab) => this.activate({ kind: "tab", tab_id: tab.tab_id }),
      navigated: (tab) => this.on_navigated(tab),
      visited: (url) => this.views.site_visited(url),
    })
    this.electron = new ElectronDriver(this)
    this.setup = new Onboarding(this.window, brain, this.electron, this.page_preload, () => this.push_state(),
      (first, view, expand) => this.finish_setup(first, view, expand))
    this.relay = new RelayLink(brain, this.electron, {
      changed: (status, previous) => this.on_relay_changed(status, previous),
      approval_needed: (extension_id) => this.ask_approval(extension_id),
      mine: (request) => this.open_chrome_page(request).catch((error) => this.notify(explain(error))),
    }, !READS_IN_CHROME)
    this.readers = new ReaderPool(() => this.relay.reading_driver(), brain, undefined, undefined, undefined, (source, feeds) => this.views.offer_feeds(source, feeds))
    this.lenses = new LensManager(this, {
      on_ready: (context) => this.on_lens_ready(context),
      on_event: (context, message) => this.on_lens_event(context, message),
      with_pending: (entry) => this.views.with_pending(entry, this.actions.pending_for(entry.item.item_id)),
    })
    this.chat = new ChatController(brain, {
      chat_view: () => this.chat_view_id,
      on_applied: (proposal) => this.on_applied(proposal),
      view_created: (view_id) => this.on_view_created(view_id),
      shopping: (view_id, created) => this.on_shopping(view_id, created),
      app_allowed: () => this.run({ type: "refresh" }),
      site_sheet: (sites) => this.site_sheet(sites),
      open_file: (view_id) => this.open_file(view_id),
      set_lock: (view_id, on) => this.set_lock(view_id, on),
      make_as: (view_id, words) => void this.forms.ask(view_id, words).catch((error) => this.notify(`${this.views.title(view_id)} could not be shown as ${words}: ${explain(error)}`)),
      everything_deleted: (boot) => this.start_over(boot),
      model_changed: () => {
        this.views.recheck(this.chat_view_id).catch((error) => this.notify(String(error)))
      },
      track: (label, work) => this.activity.track(label, work),
      open_folder: (folder) => {
        desktop.openPath(folder).catch(ignore)
      },
      set_background: (on) => this.set_background(on),
      open_storage: (pick) => this.open_storage(pick),
      show_file: (file) => desktop.showItemInFolder(file),
      open_external: (url) => {
        if (url.startsWith("https://")) desktop.openExternal(url).catch(ignore)
      },
      changed: () => this.push_state(),
    })
    this.player = new Player(this, { open_original: (url) => this.open_original(url), changed: () => this.push_state() })
    this.actions = new ActionController(brain, {
      open_page: (url) => this.open_action_page(url),
      open_original: (url) => this.open_original(url),
      notify: (text, url, action, tag) => this.notify(text, url, action, tag),
      retract: (tag) => this.retract(tag),
      changed: () => this.push_state(),
      item_changed: (item) => this.views.item_changed(item),
      pending_changed: (item_id) => this.views.pending_changed(item_id),
    })
    this.agents = new AgentWatcher(brain, {
      update: (run) => this.chat.update_plan(run),
      notify: (text) => this.notify(text),
      offer_proposal: (proposal, why) => this.chat.offer_proposal(proposal, why),
      offer_action: (decision) => this.actions.offer(decision),
      withdraw_actions: (request_ids) => this.actions.withdraw(request_ids),
    })
    configure_stage(this.lens_tokens)
    this.renditions = new RenditionMaker(brain, new SceneStudio(this.lens_preload, this.lens_tokens), {
      track: (label, work) => this.activity.track(label, work),
      title: (view_id) => this.views.title(view_id),
      say: (text) => this.chat.say(text),
      notify: (text, action, tag) => this.notify(text, undefined, action, tag),
      retract: (tag) => this.retract(tag),
      play: (rendition) => this.player.show(rendition),
    })
    this.lens_gen = new LensGenerator(brain, new SmokeTester(this.lens_preload, this.lens_tokens, path.join(dist_dir, "axe.min.js")), {
      say: (text) => this.chat.say(text),
      on_new_lens: (view_id, kind, form) => (form ? this.forms.written(view_id, form) : this.reload_lens(view_id, kind)),
      track: (label, work) => this.activity.track(label, work),
    })
    this.forms = new OpenForms(brain, {
      say: (text) => this.chat.say(text),
      title: (view_id) => this.views.title(view_id),
      own: (view_id) => this.views.own_form(view_id),
      language: (view_id) => this.views.language(view_id),
      redraw: (view_id) => this.views.redraw(view_id),
      kind: (view_id) => this.mine.kind_of(view_id) ?? "feed",
      item_ids: (view_id) => this.mine.item_ids(view_id),
      make: (view_id, words, item_ids) => void this.renditions.make(view_id, words, item_ids),
      write: (view_id, kind, made_for, words) => this.lens_gen.ensure(view_id, kind, made_for, words),
      reload: (view_id, kind) => this.reload_lens(view_id, kind),
      send_sheet: (view_id, sheet) => {
        for (const context of [this.views.context(view_id), ...this.mine.contexts(view_id)]) context?.send_sheet(sheet)
      },
      track: (label, work) => this.activity.track(label, work),
    })
    this.views = new ViewController(brain, this.lenses, this.readers, {
      ready_for_sources: () => this.scheduler.ready_for_sources(),
      open_original: (url) => this.open_original(url),
      play: (item) => this.player.play(item),
      saved: (info, saved) => this.on_saved(info, saved),
      act: (item, action, text) => this.actions.request(item, action, text),
      notify: (text, url, tag, action) => this.notify(text, url, action, tag),
      retract: (tag) => this.retract(tag),
      echo: (text) => this.chat.say(text),
      less_like_this: (view_id, item) => this.less_like_this(view_id, item),
      lens_stale: (view_id, layout_hash) => this.lens_gen.ensure(view_id, "feed", layout_hash),
      open_form: (view_id, words, made_for) => void this.forms.standing(view_id, words, made_for),
      drawn_as: (view_id) => this.forms.of(view_id),
      painted: (view_id) => this.form_sheet(view_id),
      make_of: (view_id, item, words) => this.make_of(view_id, item, words),
      form: (view_id, words) => void this.renditions.ensure(view_id, words).catch((error) => this.notify(`${this.views.title(view_id)} could not be made into ${words}: ${explain(error)}`)),
      alert: (alert) => this.alert(alert),
      track: (label, work) => this.activity.track(label, work),
    })
    this.mine = new MineController(brain, this.lenses, {
      drawn_as: (view_id) => this.forms.of(view_id),
      painted: (view_id) => this.form_sheet(view_id),
      make_of: (view_id, item, words) => this.make_of(view_id, item, words),
      notify: (text) => this.notify(text),
      open_original: (key, url) => this.open_mine_original(key, url),
      lens_stale: (view_id, kind, layout_hash) => this.lens_gen.ensure(view_id, kind, layout_hash),
      less_like_this: (view_id, item) => this.less_like_this(view_id, item),
      play: (item) => this.player.play(item),
      item_event: (item, message) => this.views.item_event(item, message),
    })
    this.scheduler = new Scheduler(
      brain,
      {
        read: (view_id, edition) => this.views.read_for_edition(view_id, edition),
        make_ahead: async (view_id, words) => {
          await this.views.read_for_edition(view_id, "", `Reading ${this.views.title(view_id)} to have it ready`)
          await this.renditions.ahead(view_id, words)
        },
        refresh_active_feeds: () => this.refresh_active_feeds(),
        // Not forced: a page that keeps failing is tried at most every 10 minutes, not every minute.
        watch: (source) => this.views.check_watch(source, false),
        summarize: (wanted) => this.views.summarize(wanted),
        packs: (status) => {
          if (status.startsWith("installed") || status.startsWith("pack refused")) this.chat.say(`Site packs: ${status}.`)
        },
        read_done: (view_id) => {
          this.views.after_edit(view_id).catch((error) => this.notify(String(error)))
        },
        edition_out: (schedule) => this.edition_out(schedule),
        failed: (text) => this.notify(text),
      },
      MINUTE_MS,
    )
    this.window.on("resize", () => this.layout())
    // With editions to read (or background reading on) closing the window only hides it; quitting closes it.
    this.window.on("close", (event) => {
      this.player.close()
      if (this.quitting || !this.keeps_running()) return
      event.preventDefault()
      this.window.hide()
    })
    // The chrome UI never navigates (a link dropped on it would otherwise take the shell bridge with it),
    // and only the UI page itself may send commands or read the state.
    this.window.webContents.on("will-navigate", (event) => event.preventDefault())
    this.window.webContents.setWindowOpenHandler(() => ({ action: "deny" }))
    ipcMain.on("moi:command", (event, command: ShellCommand) => {
      if (this.from_ui(event)) this.run(command).catch((error) => this.notify(String(error)))
    })
    ipcMain.handle("moi:setup", (event, request: SetupRequest) => this.from_ui(event) ? this.setup.run(request) : { error: "Unavailable" })
    ipcMain.handle("moi:get_state", (event) => (this.from_ui(event) ? this.state() : null))
  }

  // The UI's own main frame: never a frame inside it and never another page that ended up in the window.
  private from_ui(event: { sender: unknown; senderFrame?: unknown }): boolean {
    return event.sender === this.window.webContents && event.senderFrame === this.window.webContents.mainFrame && this.window.webContents.getURL() === this.ui_url
  }

  private get ui_url(): string {
    return pathToFileURL(path.join(this.dist_dir, "ui", "index.html")).href
  }

  // With a view that has a visit length, openMoi first asks why you are here instead of opening a feed.
  async start(first = false): Promise<void> {
    if (first) await this.setup.start(true)
    await this.window.loadFile(path.join(this.dist_dir, "ui", "index.html"))
    if (!first) await this.start_workspace()
  }

  private async finish_setup(first: boolean, view?: ViewInfo, expand?: "sources" | "watch"): Promise<void> {
    this.draft_command = expand === "watch" ? "/agent watch " : expand === "sources" ? "/sources " : undefined
    if (first) await this.start_workspace(view?.view_id)
    else if (view) await this.on_view_created(view.view_id)
    else this.activate(this.active)
    this.draft_command = undefined
  }

  private async start_workspace(saved_view?: string): Promise<void> {
    this.view_infos = await this.brain.views()
    this.views.name_views(this.view_infos)
    this.background = app.getLoginItemSettings().openAtLogin
    this.relay.start()
    this.view_files.start()
    // In the background: has a library file you took changed since? Nothing is asked of a library you took nothing from.
    this.library_changes().catch(ignore)
    // Asked while the schedule is read, so a lock held from before costs the first view no wait of its own.
    const held = this.brain.lock().catch(() => null)
    await this.scheduler.prepare()
    this.scheduler.start()
    // Standing tasks you approved (watch) run again when due.
    setInterval(() => this.agents.run_due().catch((error) => this.notify(`A standing task could not run: ${explain(error)}`)), MINUTE_MS)
    powerMonitor.on("resume", () => {
      this.scheduler.tick().catch(ignore)
    })
    if (!this.headless) this.make_tray()
    this.brain
      .weekly_mirror()
      .then((mirror) => mirror && this.chat.say(`Your week in openMoi.\n${format_mirror(mirror)}`))
      .catch(ignore)
    // A lock outlives quitting: openMoi opens in the view it is held to, with what is left of the day's time.
    this.lock = await held
    if (this.lock) {
      await this.open_view(this.lock.view_id)
      return
    }
    if (!saved_view && this.view_infos.length > 1 && this.scheduler.schedules.some((schedule) => schedule.visit_minutes)) {
      this.gate = this.choices()
      this.push_state()
      return
    }
    await this.open_view(saved_view ?? this.view_infos[0]?.view_id ?? "feed")
  }

  show(): void {
    this.window.show()
    this.window.focus()
  }

  private keeps_running(): boolean {
    return this.background || this.scheduler.schedules.some((schedule) => schedule.next_edition)
  }

  private make_tray(): void {
    this.tray = new Tray(nativeImage.createEmpty())
    this.tray.setTitle("moi")
    this.tray.setToolTip("openMoi")
    this.tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: "Open openMoi", click: () => this.show() },
        { label: "Quit openMoi", click: () => app.quit() },
      ]),
    )
  }

  private set_background(on: boolean): string {
    app.setLoginItemSettings({ openAtLogin: on })
    this.background = on
    if (on) return "openMoi now starts when you log in and keeps reading on schedule while its window is closed. Quit it from moi in the menu bar."
    return "openMoi no longer starts at login. Closing its window quits it, unless a view comes out in editions."
  }

  private schedule_of(view_id: string): ViewSchedule | undefined {
    return this.scheduler.schedules.find((schedule) => schedule.view_id === view_id)
  }

  // "Why are you here?": every view, with its visit length and next edition.
  private choices(): GateChoice[] {
    return this.view_infos.map((view) => {
      const schedule = this.schedule_of(view.view_id)
      return { view_id: view.view_id, title: view.title, visit_minutes: schedule?.visit_minutes ?? null, next_edition: schedule?.next_edition ?? null }
    })
  }

  // A visit starts when you open a view that has a visit length; opening another view ends it.
  private begin_visit(view_id: string, minutes = this.schedule_of(view_id)?.visit_minutes ?? 0, kind: MomentKind = "visit"): void {
    if (this.visit?.view_id === view_id) return
    const overdue = this.overdue
    this.overdue = null
    if (kind === "visit" && overdue?.view_id === view_id && Date.now() - overdue.ended_at < OVERDUE_MINUTES * MINUTE_MS) {
      this.show_stop(overdue)
      return
    }
    if (this.visit) clearTimeout(this.visit.timer)
    this.visit = null
    if (minutes <= 0) return
    // A locked view has the day's time and no more, however often openMoi is opened.
    const lock = this.lock?.view_id === view_id ? this.lock : null
    const left = lock ? minutes_left(lock, minutes, day_of(new Date())) : minutes
    if (left <= 0) {
      this.show_stop({ view_id, minutes, started_at: Date.now(), timer: setTimeout(ignore, 0) })
      return
    }
    this.visit = { view_id, minutes, started_at: Date.now(), timer: setTimeout(() => this.visit_over(), left * MINUTE_MS) }
    if (lock) this.run_lock_clock(minutes - left)
    this.brain.moment(view_id, kind).catch(ignore)
  }

  // Time is up: if you are still in the view, it gives way to the stop screen with what you read; if you went
  // elsewhere, the stop screen waits for you to come back to the view.
  private visit_over(): void {
    const visit = this.visit
    this.visit = null
    if (!visit) return
    if (this.lock?.view_id === visit.view_id) {
      // A locked view's time is up wherever you are: what its cards opened closes and the stop screen holds.
      this.stop_lock_clock()
      this.note_lock_used(visit.minutes)
      for (const tab of this.tabs.infos()) this.tabs.close(tab.tab_id)
      this.active = { kind: "view", view_id: visit.view_id }
      this.show_stop(visit)
      return
    }
    if (this.active.kind !== "view" || this.active.view_id !== visit.view_id) {
      this.overdue = { ...visit, ended_at: Date.now() }
      return
    }
    this.show_stop(visit)
  }

  private show_stop(visit: Visit): void {
    this.stop = {
      view_id: visit.view_id,
      title: this.view_infos.find((view) => view.view_id === visit.view_id)?.title ?? visit.view_id,
      minutes: visit.minutes,
      read: this.views.seen_since(visit.view_id, visit.started_at),
      next_edition: this.schedule_of(visit.view_id)?.next_edition ?? null,
    }
    this.activate(this.active)
  }

  // A watched page changed in a way you care about: a notice here, and a system notification while you are elsewhere.
  private alert(alert: WatchAlert): void {
    this.notify(`${alert.title}: ${alert.text}`, undefined, { label: "Show", command: { type: "open_view", view_id: alert.view_id } })
    if (this.window.isVisible() && this.window.isFocused()) return
    const notification = new Notification({ title: alert.title, body: alert.text })
    notification.on("click", () => {
      this.show()
      this.run({ type: "open_view", view_id: alert.view_id }).catch((error) => this.notify(String(error)))
    })
    notification.show()
  }

  // An edition that came out while the window is away from you shows as a system notification; click it to read.
  private edition_out(schedule: ViewSchedule): void {
    this.views.after_edit(schedule.view_id).catch((error) => this.notify(String(error)))
    if (!schedule.edition || (this.window.isVisible() && this.window.isFocused())) return
    const notification = new Notification({ title: schedule.title, body: `The ${clock_time(schedule.edition)} edition is out.` })
    notification.on("click", () => {
      this.show()
      this.run({ type: "open_view", view_id: schedule.view_id }).catch((error) => this.notify(String(error)))
    })
    notification.show()
  }

  attach(view: WebContentsView): void {
    view.setVisible(false)
    this.window.contentView.addChildView(view)
    view.setBounds(this.content_bounds())
  }

  attach_behind(view: WebContentsView): void {
    this.readers_behind.add(view)
    this.window.contentView.addChildView(view, 0)
    view.setBounds(this.content_bounds())
    this.place_readers()
  }

  detach(view: WebContentsView): void {
    this.readers_behind.delete(view)
    this.window.contentView.removeChildView(view)
  }

  // Pages being read sit under the active view and keep rendering there. With nothing on top of them (the gate, the
  // stop screen), they move past the window's edge, so a page being read never shows through.
  private place_readers(): void {
    const bounds = this.content_bounds()
    const covered = this.active_view() !== undefined
    const place = covered ? bounds : { ...bounds, x: bounds.x + bounds.width + SIDE_PANEL_WIDTH + 64 }
    for (const view of this.readers_behind) {
      if (view.getBounds().x !== place.x) view.setBounds(place)
    }
  }

  private content_bounds(): Electron.Rectangle {
    const [width, height] = this.window.getContentSize()
    const sidebar = Math.min(SIDE_PANEL_WIDTH, Math.max(268, Math.ceil(width * 0.34)))
    return { x: 0, y: TOP_BAR_HEIGHT, width: Math.max(width - sidebar, 1), height: Math.max(height - TOP_BAR_HEIGHT, 1) }
  }

  private layout(): void {
    const bounds = this.content_bounds()
    for (const child of this.window.contentView.children) child.setBounds(bounds)
    this.place_readers()
    this.setup.layout()
  }

  private active_tab(): Tab | undefined {
    return this.active.kind === "tab" ? this.tabs.get(this.active.tab_id) : undefined
  }

  // A tab in Mine shows its Mine lens; a Chrome page always does; otherwise the page itself. The gate and the stop
  // screen are drawn by the chrome UI, so nothing covers them.
  private active_view(): WebContentsView | undefined {
    if (this.setup?.state || this.gate || this.stop) return undefined
    if (this.active.kind === "view") return this.lenses.get(view_lens_key(this.active.view_id))?.view
    if (this.active.kind === "chrome") return this.lenses.get(chrome_mine_key(this.active.page_id))?.view
    const tab = this.active_tab()
    return tab?.mine ? (this.lenses.get(tab_mine_key(tab.tab_id))?.view ?? tab.view) : tab?.view
  }

  // Shows the active lens or tab on top; hidden source views stay attached underneath and keep rendering.
  private activate(target: ActiveTarget): void {
    this.activations += 1
    this.player.close()
    this.active = target
    const tab = this.active_tab()
    if (target.kind === "view") this.chat_view_id = target.view_id
    else if (target.kind === "chrome") this.chat_view_id = this.mine.view_for(chrome_mine_key(target.page_id)) ?? this.chat_view_id
    else if (tab?.mine) this.chat_view_id = this.mine.view_for(tab_mine_key(tab.tab_id)) ?? this.chat_view_id
    const shown = this.active_view()
    for (const view of [...this.lenses.all().map((context) => context.view), ...this.tabs.all().map((each) => each.view)]) {
      view.setVisible(view === shown)
    }
    if (shown) this.window.contentView.addChildView(shown)
    this.push_state()
  }

  // Loading a view can take a moment; if you opened something else meanwhile, that stays in front.
  async open_view(view_id: string): Promise<void> {
    if (this.lenses.get(view_lens_key(view_id))) {
      this.activate({ kind: "view", view_id })
      this.begin_visit(view_id)
      this.views.show(view_id).catch((error) => this.notify(`Could not update ${view_id}: ${error}`))
      return
    }
    const ticket = ++this.activations
    await this.activity.track(`Opening ${view_id}`, () => this.views.show(view_id))
    if (ticket !== this.activations) return
    this.activate({ kind: "view", view_id })
    this.begin_visit(view_id)
  }

  open_tab(url: string): void {
    this.activate({ kind: "tab", tab_id: this.tabs.open(url).tab_id })
  }

  // A tagged notice stands for one thing (an action's undo, an edition) and replaces its own earlier one; an untagged
  // one is not repeated. The oldest go first, but never an Undo: it is your only way to stop an action in time.
  // The sign in sheet: each site with what its last read came to. A site that needs you (a sign in wall, or one
  // openMoi's own session never saw) gets a notice with a button that opens it here; the notice goes once it reads.
  private async site_sheet(sites: SiteInfo[]): Promise<string> {
    const cookies = session.fromPartition(WEB_PARTITION).cookies
    const seen = await Promise.all(sites.map((site) => cookies.get({ url: site.start_url }).then((found) => found.length > 0, () => false)))
    const opened = new Set(sites.filter((_, index) => seen[index]).map((site) => site.source_id))
    const rows = site_rows(sites, this.views.site_reads, opened, Date.now())
    for (const row of rows.filter((found) => found.needs_you)) {
      // A site that already met its wall has a notice that opens the wall itself: that one stays.
      if (this.notices.some((notice) => notice.tag === source_tag(row.site.source_id))) continue
      this.notify(`Sign in to ${row.site.name} here inside openMoi: another browser does not count.`, undefined, { label: "Sign in here", command: { type: "open_tab", url: row.site.start_url } }, source_tag(row.site.source_id))
    }
    return sites_sheet(rows)
  }

  notify(text: string, url?: string, action?: Notice["action"], tag?: string): void {
    const kept = tag ? this.notices.filter((notice) => notice.tag !== tag) : this.notices
    if (!tag && kept.some((notice) => notice.text === text)) return
    const notices = [...kept, { notice_id: this.next_notice_id++, text, url, action, tag }]
    const spare = notices.filter((notice) => notice.action?.command.type !== "undo_action")
    const evicted = new Set(spare.slice(0, Math.max(0, notices.length - MAX_NOTICES)))
    this.notices = notices.filter((notice) => !evicted.has(notice))
    this.push_state()
  }

  private retract(tag: string): void {
    const kept = this.notices.filter((notice) => notice.tag !== tag)
    if (kept.length === this.notices.length) return
    this.notices = kept
    this.push_state()
  }

  // Originals open where your sessions are: your Chrome when connected, an openMoi tab otherwise.
  private open_original(url: string): void {
    const app = APP_ITEM.exec(url)
    if (app) {
      this.notify(`This is in ${APP_NAMES[app[1]]} on your Mac; openMoi only reads it there.`)
      return
    }
    if (!is_web_url(url)) {
      this.notify(`openMoi only opens web links, not ${url.slice(0, 40)}`)
      return
    }
    if (!this.relay.status.connected) {
      this.open_tab(url)
      return
    }
    this.relay.chrome.open(url, false).catch((error) => {
      this.notify(`Could not open it in Chrome: ${explain(error)}`)
      this.open_tab(url)
    })
  }

  private open_mine_original(key: string, url: string): void {
    if (key.startsWith("tab:")) this.open_in_tab(Number(key.slice(4)), url)
    else this.open_original(url)
  }

  private on_relay_changed(status: RelayInfo, previous: RelayInfo): void {
    if (status.connected || status.waiting_for_approval) this.retract(UNRECOGNIZED_TAG)
    else if (status.unrecognized && status.unrecognized !== previous.unrecognized) {
      this.notify(
        "Chrome's openMoi extension was paired with an earlier openMoi. In Chrome, open the openMoi extension's menu and press Pair again; then allow it here.",
        undefined,
        undefined,
        UNRECOGNIZED_TAG,
      )
    }
    if (status.connected && !previous.connected) {
      this.notices = this.notices.filter((notice) => notice.action?.command.type !== "relay_trust")
      this.chat.say(READS_IN_CHROME ? "Chrome is connected: openMoi now reads through your own Chrome sessions." : CHROME_HELPS, true)
      this.views.chrome_connected().catch((error) => this.notify(String(error)))
    } else if (!status.connected && previous.connected) {
      this.chat.say(READS_IN_CHROME ? "Chrome disconnected: openMoi falls back to its own session until it is back." : "Chrome disconnected: Mine this page and what you scroll there wait until it is back.")
    }
    this.push_state()
  }

  private ask_approval(extension_id: string): void {
    this.notify(`A Chrome extension wants to read pages for openMoi in your Chrome. Allow it only if this is the openMoi extension you installed (id ${extension_id}).`, undefined, {
      label: "Allow",
      command: { type: "relay_trust", extension_id },
    })
  }

  // You pressed Mine on a page in Chrome: read it there and show your version here.
  private async open_chrome_page(request: MineRequestEvent): Promise<void> {
    const page_id = this.next_chrome_page++
    const info = { page_id, title: request.title || site_domain(request.url), url: request.url }
    this.chat.say(`Making your version of ${site_domain(request.url)} from Chrome.`)
    const target = { key: chrome_mine_key(page_id), driver: this.relay.chrome, handle: request.handle, url: request.url }
    if (!(await this.mine.enable(target))) return
    this.chrome_pages.set(page_id, info)
    this.activate({ kind: "chrome", page_id })
    if (!this.headless) {
      this.window.show()
      this.window.focus()
    }
  }

  private close_chrome_page(page_id: number): Promise<void> {
    this.mine.disable(chrome_mine_key(page_id))
    this.chrome_pages.delete(page_id)
    if (this.active.kind === "chrome" && this.active.page_id === page_id) return this.open_view(this.view_infos[0]?.view_id ?? "feed")
    this.push_state()
    return Promise.resolve()
  }

  private set_mine_off(tab: Tab): void {
    if (!tab.mine) return
    tab.mine = false
    this.mine.disable(tab_mine_key(tab.tab_id))
  }

  // Making a Mine view can take minutes; a tab closed meanwhile drops it and one you left stays in the background.
  private async toggle_mine(tab: Tab): Promise<void> {
    if (tab.mine) {
      this.set_mine_off(tab)
      this.activate({ kind: "tab", tab_id: tab.tab_id })
      return
    }
    const ticket = this.activations
    const url = tab.view.webContents.getURL()
    const key = tab_mine_key(tab.tab_id)
    this.chat.say(`Making your version of ${site_domain(url)}.`)
    const enabled = await this.mine.enable({ key, driver: this.electron, handle: this.electron.adopt(tab.view.webContents), url })
    if (!this.tabs.get(tab.tab_id) || tab.view.webContents.getURL() !== url) {
      // Closed, or you went to another page meanwhile: a Mine view of the old page would not match it.
      this.mine.disable(key)
      if (this.tabs.get(tab.tab_id)) this.push_state()
      return
    }
    tab.mine = enabled
    if (ticket === this.activations) this.activate({ kind: "tab", tab_id: tab.tab_id })
    else this.push_state()
  }

  private open_in_tab(tab_id: number, url: string): void {
    const tab = this.tabs.get(tab_id)
    if (!tab) return
    this.set_mine_off(tab)
    this.tabs.navigate(tab, url)
    this.activate({ kind: "tab", tab_id })
  }

  // A page that changed underneath a Mine view no longer matches it.
  private on_navigated(tab: Tab): void {
    if (tab.mine) {
      this.set_mine_off(tab)
      if (this.active.kind === "tab" && this.active.tab_id === tab.tab_id) this.activate(this.active)
    }
    this.push_state()
  }

  private less_like_this(view_id: string, item: Item): void {
    const label = item.title || item.text?.slice(0, 80) || item.url
    this.chat.send(`Less like this: ${label}`, item.item_id, view_id).catch((error) => this.notify(String(error)))
  }

  // A view or a page of yours was drawn: a form's lens is handed what was written for it, if it asked for anything.
  private form_sheet(view_id: string): void {
    void this.forms.sheet(view_id).catch((error) => this.notify(`${this.views.title(view_id)} is drawn without the words written for its form: ${explain(error)}`))
  }

  // One item made into a form from its card: the same maker as /as, with only that item.
  private make_of(view_id: string, item: Item, words: string): void {
    void this.renditions.make(view_id, words, [item.item_id])
  }

  private async reload_lens(view_id: string, kind: LensKind): Promise<void> {
    if (kind === "feed") await this.views.reload_lens(view_id)
    else await this.mine.reload_lens(view_id)
  }

  // The address bar searches your own reality first: views by name, then what you were shown, before the web. Only
  // the latest words typed are shown; an address or a word too short shows nothing.
  private async search_reality(text: string): Promise<void> {
    const ticket = ++this.omnibox_ticket
    const query = text.trim()
    if (query.length < MIN_OMNIBOX || !is_search(query)) {
      this.omnibox = null
      this.push_state()
      return
    }
    const wanted = query.toLowerCase()
    const views: OmniHit[] = this.view_infos
      .filter((view) => view.title.toLowerCase().includes(wanted))
      .map((view) => ({ label: view.title, detail: "your view", target: { kind: "view", view_id: view.view_id } }))
    const found = await this.brain.search(query, OMNIBOX_HITS).catch(() => [])
    if (ticket !== this.omnibox_ticket) return
    const items: OmniHit[] = found.map((hit) => ({
      label: (hit.item.title || hit.item.text || hit.item.url).replace(/\s+/g, " ").slice(0, OMNIBOX_LABEL),
      detail: `${hit.item.source_id} · ${(hit.item.published_at ?? hit.item.fetched_at).slice(0, 10)}`,
      target: { kind: "link", url: hit.item.url },
    }))
    this.omnibox = { query, hits: [...views, ...items] }
    this.push_state()
  }

  // One notice per collection says it was saved to, offering a tab for it while no view reads it.
  private on_saved(info: CollectionInfo, saved: boolean): void {
    if (!saved) return
    this.retract(`collection:${info.name}`)
    const action = info.views.length ? undefined : { label: `Make a ${info.title} tab`, command: { type: "collection_view" as const, name: info.name } }
    this.notify(`Saved to ${info.title} (${info.count}).`, undefined, action, `collection:${info.name}`)
  }

  // Actions run where you can watch them: a tab on the item's page, in your session, in front.
  private async open_action_page(url: string): Promise<ActionPage> {
    const tab = this.tabs.open(url)
    this.activate({ kind: "tab", tab_id: tab.tab_id })
    await loaded(tab.view.webContents)
    return new TabPage(tab.view.webContents)
  }

  private async on_shopping(view_id: string, created: boolean): Promise<void> {
    if (created) await this.on_view_created(view_id)
    else await this.open_view(view_id)
    const context = this.lenses.get(view_lens_key(view_id))
    if (context) await this.views.refresh(context, true)
  }

  // The Keep setting: what openMoi takes on this Mac and how long it keeps what it read, with the slider on the stop
  // asked for or on the one in force.
  private async open_storage(pick?: KeepDays | null): Promise<void> {
    const report = await this.brain.storage()
    this.storage = { report, browser_bytes: await this.browser_bytes(), pick: pick === undefined ? report.keep_days : pick }
    this.push_state()
  }

  // What the built in browser's own cache takes; Chromium trims it by itself.
  private async browser_bytes(): Promise<number> {
    const sizes = await Promise.all([WEB_PARTITION, LENS_PARTITION, PLAYER_PARTITION].map((name) => session.fromPartition(name).getCacheSize()))
    return sizes.reduce((total, size) => total + size, 0)
  }

  // After you deleted everything: openMoi's own browser forgets its sign ins and pages, every tab and lens closes,
  // and the first view of the fresh start opens once the new brain answers.
  private async start_over(old_boot: string): Promise<void> {
    for (const tab of this.tabs.infos()) this.tabs.close(tab.tab_id)
    for (const context of this.lenses.all()) this.lenses.close(context.key)
    await this.readers.reset()
    for (const name of [WEB_PARTITION, LENS_PARTITION, PLAYER_PARTITION]) {
      await session.fromPartition(name).clearStorageData()
      await session.fromPartition(name).clearCache()
    }
    await wait_for(async () => {
      const { boot } = await this.brain.health()
      if (boot === old_boot) throw new Error("the brain that deleted everything is still ending")
    }, START_OVER_MS, 300)
    this.view_infos = await this.brain.views()
    this.views.name_views(this.view_infos)
    if (this.view_infos[0]) await this.open_view(this.view_infos[0].view_id)
  }

  private async on_view_created(view_id: string): Promise<void> {
    this.view_infos = await this.brain.views()
    this.views.name_views(this.view_infos)
    // The views folder may be new with this view: it is followed from now.
    this.view_files.start()
    await this.open_view(view_id)
  }

  // Whether this Mac can be asked for its owner: through openMoi's helper (Touch ID or the Mac's password in the
  // system's own dialog), else by Touch ID alone.
  private async can_ask_owner(): Promise<boolean> {
    if ((await this.brain.owner_can()).can) return true
    return !this.headless && systemPreferences.canPromptTouchID()
  }

  // Yes only when macOS says this Mac's owner is here. openMoi never sees a password.
  private async ask_owner(reason: string): Promise<boolean> {
    if ((await this.brain.owner_can()).can) return (await this.brain.owner_ask(reason)).owner
    if (this.headless || !systemPreferences.canPromptTouchID()) return false
    return systemPreferences.promptTouchID(reason).then(() => true, () => false)
  }

  // /lock holds openMoi to a view; /unlock asks the Mac's owner to open it. The answer says what came of it.
  private async set_lock(view_id: string, on: boolean): Promise<string> {
    if (!on) return this.unlock()
    if (this.lock) return locked_words(this.views.title(this.lock.view_id))
    // Never a lock that cannot be opened.
    if (!(await this.can_ask_owner())) return NO_OWNER_CHECK
    this.lock = await this.brain.lock_to(view_id)
    for (const tab of this.tabs.infos()) this.tabs.close(tab.tab_id)
    this.gate = null
    this.storage = null
    this.file = null
    this.omnibox = null
    // The visit starts again under the day's time.
    if (this.visit) clearTimeout(this.visit.timer)
    this.visit = null
    await this.open_view(view_id)
    return `${locked_words(this.views.title(view_id))} /unlock opens it: macOS asks for Touch ID or the Mac's password.`
  }

  private async unlock(): Promise<string> {
    const lock = this.lock
    if (!lock) return "openMoi is not locked."
    const title = this.views.title(lock.view_id)
    const owner = await this.activity.track("Asking this Mac for its owner", () => this.ask_owner(unlock_reason(title)))
    if (!owner) return `${title} stays locked: this Mac's owner did not say yes.`
    await this.brain.lock_open()
    this.lock = null
    this.stop_lock_clock()
    this.retract("lock")
    // A stop screen the lock was holding gives way; the view is yours again.
    if (this.stop?.view_id === lock.view_id) this.stop = null
    this.activate(this.active)
    return `${title} is unlocked.`
  }

  // Each minute of a locked visit is written down, so quitting and opening again gives no more time.
  private run_lock_clock(used_before: number): void {
    this.stop_lock_clock()
    const started_at = Date.now()
    this.lock_clock = setInterval(() => {
      if (!this.lock || this.visit?.view_id !== this.lock.view_id) {
        this.stop_lock_clock()
        return
      }
      this.note_lock_used(used_before + Math.floor((Date.now() - started_at) / MINUTE_MS))
    }, MINUTE_MS)
  }

  private stop_lock_clock(): void {
    if (this.lock_clock) clearInterval(this.lock_clock)
    this.lock_clock = null
  }

  private note_lock_used(minutes: number): void {
    if (!this.lock) return
    this.lock = { ...this.lock, day: day_of(new Date()), used_minutes: minutes }
    this.brain.lock_used(this.lock.day, minutes).catch(ignore)
  }

  // A library file you took whose writer changed it since is said once, with a button that shows the change as
  // something to confirm: nothing of yours changes by itself.
  private async library_changes(): Promise<void> {
    for (const row of await this.brain.library()) {
      const changed = row.view_id ? changed_words(row) : ""
      if (changed) {
        this.notify(`${row.title} changed in the library since you took it: ${changed}.`, undefined, { label: "See what changed", command: { type: "chat_send", text: `/library update ${row.name}` } }, `library:${row.name}`)
      }
    }
  }

  // Opens a view's own file in the app; the answer is the view's title.
  private async open_file(view_id: string): Promise<string> {
    this.file = await this.brain.view_file(view_id)
    this.file_texts.set(view_id, this.file.text)
    this.push_state()
    return this.file.title
  }

  // Saves the file as typed in the app, then shows the view by it: the same as a save from any editor.
  private async save_file(view_id: string, text: string): Promise<void> {
    const saved = await this.brain.save_view_file(view_id, tidy(text))
    this.file_texts.set(view_id, saved.text)
    if (this.file?.view_id === view_id) this.file = saved
    await this.follow_file(view_id)
  }

  // A view's file was saved on disk, by any editor: if its text is new the view follows it at once.
  private async file_saved(view_id: string): Promise<void> {
    const saved = await this.brain.view_file(view_id).catch(() => null)
    if (saved && this.file_texts.get(view_id) === saved.text) return
    if (saved) this.file_texts.set(view_id, saved.text)
    else this.file_texts.delete(view_id)
    if (this.file?.view_id === view_id) this.file = saved
    await this.follow_file(view_id)
  }

  // The names of the views are read again (a title may have changed, a view may be new or gone) and an open view
  // is drawn by its file as it is now: cards a new rule takes are struck through before they go.
  private async follow_file(view_id: string): Promise<void> {
    const known = new Set(this.view_infos.map((view) => view.view_id))
    this.view_infos = await this.brain.views()
    this.views.name_views(this.view_infos)
    // A view that is new is followed from now.
    this.view_files.start()
    if (known.has(view_id) && this.view_infos.some((view) => view.view_id === view_id)) await Promise.all([this.views.after_edit(view_id), this.mine.after_edit(view_id)])
    this.push_state()
  }

  // An applied edit can create or rename views, change rules, change the layout or roll the lens back.
  private async on_applied(proposal: Proposal): Promise<void> {
    const known = new Set(this.view_infos.map((view) => view.view_id))
    this.view_infos = await this.brain.views()
    this.views.name_views(this.view_infos)
    if (!known.has(proposal.view_id) && this.view_infos.some((view) => view.view_id === proposal.view_id)) {
      await this.open_view(proposal.view_id)
      return
    }
    if (proposal.stock_layout) {
      await this.views.reload_lens(proposal.view_id)
    } else if (proposal.lens_action === "rollback") {
      await Promise.all([this.views.reload_lens(proposal.view_id), this.mine.reload_lens(proposal.view_id)])
    } else {
      await Promise.all([this.views.after_edit(proposal.view_id), this.mine.after_edit(proposal.view_id)])
    }
    this.push_state()
  }

  // Only the foreground view checks feeds automatically. This never opens or scrolls a browser tab.
  private async refresh_active_feeds(): Promise<void> {
    if (!this.window.isFocused() || this.active.kind !== "view" || this.setup.state || this.gate || this.stop) return
    const context = this.lenses.get(view_lens_key(this.active.view_id))
    if (context) await this.views.refresh_feeds(context)
  }

  private on_lens_ready(context: LensContext): void {
    if (this.views.owns(context)) this.views.on_ready(context)
    else if (this.mine.owns(context)) this.mine.on_ready(context)
  }

  private on_lens_event(context: LensContext, message: LensToHost): void {
    const handled = this.views.owns(context) ? this.views.on_event(context, message) : this.mine.on_event(context, message)
    handled.catch((error) => this.notify(String(error)))
  }

  private async run(command: ShellCommand): Promise<void> {
    if (this.setup.state) return
    // Locked: only what reads and watches the view passes; the rest needs this Mac's owner.
    if (this.lock && !allowed_when_locked(command, this.lock)) {
      this.notify(refused_words(this.views.title(this.lock.view_id)), undefined, undefined, "lock")
      return
    }
    switch (command.type) {
      case "setup":
        await this.setup.start(false)
        this.activate(this.active)
        return
      case "open_view":
      case "choose_view":
        this.gate = null
        this.stop = null
        await this.open_view(command.view_id)
        return
      case "extend_visit": {
        const stop = this.stop
        if (!stop) return
        this.stop = null
        this.begin_visit(stop.view_id, EXTRA_MINUTES, "extended")
        this.activate({ kind: "view", view_id: stop.view_id })
        return
      }
      case "import_view":
        await this.chat.import_file(command.name.slice(0, 200), command.text)
        return
      case "import_history":
        await this.chat.import_history(command.name.slice(0, 200), command.text)
        return
      case "open_early":
        await this.brain.open_early(command.view_id)
        this.retract(`edition:${command.view_id}`)
        await this.views.after_edit(command.view_id)
        return
      case "end_visit":
        this.stop = null
        this.gate = this.choices()
        this.activate(this.active)
        return
      case "open_tab":
        this.open_tab(command.url)
        return
      case "open_link":
        this.open_original(command.url)
        return
      case "play_rendition":
        this.renditions.play(command.rendition_id)
        return
      case "install_tool":
        await this.renditions.install(command.tool, command.view_id, command.words)
        return
      case "reveal_rendition":
        if (this.player.playing?.file) desktop.showItemInFolder(this.player.playing.file)
        return
      case "close_player":
        this.player.close()
        return
      case "open_storage":
        await this.open_storage()
        return
      case "close_storage":
        this.storage = null
        this.push_state()
        return
      case "unlock":
        this.chat.say(await this.unlock())
        return
      case "open_file":
        await this.open_file(this.chat_view_id)
        return
      case "close_file":
        this.file = null
        this.push_state()
        return
      case "save_file":
        await this.save_file(command.view_id, command.text)
        return
      case "reveal_file":
        if (this.file) desktop.showItemInFolder(this.file.path)
        return
      case "keep_for": {
        // Days delete at once, which on a store of years takes a while: the status line says so meanwhile.
        const kept = await (command.days === null ? this.brain.keep(null) : this.activity.track(`Deleting what is older than ${command.days} days`, () => this.brain.keep(command.days)))
        this.chat.say(keep_done(kept))
        this.storage = { report: kept.report, browser_bytes: await this.browser_bytes(), pick: kept.report.keep_days }
        this.push_state()
        return
      }
      case "omnibox":
        await this.search_reality(command.text)
        return
      case "confirm_action":
        await this.actions.confirm(command.request_id)
        return
      case "decline_action":
        await this.actions.decline(command.request_id)
        return
      case "undo_action":
        await this.actions.undo(command.request_id)
        return
      case "approve_plan":
        this.chat.update_plan(await this.brain.agent_step(command.plan_id, "approve", command.cloud === true))
        this.agents.follow(command.plan_id)
        return
      case "decline_plan":
        this.chat.update_plan(await this.brain.agent_step(command.plan_id, "decline"))
        return
      case "stop_plan": {
        // Stop also takes what the agent left on your confirm sheet off it; the brain has declined those.
        const run = await this.brain.agent_step(command.plan_id, "stop")
        this.chat.update_plan(run)
        this.actions.withdraw(run.action_ids)
        return
      }
      case "answer_plan":
        this.chat.update_plan(await this.brain.answer_agent(command.plan_id, command.answer))
        return
      case "collection_view": {
        const view = await this.brain.collection_view(command.name)
        this.retract(`collection:${command.name}`)
        await this.on_view_created(view.view_id)
        return
      }
      case "select_tab":
        if (this.tabs.get(command.tab_id)) this.activate({ kind: "tab", tab_id: command.tab_id })
        return
      case "close_tab": {
        const tab = this.tabs.get(command.tab_id)
        if (tab) this.set_mine_off(tab)
        this.tabs.close(command.tab_id)
        if (this.active.kind === "tab" && this.active.tab_id === command.tab_id) await this.open_view(this.view_infos[0]?.view_id ?? "feed")
        else this.push_state()
        return
      }
      case "navigate": {
        this.omnibox = null
        this.omnibox_ticket += 1
        const tab = this.active_tab()
        if (tab) this.open_in_tab(tab.tab_id, command.url)
        else this.open_tab(command.url)
        return
      }
      case "refresh": {
        const context = this.active.kind === "view" ? this.lenses.get(view_lens_key(this.active.view_id)) : undefined
        if (context) await this.views.refresh(context, true)
        else this.active_tab()?.view.webContents.reload()
        return
      }
      case "toggle_mine": {
        const tab = this.active_tab()
        if (tab) await this.toggle_mine(tab)
        return
      }
      case "select_chrome_page":
        if (this.chrome_pages.has(command.page_id)) this.activate({ kind: "chrome", page_id: command.page_id })
        return
      case "close_chrome_page":
        await this.close_chrome_page(command.page_id)
        return
      case "relay_trust":
        // Only the extension asking right now and only once: a second click must not change its secret.
        if (this.relay.status.waiting_for_approval !== command.extension_id) return
        this.notices = this.notices.filter((notice) => notice.action?.command.type !== "relay_trust")
        this.push_state()
        await this.relay.trust(command.extension_id)
        return
      case "open_notice": {
        const notice = this.notices.find((candidate) => candidate.notice_id === command.notice_id)
        if (notice?.url) this.open_original(notice.url)
        return
      }
      case "dismiss_notice":
        this.notices = this.notices.filter((notice) => notice.notice_id !== command.notice_id)
        this.push_state()
        return
      case "chat_send":
        await this.chat.send(command.text)
        return
      case "proposal_apply":
        await this.chat.apply(command.proposal_id)
        return
      case "proposal_discard":
        await this.chat.discard(command.proposal_id)
        return
    }
  }

  state(): ShellState {
    const tab = this.active_tab()
    return {
      setup: this.setup?.state,
      draft_command: this.draft_command,
      views: this.view_infos,
      tabs: this.tabs.infos(),
      active: this.active,
      address: tab ? tab.view.webContents.getURL() : "",
      // What asks something of you is shown first: the list scrolls, so a button further down could go unseen.
      notices: [...this.notices.filter((notice) => notice.action), ...this.notices.filter((notice) => !notice.action)],
      chat: this.chat.list(),
      chat_view: this.view_infos.find((view) => view.view_id === this.chat_view_id)?.title ?? view_label(this.chat_view_id),
      thinking: this.chat.thinking,
      activities: this.activity.list(),
      chrome_pages: [...this.chrome_pages.values()],
      relay: this.relay.status,
      gate: this.gate,
      stop: this.stop,
      player: this.player.playing,
      omnibox: this.omnibox,
      storage: this.storage,
      file: this.file,
      lock: this.lock ? { view_id: this.lock.view_id, title: this.views.title(this.lock.view_id) } : null,
      confirm: this.actions.pending,
    }
  }

  push_state(): void {
    if (this.window.isDestroyed()) return
    this.place_readers()
    this.window.webContents.send("moi:state", this.state())
  }
}
