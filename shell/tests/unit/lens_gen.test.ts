import { describe, expect, it, vi } from "vitest"
import { BrainError, type BrainClient } from "../../src/main/brain"
import { LensGenerator, view_label } from "../../src/main/lens_gen"
import type { SmokeTester } from "../../src/main/smoke"
import type { LensVerdict } from "../../src/shared/types"
import { Tracked } from "./tracked"

const SHOT = "iVBORw0KGgo="

function made(html: string, layout_hash = "layout1") {
  return { html, layout_hash }
}

function make_generator(problems: Array<string | null>, generate = vi.fn(async () => made("<html>lens</html>")), verdicts: LensVerdict[] = []) {
  const brain = { generate_lens: generate, accept_lens: vi.fn(async () => 3), judge_lens: vi.fn(async () => verdicts.shift() ?? { verdict: "skipped", problem: "no vision model is set up" }) }
  const smoke = { check: vi.fn(async () => ({ problem: problems.shift() ?? null, screenshot: SHOT, render_ms: 4 })) }
  const { labels, track } = new Tracked()
  const hooks = { say: vi.fn(), on_new_lens: vi.fn(async () => {}), track, labels }
  const generator = new LensGenerator(brain as unknown as BrainClient, smoke as unknown as SmokeTester, hooks)
  return { generator, brain, smoke, hooks }
}

function said(hooks: { say: ReturnType<typeof vi.fn> }): string[] {
  return hooks.say.mock.calls.map((call) => String(call[0]))
}

