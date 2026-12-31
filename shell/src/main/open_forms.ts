// Any form you ask for by name (/as a newspaper, /as a table, /as flashcards): how a view is drawn, not something
// made from it. The first time, the model writes a lens for that form and view, the gates test it and the brain keeps
// it; from then on asking again only loads it, with no model at all. A view's own Form section can name one too, and
// is then how the view opens.
import type { LensKind } from "../shared/types"
import type { BrainClient } from "./brain"

const CARDS = "cards"

export interface OpenFormHooks {
  say(text: string): void
  // The view's name as you wrote it.
  title(view_id: string): string
  // The open form the view's own file names, as last read; empty when it names none.
  own(view_id: string): string
  // A form openMoi makes by its own steps (a video, a digest) goes to the maker.
  make(view_id: string, words: string): void
  // Writes the lens for a form through every gate; written() hears when it went live.
  write(view_id: string, kind: LensKind, made_for: string, words: string): Promise<void>
  // Loads the view's lens again, as it is drawn now.
  reload(view_id: string): Promise<void>
}

export class OpenForms {
  // What you asked each view to be drawn as since openMoi started ("cards" for its cards). A view not here follows
  // its own file.
  private readonly asked = new Map<string, string>()

  constructor(
    private readonly brain: Pick<BrainClient, "form_ask">,
    private readonly hooks: OpenFormHooks,
  ) {}

  // What the view's lens is loaded as: your last ask, or nothing, for the view's own file to decide.
  of(view_id: string): string | undefined {
    return this.asked.get(view_id)
  }

  // You asked for the view in some form (/as).
  async ask(view_id: string, words: string): Promise<void> {
    const ask = await this.brain.form_ask(view_id, "feed", words)
    if (ask.kind === "made") this.hooks.make(view_id, words)
    else if (ask.kind === "cards") await this.cards(view_id)
    else if (ask.stale) await this.hooks.write(view_id, "feed", ask.made_for, ask.words)
    else await this.show(view_id, ask.words)
  }

  // The view's own Form section names a form whose lens is not written yet.
  standing(view_id: string, words: string, made_for: string): Promise<void> {
    return this.hooks.write(view_id, "feed", made_for, words)
  }

  // A form's lens went live: the view is drawn by it from here on.
  written(view_id: string, words: string): Promise<void> {
    return this.show(view_id, words)
  }

  private async show(view_id: string, words: string): Promise<void> {
    this.asked.set(view_id, words)
    await this.hooks.reload(view_id)
    this.hooks.say(`${this.hooks.title(view_id)} is drawn as ${words} now. /as cards goes back.`)
  }

  private async cards(view_id: string): Promise<void> {
    const shown = this.asked.get(view_id) ?? this.hooks.own(view_id)
    if (!shown || shown === CARDS) {
      this.hooks.say(`${this.hooks.title(view_id)} shows its cards already. Ask for any other form by name: /as a newspaper, /as a table, /as flashcards, or /as a digest, audio, a video or a poster.`)
      return
    }
    this.asked.set(view_id, CARDS)
    await this.hooks.reload(view_id)
    this.hooks.say(`${this.hooks.title(view_id)} is back to its cards.`)
  }
}
