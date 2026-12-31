import { describe, expect, it } from "vitest"
import { parse_chat } from "../../src/shared/commands"
import { ago, site_rows, sites_sheet, type SiteRead } from "../../src/shared/sites"

const NOW = Date.UTC(2026, 11, 31, 12, 0)
const SITES = [
  { source_id: "page:instagram.com", name: "instagram.com", start_url: "https://www.instagram.com/" },
  { source_id: "page:linkedin.com/feed", name: "linkedin.com/feed", start_url: "https://www.linkedin.com/feed/" },
  { source_id: "page:tiktok.com/following", name: "tiktok.com/following", start_url: "https://www.tiktok.com/following" },
  { source_id: "x", name: "X", start_url: "https://x.com/home" },
  { source_id: "page:youtube.com", name: "youtube.com", start_url: "https://www.youtube.com/" },
  { source_id: "page:facebook.com", name: "facebook.com", start_url: "https://www.facebook.com/" },
]

describe("the sign in sheet", () => {
  it("says for every site what its last read came to, and which need you", () => {
    const reads = new Map<string, SiteRead>([
      ["page:instagram.com", { state: "read", at: NOW - 5 * 60_000 }],
      ["page:linkedin.com/feed", { state: "sign_in", at: NOW - 60_000 }],
      ["x", { state: "limit", at: NOW }],
      ["page:youtube.com", { state: "failed", at: NOW }],
    ])
    // openMoi's own session has been to TikTok before; it never saw Facebook.
    const rows = site_rows(SITES, reads, new Set(["page:tiktok.com/following", "page:instagram.com"]), NOW)
    expect(rows.map((row) => row.line)).toEqual([
      "instagram.com: read 5 minutes ago",
      "linkedin.com/feed: needs you to sign in",
      "tiktok.com/following: not read yet since openMoi opened",
      "X: today's reading limit reached",
      "youtube.com: could not be read",
      "facebook.com: never opened here, sign in once",
    ])
    expect(rows.filter((row) => row.needs_you).map((row) => row.site.name)).toEqual(["linkedin.com/feed", "facebook.com"])
    const sheet = sites_sheet(rows).split("\n")
    expect(sheet[0]).toBe("The sites openMoi reads as you:")
    expect(sheet.at(-1)).toBe("2 need you: sign in here in openMoi, another browser does not count.")
    // A site that read once needs nothing, whatever its cookies say.
    expect(site_rows(SITES.slice(0, 1), reads, new Set(), NOW)[0].needs_you).toBe(false)
    expect(sites_sheet(site_rows(SITES.slice(0, 1), reads, new Set(), NOW)).split("\n").at(-1)).toBe("None needs you.")
    expect(sites_sheet(site_rows(SITES.slice(5), reads, new Set(), NOW)).split("\n").at(-1)).toBe("1 needs you: sign in here in openMoi, another browser does not count.")
  })

  it("says how to name a site when no view reads one", () => {
    expect(sites_sheet([])).toContain('"* Instagram"')
  })

  it("words how long ago as a person would", () => {
    expect([0, 59_000, 60_000, 45 * 60_000, 60 * 60_000, 5 * 3_600_000, 30 * 3_600_000, 72 * 3_600_000].map(ago)).toEqual(["just now", "just now", "1 minute ago", "45 minutes ago", "1 hour ago", "5 hours ago", "1 day ago", "3 days ago"])
  })

  it("is asked for with /sites alone", () => {
    expect(parse_chat("/sites")).toEqual({ kind: "sites" })
    expect(parse_chat("/sites now")).toMatchObject({ kind: "error" })
  })
})
