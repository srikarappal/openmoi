// Scenario 1, Editions: openMoi reads X, Instagram and LinkedIn before the edition is due, your rules keep 15 items,
// the edition comes out, it has a last item, and nothing more comes until the next one.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "../harness"
import { Recorder } from "../recorder"
import { clock_label, clock_of, minute_after, site } from "./kit"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("scenario 1: an edition is read ahead, comes out with 15 items your rules kept and then ends", async () => {
  test.setTimeout(300_000)
  const edition = minute_after(45)
  const evening = new Date(edition.getTime() + 11 * 3_600_000)
  const morning = [
    "# Morning",
    "",
    "## Sources",
    `* Page: ${site(world, "x")}`,
    `* Page: ${site(world, "instagram")}`,
    `* Page: ${site(world, "linkedin")}`,
    "",
    "## Rules",
    "* No crypto.",
    "* No sponsored.",
    "* Hide rage bait.",
    "",
    "## Time",
    `* Editions at ${clock_of(edition)} and ${clock_of(evening)}.`,
    "* Each edition has 15 items.",
    "",
  ].join("\n")
  const harness = await Harness.launch(world, { views: { morning }, env: { MOI_MINUTE_MS: "2000" } })
  const recorder = new Recorder(harness, "01_editions", "1. Editions")
  try {
    const out = clock_label(edition)
    await recorder.say(`It is before ${out}. openMoi reads X, Instagram and LinkedIn for the ${out} edition.`)
    await eventually(
      () => harness.last_lens_text(),
      (text) => text.includes(`The ${out} edition is being read now. It comes out at ${out}.`),
    )
    await recorder.still("01_a_before.png")
    const cards = () => harness.in_lenses<number>(`document.querySelectorAll("[data-item-id]").length`).then((counts) => Math.max(0, ...counts))
    await recorder.quickly(() => eventually(cards, (count) => count > 0, 200_000))
    await recorder.say(`${out}: the edition is out. Your rules kept 15 of 36 posts.`)
    expect(await cards()).toBe(15)
    // No card of what the rules hide; the line at the top names the rules themselves and is not a card.
    const text = (await harness.in_lenses<string>(`document.getElementById("items")?.innerText ?? ""`)).at(-1) ?? ""
    for (const hidden of ["crypto", "Sponsored", "furious", "Outrage"]) expect(text).not.toContain(hidden)
    await recorder.still("01_b_edition.png")
    await harness.in_lenses(`window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" })`)
    await recorder.say("The edition has a last item.")
    await expect(harness.chrome.locator(".notice", { hasText: "That is all of the" })).toBeVisible({ timeout: 30_000 })
    await recorder.say(`Nothing more until ${clock_label(evening)}.`)
    expect(await harness.last_lens_text()).toContain(`That is all of the ${out} edition. The next one comes out at ${clock_label(evening)}.`)
    await recorder.still("01_c_end.png")
    await harness.chrome.locator(".refresh, [title='Refresh']").first().click().catch(() => undefined)
    await recorder.look(3_000)
    expect(await cards()).toBe(15)
  } finally {
    await recorder.save()
    await harness.close()
  }
})
