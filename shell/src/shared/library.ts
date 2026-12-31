// The library in words: how its commands are read and what /library says.

// One file of the library, as the brain lists it.
export interface LibraryRow {
  name: string
  title: string
  by: string
  about: string
  // The view of yours it became, when you took it.
  view_id: string
  // Rules it gained and lost since you took it.
  added: string[]
  removed: string[]
}

export type LibraryAsk =
  | { act: "list" }
  | { act: "take"; name: string }
  | { act: "rules"; name: string }
  | { act: "rule"; name: string; number: number }
  | { act: "update"; name: string }
  // A second library by the https address of its index; null for the shipped one alone.
  | { act: "at"; url: string | null }

const NAME = /^[a-z0-9][a-z0-9_]{0,39}$/

// "/library", "/library take calm_news", "/library rules calm_news", "/library rule calm_news 2",
// "/library update calm_news", "/library at https://... | none"; null for anything else.
export function parse_library(words: string[]): LibraryAsk | null {
  if (!words.length) return { act: "list" }
  if (words[0].toLowerCase() === "at" && words.length === 2) {
    if (words[1].toLowerCase() === "none") return { act: "at", url: null }
    return /^https:\/\/\S+$/.test(words[1]) ? { act: "at", url: words[1] } : null
  }
  const [act, name, number] = words.map((word) => word.toLowerCase())
  if (!name || !NAME.test(name)) return null
  if ((act === "take" || act === "rules" || act === "update") && words.length === 2) return { act, name }
  if (act === "rule" && words.length === 3 && /^[1-9]\d{0,2}$/.test(number)) return { act, name, number: Number(number) }
  return null
}

function count(number: number, one: string, many: string): string {
  return `${number} ${number === 1 ? one : many}`
}

// What changed in a file since you took it: "2 rules added, 1 taken out".
export function changed_words(row: Pick<LibraryRow, "added" | "removed">): string {
  return [row.added.length ? `${count(row.added.length, "rule", "rules")} added` : "", row.removed.length ? `${row.removed.length} taken out` : ""].filter(Boolean).join(", ")
}

function row_line(row: LibraryRow): string {
  const said = `${row.name}: ${row.title}${row.by ? `, by ${row.by}` : ""}.${row.about ? ` ${row.about}` : ""}`
  if (!row.view_id) return said
  const changed = changed_words(row)
  return `${said} Yours as ${row.view_id}${changed ? `; since you took it: ${changed}. See them with /library update ${row.name}` : ", unchanged since you took it"}.`
}

export function format_library(rows: LibraryRow[]): string {
  if (!rows.length) return "The library is empty."
  return [
    "The library, files other people wrote that you may take:",
    ...rows.map(row_line),
    "Take one whole with /library take <name>. See its rules with /library rules <name> and take one into this view with /library rule <name> <number>. Nothing is written before you say yes.",
  ].join("\n")
}

export function format_library_rules(name: string, title: string, rules: string[]): string {
  if (!rules.length) return `${title} has no rules to take.`
  return [`${title} has ${count(rules.length, "rule", "rules")}:`, ...rules.map((rule, index) => `${index + 1}. ${rule}`), `Take one into this view with /library rule ${name} <number>.`].join("\n")
}
