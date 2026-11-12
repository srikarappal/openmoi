// Scenario 2, You missed nothing: openMoi follows a newest first Following feed down to the last post it read before
// and says that nothing else came since, so you can stop because you know.
import { expect, test } from "@playwright/test"
import { FakeWorld, Harness, eventually } from "../harness"
import { Recorder } from "../recorder"
import { site } from "./kit"

let world: FakeWorld

test.beforeAll(async () => {
  world = await FakeWorld.start()
})

test.afterAll(() => world.stop())

test("scenario 2: a Following feed is read down to the last post you saw, and openMoi says nothing was missed", async () => {
  test.setTimeout(240_000)
  const friends = `# Friends\n\n## Sources\n* Page: ${site(world, "following")} (newest first)\n`
  const harness = await Harness.launch(world, { views: { friends } })
  const recorder = new Recorder(harness, "02_missed_nothing", "2. You missed nothing")
  const posts = () => harness.in_lenses<number>(`document.querySelectorAll("[data-item-id]").length`).then((counts) => Math.max(0, ...counts))
  try {
    await recorder.say("Your Following feed, newest first. openMoi reads it to the end the first time.")
    await eventually(posts, (count) => count === 11, 60_000)
    await recorder.still("02_a_first.png")
    await harness.in_lenses(`window.scrollTo({ top: document.body.scrollHeight, behavior: "smooth" })`)
    await recorder.say("You read it all. Later, three new posts arrive on the site.")
    await harness.in_lenses(`window.scrollTo({ top: 0 })`)
    await harness.chrome.locator("button.action", { hasText: "Refresh" }).click()
    await recorder.say("You come back. openMoi reads down to the last post it read before, and stops there.")
    await eventually(() => harness.last_lens_text(), (text) => text.includes("We are hiring a second baker") && text.includes("Bought the cargo bike"), 60_000)
    const notice = harness.chrome.locator(".notice", { hasText: "Nothing missed" })
    await expect(notice).toContainText(/Nothing missed: everything new on following\.localhost since .+ is in this view\./, { timeout: 30_000 })
    expect(await posts()).toBe(14)
    // What is new is on top, not under what you had already read.
    const order = (await harness.in_lenses<string[]>(`Array.from(document.querySelectorAll("[data-item-id]"), (node) => node.innerText).slice(0, 3)`)).flat()
    expect(order.every((text) => /second baker|university news desk|cargo bike\. First trip/.test(text))).toBe(true)
    await recorder.say("Three new posts, and proof that there is nothing else. You can stop.")
    await recorder.still("02_b_nothing_missed.png")
  } finally {
    await recorder.save()
    await harness.close()
  }
})
