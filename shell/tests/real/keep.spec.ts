// Not a scenario: the Keep setting on what you really have, in the app as you run it. Your home is copied to a scratch
// folder (the store through SQLite's own backup, so the copy is whole even while your openMoi runs) and only the copy
// is opened and deleted from. The copy reads no site and asks no model: its one view has no sources and its model
// address answers nobody. It prints counts, sizes and timings only and removes the copy when done.
//   npm run build && npx playwright test -c playwright.real.config.ts tests/real/keep.spec.ts
import { execFileSync } from "node:child_process"
import { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { size_words } from "../../src/shared/storage"
import type { StorageReport } from "../../src/shared/types"
import { Harness, REPO_DIR, free_port } from "../e2e/harness"

const YOURS = path.join(homedir(), "openMoi")
const COPY = path.join(REPO_DIR, "recordings", "homes", "keep")
const STILLS = path.join(REPO_DIR, "recordings", "real_use")
const NOBODY = { base_url: "http://127.0.0.1:9/v1", model: "nobody" }

function copy_your_home(): void {
  rmSync(COPY, { recursive: true, force: true })
  mkdirSync(STILLS, { recursive: true })
  cpSync(YOURS, COPY, { recursive: true, filter: (source) => !path.basename(source).startsWith("openmoi.db") && source !== path.join(YOURS, "views") })
  execFileSync("/usr/bin/sqlite3", [`file:${path.join(YOURS, ".moi", "openmoi.db")}?mode=ro`, `.backup '${path.join(COPY, ".moi", "openmoi.db")}'`])
  mkdirSync(path.join(COPY, "views"), { recursive: true })
  writeFileSync(path.join(COPY, "views", "feed.md"), "# Feed\n\n## Sources\n\n## Rules\n\n## Layout\n")
  const config = JSON.parse(readFileSync(path.join(COPY, ".moi", "config.json"), "utf-8"))
  writeFileSync(path.join(COPY, ".moi", "config.json"), JSON.stringify({ ...config, fast: NOBODY, smart: NOBODY, embed: null, vision: null }))
}

function line(report: StorageReport): string {
  const choices = report.choices.map((choice) => `${choice.days ?? "forever"}: ${size_words(choice.settles_at)}, deletes ${choice.removes}`).join(" | ")
  return `kept ${report.keep_days ?? "forever"}; ${report.items} items (${report.held} never deleted) since ${report.oldest?.slice(0, 10)}; read ${size_words(report.read_bytes)}, made ${size_words(report.made_bytes)}, other ${size_words(report.other_bytes)}; ${size_words(report.bytes_a_day * 365)} a year; ${choices}`
}

test("the Keep setting on a copy of what you really have", async () => {
  test.skip(!existsSync(path.join(YOURS, ".moi", "openmoi.db")), "no openMoi home on this Mac")
  copy_your_home()
  const harness = await Harness.launch_real(COPY, { MOI_RELAY_PORT: String(await free_port()) })
  const sheet = harness.chrome.locator(".keep_sheet")
  try {
    const started = Date.now()
    await harness.chat("/keep")
    await expect(sheet.locator("h2")).toHaveText("Forever")
    const before = await harness.brain<StorageReport>("/storage")
    console.log(`sheet open in ${Date.now() - started} ms`)
    console.log(line(before))
    expect(before.keep_days).toBeNull()
    await sheet.screenshot({ path: path.join(STILLS, "keep_forever.png") })

    const slider = sheet.locator('input[type="range"]')
    await slider.focus()
    for (const days of [90, 60, 30]) {
      await slider.press("ArrowRight")
      await expect(sheet.locator("h2")).toHaveText(`${days} days`)
    }
    await sheet.screenshot({ path: path.join(STILLS, "keep_30_days.png") })
    expect((await harness.brain<StorageReport>("/storage")).items).toBe(before.items)

    for (const days of [30, 7] as const) {
      const asked = Date.now()
      await sheet.locator(".keep_stops button").filter({ hasText: new RegExp(`^${days}$`) }).click()
      const expected = before.choices.find((choice) => choice.days === days)?.removes ?? 0
      await sheet.locator(".keep_apply.deletes").click()
      await expect(sheet.locator(".keep_now")).toHaveText("This is what openMoi does now.")
      const after = await harness.brain<StorageReport>("/storage")
      console.log(`after ${days} days, in ${Date.now() - asked} ms: ${line(after)}`)
      expect(after.keep_days).toBe(days)
      expect(after.items).toBeLessThanOrEqual(before.items)
      if (days === 30) expect(before.items - after.items).toBe(expected)
      expect(after.held).toBe(before.held)
    }
    await sheet.screenshot({ path: path.join(STILLS, "keep_7_days_in_force.png") })
    await slider.press("Home")
    await sheet.locator(".keep_apply").click()
    await expect(sheet.locator(".keep_now")).toHaveText("This is what openMoi does now.")
    expect((await harness.brain<StorageReport>("/storage")).keep_days).toBeNull()
  } finally {
    await harness.close()
    rmSync(COPY, { recursive: true, force: true })
  }
})
