// Builds a new lens when a view's Layout changed: generate (a patch on the live lens), then the static gate, the test
// gate and the visual judge; up to three rounds, each told what failed last, then accept or keep the old lens. The chat
// hears how each round went as it ends: with a slow model a round takes minutes, and silence reads as a hang.
import { gate_problem } from "../shared/lens_gate"
import type { LensKind } from "../shared/types"
import type { Track } from "./activity"
import type { BrainClient } from "./brain"
import { explain } from "./chat"
import type { SmokeTester } from "./smoke"

const ROUNDS = 3

export interface LensGenHooks {
  say(text: string): void
  on_new_lens(view_id: string, kind: LensKind): Promise<void>
  track: Track
}

// How long something took, as people say it: 40 s, 4 min.
function took(started: number): string {
  const seconds = Math.round((Date.now() - started) / 1000)
  return seconds < 90 ? `${seconds} s` : `${Math.round(seconds / 60)} min`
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
  // a build runs waits for it and is built after, so an edit made just as a look goes live is not lost.
  ensure(view_id: string, kind: LensKind, layout_hash: string): Promise<void> {
    const running_key = `${view_id}:${kind}`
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
      .track(`Designing a new look for ${view_label(view_id)}`, () => this.build(view_id, kind))
      .then((built) => {
        if (built === null) this.failed.add(layout_key)
        else made_for = built
      })
      .catch((error) => {
        this.failed.add(layout_key)
        this.hooks.say(`Could not build a new look for ${view_label(view_id)}: ${explain(error)}`)
      })
      .finally(() => {
        this.running.delete(running_key)
        const next = this.queued.get(running_key)
        this.queued.delete(running_key)
        if (next !== undefined && next !== made_for) return this.ensure(view_id, kind, next)
      })
  }

  // The first problem a lens has, from the cheapest check to the dearest: what it says, how it runs, how it looks.
  private async problem(view_id: string, kind: LensKind, html: string): Promise<string | null> {
    const static_problem = gate_problem(html)
    if (static_problem) return static_problem
    const check = await this.smoke.check(html, kind)
    if (check.problem || !check.screenshot) return check.problem
    const verdict = await this.brain.judge_lens(view_id, kind, check.screenshot)
    return verdict.verdict === "differs" ? `it does not look the way the layout asks: ${verdict.problem}` : null
  }

  // The Layout hash of the lens that passed every gate and went live, or null when none did.
  private async build(view_id: string, kind: LensKind): Promise<string | null> {
    const started = Date.now()
    this.hooks.say(`Building a new look for ${view_label(view_id)}: the model writes it, then openMoi tests it before it goes live. Up to ${ROUNDS} tries; a slow model can take minutes for each.`)
    let last_error: string | undefined
    for (let round = 0; round < ROUNDS; round++) {
      const round_started = Date.now()
      const { html, layout_hash } = await this.brain.generate_lens(view_id, kind, last_error)
      const problem = await this.problem(view_id, kind, html)
      if (!problem) {
        const version = await this.brain.accept_lens(view_id, kind, html, layout_hash)
        this.hooks.say(`New look for ${view_label(view_id)} is live (version ${version}, ${Math.round((Date.now() - started) / 1000)} s).`)
        await this.hooks
          .on_new_lens(view_id, kind)
          .catch((error) => this.hooks.say(`The new look is saved but could not be shown yet (${explain(error)}); reopen ${view_label(view_id)} to see it.`))
        return layout_hash
      }
      last_error = problem
      if (round + 1 < ROUNDS) this.hooks.say(`Try ${round + 1} of ${ROUNDS} did not pass its tests after ${took(round_started)} (${problem}). Trying again, telling the model what failed.`)
    }
    this.hooks.say(`That look did not work after ${ROUNDS} tries and ${took(started)} (${last_error}). Keeping the current one.`)
    return null
  }
}
