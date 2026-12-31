import { describe, expect, it, vi } from "vitest"
import { OpenForms } from "../../src/main/open_forms"
import type { FormAsk, LensKind, Sheet } from "../../src/shared/types"
import { Tracked } from "./tracked"

function ask_of(kind: FormAsk["kind"], words: string, stale = false, language = ""): FormAsk {
  return { kind, words, language, made_for: kind === "open" ? "ask1" : "", stale }
}

function make_forms(answers: FormAsk[], own = "", own_language = "") {
  const brain = {
    form_ask: vi.fn(async () => answers.shift() as FormAsk),
    set_language: vi.fn(async (_view_id: string, language: string) => language),
    form_sheet: vi.fn(async (): Promise<Sheet> => ({ script: null })),
  }
  const { labels, track } = new Tracked()
  const hooks = {
    say: vi.fn(),
    title: (view_id: string) => (view_id === "feed" ? "Feed" : view_id),
    own: vi.fn(() => own),
    language: vi.fn(() => own_language),
    kind: vi.fn((view_id: string): LensKind => (view_id.startsWith("site_") ? "listing" : "feed")),
    item_ids: vi.fn((view_id: string) => (view_id.startsWith("site_") ? ["p1", "p2"] : [])),
    make: vi.fn(),
    write: vi.fn(async () => {}),
    reload: vi.fn(async () => {}),
    redraw: vi.fn(async () => {}),
    send_sheet: vi.fn(),
    track,
    labels,
  }
  return { forms: new OpenForms(brain, hooks), brain, hooks }
}

function said(hooks: { say: ReturnType<typeof vi.fn> }): string[] {
  return hooks.say.mock.calls.map((call) => String(call[0]))
}

