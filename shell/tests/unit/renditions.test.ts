import { describe, expect, it, vi } from "vitest"
import { RenditionMaker, missing_text, ready_text, type RenditionHooks } from "../../src/main/renditions"
import type { Studio } from "../../src/main/scenes"
import { createHash } from "node:crypto"
import { JSDOM } from "jsdom"
import { byte_range, clock, form_noun, is_spoken, rendition_title, stage_html, stage_url, MAX_RANGE_BYTES, SPOKEN_CSP, STAGE_CSP, STAGE_SCRIPT, STAGE_SCRIPT_HASH } from "../../src/shared/stage_doc"
import { parse_chat } from "../../src/shared/commands"
import type { Drawing, Rendition } from "../../src/shared/types"

const MADE_AT = "2026-12-27T20:00:00Z"
const DRAWING: Drawing = { lens: "<body></body>", width: 1280, height: 720, scenes: [{ index: 0, total: 1, view: "Morning", heading: "Rockets", points: [], items: [], file: "/work/scene_00.png" }] }

function rendition(update: Partial<Rendition> = {}): Rendition {
  return {
    rendition_id: "r1", view_id: "morning", title: "Morning", form: "video", label: "a video", words: "a two minute video", status: "working",
    step: "script", where: "brain", doing: "Writing the script", script: null, drawing: null, file: "", media_type: "", seconds: 0, made_at: MADE_AT,
    reused: false, problem: "", missing: null, ...update,
  }
}

const FILM = rendition({ status: "ready", step: null, where: null, doing: "", file: "/home/renditions/morning/20261227_120000_video.mp4", media_type: "video/mp4", seconds: 112 })

// A brain that walks a video through its steps, recording what it was asked.
function make_setup(states: Rendition[], listed: Rendition[] = []) {
  const asked: string[] = []
  const brain = {
    start_rendition: vi.fn(async (view_id: string, words: string) => {
      asked.push(`start ${view_id}: ${words}`)
      return states[0]
    }),
    rendition_step: vi.fn(async (_id: string, drawn: string[] = []) => {
      asked.push(`step ${drawn.join(",") || "brain"}`)
      return states[Math.min(brain.rendition_step.mock.calls.length, states.length - 1)]
    }),
    renditions: vi.fn(async () => listed),
    install_tool: vi.fn(async () => ({ installed: true, message: "ffmpeg is installed." })),
  }
  const studio: Studio = { draw: vi.fn(async () => ["scene_00.png"]) }
  const tracked: string[] = []
  const hooks = {
    track: vi.fn(async (label: string, work: () => Promise<unknown>) => {
      tracked.push(label)
      return work()
    }) as unknown as RenditionHooks["track"],
    title: () => "Morning",
    say: vi.fn(),
    notify: vi.fn(),
    retract: vi.fn(),
    play: vi.fn(),
  }
  let now = Date.parse(MADE_AT) + 60_000
  const maker = new RenditionMaker(brain, studio, hooks, () => now)
  return { maker, brain, studio, hooks, asked, tracked, later: (ms: number) => (now += ms) }
}

const STEPS = [
  rendition(),
  rendition({ step: "voice", doing: "Recording the voice" }),
  rendition({ step: "scenes", where: "shell", doing: "Drawing the scenes", drawing: DRAWING }),
  rendition({ step: "film", doing: "Putting the film together" }),
  FILM,
]

