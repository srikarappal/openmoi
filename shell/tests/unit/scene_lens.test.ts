import { readFileSync } from "node:fs"
import path from "node:path"
import type { JSDOM } from "jsdom"
import { describe, expect, it } from "vitest"
import { synthetic_item as view_item } from "../../src/shared/fixtures"
import type { SceneInfo } from "../../src/shared/types"
import { run_lens } from "./lens_contract"

const SCENE_LENS = readFileSync(path.resolve(__dirname, "..", "..", "..", "lenses", "scene", "scene.html"), "utf-8")
const ABOUT: SceneInfo = { index: 1, total: 3, view: "Morning", points: ["A first point", "A second point"] }
const PICTURED = view_item("a", { title: "Rockets", image_url: "https://i.example/a.jpg", author_name: "Maya Chen" })
const PLAIN = view_item("b", { title: "Words only" })

function text_of(document: Document, id: string): string {
  return document.getElementById(id)?.textContent ?? ""
}

// Which parts of the page are laid out at all: a layer of a film shows its own and nothing else.
function shown(dom: JSDOM): string[] {
  const view = dom.window
  const parts = ["#scene", "#footer", "#film .plate", "#film .said", "#film .scrim", "#film .wide.top", "#film .credits"]
  return parts.filter((selector) => {
    let node: Element | null = view.document.querySelector(selector)
    while (node) {
      if (view.getComputedStyle(node).display === "none") return false
      node = node.parentElement
    }
    return true
  })
}

describe("scene lens", () => {
  it("draws a whole scene for a poster: the view, the heading, its points and its pictures", () => {
    const { dom, moi } = run_lens(SCENE_LENS)
    moi.scene([PICTURED, PLAIN], "Three launches in a year", ABOUT)
    const document = dom.window.document
    expect(document.body.dataset.layer).toBe("whole")
    expect(shown(dom)).toEqual(["#scene", "#footer"])
    expect([text_of(document, "kicker"), text_of(document, "heading"), text_of(document, "count")]).toEqual(["Morning", "Three launches in a year", "2 / 3"])
    expect(Array.from(document.querySelectorAll("#points li"), (node) => node.textContent)).toEqual(ABOUT.points)
    expect(document.querySelectorAll("#pictures figure img")).toHaveLength(1)
    expect(document.getElementById("scene")?.classList.contains("pictured")).toBe(true)
  })

  it("draws a film's words on nothing: the line, the view and whose words they are, with no picture", () => {
    const { dom, moi } = run_lens(SCENE_LENS)
    moi.scene([PICTURED], "Three launches in a year", { ...ABOUT, layer: "words", by: ["Maya Chen", "X"] })
    const document = dom.window.document
    expect(document.body.dataset.layer).toBe("words")
    expect(shown(dom)).toEqual(["#film .said", "#film .scrim", "#film .wide.top"])
    expect([text_of(document, "film_view"), text_of(document, "line"), text_of(document, "by_name"), text_of(document, "by_from")]).toEqual(["Morning", "Three launches in a year", "Maya Chen", "X"])
    expect(document.querySelectorAll("#film img")).toHaveLength(0)
    // The item still has its element, as in any lens.
    expect(document.querySelector("#film [data-item-id='a']")).not.toBeNull()
    expect(document.getElementById("by")?.classList.contains("nobody")).toBe(false)
    moi.scene([], "A scene from nobody in particular ".repeat(3), { ...ABOUT, layer: "words", by: [] })
    expect(document.getElementById("by")?.classList.contains("nobody")).toBe(true)
    expect(document.getElementById("line")?.classList.contains("long")).toBe(true)
  })

  it("draws a plate as one picture alone, and a quiet ground when the scene has none", () => {
    const { dom, moi } = run_lens(SCENE_LENS)
    moi.scene([PICTURED], "Three launches in a year", { ...ABOUT, layer: "plate" })
    const document = dom.window.document
    expect(document.body.dataset.layer).toBe("plate")
    expect(shown(dom)).toEqual(["#film .plate"])
    expect(Array.from(document.querySelectorAll("#plate img"), (image) => image.getAttribute("src"))).toEqual(["https://i.example/a.jpg"])
    moi.scene([], "Words only", { ...ABOUT, layer: "plate" })
    expect(document.querySelectorAll("#plate img")).toHaveLength(0)
  })

  it("draws the card that closes a film: its title and how it was made", () => {
    const { dom, moi } = run_lens(SCENE_LENS)
    moi.scene([], "Morning in brief", { ...ABOUT, index: 3, layer: "credits", credits: ["Made from 5 sources", "a film by openMoi"] })
    const document = dom.window.document
    expect(document.body.dataset.layer).toBe("credits")
    expect(shown(dom)).toEqual(["#film .credits"])
    expect(Array.from(document.querySelectorAll("#credits > *"), (node) => node.textContent)).toEqual(["Morning in brief", "Made from 5 sources", "a film by openMoi"])
  })

  it("goes back to a whole scene after a film layer, as one page draws them all in turn", () => {
    const { dom, moi } = run_lens(SCENE_LENS)
    moi.scene([PICTURED], "A line", { ...ABOUT, layer: "words", by: ["Maya Chen", "X"] })
    moi.scene([PICTURED], "A poster", ABOUT)
    expect(dom.window.document.body.dataset.layer).toBe("whole")
    expect(text_of(dom.window.document, "heading")).toBe("A poster")
  })
})
