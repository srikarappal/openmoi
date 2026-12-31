// Makes a view into another form (a digest, audio, a video, a poster). The brain owns the steps and runs the tools;
// this asks it for the next step until the rendition is ready, shows what is going on meanwhile and does the one
// step that is the lens engine's: drawing the scenes.
import path from "node:path"
import { clock, form_noun } from "../shared/stage_doc"
import type { Notice, Rendition } from "../shared/types"
import type { Track } from "./activity"
import type { BrainClient } from "./brain"
import type { Studio } from "./scenes"

// A view's own Form is not made again while its last one is this fresh and a view that keeps getting items is
// looked at this often at most.
const REST_MS = 30 * 60_000
const LOOK_MS = 60_000

export interface RenditionHooks {
  track: Track
  // The view's name as you wrote it.
  title(view_id: string): string
  say(text: string): void
  notify(text: string, action?: Notice["action"], tag?: string): void
  retract(tag: string): void
  // Puts a finished rendition on the stage.
  play(rendition: Rendition): void
}

type Brain = Pick<BrainClient, "start_rendition" | "rendition_step" | "renditions" | "install_tool">

function explain(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

// What is said when a rendition is ready: what it is, how long it runs and where the file is.
export function ready_text(rendition: Rendition): string {
  const timed = rendition.media_type.startsWith("audio/") || rendition.media_type.startsWith("video/")
  const length = timed && rendition.seconds ? ` (${clock(rendition.seconds)})` : ""
  const kept = rendition.reused ? " Nothing in the view changed since it was made, so this is the same one." : ""
  return `The ${form_noun(rendition)} of ${rendition.title || rendition.view_id} is ready${length}.${kept} The file is ${path.join("renditions", rendition.view_id, path.basename(rendition.file))}.`
}

// What is said when a tool is missing: what it is for and how it gets here.
export function missing_text(rendition: Rendition): string {
  const need = rendition.missing
  if (!need) return rendition.problem
  if (need.can_install) return `${rendition.problem} openMoi can install it for you: it would run "${need.install}".`
  if (need.install) return `${rendition.problem} Install it with "${need.install}" (Homebrew, from https://brew.sh), then ask again.`
  return rendition.problem
}

export class RenditionMaker {
  private readonly making = new Map<string, Promise<void>>()
  private readonly ready = new Map<string, Rendition>()
  // Files you were already told about, so a view opened again does not say it twice.
  private readonly told = new Set<string>()
  private readonly looked = new Map<string, number>()

  constructor(
    private readonly brain: Brain,
    private readonly studio: Studio,
    private readonly hooks: RenditionHooks,
    private readonly now = Date.now,
  ) {}

  // You asked for it (/as): made now and put on the stage as soon as it is ready. item_ids: only these items, for
  // a form of one item or of a page you turned into your own.
  make(view_id: string, words: string, item_ids: string[] = []): Promise<void> {
    return this.once(view_id, () => this.run(view_id, words, true, item_ids))
  }

  // A form that is to be ready at a time ("ready Friday at 8"): made now, ahead of it, and offered with a button
  // when done. Never put in front of you.
  ahead(view_id: string, words: string): Promise<void> {
    return this.once(view_id, () => this.run(view_id, words, false))
  }

  // The view's own Form section: made when the view has no fresh one, then offered. Never put in front of you.
  async ensure(view_id: string, words: string): Promise<void> {
    const key = `${view_id}\0${words}`
    if (this.making.has(view_id) || this.now() - (this.looked.get(key) ?? -Infinity) < LOOK_MS) return
    this.looked.set(key, this.now())
    const [latest] = (await this.brain.renditions(view_id)).filter((made) => made.words === words)
    if (latest && this.now() - Date.parse(latest.made_at) < REST_MS) {
      this.offer(latest)
      return
    }
    await this.once(view_id, () => this.run(view_id, words, false))
  }

  // One rendition of a view at a time: asking again while one is being made changes nothing.
  private once(view_id: string, work: () => Promise<void>): Promise<void> {
    const running = this.making.get(view_id)
    if (running) return running
    const made = work()
      .catch((error) => this.hooks.notify(`${this.hooks.title(view_id)} could not be made into that: ${explain(error)}`))
      .finally(() => this.making.delete(view_id))
    this.making.set(view_id, made)
    return made
  }

  private async run(view_id: string, words: string, asked_now: boolean, item_ids: string[] = []): Promise<void> {
    let state = await this.brain.start_rendition(view_id, words, item_ids)
    while (state.status === "working") state = await this.step(state)
    if (state.status === "failed") {
      this.failed(state, words)
      return
    }
    if (asked_now) this.show(state)
    else this.offer(state)
  }

  // One step, with the side panel saying what it is. The lens engine's step draws first, then hands the brain the
  // pictures; a drawing that fails is told to the brain too, so it ends the rendition and clears its work.
  private step(state: Rendition): Promise<Rendition> {
    return this.hooks.track(`${state.doing} for ${this.hooks.title(state.view_id)}`, async () => {
      if (state.where !== "shell" || !state.drawing) return this.brain.rendition_step(state.rendition_id)
      let drawn: string[]
      try {
        drawn = await this.studio.draw(state.drawing)
      } catch (error) {
        const ended = await this.brain.rendition_step(state.rendition_id)
        return { ...ended, status: "failed", problem: `${state.doing} did not work: ${explain(error)}` }
      }
      return this.brain.rendition_step(state.rendition_id, drawn)
    })
  }

  private failed(state: Rendition, words: string): void {
    const need = state.missing
    if (!need) {
      this.hooks.notify(state.problem)
      return
    }
    const install: Notice["action"] = need.can_install ? { label: `Install ${need.name}`, command: { type: "install_tool", tool: need.name, view_id: state.view_id, words } } : undefined
    this.hooks.notify(missing_text(state), install, `tool:${need.name}`)
  }

  // You said yes to the prompt: the brain installs that one tool, then what you had asked for is made.
  async install(tool: string, view_id: string, words: string): Promise<void> {
    this.hooks.retract(`tool:${tool}`)
    const result = await this.hooks.track(`Installing ${tool}`, () => this.brain.install_tool(tool))
    this.hooks.say(result.message)
    if (result.installed) await this.make(view_id, words)
  }

  private show(rendition: Rendition): void {
    this.ready.set(rendition.rendition_id, rendition)
    this.told.add(rendition.file)
    this.hooks.retract(`rendition:${rendition.view_id}`)
    this.hooks.play(rendition)
    this.hooks.say(ready_text(rendition))
  }

  private offer(rendition: Rendition): void {
    this.ready.set(rendition.rendition_id, rendition)
    if (this.told.has(rendition.file)) return
    this.told.add(rendition.file)
    const open = rendition.media_type.startsWith("text/") || rendition.media_type.startsWith("image/") ? "Open" : "Play"
    this.hooks.notify(ready_text(rendition), { label: open, command: { type: "play_rendition", rendition_id: rendition.rendition_id } }, `rendition:${rendition.view_id}`)
  }

  // The Play button of a notice.
  play(rendition_id: string): void {
    const rendition = this.ready.get(rendition_id)
    if (rendition) this.hooks.play(rendition)
    else this.hooks.notify("That one is no longer here. Ask for it again with /as.")
  }
}
