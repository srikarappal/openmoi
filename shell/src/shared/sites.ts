// The sign in sheet: every site openMoi reads as you, with what its last read came to and whether it needs you.
import type { SiteInfo } from "./types"

// What the last read of a site came to, and when.
export interface SiteRead {
  state: "read" | "sign_in" | "limit" | "failed"
  at: number
}

export interface SiteRow {
  site: SiteInfo
  line: string
  // You have to open it here once: it met a sign in wall, or openMoi's own session never saw it.
  needs_you: boolean
}

// How long ago, in the words a person would use.
export function ago(ms: number): string {
  const minutes = Math.floor(ms / 60_000)
  if (minutes < 1) return "just now"
  if (minutes < 60) return `${minutes} ${minutes === 1 ? "minute" : "minutes"} ago`
  const hours = Math.floor(minutes / 60)
  return hours < 24 ? `${hours} ${hours === 1 ? "hour" : "hours"} ago` : `${Math.floor(hours / 24)} ${hours < 48 ? "day" : "days"} ago`
}

function state_words(read: SiteRead | undefined, opened: boolean, now: number): string {
  if (read?.state === "read") return `read ${ago(now - read.at)}`
  if (read?.state === "sign_in") return "needs you to sign in"
  if (read?.state === "limit") return "today's reading limit reached"
  if (read?.state === "failed") return "could not be read"
  return opened ? "not read yet since openMoi opened" : "never opened here, sign in once"
}

// One row a site, by name; `opened` holds the sites openMoi's own session has been to before.
export function site_rows(sites: SiteInfo[], reads: ReadonlyMap<string, SiteRead>, opened: ReadonlySet<string>, now: number): SiteRow[] {
  return sites.map((site) => {
    const read = reads.get(site.source_id)
    const was_opened = opened.has(site.source_id)
    return { site, line: `${site.name}: ${state_words(read, was_opened, now)}`, needs_you: read ? read.state === "sign_in" : !was_opened }
  })
}

export function sites_sheet(rows: SiteRow[]): string {
  if (!rows.length) return 'No view reads a site as you yet. Name one under a view\'s Sources: "* Instagram", "* LinkedIn", "* TikTok", "* YouTube home", "* Facebook" or "* Page: <address>".'
  const waiting = rows.filter((row) => row.needs_you).length
  const tail = waiting ? `${waiting} ${waiting === 1 ? "needs" : "need"} you: sign in here in openMoi, another browser does not count.` : "None needs you."
  return ["The sites openMoi reads as you:", ...rows.map((row) => row.line), tail].join("\n")
}
