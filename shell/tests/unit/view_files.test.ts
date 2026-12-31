import { appendFileSync, mkdtempSync, renameSync, rmSync, writeFileSync } from "node:fs"
import { tmpdir } from "node:os"
import path from "node:path"
import { afterEach, describe, expect, it } from "vitest"
import { ViewFileWatcher, view_of } from "../../src/main/view_files"
import { draft_note, draft_state, tidy } from "../../src/shared/file_sheet"
import { sleep } from "../../src/shared/timing"

const folders: string[] = []
// The system starts telling of changes a moment after it is asked; openMoi asks at start, long before any edit.
const STARTS_MS = 300

function folder(): string {
  const made = mkdtempSync(path.join(tmpdir(), "moi_views_"))
  folders.push(made)
  return made
}

async function until(done: () => boolean, timeout_ms = 5_000): Promise<void> {
  const deadline = Date.now() + timeout_ms
  while (!done() && Date.now() < deadline) await sleep(20)
}

afterEach(() => {
  for (const made of folders.splice(0)) rmSync(made, { recursive: true, force: true })
})

describe("a view's file by its name", () => {
  it("knows a view's file from an editor's own files", () => {
    expect(["feed.md", "my-view.2.md", "Friends.md"].map(view_of)).toEqual(["feed", "my-view.2", "Friends"])
    expect([".feed.md.swp", "feed.md~", "feed.md.tmp", "notes.txt", "4913", ".DS_Store", ""].map(view_of)).toEqual([null, null, null, null, null, null, null])
  })
})

describe("ViewFileWatcher", () => {
  it("says once that a view was saved, however the editor saves it", { timeout: 20_000 }, async () => {
    const views = folder()
    writeFileSync(path.join(views, "feed.md"), "# Feed\n")
    writeFileSync(path.join(views, "notes.txt"), "x")
    const saved: string[] = []
    const watcher = new ViewFileWatcher(views, (view_id) => saved.push(view_id), 80)
    watcher.start()
    await sleep(STARTS_MS)
    try {
      // An editor that writes into the file itself.
      appendFileSync(path.join(views, "feed.md"), "\n## Rules\n* No politics.\n")
      await until(() => saved.length === 1)
      await sleep(200)
      expect(saved).toEqual(["feed"])
      // An editor that writes a temporary file and puts it in the old one's place, then touches it: still one save.
      writeFileSync(path.join(views, ".feed.md.tmp"), "# Feed\n\n## Rules\n* No politics.\n* More science.\n")
      renameSync(path.join(views, ".feed.md.tmp"), path.join(views, "feed.md"))
      appendFileSync(path.join(views, "feed.md"), "\n")
      await until(() => saved.length === 2)
      await sleep(200)
      expect(saved).toEqual(["feed", "feed"])
      // The file that took the old one's place is followed in its turn.
      appendFileSync(path.join(views, "feed.md"), "* Less bragging.\n")
      await until(() => saved.length === 3)
      expect(saved).toEqual(["feed", "feed", "feed"])
      // A file that is no view says nothing.
      appendFileSync(path.join(views, "notes.txt"), "y")
      await sleep(300)
      expect(saved).toHaveLength(3)
    } finally {
      watcher.stop()
    }
  })

  it("follows a view that is new once it is told to look again", { timeout: 20_000 }, async () => {
    const views = folder()
    const saved: string[] = []
    const watcher = new ViewFileWatcher(views, (view_id) => saved.push(view_id), 80)
    watcher.start()
    try {
      writeFileSync(path.join(views, "friends.md"), "# Friends\n")
      watcher.start()
      await sleep(STARTS_MS)
      appendFileSync(path.join(views, "friends.md"), "\n## Rules\n* Only people I know.\n")
      await until(() => saved.includes("friends"))
      expect(saved).toContain("friends")
    } finally {
      watcher.stop()
    }
  })

  it("says nothing after it is stopped, and waits quietly for a folder that is not there yet", async () => {
    const views = folder()
    writeFileSync(path.join(views, "feed.md"), "# Feed\n")
    const saved: string[] = []
    const watcher = new ViewFileWatcher(views, (view_id) => saved.push(view_id), 40)
    watcher.start()
    await sleep(STARTS_MS)
    watcher.stop()
    appendFileSync(path.join(views, "feed.md"), "more\n")
    await sleep(300)
    expect(saved).toEqual([])
    const missing = new ViewFileWatcher(path.join(views, "none", "views"), (view_id) => saved.push(view_id), 40)
    expect(() => missing.start()).not.toThrow()
    missing.stop()
  })
})

describe("a draft of a view's file", () => {
  it("is the same as the file, edited, or edited while the file changed under it", () => {
    expect(draft_state("a\n", "a\n", "a\n")).toBe("same")
    expect(draft_state("a b\n", "a\n", "a\n")).toBe("edited")
    expect(draft_state("a b\n", "a\n", "a c\n")).toBe("behind")
    // A draft that came to say what the file now says is the same, whatever it started from.
    expect(draft_state("a c\n", "a\n", "a c\n")).toBe("same")
    expect(draft_note("edited")).toBe("Edited, not saved yet.")
    expect(draft_note("behind")).toContain("changed on disk")
    expect(draft_note("same")).toContain("Any editor works too")
  })

  it("ends a saved file with one line end", () => {
    expect([tidy("# Feed\n\n\n"), tidy("# Feed"), tidy("# Feed  \n \n")]).toEqual(["# Feed\n", "# Feed\n", "# Feed\n"])
  })
})