describe("making a view into another form", () => {
  it("asks the brain for each step, draws the one that is the lens engine's and puts the result on the stage", async () => {
    const { maker, studio, hooks, asked, tracked } = make_setup(STEPS)
    await maker.make("morning", "a two minute video")
    expect(asked).toEqual(["start morning: a two minute video", "step brain", "step brain", "step scene_00.png", "step brain"])
    expect(studio.draw).toHaveBeenCalledWith(DRAWING)
    // The side panel says what is going on at every step.
    expect(tracked).toEqual(["Writing the script for Morning", "Recording the voice for Morning", "Drawing the scenes for Morning", "Putting the film together for Morning"])
    expect(hooks.play).toHaveBeenCalledWith(FILM)
    expect(hooks.say).toHaveBeenCalledWith("The video of Morning is ready (1:52). The file is renditions/morning/20261227_120000_video.mp4.")
  })

  it("makes one at a time for a view: asking again meanwhile changes nothing", async () => {
    const { maker, brain } = make_setup(STEPS)
    await Promise.all([maker.make("morning", "a video"), maker.make("morning", "a video")])
    expect(brain.start_rendition).toHaveBeenCalledTimes(1)
  })

  it("says what went wrong and ends the brain's work when the drawing fails", async () => {
    const failed = rendition({ status: "failed", step: null, problem: "Writing the script did not work: the model is away" })
    const first = make_setup([failed])
    await first.maker.make("morning", "a digest")
    expect(first.hooks.notify).toHaveBeenCalledWith("Writing the script did not work: the model is away")
    expect(first.hooks.play).not.toHaveBeenCalled()

    const second = make_setup([STEPS[2], rendition({ status: "failed", step: null, problem: "The scenes are not all drawn." })])
    second.studio.draw = vi.fn(async () => {
      throw new Error("the scene page never got ready")
    })
    await second.maker.make("morning", "a video")
    expect(second.asked).toEqual(["start morning: a video", "step brain"])
    expect(second.hooks.notify).toHaveBeenCalledWith("Drawing the scenes did not work: the scene page never got ready")
  })

  it("prompts to install a missing tool, installs it on your yes and then makes what you asked for", async () => {
    const need = { name: "ffmpeg", what_for: "puts pictures and sound together as a video or an audio file", install: "brew install ffmpeg", can_install: true }
    const blocked = rendition({ status: "failed", step: null, missing: need, problem: "A video needs ffmpeg, which puts pictures and sound together as a video or an audio file. It is not on this Mac yet." })
    const { maker, brain, hooks } = make_setup([blocked])
    await maker.make("morning", "a video")
    expect(hooks.notify).toHaveBeenCalledWith(
      `${blocked.problem} openMoi can install it for you: it would run "brew install ffmpeg".`,
      { label: "Install ffmpeg", command: { type: "install_tool", tool: "ffmpeg", view_id: "morning", words: "a video" } },
      "tool:ffmpeg",
    )
    // Nothing is installed until you press the button.
    expect(brain.install_tool).not.toHaveBeenCalled()
    brain.start_rendition.mockResolvedValue(FILM)
    await maker.install("ffmpeg", "morning", "a video")
    expect(brain.install_tool).toHaveBeenCalledWith("ffmpeg")
    expect(hooks.retract).toHaveBeenCalledWith("tool:ffmpeg")
    expect(hooks.say).toHaveBeenCalledWith("ffmpeg is installed.")
    expect(hooks.play).toHaveBeenCalledWith(FILM)
    // Without Homebrew there is no button, only how to get it.
    expect(missing_text({ ...blocked, missing: { ...need, can_install: false } })).toBe(`${blocked.problem} Install it with "brew install ffmpeg" (Homebrew, from https://brew.sh), then ask again.`)
  })
})

describe("a form made ahead of its time", () => {
  it("is made and offered with a button, never put in front of you", async () => {
    const { maker, hooks, brain } = make_setup([FILM])
    await maker.ahead("morning", "a two minute video, ready at 8")
    expect(brain.start_rendition).toHaveBeenCalledExactlyOnceWith("morning", "a two minute video, ready at 8", [])
    expect(hooks.play).not.toHaveBeenCalled()
    expect(hooks.notify).toHaveBeenCalledExactlyOnceWith(expect.stringContaining("The video of Morning is ready"), { label: "Play", command: { type: "play_rendition", rendition_id: "r1" } }, "rendition:morning")
  })
})

describe("a form of some items only", () => {
  it("hands the brain the items named: one item from its card, or the items of a page you turned into your own", async () => {
    const { maker, brain } = make_setup([FILM])
    await maker.make("site_shop.example", "a digest", ["p1", "p2"])
    expect(brain.start_rendition).toHaveBeenCalledExactlyOnceWith("site_shop.example", "a digest", ["p1", "p2"])
  })
})

