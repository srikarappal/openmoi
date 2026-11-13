// Scenario 1 on real sites, Editions: openMoi reads your X, Reddit, YouTube and the news through your own Chrome
// before the edition is due, your rules keep 15 items, the edition comes out, it has a last item, and nothing more
// comes until the next one.
import { expect, test } from "@playwright/test"
import { clock_label, clock_of, minute_after } from "../e2e/scenarios/kit"
import { Director } from "./director"

test("scenario 1: an edition of your real feeds is read ahead, comes out with 15 items and then ends", async () => {
  const edition = minute_after(Number(process.env.MOI_EDITION_IN ?? 300))
  const evening = new Date(edition.getTime() + 11 * 3_600_000)
  const morning = [
    "# Morning",
    "",
    "## Sources",
    "* X home timeline",
    "* Page: https://www.reddit.com/",
    "* YouTube: @veritasium, @3blue1brown",
    "* RSS: https://feeds.arstechnica.com/arstechnica/index",
    "* RSS: https://www.theverge.com/rss/index.xml",
    "",
    "## Rules",
    "* No crypto.",
    "* No sponsored posts or ads.",
    "* Hide rage bait.",
    "",
    "## Time",
    `* Editions at ${clock_of(edition)} and ${clock_of(evening)}.`,
    "* Each edition has 15 items.",
    "",
  ].join("\n")
  const director = await Director.open({ name: "01_editions", title: "1. Editions", views: { morning } })
  const { film } = director
  try {
    const out = clock_label(edition)
    await director.say(`A morning paper made of your own feeds. It is before ${out}, when the next edition is due.`)
    await director.chrome_connected()
    await director.zoom_on(director.chrome.locator(".relay.on"), 120)
    await director.say("openMoi reads through your own Chrome, signed in as you.")
    await director.wide()
    await director.wait_for(
      `It reads X, Reddit, YouTube and the news ahead of time, at a person's pace.`,
      () => director.lens_text(),
      (text) => text.includes(`The ${out} edition is being read now. It comes out at ${out}.`),
      120_000,
    )
    await director.zoom_lens(`document.getElementById("footer")`, 140)
    await film.look()
    await film.still("01_a_before.png")
    await film.zoom(await director.panel())
    await director.say("The side panel says what it is reading right now.")
    await film.still("01_b_reading.png")
    await director.wide()
    await director.wait_for(`Nothing to scroll until ${out}.`, () => director.cards(), (count) => count > 0, 25 * 60_000)
    await director.say(`${out}: the edition is out.`)
    await film.still("01_c_edition.png")
    const count = await director.cards()
    expect(count).toBeGreaterThan(0)
    expect(count).toBeLessThanOrEqual(15)
    await director.zoom_lens(`document.querySelector("[data-item-id]")`, 60)
    await director.say(`Your rules chose ${count} items: no crypto, no ads, no rage bait.`)
    await director.wide()
    for (let step = 0; step < 4; step++) await director.scroll(700)
    await director.harness.in_lenses(`window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" })`)
    await film.look(1_400)
    await director.zoom_lens(`document.getElementById("footer")`, 140)
    await director.say("The edition has a last item. There is no endless scroll.")
    expect(await director.lens_text()).toContain(`That is all of the ${out} edition. The next one comes out at ${clock_label(evening)}.`)
    await film.still("01_d_end.png")
    await director.wide()
    await film.click(director.chrome.locator("button.action", { hasText: "Refresh" }))
    await director.say(`Refresh brings nothing more until ${clock_label(evening)}.`)
    await film.look(3_000)
    expect(await director.cards()).toBe(count)
    await film.still("01_e_refresh.png")
  } finally {
    console.log(`side panel at the end:\n${await director.said().catch(() => "")}`)
    await director.close()
  }
})
