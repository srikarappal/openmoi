// The lock: openMoi held to one view until the Mac's owner opens it (Touch ID or the Mac's password). While it holds,
// nothing changes the view, nothing leads out of it and its time for the day cannot be stretched. What a card links
// to still opens: reading and watching what the view lets through is the point.
import type { ShellCommand } from "./types"

// The lock as the brain keeps it: the view, and how much of the day's time in it is used.
export interface Lock {
  view_id: string
  // The day (YYYY-MM-DD, your clock) the minutes below were used on.
  day: string
  used_minutes: number
}

// What a locked openMoi still takes from its own window.
const STILL_ALLOWED = new Set<ShellCommand["type"]>(["refresh", "open_link", "select_tab", "close_tab", "play_rendition", "close_player", "dismiss_notice", "unlock"])
const CHAT_ALLOWED = /^\/(unlock|help)\s*$/i

export function allowed_when_locked(command: ShellCommand, lock: Lock): boolean {
  if (command.type === "open_view" || command.type === "choose_view") return command.view_id === lock.view_id
  if (command.type === "chat_send") return CHAT_ALLOWED.test(command.text.trim())
  return STILL_ALLOWED.has(command.type)
}

export function day_of(moment: Date): string {
  const two = (number: number) => String(number).padStart(2, "0")
  return `${moment.getFullYear()}-${two(moment.getMonth() + 1)}-${two(moment.getDate())}`
}

// Minutes of a locked view's daily time that are left; all of it on a new day, none below zero. A view with no
// visit length has no end.
export function minutes_left(lock: Lock, visit_minutes: number, today: string): number {
  if (visit_minutes <= 0) return Number.POSITIVE_INFINITY
  return Math.max(0, visit_minutes - (lock.day === today ? lock.used_minutes : 0))
}

export function locked_words(title: string): string {
  return `openMoi is locked to ${title}. Its rules and its time stay as they are until this Mac's owner unlocks it.`
}

export function refused_words(title: string): string {
  return `${title} is locked: that needs this Mac's owner. /unlock asks for Touch ID or the Mac's password.`
}

// What macOS shows in its own dialog when openMoi asks for the Mac's owner.
export function unlock_reason(title: string): string {
  return `unlock ${title} in openMoi`
}

// Why openMoi will not make a lock on this Mac, when it has no way to ask for its owner.
export const NO_OWNER_CHECK = "openMoi will not make a lock it cannot open: this Mac has no Touch ID, and the password check needs openMoi's Mac helper built again (sh helper/build.sh)."
