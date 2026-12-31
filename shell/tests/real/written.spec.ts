// Not a scenario: /as <a language> in the app as you run it, on real public news with the model you linked. A scratch
// home, the window hidden, your own openMoi untouched. It prints how many cards took new words, how long that took
// and what it cost, and keeps a still under recordings/real_use.
//   npm run build && LANGUAGE=Spanish npx playwright test -c playwright.real.config.ts tests/real/written.spec.ts
import { existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { Harness, REPO_DIR, eventually, free_port } from "../e2e/harness"

const HOME = path.join(REPO_DIR, "recordings", "homes", "written")
const STILLS = path.join(REPO_DIR, "recordings", "real_use")
const YOUR_CONFIG = path.join(homedir(), "openMoi", ".moi", "config.json")
const LANGUAGE = process.env.LANGUAGE ?? "Spanish"
const NEWS = "# News\n\n## Sources\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n"
const TITLES = "Array.from(document.querySelectorAll('[data-item-id] .title'), (node) => node.textContent)"
const REWRITTEN = "document.querySelectorAll('details.own_words').length"

interface Call {
  task: string
  tokens_out?: number
  cost_usd?: number
  error?: string | null
}

function calls(): Call[] {
  const log = path.join(HOME, ".moi", "logs", "llm_calls.jsonl")
  if (!existsSync(log)) return []
  return readFileSync(log, "utf-8")
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as Call)
}

async function still(harness: Harness, name: string): Promise<void> {
  await harness.app.evaluate(async ({ webContents }, file) => {
    const lens = webContents
      .getAllWebContents()
      .filter((contents) => contents.getURL().startsWith("data:text/html"))
      .at(-1)
    if (lens) process.getBuiltinModule("node:fs").writeFileSync(file, (await lens.capturePage()).toPNG())
  }, path.join(STILLS, `${name}.png`))
}

test("real news is put into another language, a few cards at a time", async () => {
  rmSync(HOME, { recursive: true, force: true })
  mkdirSync(path.join(HOME, "views"), { recursive: true })
  mkdirSync(path.join(HOME, ".moi"), { recursive: true })
  mkdirSync(STILLS, { recursive: true })
  writeFileSync(path.join(HOME, "views", "news.md"), NEWS)
  writeFileSync(path.join(HOME, ".moi", "config.json"), readFileSync(YOUR_CONFIG, "utf-8"))
  const harness = await Harness.launch_real(HOME, { MOI_RELAY_PORT: String(await free_port()) })
  try {
    const before = await eventually(() => harness.in_lenses<string[]>(TITLES).then((found) => found.flat()), (titles) => titles.length > 5, 120_000)
    const asked = Date.now()
    await harness.chrome.locator(".composer input").fill(`/as ${LANGUAGE}`)
    await harness.chrome.locator(".composer input").press("Enter")
    // Public news only in this home, so its headlines may be printed.
    const first = await eventually(() => harness.in_lenses<number>(REWRITTEN).then((counts) => Math.max(0, ...counts)), (count) => count > 0, 10 * 60_000).catch(() => 0)
    const first_after = ((Date.now() - asked) / 1000).toFixed(0)
    const all = await eventually(() => harness.in_lenses<number>(REWRITTEN).then((counts) => Math.max(0, ...counts)), (count) => count >= before.length - 1, 10 * 60_000).catch(() => -1)
    const after = (await harness.in_lenses<string[]>(TITLES)).flat()
    await still(harness, `written_${LANGUAGE.toLowerCase()}`)
    const made = calls()
    const writes = made.filter((call) => call.task === "write")
    const failed = writes.filter((call) => call.error)
    const cost = made.reduce((sum, call) => sum + (call.cost_usd ?? 0), 0)
    console.log(`WRITTEN ${LANGUAGE}: ${before.length} cards, first new words after ${first_after} s (${first} cards), ${all < 0 ? "not all" : all} rewritten after ${((Date.now() - asked) / 1000).toFixed(0)} s`)
    console.log(`  write calls ${writes.length} (${failed.length} failed${failed[0]?.error ? `: ${failed[0].error.slice(0, 160)}` : ""}), every call $${cost.toFixed(3)}`)
    for (const [index, title] of after.slice(0, 4).entries()) console.log(`  "${before[index]?.slice(0, 70)}" -> "${title.slice(0, 90)}"`)
    console.log(`  notices: ${(await harness.chrome.locator(".notice").allInnerTexts()).join(" | ").slice(0, 300)}`)
    expect(first).toBeGreaterThan(0)
  } finally {
    await harness.close(true)
  }
})
