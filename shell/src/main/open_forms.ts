// Any form you ask for by name (/as a newspaper, /as a table, /as flashcards): how a view is drawn, not something
// made from it. The first time, the model writes a lens for that form and view, the gates test it and the brain keeps
// it; from then on asking again only loads it, with no model at all. A view's own Form section can name one too, and
// is then how the view opens. An ask may name a language as well (/as Spanish, /as a newspaper in Spanish): the
// view's words are then written in it, a few cards at a time.
import type { LensKind, Sheet } from "../shared/types"
import type { Track } from "./activity"
import type { BrainClient } from "./brain"

const CARDS = "cards"

export interface OpenFormHooks {
  say(text: string): void
  // The view's name as you wrote it.
  title(view_id: string): string
  // The open form the view's own file names, as last read; empty when it names none.
  own(view_id: string): string
  // The language the view was last shown in, when not its own.
  language(view_id: string): string
  // What the view shows: a feed, or a page you turned into your own (a listing, an article), whose items are the
  // ones on that page and nothing else.
  kind(view_id: string): LensKind
  item_ids(view_id: string): string[]
  // A form openMoi makes by its own steps (a video, a digest) goes to the maker, of these items when any are named.
  make(view_id: string, words: string, item_ids: string[]): void
  // Writes the lens for a form through every gate; written() hears when it went live.
  write(view_id: string, kind: LensKind, made_for: string, words: string): Promise<void>
  // Loads the view's lens again, as it is drawn now.
  reload(view_id: string, kind: LensKind): Promise<void>
  // Hands the view's lens what was written for it.
  send_sheet(view_id: string, sheet: Sheet): void
  track: Track
  // Draws the view's items again in the lens it has.
  redraw(view_id: string): Promise<void>
}

export class OpenForms {
  // What you asked each view to be drawn as since openMoi started ("cards" for its cards). A view not here follows
  // its own file.
  private readonly asked = new Map<string, string>()
  // The language you asked each view to be shown in since openMoi started; empty for its own words.
  private readonly spoken = new Map<string, string>()
  // The forms whose script was asked for once already: the first ask may take a model, so it shows in the status
  // line; later ones mostly give back what is kept and stay quiet.
  private readonly sheeted = new Set<string>()

  constructor(
    private readonly brain: Pick<BrainClient, "form_ask" | "set_language" | "form_sheet">,
    private readonly hooks: OpenFormHooks,
  ) {}

  // What the view's lens is loaded as: your last ask, or nothing, for the view's own file to decide.
  of(view_id: string): string | undefined {
    return this.asked.get(view_id)
  }

  // You asked for the view in some form (/as). A language in the ask changes only the language and a form only the
  // form; cards alone is the view as it comes, in its own words.
  async ask(view_id: string, words: string): Promise<void> {
    const kind = this.hooks.kind(view_id)
    const ask = await this.brain.form_ask(view_id, kind, words)
    if (ask.kind === "made") {
      this.hooks.make(view_id, words, this.hooks.item_ids(view_id))
      return
    }
    if (ask.kind === CARDS && !ask.language) {
      await this.cards(view_id)
      return
    }
    if (ask.language) this.spoken.set(view_id, await this.brain.set_language(view_id, ask.language))
    if (ask.kind === CARDS) {
      await this.hooks.redraw(view_id)
      this.hooks.say(`${this.hooks.title(view_id)} is shown in ${ask.language} now, a few cards at a time. /as cards goes back.`)
    } else if (ask.stale) await this.hooks.write(view_id, kind, ask.made_for, ask.words)
    else await this.show(view_id, ask.words)
  }

  // The view was drawn: when it is drawn in a form whose lens asked for a script, the lens gets it. The brain
  // writes one only when the items changed, so most asks cost no model.
  async sheet(view_id: string): Promise<void> {
    const words = this.asked.get(view_id) ?? this.hooks.own(view_id)
    if (!words || words === CARDS) return
    const key = `${view_id}\0${words}`
    const fetch = () => this.brain.form_sheet(view_id, this.hooks.kind(view_id), words, this.hooks.item_ids(view_id))
    const sheet = this.sheeted.has(key) ? await fetch() : await this.hooks.track(`Writing ${words} for ${this.hooks.title(view_id)}`, fetch)
    this.sheeted.add(key)
    if (sheet.script) this.hooks.send_sheet(view_id, sheet)
  }

  // The view's own Form section names a form whose lens is not written yet.
  standing(view_id: string, words: string, made_for: string): Promise<void> {
    return this.hooks.write(view_id, this.hooks.kind(view_id), made_for, words)
  }

  // A form's lens went live: the view is drawn by it from here on.
  written(view_id: string, words: string): Promise<void> {
    return this.show(view_id, words)
  }

  private async show(view_id: string, words: string): Promise<void> {
    this.asked.set(view_id, words)
    await this.hooks.reload(view_id, this.hooks.kind(view_id))
    const language = this.language(view_id)
    this.hooks.say(`${this.hooks.title(view_id)} is drawn as ${words} now${language ? `, in ${language}` : ""}. /as cards goes back.`)
  }

  // The language a view is shown in: the one you asked for, else the one it was last shown in (its file may name one).
  private language(view_id: string): string {
    return this.spoken.get(view_id) ?? this.hooks.language(view_id)
  }

  // Back to the view as it comes: its cards, in its own words.
  private async cards(view_id: string): Promise<void> {
    const shown = this.asked.get(view_id) ?? this.hooks.own(view_id)
    const drawn = Boolean(shown) && shown !== CARDS
    const language = this.language(view_id)
    if (!drawn && !language) {
      this.hooks.say(`${this.hooks.title(view_id)} shows its cards already. Ask for any other form by name: /as a newspaper, /as a table, /as flashcards, /as Spanish, or /as a digest, audio, a video or a poster.`)
      return
    }
    if (language) this.spoken.set(view_id, await this.brain.set_language(view_id, ""))
    this.asked.set(view_id, CARDS)
    if (drawn) await this.hooks.reload(view_id, this.hooks.kind(view_id))
    else await this.hooks.redraw(view_id)
    this.hooks.say(`${this.hooks.title(view_id)} is back to its cards${language ? ", in its own words" : ""}.`)
  }
}
