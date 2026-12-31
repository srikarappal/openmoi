import { describe, expect, it } from "vitest"
import { allowed_when_locked, day_of, locked_words, minutes_left, refused_words, type Lock } from "../../src/shared/lock"
import type { ShellCommand } from "../../src/shared/types"

const LOCK: Lock = { view_id: "kids", day: "2026-12-31", used_minutes: 10 }

describe("what a locked openMoi still takes", () => {
  it("lets you read and watch the locked view, and nothing that changes it or leads out of it", () => {
    const allowed: ShellCommand[] = [
      { type: "open_view", view_id: "kids" },
      { type: "choose_view", view_id: "kids" },
      { type: "refresh" },
      { type: "open_link", url: "https://www.youtube.com/watch?v=abc" },
      { type: "select_tab", tab_id: 1 },
      { type: "close_tab", tab_id: 1 },
      { type: "play_rendition", rendition_id: "r1" },
      { type: "close_player" },
      { type: "dismiss_notice", notice_id: 1 },
      { type: "unlock" },
      { type: "chat_send", text: "/unlock" },
      { type: "chat_send", text: "  /help " },
    ]
    const refused: ShellCommand[] = [
      { type: "open_view", view_id: "feed" },
      { type: "choose_view", view_id: "feed" },
      { type: "open_tab", url: "https://example.com" },
      { type: "navigate", url: "https://example.com" },
      { type: "omnibox", text: "anything" },
      { type: "setup" },
      { type: "extend_visit" },
      // The day's time is up: nothing waves the stop screen away but the owner.
      { type: "end_visit" },
      { type: "proposal_apply", proposal_id: "p1" },
      { type: "save_file", view_id: "kids", text: "# Kids\n" },
      { type: "open_file" },
      { type: "open_storage" },
      { type: "keep_for", days: 7 },
      { type: "import_view", name: "x.md", text: "# X" },
      { type: "toggle_mine" },
      { type: "chat_send", text: "more cartoons" },
      { type: "chat_send", text: "/file" },
      { type: "chat_send", text: "/unlock please and also /file" },
      { type: "chat_send", text: "/library take calm_news" },
    ]
    expect(allowed.filter((command) => !allowed_when_locked(command, LOCK))).toEqual([])
    expect(refused.filter((command) => allowed_when_locked(command, LOCK))).toEqual([])
  })
})

describe("a locked view's time for the day", () => {
  it("is what the day has left, whole again on a new day and never below nothing", () => {
    expect(minutes_left(LOCK, 30, "2026-12-31")).toBe(20)
    expect(minutes_left({ ...LOCK, used_minutes: 45 }, 30, "2026-12-31")).toBe(0)
    expect(minutes_left(LOCK, 30, "2027-01-01")).toBe(30)
    // A view with no visit length has no end.
    expect(minutes_left(LOCK, 0, "2026-12-31")).toBe(Number.POSITIVE_INFINITY)
    expect(day_of(new Date(2027, 0, 5, 23, 59))).toBe("2027-01-05")
  })

  it("says in plain words that it is locked and who can open it", () => {
    expect(locked_words("Kids")).toBe("openMoi is locked to Kids. Its rules and its time stay as they are until this Mac's owner unlocks it.")
    expect(refused_words("Kids")).toContain("/unlock asks for Touch ID or the Mac's password.")
  })
})
