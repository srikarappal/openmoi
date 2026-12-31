// Not a scenario: /as <any form> in the app as you run it, on real public news, with the model you linked writing
// the lens (or a stronger one named in FORM_MODEL, which needs credits on that account). A scratch home, the window
// hidden, your own openMoi untouched. It prints what each form cost and keeps a still of each under
// recordings/real_use.
//   npm run build && FORMS="a newspaper|a table" npx playwright test -c playwright.real.config.ts tests/real/open_forms.spec.ts
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { expect, test } from "@playwright/test"
import { Harness, REPO_DIR, eventually, free_port } from "../e2e/harness"

const HOME = path.join(REPO_DIR, "recordings", "homes", "open_forms")
const STILLS = path.join(REPO_DIR, "recordings", "real_use")
const YOUR_CONFIG = path.join(homedir(), "openMoi", ".moi", "config.json")
const FORMS = (process.env.FORMS ?? "a newspaper").split("|")
const WRITER = process.env.FORM_MODEL ?? ""
const NEWS = "# News\n\n## Sources\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n* RSS: https://www.nasa.gov/feed/\n"
const CARDS = `document.querySelectorAll("[data-item-id]").length`

interface Call {
  task: string
  model: string
  tokens_in?: number
  tokens_out?: number
  cost_usd?: number
}

function slot(yours: Record<string, unknown>, model: string, input: number, output: number): Record<string, unknown> {
  return { ...yours, model, input_cost_per_million: input, output_cost_per_million: output, extra: {} }
}

function calls(): Call[] {
  const log = path.join(HOME, ".moi", "logs", "llm_calls.jsonl")
  if (!existsSync(log)) return []
  return readFileSync(log, "utf-8")
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as Call)
}

function spent(since: number): string {
  const made = calls().slice(since)
  const by_task = new Map<string, number>()
  for (const call of made) by_task.set(call.task, (by_task.get(call.task) ?? 0) + 1)
  const cost = made.reduce((sum, call) => sum + (call.cost_usd ?? 0), 0)
  const written = made.reduce((sum, call) => sum + (call.tokens_out ?? 0), 0)
  const tasks = [...by_task].map(([task, count]) => `${task} x${count}`).join(", ")
  return `$${cost.toFixed(3)}, ${written} tokens written, calls: ${tasks}`
}

function shown(harness: Harness): Promise<number> {
  return harness.in_lenses<number>(CARDS).then((counts) => Math.max(0, ...counts))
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

test("real news is drawn in any form a strong model can write a lens for", async () => {
  const yours = JSON.parse(readFileSync(YOUR_CONFIG, "utf-8")) as { fast: Record<string, unknown>; smart: Record<string, unknown> }
  const strong = slot(yours.smart, WRITER, 4, 20)
  // With a stronger writer the small jobs go to a small paid model too, so the run takes nothing from a free quota.
  const config = WRITER ? { ...yours, fast: slot(yours.fast, "anthropic/claude-haiku-5.5", 0.1, 0.5), smart: strong, vision: strong } : yours
  rmSync(HOME, { recursive: true, force: true })
  mkdirSync(path.join(HOME, "views"), { recursive: true })
  mkdirSync(path.join(HOME, ".moi"), { recursive: true })
  mkdirSync(STILLS, { recursive: true })
  writeFileSync(path.join(HOME, "views", "news.md"), NEWS)
  writeFileSync(path.join(HOME, ".moi", "config.json"), JSON.stringify(config))
  const harness = await Harness.launch_real(HOME, { MOI_RELAY_PORT: String(await free_port()) })
  try {
    await eventually(() => shown(harness), (count) => count > 5, 120_000)
    for (const form of FORMS) {
      const [asked, before] = [Date.now(), calls().length]
      await harness.chrome.locator(".composer input").fill(`/as ${form}`)
      await harness.chrome.locator(".composer input").press("Enter")
      const drawn = harness.chrome.locator(".message.moi", { hasText: `is drawn as ${form} now` })
      const failed = harness.chrome.locator(".message.moi, .notice", { hasText: /did not work after|Could not draw|could not be shown/ })
      await eventually(async () => (await drawn.count()) + (await failed.count()), (count) => count > 0, 20 * 60_000)
      const tries = await harness.chrome.locator(".message.moi", { hasText: /^Try \d of 3/ }).allInnerTexts()
      const name = `form_${form.replace(/[^a-z0-9]+/gi, "_").toLowerCase()}`
      // A script the lens asked for is written after the first drawing.
      await harness.chrome.waitForTimeout(25_000)
      await still(harness, name)
      const outcome = (await drawn.count()) ? "drawn" : "FAILED"
      console.log(`FORM ${form}: ${outcome} after ${((Date.now() - asked) / 1000).toFixed(0)} s, ${await shown(harness)} items on the page, ${spent(before)}`)
      for (const text of [...tries, ...(await failed.allInnerTexts())]) console.log(`  ${text.slice(0, 400)}`)
      // A form with words of its own: whether its lens asked for a script and what was written for it.
      const sheets = path.join(HOME, ".moi", "sheets")
      for (const file of existsSync(sheets) ? readdirSync(sheets) : []) {
        const kept = JSON.parse(readFileSync(path.join(sheets, file), "utf-8")) as { script: { title: string; scenes: Array<{ heading: string; narration: string }> } }
        console.log(`  script ${file}: "${kept.script.title}", ${kept.script.scenes.length} parts; first: ${kept.script.scenes[0]?.heading.slice(0, 90)} / ${kept.script.scenes[0]?.narration.slice(0, 120)}`)
      }
      expect.soft(await drawn.count(), form).toBe(1)
    }
    console.log(`ALL ${spent(0)}; stills in ${STILLS}`)
  } finally {
    await harness.close(true)
  }
})
