// The file of a view, shown and edited in the app: what the sheet says about a draft against the file on disk.

// A view's file as the brain gives it and as the sheet shows it: its text on disk and what reading it warned about.
export interface FileSheet {
  view_id: string
  title: string
  // The file's place, for showing it in Finder.
  path: string
  text: string
  warnings: string[]
}

export type DraftState = "same" | "edited" | "behind"

// Where a draft stands: the same as the file, edited by you, or edited while the file changed on disk under it.
// `opened` is the file's text when the draft was last taken from it.
export function draft_state(draft: string, opened: string, on_disk: string): DraftState {
  if (draft === on_disk) return "same"
  return opened === on_disk ? "edited" : "behind"
}

export function draft_note(state: DraftState): string {
  if (state === "edited") return "Edited, not saved yet."
  if (state === "behind") return "This file changed on disk while you were editing. Saving keeps your text; Load takes the file's."
  return "Saved. Any editor works too: openMoi follows the file as it is saved."
}

// A file of a view ends with one line end, whatever was typed.
export function tidy(text: string): string {
  return `${text.replace(/\s+$/, "")}\n`
}
