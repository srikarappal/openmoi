// The app's view of the Chrome relay: connection state, approval requests, Mine requests and which driver reads pages.
import { sleep } from "../shared/timing"
import type { MineRequestEvent, RelayInfo } from "../shared/types"
import type { BrainClient } from "./brain"
import { RelayDriver, type PageDriver } from "./drivers"

const RETRY_MS = 2_000
// The extension retries every 3 s while Chrome keeps it awake and wakes on a 30 s alarm otherwise.
const CHROME_WAIT_MS = 35_000

export interface RelayLinkHooks {
  changed(status: RelayInfo, previous: RelayInfo): void
  approval_needed(extension_id: string): void
  mine(request: MineRequestEvent): void
}

export class RelayLink {
  status: RelayInfo = { connected: false, waiting_for_approval: null, paired: false }
  readonly chrome: RelayDriver
  private polling = false
  private polled = false
  private asked: string | null = null
  private revision = 0
  private watching = false
  private readonly readers = new Set<() => void>()

  constructor(
    private readonly brain: BrainClient,
    private readonly fallback: PageDriver,
    private readonly hooks: RelayLinkHooks,
    // Reads go through openMoi's own session, where pages are drawn and so keep loading as they scroll; a tab of
    // your Chrome that nobody looks at is not drawn, and its feed stays at the first screen.
    private readonly read_own = false,
  ) {
    this.chrome = new RelayDriver(brain)
  }

  start(): void {
    if (this.watching) return
    this.watching = true
    void this.watch()
  }

  stop(): void {
    this.watching = false
    for (const ready of this.readers) ready()
  }

  private async watch(): Promise<void> {
    while (this.watching) {
      try {
        await this.poll()
        while (this.watching && await this.brain.wait_for_change(this.revision, 30_000, "relay") === this.revision) {
          // Renew the wait without fetching the same status again.
        }
      } catch {
        if (this.watching) await sleep(RETRY_MS)
      }
    }
  }

  // Your Chrome whenever it is connected; openMoi's own session only as the fallback.
  driver(): PageDriver {
    return this.status.connected ? this.chrome : this.fallback
  }

  // For reading: a Chrome you paired before gets time to reconnect, since openMoi's own session is not signed in anywhere.
  // One that is there but needs Pair again will not connect by waiting, so reads go on without it.
  async reading_driver(wait_ms = CHROME_WAIT_MS): Promise<PageDriver> {
    if (this.read_own) return this.fallback
    if (!this.status.connected && !this.status.unrecognized && (!this.polled || this.status.paired)) {
      await new Promise<void>((resolve) => {
        const ready = () => {
          clearTimeout(timer)
          this.readers.delete(ready)
          resolve()
        }
        const timer = setTimeout(ready, wait_ms)
        this.readers.add(ready)
      })
    }
    return this.driver()
  }

  async trust(extension_id: string): Promise<void> {
    await this.brain.relay_trust(extension_id)
    await this.poll()
  }

  async poll(): Promise<void> {
    if (this.polling) return
    this.polling = true
    try {
      const { revision, status, events } = await this.brain.relay_poll()
      this.revision = revision
      const previous = this.status
      this.status = { connected: status.connected, waiting_for_approval: status.waiting_for_approval, paired: status.paired, unrecognized: status.unrecognized ?? null }
      this.polled = true
      if (status.connected || status.unrecognized || !status.paired) for (const ready of this.readers) ready()
      const moved = ["connected", "waiting_for_approval", "unrecognized"] as const
      if (moved.some((key) => (previous[key] ?? null) !== (this.status[key] ?? null))) {
        this.hooks.changed(this.status, previous)
      }
      // Asked once per request: when it clears (allowed, or the extension left), the next one asks again.
      const waiting = this.status.waiting_for_approval
      if (!waiting) this.asked = null
      if (waiting && waiting !== this.asked) {
        this.asked = waiting
        this.hooks.approval_needed(waiting)
      }
      for (const request of events) this.hooks.mine(request)
    } finally {
      this.polling = false
    }
  }
}
