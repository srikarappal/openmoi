// Shared by the scenario tests: fake social sites on their own hosts and times of day on this machine's clock.
import type { FakeWorld } from "../harness"

// A fake social site's feed page on its own host (instagram.localhost resolves to this machine in Chromium), so each
// site is its own source. The set picks which posts it serves (fixtures/pages/social_data/<set>/<net>.json).
export function site(world: FakeWorld, net: string, set = "home"): string {
  const page = new URL(world.base_url)
  return `http://${net}.localhost:${page.port}/${set === "home" ? "" : `?set=${set}`}`
}

// A time of day as openMoi shows it (1:45 PM).
export function clock_label(moment: Date): string {
  return moment.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
}

// A time of day as a Time line writes it (7:05), from a moment.
export function clock_of(moment: Date): string {
  return `${moment.getHours()}:${String(moment.getMinutes()).padStart(2, "0")}`
}

// The start of the minute that begins at least `seconds` from now.
export function minute_after(seconds: number): Date {
  const moment = new Date(Date.now() + seconds * 1000)
  moment.setSeconds(0, 0)
  moment.setMinutes(moment.getMinutes() + 1)
  return moment
}