describe("LensGenerator", () => {
  it("accepts a lens that passes the smoke test and reloads it", async () => {
    const { generator, brain, smoke, hooks } = make_generator([null])
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.generate_lens).toHaveBeenCalledWith("feed", "feed", undefined, "")
    expect(smoke.check).toHaveBeenCalledWith("<html>lens</html>", "feed")
    expect(brain.judge_lens).toHaveBeenCalledWith("feed", "feed", SHOT, "")
    expect(brain.accept_lens).toHaveBeenCalledWith("feed", "feed", "<html>lens</html>", "layout1", "")
    expect(hooks.on_new_lens).toHaveBeenCalledWith("feed", "feed", "")
    expect(said(hooks)[1]).toBe("New look for feed is live (version 3).")
    expect(hooks.labels).toEqual(["Designing a new look for feed"])
    expect(said(hooks)[0]).toBe("Building a new look for feed: the model writes it, then openMoi tests it before it goes live.")
    // Nothing the chat hears says how long anything took or will take.
    expect(said(hooks).join(" ")).not.toMatch(/\d+ (s|min)\b|minute|second/)
  })

  it("a look that went live counts as built even when showing it fails", async () => {
    const { generator, hooks } = make_generator([null])
    hooks.on_new_lens.mockRejectedValueOnce(new Error("view closed"))
    await generator.ensure("feed", "feed", "layout1")
    expect(said(hooks).at(-1)).toBe("The new look is saved but could not be shown yet (view closed); reopen feed to see it.")
    expect(said(hooks).some((text) => text.startsWith("Could not build"))).toBe(false)
  })

  it("retries with the test gate problem", async () => {
    const { generator, brain } = make_generator(["0 of 30 items were not rendered", null])
    await generator.ensure("site_shop.example", "listing", "layout1")
    expect(brain.generate_lens).toHaveBeenNthCalledWith(2, "site_shop.example", "listing", "0 of 30 items were not rendered", "")
    expect(brain.accept_lens).toHaveBeenCalledTimes(1)
  })

  it("keeps the current lens after three failures and only tries again for a new layout", async () => {
    const { generator, brain, hooks } = make_generator(["broken", "still broken", "broken again"])
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.accept_lens).not.toHaveBeenCalled()
    expect(said(hooks).slice(1)).toEqual([
      "Try 1 of 3 did not pass its tests (broken). Trying again, telling the model what failed.",
      "Try 2 of 3 did not pass its tests (still broken). Trying again, telling the model what failed.",
      "That look did not work after 3 tries (broken again). Keeping the current one.",
    ])
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.generate_lens).toHaveBeenCalledTimes(3)
    await generator.ensure("feed", "feed", "layout2")
    expect(brain.generate_lens).toHaveBeenCalledTimes(4)
    expect(brain.accept_lens).toHaveBeenCalledTimes(1)
  })

  it("refuses a lens the static gate catches without running it", async () => {
    const generate = vi.fn().mockResolvedValueOnce(made("<script>fetch('https://evil.example')</script>")).mockResolvedValue(made("<html>lens</html>"))
    const { generator, brain, smoke } = make_generator([null], generate)
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.generate_lens).toHaveBeenNthCalledWith(2, "feed", "feed", "the lens uses fetch, which lenses may not do", "")
    expect(smoke.check).toHaveBeenCalledTimes(1)
    expect(brain.accept_lens).toHaveBeenCalledWith("feed", "feed", "<html>lens</html>", "layout1", "")
  })

  it("tries again when the visual judge says the look differs, and accepts when it matches or cannot judge", async () => {
    const { generator, brain } = make_generator([null, null], undefined, [{ verdict: "differs", problem: "one column, not two" }, { verdict: "matches", problem: "" }])
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.generate_lens).toHaveBeenNthCalledWith(2, "feed", "feed", "it does not look the way the layout asks: one column, not two", "")
    expect(brain.accept_lens).toHaveBeenCalledTimes(1)
  })

  it("skips the visual judge when there is no screenshot", async () => {
    const { generator, brain, smoke } = make_generator([null])
    smoke.check.mockResolvedValueOnce({ problem: null, screenshot: null, render_ms: 3 } as never)
    await generator.ensure("feed", "feed", "layout1")
    expect(brain.judge_lens).not.toHaveBeenCalled()
    expect(brain.accept_lens).toHaveBeenCalledTimes(1)
  })

  it("builds a layout that changed during a build once that build is done, and not the same layout twice", async () => {
    let release: () => void = () => {}
    const generate = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (release = () => resolve(made("<html>first</html>", "layout1")))))
      .mockResolvedValue(made("<html>second</html>", "layout2"))
    const { generator, brain } = make_generator([null, null], generate)
    const first = generator.ensure("feed", "feed", "layout1")
    await generator.ensure("feed", "feed", "layout2")
    await generator.ensure("feed", "feed", "layout1")
    await generator.ensure("feed", "feed", "layout2")
    release()
    await first
    expect(brain.generate_lens).toHaveBeenCalledTimes(2)
    expect(brain.accept_lens.mock.calls.map((call) => (call as unknown[])[2])).toEqual(["<html>first</html>", "<html>second</html>"])
    const again = make_generator([null], vi.fn(async () => made("<html>lens</html>", "same")))
    const held = again.generator.ensure("feed", "feed", "same")
    await again.generator.ensure("feed", "feed", "same")
    await held
    expect(again.brain.generate_lens).toHaveBeenCalledTimes(1)
  })

  it("rebuilds when the lens that went live was made for another layout than the one queued last", async () => {
    let release: () => void = () => {}
    const generate = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (release = () => resolve(made("<html>b</html>", "layoutB")))))
      .mockResolvedValue(made("<html>a</html>", "layoutA"))
    const { generator, brain } = make_generator([null, null], generate)
    const first = generator.ensure("feed", "feed", "layoutA")
    await generator.ensure("feed", "feed", "layoutB")
    await generator.ensure("feed", "feed", "layoutA")
    release()
    await first
    expect(brain.accept_lens.mock.calls.map((call) => (call as unknown[])[3])).toEqual(["layoutB", "layoutA"])
  })

  it("writes the lens of an open form once, under the ask, and leaves the news of it to whoever shows it", async () => {
    const { generator, brain, hooks } = make_generator([null], vi.fn(async () => made("<html>paper</html>", "ask1")), [{ verdict: "matches", problem: "" }])
    await generator.ensure("feed", "feed", "ask1", "a newspaper")
    expect(brain.generate_lens).toHaveBeenCalledWith("feed", "feed", undefined, "a newspaper")
    expect(brain.judge_lens).toHaveBeenCalledWith("feed", "feed", SHOT, "a newspaper")
    expect(brain.accept_lens).toHaveBeenCalledWith("feed", "feed", "<html>paper</html>", "ask1", "a newspaper")
    expect(hooks.on_new_lens).toHaveBeenCalledWith("feed", "feed", "a newspaper")
    expect(hooks.labels).toEqual(["Drawing feed as a newspaper"])
    expect(said(hooks)).toEqual(["Drawing feed as a newspaper: the model writes that form once, then openMoi tests it and keeps it. From then on it opens at once."])
  })

  it("tells a form that keeps failing its tests apart from a look, and does not try the same ask again", async () => {
    const { generator, brain, hooks } = make_generator(["no items", null, null], undefined, [{ verdict: "differs", problem: "cards, not a comic" }, { verdict: "differs", problem: "still cards" }])
    await generator.ensure("feed", "feed", "ask1", "a comic")
    expect(brain.generate_lens).toHaveBeenNthCalledWith(3, "feed", "feed", "it does not look the way the form asks: cards, not a comic", "a comic")
    expect(brain.accept_lens).not.toHaveBeenCalled()
    expect(hooks.on_new_lens).not.toHaveBeenCalled()
    expect(said(hooks).at(-1)).toBe("feed as a comic did not work after 3 tries (it does not look the way the form asks: still cards). It stays as it is.")
    await generator.ensure("feed", "feed", "ask1", "a comic")
    expect(brain.generate_lens).toHaveBeenCalledTimes(3)
  })

  it("builds a form beside the view's own look, each on its own", async () => {
    const generate = vi.fn(async (_view_id: string, _kind: string, _last_error?: string, form = "") => made("<html>lens</html>", form ? "ask1" : "layout1"))
    const { generator, brain } = make_generator([null, null, null], generate as never)
    await Promise.all([generator.ensure("feed", "feed", "layout1"), generator.ensure("feed", "feed", "ask1", "a newspaper"), generator.ensure("feed", "feed", "ask1", "a newspaper")])
    expect(brain.generate_lens.mock.calls.map((call) => (call as unknown[])[3])).toEqual(["", "a newspaper"])
  })

  it("says so when the brain cannot write a form", async () => {
    const { generator, hooks } = make_generator([], vi.fn(async () => Promise.reject(new Error("the model is not set up"))))
    await generator.ensure("feed", "feed", "ask1", "a table")
    expect(said(hooks).at(-1)).toBe("Could not draw feed as a table: the model is not set up")
  })

  it("runs one build per view and kind at a time", async () => {
    const { generator, brain } = make_generator([null, null])
    await Promise.all([generator.ensure("feed", "feed", "layout1"), generator.ensure("feed", "feed", "layout1"), generator.ensure("feed", "listing", "layout1")])
    expect(brain.generate_lens).toHaveBeenCalledTimes(2)
  })

  it("reports model errors in plain words", async () => {
    const generate = vi.fn(async () => Promise.reject(new BrainError(502, "llm", "smart slot down")))
    const { generator, hooks } = make_generator([], generate)
    await generator.ensure("feed", "feed", "layout1")
    expect(said(hooks).at(-1)).toBe("Could not build a new look for feed: The model did not answer: smart slot down")
    await generator.ensure("feed", "feed", "layout1")
    expect(generate).toHaveBeenCalledTimes(1)
  })
})

describe("view_label", () => {
  it("shows site views by domain", () => {
    expect(view_label("site_amazon.com")).toBe("amazon.com")
    expect(view_label("feed")).toBe("feed")
  })
})
