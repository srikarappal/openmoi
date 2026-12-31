// Not a scenario: a travel time worked out for real items, in the app as you run it. A public feed whose items
// name places (earthquake reports), the model you linked reading where each one is, and a Mac helper built with
// `travel` asking Apple Maps for the drive to a public landmark. A scratch home, the window hidden, your own openMoi
// and its helper untouched. It prints counts, a few cards and what the map was asked.
//   sh ../helper/build.sh ../recordings/real_use/moi_mac_helper
//   npm run build && npx playwright test -c playwright.real.config.ts tests/real/computed.spec.ts
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { Harness, REPO_DIR, eventually, free_port } from "../e2e/harness"

const HOME = path.join(REPO_DIR, "recordings", "homes", "computed")
const HELPER = process.env.REAL_HELPER ?? path.join(REPO_DIR, "recordings", "real_use", "moi_mac_helper")
const YOUR_CONFIG = path.join(homedir(), "openMoi", ".moi", "config.json")
const VIEW = "# Quakes\n\n## Sources\n* RSS: https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.atom\n\n## Rules\n* Add the drive to my desk, shortest first.\n"
const CARDS = "Array.from(document.querySelectorAll('[data-item-id]'), (node) => [node.querySelector('.title')?.textContent ?? '', node.querySelector('.details')?.textContent ?? ''].join(' => '))"

test("the drive from where a real item is to a place of yours is on its card", async () => {
  expect(existsSync(HELPER), `build the helper first: sh helper/build.sh ${HELPER}`).toBe(true)
  rmSync(HOME, { recursive: true, force: true })
  mkdirSync(path.join(HOME, "views"), { recursive: true })
  mkdirSync(path.join(HOME, "memory"), { recursive: true })
  mkdirSync(path.join(HOME, ".moi"), { recursive: true })
  writeFileSync(path.join(HOME, "views", "quakes.md"), VIEW)
  writeFileSync(path.join(HOME, "memory", "places.md"), "# Places\n\n* desk: Ferry Building, San Francisco\n")
  writeFileSync(path.join(HOME, ".moi", "config.json"), readFileSync(YOUR_CONFIG, "utf-8"))
  const started = Date.now()
  const harness = await Harness.launch_real(HOME, { MOI_RELAY_PORT: String(await free_port()), MOI_MAC_HELPER: HELPER })
  try {
    const cards = () => harness.in_lenses<string[]>(CARDS).then((found) => found.flat())
    // Cards come once the tagging pass has read each place and the map has answered.
    const shown = await eventually(
      async () => {
        await harness.chrome.locator(".refresh").click()
        await harness.chrome.waitForTimeout(4000)
        return cards()
      },
      (found) => found.filter((card) => /\d+ min/.test(card)).length >= 3,
      8 * 60_000,
    ).catch(cards)
    const with_minutes = shown.filter((card) => /\d+ min/.test(card))
    const kept_file = path.join(HOME, ".moi", "travel_times.json")
    const kept = existsSync(kept_file) ? (JSON.parse(readFileSync(kept_file, "utf-8")) as Record<string, number | null>) : {}
    const compiled = JSON.parse(readFileSync(path.join(HOME, ".moi", "compiled", "quakes.json"), "utf-8")) as { rules: unknown[]; judgments: unknown[] }
    console.log(`COMPUTED after ${((Date.now() - started) / 1000).toFixed(0)} s: ${shown.length} cards, ${with_minutes.length} with minutes; the map was asked ${Object.keys(kept).length} pairs, ${Object.values(kept).filter((minutes) => minutes === null).length} with no way`)
    console.log(`  rules as compiled: ${JSON.stringify(compiled.rules).slice(0, 500)}`)
    console.log(`  judgments: ${JSON.stringify(compiled.judgments).slice(0, 400)}`)
    for (const card of shown.slice(0, 6)) console.log(`  ${card.slice(0, 140)}`)
    console.log(`  notices: ${(await harness.chrome.locator(".notice").allInnerTexts()).join(" | ").slice(0, 400)}`)
    expect(with_minutes.length).toBeGreaterThan(0)
  } finally {
    await harness.close(true)
  }
})