describe("OpenForms", () => {
  it("sends a form openMoi makes by its own steps to the maker and draws nothing", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("made", "a two minute video")])
    await forms.ask("feed", "a two minute video")
    expect(brain.form_ask).toHaveBeenCalledWith("feed", "feed", "a two minute video")
    expect(hooks.make).toHaveBeenCalledWith("feed", "a two minute video", [])
    expect(hooks.reload).not.toHaveBeenCalled()
    expect(forms.of("feed")).toBeUndefined()
  })

  it("has the lens of a new form written, and shows the view that way only once it went live", async () => {
    const { forms, hooks } = make_forms([ask_of("open", "a newspaper", true)])
    await forms.ask("feed", "a newspaper")
    expect(hooks.write).toHaveBeenCalledWith("feed", "feed", "ask1", "a newspaper")
    expect(hooks.reload).not.toHaveBeenCalled()
    expect(forms.of("feed")).toBeUndefined()
    await forms.written("feed", "a newspaper")
    expect(forms.of("feed")).toBe("a newspaper")
    expect(hooks.reload).toHaveBeenCalledWith("feed", "feed")
    expect(said(hooks)).toEqual(["Feed is drawn as a newspaper now. /as cards goes back."])
  })

  it("shows a form whose lens is kept at once, with nothing written", async () => {
    const { forms, hooks } = make_forms([ask_of("open", "a newspaper")])
    await forms.ask("feed", "a newspaper")
    expect(hooks.write).not.toHaveBeenCalled()
    expect(hooks.reload).toHaveBeenCalledTimes(1)
    expect(forms.of("feed")).toBe("a newspaper")
    expect(said(hooks)).toEqual(["Feed is drawn as a newspaper now. /as cards goes back."])
  })

  it("goes back to the cards, and says so when the cards are what is shown", async () => {
    const { forms, hooks } = make_forms([ask_of("cards", "cards"), ask_of("open", "a table"), ask_of("cards", "cards"), ask_of("cards", "cards")])
    await forms.ask("feed", "cards")
    expect(hooks.reload).not.toHaveBeenCalled()
    expect(said(hooks)[0]).toMatch(/^Feed shows its cards already\. Ask for any other form by name: \/as a newspaper, \/as a table, \/as flashcards, \/as Spanish/)
    await forms.ask("feed", "a table")
    await forms.ask("feed", "cards")
    expect(forms.of("feed")).toBe("cards")
    expect(hooks.reload).toHaveBeenCalledTimes(2)
    expect(said(hooks).at(-1)).toBe("Feed is back to its cards.")
    await forms.ask("feed", "cards")
    expect(hooks.reload).toHaveBeenCalledTimes(2)
  })

  it("lets you ask for the cards of a view whose own file names a form", async () => {
    const { forms, hooks } = make_forms([ask_of("cards", "cards")], "A newspaper")
    await forms.ask("feed", "cards")
    expect(forms.of("feed")).toBe("cards")
    expect(hooks.reload).toHaveBeenCalledWith("feed", "feed")
    expect(said(hooks)).toEqual(["Feed is back to its cards."])
  })

  it("has the lens of a view's own form written the first time the view says it has none", async () => {
    const { forms, brain, hooks } = make_forms([])
    await forms.standing("morning", "A newspaper", "ask9")
    expect(hooks.write).toHaveBeenCalledWith("morning", "feed", "ask9", "A newspaper")
    expect(brain.form_ask).not.toHaveBeenCalled()
  })

  it("shows the cards in a language you name, and gives the view's own words back with the cards", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("cards", "Spanish", false, "Spanish"), ask_of("cards", "cards")])
    await forms.ask("feed", "Spanish")
    expect(brain.set_language).toHaveBeenCalledExactlyOnceWith("feed", "Spanish")
    // Only the words change: the lens stays and the items are drawn again.
    expect(hooks.redraw).toHaveBeenCalledExactlyOnceWith("feed")
    expect(hooks.reload).not.toHaveBeenCalled()
    expect(forms.of("feed")).toBeUndefined()
    expect(said(hooks)).toEqual(["Feed is shown in Spanish now, a few cards at a time. /as cards goes back."])
    await forms.ask("feed", "cards")
    expect(brain.set_language).toHaveBeenLastCalledWith("feed", "")
    expect(hooks.redraw).toHaveBeenCalledTimes(2)
    expect(said(hooks).at(-1)).toBe("Feed is back to its cards, in its own words.")
  })

  it("takes a form and a language from one ask, and keeps the language when only the form changes", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("open", "a newspaper", false, "Spanish"), ask_of("open", "a table"), ask_of("cards", "cards")])
    await forms.ask("feed", "a newspaper in Spanish")
    expect(brain.set_language).toHaveBeenCalledExactlyOnceWith("feed", "Spanish")
    expect(said(hooks).at(-1)).toBe("Feed is drawn as a newspaper now, in Spanish. /as cards goes back.")
    await forms.ask("feed", "a table")
    expect(brain.set_language).toHaveBeenCalledTimes(1)
    expect(said(hooks).at(-1)).toBe("Feed is drawn as a table now, in Spanish. /as cards goes back.")
    await forms.ask("feed", "cards")
    expect(brain.set_language).toHaveBeenLastCalledWith("feed", "")
    expect(hooks.reload).toHaveBeenCalledTimes(3)
    expect(said(hooks).at(-1)).toBe("Feed is back to its cards, in its own words.")
  })

  it("gives a view whose own file names a language its own words back when you ask for the cards", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("cards", "cards")], "", "Spanish")
    await forms.ask("feed", "cards")
    expect(brain.set_language).toHaveBeenCalledExactlyOnceWith("feed", "")
    expect(hooks.redraw).toHaveBeenCalledTimes(1)
    expect(said(hooks)).toEqual(["Feed is back to its cards, in its own words."])
  })

  it("leaves the language to the script when the form is one openMoi makes", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("made", "a two minute audio in Portuguese", false, "Portuguese")])
    await forms.ask("feed", "a two minute audio in Portuguese")
    expect(hooks.make).toHaveBeenCalledWith("feed", "a two minute audio in Portuguese", [])
    expect(brain.set_language).not.toHaveBeenCalled()
  })

  it("on a page you turned into your own, asks by that page's kind and makes a form of its items only", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("made", "a digest"), ask_of("open", "one honest table", true), ask_of("open", "one honest table")])
    await forms.ask("site_shop.example", "a digest")
    expect(brain.form_ask).toHaveBeenLastCalledWith("site_shop.example", "listing", "a digest")
    expect(hooks.make).toHaveBeenCalledWith("site_shop.example", "a digest", ["p1", "p2"])
    await forms.ask("site_shop.example", "one honest table")
    expect(hooks.write).toHaveBeenCalledWith("site_shop.example", "listing", "ask1", "one honest table")
    await forms.ask("site_shop.example", "one honest table")
    expect(hooks.reload).toHaveBeenCalledWith("site_shop.example", "listing")
  })

  it("hands a form's lens what was written for it after a drawing, and nothing to cards or a form that asked for nothing", async () => {
    const { forms, brain, hooks } = make_forms([ask_of("open", "flashcards"), ask_of("cards", "cards")])
    await forms.sheet("feed")
    expect(brain.form_sheet).not.toHaveBeenCalled()
    await forms.ask("feed", "flashcards")
    const sheet: Sheet = { script: { title: "Feed as flashcards", scenes: [{ heading: "Why?", narration: "Because.", points: [], item_ids: ["a"] }] } }
    brain.form_sheet.mockResolvedValueOnce(sheet)
    await forms.sheet("feed")
    expect(brain.form_sheet).toHaveBeenCalledWith("feed", "feed", "flashcards", [])
    expect(hooks.send_sheet).toHaveBeenCalledExactlyOnceWith("feed", sheet)
    // The first ask may take a model and says so; the next ones give back what is kept, quietly.
    expect(hooks.labels).toEqual(["Writing flashcards for Feed"])
    await forms.sheet("feed")
    expect(hooks.labels).toHaveLength(1)
    expect(hooks.send_sheet).toHaveBeenCalledTimes(1)
    await forms.ask("feed", "cards")
    await forms.sheet("feed")
    expect(brain.form_sheet).toHaveBeenCalledTimes(2)
  })

  it("hands the lens of a view's own form its script too, of a mined page's items when that is what is shown", async () => {
    const { forms, brain } = make_forms([], "Flashcards")
    await forms.sheet("site_school.example")
    expect(brain.form_sheet).toHaveBeenCalledWith("site_school.example", "listing", "Flashcards", ["p1", "p2"])
  })

  it("keeps what each view is drawn as apart", async () => {
    const { forms } = make_forms([ask_of("open", "a newspaper"), ask_of("open", "a table")])
    await forms.ask("feed", "a newspaper")
    await forms.ask("mail", "a table")
    expect([forms.of("feed"), forms.of("mail"), forms.of("other")]).toEqual(["a newspaper", "a table", undefined])
  })
})