describe("a view whose Form section names a form", () => {
  it("offers a fresh one once, with a button and never puts it in front of you", async () => {
    const { maker, brain, hooks } = make_setup(STEPS, [FILM])
    await maker.ensure("morning", "a two minute video")
    await maker.ensure("morning", "a two minute video")
    // A view that keeps getting items is looked at once a minute at most.
    expect(brain.renditions).toHaveBeenCalledTimes(1)
    expect(brain.start_rendition).not.toHaveBeenCalled()
    expect(hooks.play).not.toHaveBeenCalled()
    expect(hooks.notify).toHaveBeenCalledTimes(1)
    expect(hooks.notify).toHaveBeenCalledWith(ready_text(FILM), { label: "Play", command: { type: "play_rendition", rendition_id: "r1" } }, "rendition:morning")
    maker.play("r1")
    expect(hooks.play).toHaveBeenCalledWith(FILM)
  })

  it("makes a new one when the last is old, or was asked for in other words", async () => {
    const stale = make_setup(STEPS, [FILM])
    stale.later(31 * 60_000)
    await stale.maker.ensure("morning", "a two minute video")
    expect(stale.brain.start_rendition).toHaveBeenCalledWith("morning", "a two minute video", [])
    expect(stale.hooks.play).not.toHaveBeenCalled()
    expect(stale.hooks.notify).toHaveBeenCalledWith(ready_text(FILM), expect.objectContaining({ label: "Play" }), "rendition:morning")
    const other = make_setup(STEPS, [FILM])
    await other.maker.ensure("morning", "audio")
    expect(other.brain.start_rendition).toHaveBeenCalledWith("morning", "audio", [])
  })
})

describe("the words about a rendition", () => {
  it("name the form, its length and the file", () => {
    expect([form_noun(FILM), rendition_title(FILM), clock(112), clock(59.6)]).toEqual(["video", "Video of Morning", "1:52", "1:00"])
    const digest = rendition({ status: "ready", form: "digest", label: "a digest", media_type: "text/markdown", seconds: 90, file: "/h/renditions/morning/x_digest.md", reused: true })
    expect(ready_text(digest)).toBe("The digest of Morning is ready. Nothing in the view changed since it was made, so this is the same one. The file is renditions/morning/x_digest.md.")
  })
})

