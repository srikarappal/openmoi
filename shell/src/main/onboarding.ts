import { WebContentsView, type BrowserWindow } from "electron"
import { is_web_url, normalize_address } from "../shared/address"
import type { SetupPreview, SetupReply, SetupRequest, SetupState } from "../shared/onboarding"
import type { ModelInfo, RawRecord, StructuredPage, ViewInfo } from "../shared/types"
import type { BrainClient } from "./brain"
import type { ElectronDriver } from "./drivers"
import { find_listing_spec } from "./listing_spec"
import { encrypt_key, store_key } from "./model_keys"
import { web_preferences } from "./sessions"

function secure_url(address: string): boolean {
  if (!is_web_url(address)) return false
  const url = new URL(address)
  return url.protocol === "https:" || ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
}

function source_url(input: string): string {
  const address = normalize_address(input)
  if (!secure_url(address) || address.startsWith("https://duckduckgo.com/?q=")) throw new Error("Enter an HTTPS website address.")
  const url = new URL(address)
  if (url.username || url.password || [...url.searchParams.keys()].some((key) => /^(code|access_token|token|session|password|key|auth|state|signature)$/i.test(key))) {
    throw new Error("Choose the content page after signing in. Avoid private access links.")
  }
  url.hash = ""
  return url.href
}

export class Onboarding {
  private browser?: WebContentsView
  private handle?: string
  private saved?: ViewInfo
  private original?: string
  private busy = false
  state?: SetupState

  constructor(
    private readonly window: BrowserWindow,
    private readonly brain: BrainClient,
    private readonly driver: ElectronDriver,
    private readonly preload: string,
    private readonly changed: () => void,
    private readonly finish: (first: boolean, view?: ViewInfo, expand?: "sources" | "watch") => Promise<void>,
  ) {}

  async start(first: boolean): Promise<void> {
    this.state = { first, model: await this.brain.model_info() }
    this.saved = undefined
    this.original = undefined
    this.changed()
  }

  layout(): void {
    const [width, height] = this.window.getContentSize()
    this.browser?.setBounds({ x: 0, y: 84, width, height: Math.max(1, height - 84) })
  }

  private async close_page(): Promise<void> {
    if (this.handle) await this.driver.close(this.handle)
    this.handle = undefined
    if (!this.browser) return
    this.window.contentView.removeChildView(this.browser)
    this.browser.webContents.close()
    this.browser = undefined
    if (this.state) this.state.host = undefined
    this.changed()
  }

  private async browse(url: string): Promise<void> {
    await this.close_page()
    const page = new WebContentsView({ webPreferences: web_preferences(this.preload, false) })
    this.browser = page
    this.handle = this.driver.adopt(page.webContents)
    page.webContents.setWindowOpenHandler(() => ({ action: "deny" }))
    page.webContents.on("will-navigate", (event, target) => {
      if (!secure_url(target)) event.preventDefault()
    })
    page.webContents.on("will-redirect", (event, target) => {
      if (!secure_url(target)) event.preventDefault()
    })
    page.webContents.on("did-start-navigation", (_event, _url, same_document, main_frame) => {
      if (!same_document && main_frame && this.state && this.browser === page) {
        this.state.ready = false
        this.changed()
      }
    })
    page.webContents.on("did-fail-load", (_event, code, _message, _url, main_frame) => {
      if (main_frame && code !== -3 && this.state && this.browser === page) {
        this.state.host = "Could not load this page"
        this.state.ready = false
        this.changed()
      }
    })
    page.webContents.on("dom-ready", () => {
      if (this.state && this.browser === page) {
        this.state.ready = this.state.host !== "Could not load this page" && secure_url(page.webContents.getURL())
        this.changed()
      }
    })
    page.webContents.on("did-navigate", (_event, target) => {
      if (this.state && this.browser === page) {
        this.state.host = new URL(target).origin
        this.changed()
      }
    })
    this.window.contentView.addChildView(page)
    this.layout()
    if (this.state) {
      this.state.host = new URL(url).origin
      this.state.ready = false
    }
    this.changed()
    page.webContents.loadURL(url).catch(error => {
      if (error.code === "ERR_ABORTED") return
      if (this.browser === page && this.state && !this.state.ready) {
        this.state.host = "Could not load this page"
        this.changed()
      }
    })
  }

  private async read(): Promise<SetupReply> {
    const handle = this.handle
    if (!handle || !this.browser) throw new Error("Choose a website first.")
    if (!this.state?.ready) throw new Error("Wait for the page to load.")
    const url = source_url(await this.driver.url(handle))
    if (await this.driver.run<boolean>(handle, "challenge")) throw new Error("Finish signing in and open the page you want to read.")
    await this.brain.request("POST", "/setup/mode", { kind: "page", url })
    const article = await this.driver.run<RawRecord | null>(handle, "readability")
    let records: RawRecord[] = []
    if (article) records = [article]
    else {
      const structured = await this.driver.run<StructuredPage>(handle, "structured")
      if (structured.page_type === "product" && structured.records.length) records = structured.records
      else {
        const result = await find_listing_spec(this.brain, this.driver, handle, url, await this.brain.find_extractor(url), null, structured.records)
        if ("problem" in result) throw new Error("Could not read a list here. Try a results page or an RSS feed.")
        records = result.records
      }
    }
    if (source_url(await this.driver.url(handle)) !== url) throw new Error("The page changed. Try again once it has loaded.")
    const preview = await this.brain.request<SetupPreview>("POST", "/setup/source", { kind: "page", url, records: records.slice(0, 100) })
    this.original = url
    await this.close_page()
    return { preview, host: new URL(url).hostname }
  }

  async run(request: SetupRequest): Promise<SetupReply> {
    if (!this.state || this.busy) return { error: "Setup is unavailable. Try again." }
    this.busy = true
    try {
      switch (request.type) {
        case "model": {
          const encrypted = request.key ? encrypt_key(request.key) : null
          const model = await this.brain.request<ModelInfo>("POST", "/setup/model", request, 35_000)
          if (encrypted) store_key(request.provider, encrypted)
          this.state.model = model
          return { model }
        }
        case "browse":
          await this.browse(source_url(request.url))
          return {}
        case "original":
          if (!this.original) throw new Error("Read a page first.")
          await this.browse(this.original)
          return {}
        case "back":
          await this.close_page()
          return {}
        case "read":
          return await this.read()
        case "rss": {
          const url = source_url(request.url)
          const preview = await this.brain.request<SetupPreview>("POST", "/setup/source", { kind: "rss", url })
          this.original = url
          return { preview, host: new URL(url).hostname }
        }
        case "filter":
          return { preview: await this.brain.request("POST", "/setup/filter", request) }
        case "save":
          this.saved = await this.brain.request<ViewInfo>("POST", "/setup/save", request)
          return { saved: this.saved }
        case "finish": {
          await this.close_page()
          await this.brain.request("POST", "/setup/close")
          const first = this.state.first
          this.state = undefined
          await this.finish(first, this.saved, request.expand)
          return {}
        }
      }
    } catch (error) {
      return { error: error instanceof Error ? error.message : "Could not complete that step." }
    } finally {
      this.busy = false
    }
  }
}
