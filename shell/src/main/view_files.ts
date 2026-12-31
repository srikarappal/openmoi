// Follows the views folder: a view's file saved from any editor is taken up as it is saved, with no Refresh. The
// system tells openMoi of each change (nothing is polled). Each view's file is followed by itself, which the system
// reports everywhere; the folder is followed too, for a view that is new.
import { existsSync, readdirSync, watch, type FSWatcher } from "node:fs"
import path from "node:path"

// Long enough for an editor's two or three steps to be one save, short enough to feel like at once.
const SETTLE_MS = 120
const VIEW_FILE = /^([\w.-]+)\.md$/

// The view a file in the views folder belongs to; none for an editor's hidden or temporary file.
export function view_of(name: string): string | null {
  if (name.startsWith(".") || name.endsWith("~")) return null
  return VIEW_FILE.exec(name)?.[1] ?? null
}

function closed(watcher: FSWatcher | undefined | null): void {
  try {
    watcher?.close()
  } catch {
    return
  }
}

export class ViewFileWatcher {
  private folder_watcher: FSWatcher | null = null
  private readonly files = new Map<string, FSWatcher>()
  private readonly timers = new Map<string, NodeJS.Timeout>()

  constructor(
    private readonly folder: string,
    private readonly on_saved: (view_id: string) => void,
    private readonly settle_ms = SETTLE_MS,
  ) {}

  // Follows the folder and every view's file in it that is not followed yet; called again when views were added.
  start(): void {
    if (!existsSync(this.folder)) return
    if (!this.folder_watcher) {
      try {
        this.folder_watcher = watch(this.folder, (_event, name) => this.noticed(view_of(name ? String(name) : "")))
        this.folder_watcher.on("error", () => {
          closed(this.folder_watcher)
          this.folder_watcher = null
        })
      } catch {
        this.folder_watcher = null
      }
    }
    for (const name of readdirSync(this.folder)) {
      const view_id = view_of(name)
      if (view_id) this.follow(view_id)
    }
  }

  // Follows one view's file as it is now. An editor that saves by writing a new file over the old one leaves the
  // old file behind, so the file is followed afresh after every change.
  private follow(view_id: string): void {
    closed(this.files.get(view_id))
    this.files.delete(view_id)
    const file = path.join(this.folder, `${view_id}.md`)
    if (!existsSync(file)) return
    try {
      const watcher = watch(file, () => this.noticed(view_id))
      watcher.on("error", () => closed(watcher))
      this.files.set(view_id, watcher)
    } catch {
      return
    }
  }

  // An editor writes a file in several steps (a temporary file, then a rename): one call a view once it is quiet.
  private noticed(view_id: string | null): void {
    if (!view_id) return
    clearTimeout(this.timers.get(view_id))
    this.timers.set(
      view_id,
      setTimeout(() => {
        this.timers.delete(view_id)
        this.follow(view_id)
        this.on_saved(view_id)
      }, this.settle_ms),
    )
  }

  stop(): void {
    closed(this.folder_watcher)
    this.folder_watcher = null
    for (const watcher of this.files.values()) closed(watcher)
    this.files.clear()
    for (const timer of this.timers.values()) clearTimeout(timer)
    this.timers.clear()
  }
}
