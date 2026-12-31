import { describe, expect, it } from "vitest"
import { changed_words, format_library, format_library_rules, parse_library, type LibraryRow } from "../../src/shared/library"

function row(fields: Partial<LibraryRow>): LibraryRow {
  return { name: "calm_news", title: "Calm news", by: "openMoi", about: "News without the alarm.", view_id: "", added: [], removed: [], ...fields }
}

describe("the library's commands", () => {
  it("reads what is asked of the library", () => {
    expect(parse_library([])).toEqual({ act: "list" })
    expect(parse_library(["take", "calm_news"])).toEqual({ act: "take", name: "calm_news" })
    expect(parse_library(["rules", "Calm_News"])).toEqual({ act: "rules", name: "calm_news" })
    expect(parse_library(["rule", "calm_news", "2"])).toEqual({ act: "rule", name: "calm_news", number: 2 })
    expect(parse_library(["update", "calm_news"])).toEqual({ act: "update", name: "calm_news" })
    // A second library is named by the https address of its index, case kept; none goes back to the shipped one.
    expect(parse_library(["at", "https://files.example/Lib/index.json"])).toEqual({ act: "at", url: "https://files.example/Lib/index.json" })
    expect(parse_library(["at", "none"])).toEqual({ act: "at", url: null })
    expect([parse_library(["at", "http://files.example/index.json"]), parse_library(["at"]), parse_library(["at", "https://a.example", "x"])]).toEqual([null, null, null])
  })

  it("takes nothing else for a command", () => {
    for (const words of [["take"], ["take", "calm news", "x"], ["take", "../secret"], ["rule", "calm_news"], ["rule", "calm_news", "0"], ["rule", "calm_news", "two"], ["burn", "calm_news"], ["rules", "calm_news", "2"]]) {
      expect(parse_library(words)).toBeNull()
    }
  })
})

describe("the library in words", () => {
  it("lists each file with who wrote it, what it is for and where you stand with it", () => {
    const lines = format_library([
      row({}),
      row({ name: "young_child", title: "For a young child", about: "", view_id: "young_child" }),
      row({ name: "kinder_feed", title: "A kinder feed", by: "", view_id: "kinder", added: ["No dunking.", "No outrage."], removed: ["Less bragging."] }),
    ]).split("\n")
    expect(lines[0]).toBe("The library, files other people wrote that you may take:")
    expect(lines[1]).toBe("calm_news: Calm news, by openMoi. News without the alarm.")
    expect(lines[2]).toBe("young_child: For a young child, by openMoi. Yours as young_child, unchanged since you took it.")
    expect(lines[3]).toBe("kinder_feed: A kinder feed. News without the alarm. Yours as kinder; since you took it: 2 rules added, 1 taken out. See them with /library update kinder_feed.")
    expect(lines[4]).toContain("Nothing is written before you say yes.")
    expect(format_library([])).toBe("The library is empty.")
  })

  it("numbers a file's rules so one can be taken", () => {
    expect(format_library_rules("calm_news", "Calm news", ["No rage bait.", "More reporting that names its sources."]).split("\n")).toEqual([
      "Calm news has 2 rules:",
      "1. No rage bait.",
      "2. More reporting that names its sources.",
      "Take one into this view with /library rule calm_news <number>.",
    ])
    expect(format_library_rules("x", "Empty one", [])).toBe("Empty one has no rules to take.")
    expect([changed_words({ added: ["a"], removed: [] }), changed_words({ added: [], removed: ["a", "b"] }), changed_words({ added: [], removed: [] })]).toEqual(["1 rule added", "2 taken out", ""])
  })
})