describe("the stage's page", () => {
  const script = { title: "Morning <in> brief", scenes: [{ heading: "Rockets & <b>more</b>", narration: `He said "go" </script><script>alert(1)</script>`, points: ["<img src=x onerror=alert(1)>"], item_ids: [] }] }

  it("shows the file with the script under it and nothing an item wrote runs", () => {
    const page = stage_html({ ...FILM, script })
    expect(page).toContain(`<video controls autoplay playsinline src="media"></video>`)
    expect(page).toContain("Rockets &#38; &#60;b&#62;more&#60;/b&#62;")
    expect(page).not.toContain("<script")
    expect(page).not.toContain("<img src=x")
    expect(page).toContain(`content="default-src 'none'; media-src 'self'; img-src 'self'; style-src 'unsafe-inline'"`)
    expect(stage_html(rendition({ status: "ready", media_type: "audio/mp4", script }))).toContain(`<audio controls autoplay src="media"></audio>`)
    expect(stage_html(rendition({ status: "ready", media_type: "image/png", script }))).toContain(`<img alt="" src="media">`)
    const digest = stage_html(rendition({ status: "ready", media_type: "text/markdown", script }))
    expect(digest).not.toMatch(/<video|<audio|<img/)
    expect(stage_url("a/b")).toBe("moi-stage://rendition/a%2Fb/")
  })

  it("runs one script for something spoken, the host's own, let through by its hash and by nothing else", () => {
    expect(STAGE_SCRIPT_HASH).toBe(`sha256-${createHash("sha256").update(STAGE_SCRIPT).digest("base64")}`)
    expect(SPOKEN_CSP).toBe(`${STAGE_CSP}; script-src '${STAGE_SCRIPT_HASH}'`)
    const spoken = rendition({ status: "ready", media_type: "audio/mp4", seconds: 9, script, starts: [0], wave: [0, 40, 100, 250, -3] })
    const page = stage_html(spoken)
    expect(is_spoken(spoken)).toBe(true)
    expect(page).toContain(`content="${SPOKEN_CSP}"`)
    // Exactly one script, and it is the host's, whatever the items said.
    expect(page.match(/<script/g)).toHaveLength(1)
    expect(page).toContain(`<script>${STAGE_SCRIPT}</script></body>`)
    expect(page).not.toContain("alert(1)</script>")
    // The wave: one bar a number, never shorter than a sliver or taller than the box.
    expect(page).toContain(`<div class="wave" aria-hidden="true"><i style="height:4%"></i><i style="height:40%"></i><i style="height:100%"></i><i style="height:100%"></i><i style="height:4%"></i></div><audio`)
    // Times that do not match the scenes, or none at all: the page as it always was, with no script.
    for (const plain of [rendition({ status: "ready", media_type: "audio/mp4", script }), rendition({ status: "ready", media_type: "audio/mp4", script, starts: [0, 4] }), rendition({ status: "ready", media_type: "text/markdown", script, starts: [0] })]) {
      expect(is_spoken(plain)).toBe(false)
      expect(stage_html(plain)).not.toContain("<script")
      expect(stage_html(plain)).toContain(`content="${STAGE_CSP}"`)
    }
    // A film has its pictures: it gets the words in time, and no wave.
    expect(stage_html({ ...FILM, script, starts: [0], wave: [10, 20] })).not.toContain(`class="wave"`)
  })

  it("lights the words as the voice reaches them, the scene it is in and the wave behind it", () => {
    const two = { title: "Morning", scenes: [{ heading: "First", narration: "one two three four", points: [], item_ids: [] }, { heading: "Second", narration: "five six", points: [], item_ids: [] }] }
    const dom = new JSDOM(stage_html(rendition({ status: "ready", media_type: "audio/mp4", seconds: 10, script: two, starts: [0, 6], wave: [10, 20, 30, 40] })), { runScripts: "outside-only" })
    const document = dom.window.document
    const media = document.querySelector("audio") as HTMLAudioElement
    let played = 0
    Object.defineProperty(media, "duration", { value: 10 })
    Object.defineProperty(media, "currentTime", { get: () => played, set: (value: number) => (played = value) })
    media.play = async () => {}
    dom.window.eval(STAGE_SCRIPT)
    const said = () => Array.from(document.querySelectorAll("p span.said"), (word) => word.textContent)
    const now = () => Array.from(document.querySelectorAll("section.now h2"), (heading) => heading.textContent)
    const bars = () => document.querySelectorAll(".wave i.played").length
    expect([said(), now(), bars()]).toEqual([[], ["First"], 0])
    played = 3
    media.dispatchEvent(new dom.window.Event("timeupdate"))
    expect([said(), now(), bars()]).toEqual([["one", "two"], ["First"], 2])
    played = 8
    media.dispatchEvent(new dom.window.Event("timeupdate"))
    expect([said(), now(), bars()]).toEqual([["five"], ["Second"], 4])
    // A click on a scene goes to where it starts.
    ;(document.querySelectorAll("section")[0] as HTMLElement).click()
    expect(played).toBe(0)
    ;(document.querySelectorAll("section")[1] as HTMLElement).click()
    expect(played).toBe(6)
  })

  it("gives a player the part of the file it asks for", () => {
    expect(byte_range(null, 1000)).toEqual({ start: 0, end: 999 })
    expect(byte_range("bytes=0-", 1000)).toEqual({ start: 0, end: 999 })
    expect(byte_range("bytes=200-299", 1000)).toEqual({ start: 200, end: 299 })
    expect(byte_range("bytes=-100", 1000)).toEqual({ start: 900, end: 999 })
    expect(byte_range("bytes=0-", MAX_RANGE_BYTES * 3)).toEqual({ start: 0, end: MAX_RANGE_BYTES - 1 })
    expect(byte_range("bytes=1000-", 1000)).toBeNull()
    expect(byte_range("bytes=5-2", 1000)).toBeNull()
    expect(byte_range("items=0-5", 1000)).toBeNull()
    expect(byte_range("bytes=0-", 0)).toBeNull()
  })
})

describe("asking in the chat", () => {
  it("/as takes the form in your own words; /allow knows the inbox", () => {
    expect(parse_chat("/as a two minute video for a ten year old")).toEqual({ kind: "as", words: "a two minute video for a ten year old" })
    expect(parse_chat("/as").kind).toBe("error")
    expect(parse_chat("/allow inbox")).toEqual({ kind: "allow", capability: "inbox" })
  })
})
