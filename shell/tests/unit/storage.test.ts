import { describe, expect, it } from "vitest"
import { KEEP_STOPS, count_words, keep_action, keep_done, keep_effects, keep_label, keep_now, keep_size, keep_summary, parse_keep, size_words } from "../../src/shared/storage"
import { REPORT } from "./storage_report"

const [forever, ninety, sixty, thirty, seven] = REPORT.choices

describe("the Keep setting in words", () => {
  it("says sizes in megabytes until there is a gigabyte", () => {
    expect([0, 499_999, 500_000, 3_100_000, 9_960_000, 23_175_000, 999_400_000].map(size_words)).toEqual(["under 1 MB", "under 1 MB", "0.5 MB", "3.1 MB", "10 MB", "23 MB", "999 MB"])
    expect([999_600_000, 1_000_000_000, 4_380_000_000, 99_960_000_000, 250_000_000_000].map(size_words)).toEqual(["1.0 GB", "1.0 GB", "4.4 GB", "100 GB", "250 GB"])
    expect([count_words(1, "item"), count_words(0, "item"), count_words(12_345, "item")]).toEqual(["1 item", "0 items", "12,345 items"])
  })

  it("has five stops, from forever down to a week", () => {
    expect(KEEP_STOPS.map(keep_label)).toEqual(["Forever", "90 days", "60 days", "30 days", "7 days"])
    expect(REPORT.choices.map((choice) => choice.days)).toEqual(KEEP_STOPS)
  })

  it("reads the stop you typed and only one of the five", () => {
    expect(["forever", "Never", "90", "60", "30", "7"].map(parse_keep)).toEqual([null, null, 90, 60, 30, 7])
    expect(["45", "0", "-7", "30.0", "month", "", undefined].map(parse_keep)).toEqual(Array(7).fill(undefined))
  })

  it("estimates what a choice takes from your own pace", () => {
    expect(keep_size(REPORT, forever)).toBe("About 23 MB a year from now: 20 MB more each year at your pace.")
    expect(keep_size(REPORT, thirty)).toBe("Holds about 1.7 MB.")
    expect(keep_size(REPORT, seven)).toBe("Holds under 1 MB.")
    expect(keep_size({ ...REPORT, bytes_a_day: 12_000_000 }, { days: null, settles_at: 4_383_100_000, removes: 0 })).toBe("About 4.4 GB a year from now: 4.4 GB more each year at your pace.")
    expect(keep_size({ ...REPORT, bytes_a_day: 0 }, forever)).toBe("3.1 MB today. Nothing was read lately, so there is no pace to estimate from.")
  })

  it("says what forever means: nothing is deleted", () => {
    expect(keep_effects(REPORT, forever)).toEqual(["Nothing is deleted.", "Search and answers reach back to your first day, Nov 4, 2026.", "The only cost is disk space."])
    expect(keep_effects({ ...REPORT, oldest: null }, forever)[1]).toBe("Search and answers reach back to your first day.")
    expect(keep_now(forever)).toBe("Nothing more is deleted. What was already deleted does not come back.")
    expect(keep_action(forever)).toBe("Keep everything forever")
  })

  it("says what deleting after some days costs you and what it never takes", () => {
    expect(keep_effects(REPORT, thirty)).toEqual([
      "Whatever no site has listed for 30 days is deleted for good. It cannot be brought back.",
      "Search and answers stop finding it.",
      "If a site lists it again it comes back as new: openMoi no longer knows you saw it.",
      "Never deleted: what you opened or saved, your own history, your rules and memory and the audio and video made for you (1.4 MB).",
    ])
    expect(keep_effects({ ...REPORT, made_bytes: 0 }, seven)[3]).toBe("Never deleted: what you opened or saved, your own history, your rules and memory and the audio and video made for you.")
    expect([ninety, sixty, thirty].map(keep_now)).toEqual(["Nothing is old enough to go yet.", "1 item older than that goes now.", "212 items older than that go now."])
    expect(keep_action(seven)).toBe("Delete after 7 days")
  })

  it("says what was done once you chose", () => {
    const after = { ...REPORT, keep_days: 30 as const, items: 252 }
    expect(keep_done({ removed: 212, report: after })).toBe("Deleted 212 items older than 30 days. From here on, whatever no site has listed for 30 days is deleted, except what you opened or saved.")
    expect(keep_done({ removed: 0, report: after })).toMatch(/^Nothing was old enough to delete\. From here on/)
    expect(keep_done({ removed: 0, report: REPORT })).toBe("Kept forever from here on: nothing openMoi reads is deleted.")
    expect(keep_summary(REPORT)).toBe("Kept forever: 3.1 MB read so far, 464 items (change with /keep)")
    expect(keep_summary(after)).toBe("Kept for 30 days: 3.1 MB read so far, 252 items (change with /keep)")
  })
})
