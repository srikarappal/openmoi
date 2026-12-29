// The Keep setting in words: how long openMoi keeps what it read, what each choice takes on disk and what it costs
// you. Nothing is deleted unless you choose a number of days.
import type { KeepChoice, KeepDays, Kept, StorageReport } from "./types"

// The stops of the slider, left to right.
export const KEEP_STOPS: Array<KeepDays | null> = [null, 90, 60, 30, 7]

const MB = 1_000_000
const GB = 1_000 * MB

// A size as a person reads it: megabytes until there is a gigabyte, then gigabytes.
export function size_words(bytes: number): string {
  if (bytes < MB / 2) return "under 1 MB"
  if (bytes < 999.5 * MB) return `${bytes < 9.95 * MB ? (bytes / MB).toFixed(1) : Math.round(bytes / MB)} MB`
  return `${bytes < 99.95 * GB ? (bytes / GB).toFixed(1) : Math.round(bytes / GB)} GB`
}

// The same as an estimate: "about 23 MB", or "under 1 MB" as it is.
function about(bytes: number): string {
  return bytes < MB / 2 ? size_words(bytes) : `about ${size_words(bytes)}`
}

function capital(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1)
}

export function count_words(count: number, one: string): string {
  return `${count.toLocaleString("en-US")} ${count === 1 ? one : `${one}s`}`
}

export function keep_label(days: KeepDays | null): string {
  return days === null ? "Forever" : `${days} days`
}

export function parse_keep(word: string | undefined): KeepDays | null | undefined {
  const asked = (word ?? "").toLowerCase()
  if (asked === "forever" || asked === "never") return null
  return KEEP_STOPS.find((days) => days !== null && String(days) === asked) ?? undefined
}

export function day_words(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })
}

// What a choice takes on disk, as an estimate from your own pace.
export function keep_size(report: StorageReport, choice: KeepChoice): string {
  if (choice.days !== null) return `Holds ${about(choice.settles_at)}.`
  if (report.bytes_a_day <= 0) return `${capital(size_words(report.read_bytes))} today. Nothing was read lately, so there is no pace to estimate from.`
  return `${capital(about(choice.settles_at))} a year from now: ${size_words(report.bytes_a_day * 365)} more each year at your pace.`
}

// What choosing it means for you, one plain line each.
export function keep_effects(report: StorageReport, choice: KeepChoice): string[] {
  if (choice.days === null) {
    return [
      "Nothing is deleted.",
      report.oldest ? `Search and answers reach back to your first day, ${day_words(report.oldest)}.` : "Search and answers reach back to your first day.",
      "The only cost is disk space.",
    ]
  }
  return [
    `Whatever no site has listed for ${choice.days} days is deleted for good. It cannot be brought back.`,
    "Search and answers stop finding it.",
    "If a site lists it again it comes back as new: openMoi no longer knows you saw it.",
    `Never deleted: what you opened or saved, your own history, your rules and memory${report.made_bytes > 0 ? ` and the audio and video made for you (${size_words(report.made_bytes)})` : " and the audio and video made for you"}.`,
  ]
}

// What pressing the button does right now.
export function keep_now(choice: KeepChoice): string {
  if (choice.days === null) return "Nothing more is deleted. What was already deleted does not come back."
  return choice.removes > 0 ? `${count_words(choice.removes, "item")} older than that ${choice.removes === 1 ? "goes" : "go"} now.` : "Nothing is old enough to go yet."
}

export function keep_action(choice: KeepChoice): string {
  return choice.days === null ? "Keep everything forever" : `Delete after ${choice.days} days`
}

// What was done, said in the chat once the choice is made.
export function keep_done(kept: Kept): string {
  const days = kept.report.keep_days
  if (days === null) return "Kept forever from here on: nothing openMoi reads is deleted."
  const now = kept.removed > 0 ? `Deleted ${count_words(kept.removed, "item")} older than ${days} days.` : "Nothing was old enough to delete."
  return `${now} From here on, whatever no site has listed for ${days} days is deleted, except what you opened or saved.`
}

// One line for /settings.
export function keep_summary(report: StorageReport): string {
  const kept = report.keep_days === null ? "forever" : `for ${report.keep_days} days`
  return `Kept ${kept}: ${size_words(report.read_bytes)} read so far, ${count_words(report.items, "item")} (change with /keep)`
}
