// Not a scenario: opens a page through your Chrome the way a read does and reports what the reader sees there
// (how many items, which fields fill, how long each call takes), for fixing a spec against the live site.
//   MOI_PROBE=x|reddit npx playwright test -c playwright.real.config.ts tests/real/probe.spec.ts
import { readFileSync, writeFileSync } from "node:fs"
import path from "node:path"
import { test } from "@playwright/test"
import { sleep } from "../../src/shared/timing"
import type { ExtractorSpec, RawRecord } from "../../src/shared/types"
import { REPO_DIR } from "../e2e/harness"
import { Director } from "./director"

const PROBES: Record<string, { url: string; spec: string; extra: ExtractorSpec["fields"] }> = {
  x: {
    url: "https://x.com/home",
    spec: "x_home_timeline.json",
    extra: {
      "probe.photo": { select: "[data-testid='tweetPhoto']", take: "const:yes", optional: true },
      "probe.photo_img": { select: "[data-testid='tweetPhoto'] img", take: "attr:src", optional: true },
      "probe.any_img": { select: "img[src*='pbs.twimg.com/media'], img[src*='video_thumb'], img[src*='card_img']", take: "attr:src", optional: true },
      "probe.video": { select: "video", take: "const:yes", optional: true },
      "probe.card": { select: "[data-testid='card.wrapper']", take: "const:yes", optional: true },
      "probe.media_link": { select: "a[href*='/photo/'], a[href*='/video/']", take: "attr:href", optional: true },
    },
  },
  reddit: {
    url: process.env.MOI_PROBE_URL ?? "https://www.reddit.com/",
    spec: "reddit_feed.json",
    extra: {
      "probe.media": { select: "[slot='post-media-container']", take: "const:yes", optional: true },
      "probe.any_img": { select: "img[src^='https://']", take: "attr:src", optional: true },
      "probe.type": { select: ":scope", take: "attr:post-type", optional: true },
    },
  },
}

test("probe a live page through Chrome", async () => {
  const name = process.env.MOI_PROBE ?? "x"
  const probe = PROBES[name]
  const spec: ExtractorSpec = JSON.parse(readFileSync(path.join(REPO_DIR, "extractors", probe.spec), "utf-8"))
  spec.fields = { ...spec.fields, ...probe.extra }
  const director = await Director.open({ name: `probe_${name}`, title: "probe", views: { empty: "# Empty\n\n## Sources\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n" }, env: { MOI_RECORD: "0" } })
  const call = <T>(op: string, args: Record<string, unknown>) => director.harness.brain<{ result: T }>("/relay/call", { op, args }).then((reply) => reply.result)
  const seen = new Map<string, RawRecord>()
  const lines: string[] = []
  try {
    await director.chrome.locator(".relay.on").waitFor({ timeout: 120_000 })
    const { handle } = await call<{ handle: string }>("open", { url: probe.url, background: true })
    try {
      await sleep(5_000)
      for (let step = 0; step < Number(process.env.MOI_PROBE_STEPS ?? 14); step++) {
        const began = Date.now()
        const records = await call<RawRecord[]>("run", { handle, op: "extract", args: { spec } })
        for (const record of records) seen.set(String(record.native_id ?? record.url), { ...seen.get(String(record.native_id ?? record.url)), ...record })
        lines.push(`step ${step}: ${records.length} on the page, ${seen.size} in all, extract took ${Date.now() - began} ms`)
        await call("run", { handle, op: "scroll", args: { step_px: 1200 } })
        if (step % 4 === 0) lines.push(`  the page says: ${JSON.stringify(await call("run", { handle, op: "info", args: {} }))}`)
        await sleep(2_500)
      }
      if (process.env.MOI_PROBE_SKELETON) writeFileSync(path.join(director.harness.home, "skeleton.txt"), await call<string>("run", { handle, op: "skeleton", args: {} }))
    } finally {
      await call("close", { handle }).catch(() => undefined)
    }
  } catch (error) {
    lines.push(`failed: ${error instanceof Error ? error.message : String(error)}`)
  } finally {
    const records = [...seen.values()]
    const filled: Record<string, number> = {}
    for (const record of records) for (const [field, value] of Object.entries(record)) if (value) filled[field] = (filled[field] ?? 0) + 1
    lines.push(`fields filled, of ${records.length}: ${JSON.stringify(filled)}`)
    writeFileSync(path.join(director.harness.home, "probe.json"), JSON.stringify(records, null, 1))
    console.log(lines.join("\n"))
    await director.harness.close()
  }
})
