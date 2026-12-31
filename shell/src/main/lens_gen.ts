// Builds a new lens when a view's Layout changed: generate (a patch on the live lens), then the static gate, the test
// gate and the visual judge; up to three rounds, each told what failed last, then accept or keep the old lens. An open
// form (/as a newspaper) is a lens too, written whole for that form and kept beside the view's own. The chat
// hears how each round went as it ends, since silence reads as a hang. It never says how long anything took or will
// take: nobody can promise a model's pace, and a count of seconds only makes waiting longer.
import { gate_problem } from "../shared/lens_gate"
import type { LensKind } from "../shared/types"
import type { Track } from "./activity"
import type { BrainClient } from "./brain"
import { explain } from "./chat"
import type { SmokeTester } from "./smoke"

const ROUNDS = 3

export interface LensGenHooks {
  say(text: string): void
  // form: the words of the open form the lens draws; empty for the view's own look.
  on_new_lens(view_id: string, kind: LensKind, form: string): Promise<void>
  track: Track
}

export function view_label(view_id: string): string {
  return view_id.replace(/^site_/, "")
}

export class LensGenerator {
  private readonly running = new Set<string>()
  private readonly failed = new Set<string>()
  // A layout that changed while a build for the same view and kind was running; it is built next.
  private readonly queued = new Map<string, string>()

  constructor(
    private readonly brain: BrainClient,
    private readonly smoke: SmokeTester,
    private readonly hooks: LensGenHooks,
  ) {}

  // Starts a build unless this exact layout already failed; a changed layout tries again. A layout that changes while
  // a build runs waits for it and is built after, so an edit made just as a look goes live is not lost. With form,
  // the lens is the one that draws the view in that open form and layout_hash the fingerprint of the ask.
  ensure(view_id: string, kind: LensKind, layout_hash: string, form = ""): Promise<void> {
    const running_key = `${view_id}:${kind}:${form}`
    const layout_key = `${running_key}:${layout_hash}`
    if (this.failed.has(layout_key)) return Promise.resolve()
    if (this.running.has(running_key)) {
      this.queued.set(running_key, layout_hash)
      return Promise.resolve()
    }
    this.running.add(running_key)
    // The Layout the live lens was made for once this build is over: a queued Layout other than that is built next.
    let made_for: string = layout_hash
    return this.hooks
      .track(form ? `Drawing ${view_label(view_id)} as ${form}` : `Designing a new look for ${view_label(view_id)}`, () => this.build(view_id, kind, form))
      .then((built) => {
        if (built === null) this.failed.add(layout_key)
        else made_for = built
      })
      .catch((error) => {
        this.failed.add(layout_key)
        this.hooks.say(form ? `Could not draw ${view_label(view_id)} as ${form}: ${explain(error)}` : `Could not build a new look for ${view_label(view_id)}: ${explain(error)}`)
      })
      .finally(() => {
        this.running.delete(running_key)
        const next = this.queued.get(running_key)
        this.queued.delete(running_key)
        if (next !== undefined && next !== made_for) return this.ensure(view_id, kind, next, form)
      })
  }

  // The first problem a lens has, from the cheapest check to the dearest: what it says, how it runs, how it looks.
  private async problem(view_id: string, kind: LensKind, html: string, form: string): Promise<string | null> {
    const static_problem = gate_problem(html)
    if (static_problem) return static_problem
    const check = await this.smoke.check(html, kind)
    if (check.problem || !check.screenshot) return check.problem
    const verdict = await this.brain.judge_lens(view_id, kind, check.screenshot, form)
    return verdict.verdict === "differs" ? `it does not look the way the ${form ? "form" : "layout"} asks: ${verdict.problem}` : null
  }

  // The Layout hash (for a form, the ask's fingerprint) of the lens that passed every gate and went live, or null
  // when none did. A form that went live is announced by whoever shows it, so nothing is said twice.
  private async build(view_id: string, kind: LensKind, form: string): Promise<string | null> {
    const label = view_label(view_id)
    this.hooks.say(
      form
        ? `Drawing ${label} as ${form}: the model writes that form once, then openMoi tests it and keeps it. From then on it opens at once.`
        : `Building a new look for ${label}: the model writes it, then openMoi tests it before it goes live.`,
    )
    let last_error: string | undefined
    for (let round = 0; round < ROUNDS; round++) {
      const { html, layout_hash } = await this.brain.generate_lens(view_id, kind, last_error, form)
      const problem = await this.problem(view_id, kind, html, form)
      if (!problem) {
        const version = await this.brain.accept_lens(view_id, kind, html, layout_hash, form)
        if (!form) this.hooks.say(`New look for ${label} is live (version ${version}).`)
        await this.hooks
          .on_new_lens(view_id, kind, form)
          .catch((error) => this.hooks.say(`The new look is saved but could not be shown yet (${explain(error)}); reopen ${label} to see it.`))
        return layout_hash
      }
      last_error = problem
      if (round + 1 < ROUNDS) this.hooks.say(`Try ${round + 1} of ${ROUNDS} did not pass its tests (${problem}). Trying again, telling the model what failed.`)
    }
    this.hooks.say(form ? `${label} as ${form} did not work after ${ROUNDS} tries (${last_error}). It stays as it is.` : `That look did not work after ${ROUNDS} tries (${last_error}). Keeping the current one.`)
    return null
  }
}
