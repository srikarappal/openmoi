import { afterEach, describe, expect, it, vi } from "vitest"
import type { BrainClient } from "../../src/main/brain"
import { Scheduler } from "../../src/main/scheduler"
import type { ContentWanted, PageSource, ViewSchedule } from "../../src/shared/types"

const SEVEN = "2026-11-10T07:00:00Z"
const SIX_PM = "2026-11-10T18:00:00Z"

function schedule(fields: Partial<ViewSchedule> = {}): ViewSchedule {
  return { view_id: "feed", title: "Feed", edition: null, next_edition: SEVEN, read_for: null, visit_minutes: null, ...fields }
}

function make_scheduler(answers: Array<ViewSchedule[] | Error>, read: (view_id: string) => Promise<void> = async () => {}) {
  const brain = {
    schedule: vi.fn(async () => {
      const answer = answers.length > 1 ? answers.shift() : answers[0]
      if (answer instanceof Error) throw answer
      return answer ?? []
    }),
    schedule_done: vi.fn(async () => ({ status: "done" })),
    form_made: vi.fn(async () => ({ status: "done" })),
    watches_due: vi.fn(async (): Promise<PageSource[]> => []),
    content_wanted: vi.fn(async (): Promise<ContentWanted[]> => []),
    update_packs: vi.fn(async () => ({ status: "no pack channel" })),
  }
  const hooks = {
    read: vi.fn(read),
    make_ahead: vi.fn(async (_view_id: string, _words: string) => {}),
    watch: vi.fn(async (_source: PageSource) => {}),
    refresh_active_feeds: vi.fn(async () => {}),
    summarize: vi.fn(async (_wanted: ContentWanted) => {}),
    edition_out: vi.fn(),
    read_done: vi.fn(),
    packs: vi.fn(),
    failed: vi.fn(),
  }
  const scheduler = new Scheduler(brain as unknown as BrainClient, hooks, 1_000)
  return { scheduler, brain, hooks }
}

// A read that ends only when the test releases it.
class HeldRead {
  release: () => void = () => {}

  run(): Promise<void> {
    return new Promise<void>((resolve) => {
      this.release = resolve
    })
  }
}

async function failing_read(): Promise<void> {
  throw new Error("brain gone")
}

afterEach(() => {
  vi.useRealTimers()
})

describe("Scheduler", () => {
  it("checks foreground feeds every five ticks without overlapping a slow refresh", async () => {
    vi.useFakeTimers()
    const held = new HeldRead()
    const { scheduler, hooks } = make_scheduler([[]])
    hooks.refresh_active_feeds.mockReturnValueOnce(held.run())
    scheduler.start()
    await vi.advanceTimersByTimeAsync(4_000)
    expect(hooks.refresh_active_feeds).not.toHaveBeenCalled()
    await vi.advanceTimersByTimeAsync(7_000)
    expect(hooks.refresh_active_feeds).toHaveBeenCalledTimes(1)
    held.release()
    await scheduler.idle()
    await vi.advanceTimersByTimeAsync(1_000)
    expect(hooks.refresh_active_feeds).toHaveBeenCalledTimes(2)
    scheduler.stop()
    await vi.advanceTimersByTimeAsync(10_000)
    expect(hooks.refresh_active_feeds).toHaveBeenCalledTimes(2)
  })

  it("runs a due read once and marks the edition read when it ends", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[schedule({ read_for: SEVEN })], [schedule()]])
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.read).toHaveBeenCalledWith("feed", SEVEN)
    expect(brain.schedule_done).toHaveBeenCalledWith("feed", SEVEN)
    await scheduler.tick()
    expect(hooks.read).toHaveBeenCalledTimes(1)
  })

  it("never starts a second read of a view while one runs", async () => {
    const held = new HeldRead()
    const { scheduler, brain, hooks } = make_scheduler([[schedule({ read_for: SEVEN })]], held.run.bind(held))
    await scheduler.tick()
    await scheduler.tick()
    expect(hooks.read).toHaveBeenCalledTimes(1)
    held.release()
    await scheduler.idle()
    expect(brain.schedule_done).toHaveBeenCalledTimes(1)
  })

  it("marks an edition read even when its read failed, and says so", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[schedule({ read_for: SEVEN })]], failing_read)
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.failed).toHaveBeenCalledWith("Reading for feed failed: brain gone")
    expect(brain.schedule_done).toHaveBeenCalledWith("feed", SEVEN)
  })

  it("reports an edition it could not mark read", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[schedule({ read_for: SEVEN })]])
    brain.schedule_done.mockRejectedValueOnce(new Error("offline"))
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.failed).toHaveBeenCalledWith("Could not mark the feed edition read: offline")
  })

  it("survives a schedule it could not read", async () => {
    const { scheduler, hooks } = make_scheduler([new Error("brain restarting"), [schedule()]])
    await scheduler.tick()
    expect(hooks.failed).toHaveBeenCalledWith("The schedule could not be read: brain restarting")
    await scheduler.tick()
    expect(scheduler.schedules).toEqual([schedule()])
  })

  it("announces an edition only when a new one comes out, never the one on show at launch", async () => {
    const { scheduler, hooks } = make_scheduler([[schedule({ edition: SEVEN })], [schedule({ edition: SEVEN })], [schedule({ edition: SIX_PM })], [schedule({ view_id: "tech", edition: SIX_PM })]])
    await scheduler.tick()
    await scheduler.tick()
    expect(hooks.edition_out).not.toHaveBeenCalled()
    await scheduler.tick()
    expect(hooks.edition_out).toHaveBeenCalledWith(schedule({ edition: SIX_PM }))
    await scheduler.tick()
    expect(hooks.edition_out).toHaveBeenCalledTimes(1)
  })

  it("shares one look between ticks that overlap", async () => {
    const { scheduler, brain } = make_scheduler([[schedule()]])
    await Promise.all([scheduler.tick(), scheduler.tick(), scheduler.tick()])
    expect(brain.schedule).toHaveBeenCalledTimes(1)
  })

  it("looks again on every tick of its clock until stopped", async () => {
    vi.useFakeTimers()
    const { scheduler, brain } = make_scheduler([[schedule()]])
    scheduler.start()
    await vi.advanceTimersByTimeAsync(3_000)
    expect(brain.schedule).toHaveBeenCalledTimes(3)
    scheduler.start()
    await vi.advanceTimersByTimeAsync(1_000)
    expect(brain.schedule).toHaveBeenCalledTimes(4)
    scheduler.stop()
    await vi.advanceTimersByTimeAsync(5_000)
    expect(brain.schedule).toHaveBeenCalledTimes(4)
  })
})

describe("Scheduler watched pages", () => {
  const WATCHED = { source_id: "watch:visa.example.gov/slots", start_url: "https://visa.example.gov/slots", purpose: "watch" } as PageSource

  it("looks at each due watched page once at a time", async () => {
    const held = new HeldRead()
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.watches_due.mockResolvedValue([WATCHED])
    hooks.watch.mockImplementation(() => held.run())
    await scheduler.tick()
    await scheduler.tick()
    expect(hooks.watch).toHaveBeenCalledTimes(1)
    held.release()
    await scheduler.idle()
    await scheduler.tick()
    expect(hooks.watch).toHaveBeenCalledTimes(2)
  })

  it("reports a look or a due list that failed", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.watches_due.mockRejectedValueOnce(new Error("brain restarting")).mockResolvedValue([WATCHED])
    hooks.watch.mockRejectedValue(new Error("tab crashed"))
    await scheduler.tick()
    expect(hooks.failed).toHaveBeenCalledWith("Watched pages could not be checked: brain restarting")
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.failed).toHaveBeenCalledWith("Looking at https://visa.example.gov/slots failed: tab crashed")
  })
})

describe("Scheduler summaries", () => {
  const FIRST = { item_id: "a1", url: "https://blog.example/1", video: false }
  const SECOND = { item_id: "a2", url: "https://blog.example/2", video: false }

  it("reads wanted items one at a time and never starts a second round while one runs", async () => {
    const held = new HeldRead()
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.content_wanted.mockResolvedValue([FIRST, SECOND])
    hooks.summarize.mockImplementationOnce(() => held.run())
    await scheduler.tick()
    await scheduler.tick()
    expect(brain.content_wanted).toHaveBeenCalledTimes(1)
    expect(hooks.summarize).toHaveBeenCalledTimes(1)
    held.release()
    await scheduler.idle()
    expect(hooks.summarize.mock.calls.map((call) => call[0])).toEqual([FIRST, SECOND])
  })

  it("reports summaries that could not be made", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.content_wanted.mockRejectedValueOnce(new Error("brain restarting"))
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.failed).toHaveBeenCalledWith("Summaries could not be made: brain restarting")
  })
})

describe("Scheduler after the review", () => {
  const SEVEN = "2026-11-10T07:00:00Z"

  it("announces an edition the Mac slept through only once its late read is done, then shows it again", async () => {
    const late = { view_id: "feed", title: "Feed", edition: SEVEN, next_edition: null, read_for: SEVEN, visit_minutes: null }
    const read = { ...late, read_for: null }
    const { scheduler, hooks, brain } = make_scheduler([[{ ...late, edition: "2026-11-09T18:00:00Z", read_for: null }], [late], [read]])
    await scheduler.tick()
    await scheduler.tick()
    expect(hooks.edition_out).not.toHaveBeenCalled()
    await scheduler.idle()
    expect(brain.schedule_done).toHaveBeenCalledWith("feed", SEVEN)
    expect(hooks.read_done).toHaveBeenCalledWith("feed")
    await scheduler.tick()
    expect(hooks.edition_out).toHaveBeenCalledWith(read)
  })

  it("keeps summarizing while a view named summaries has a read due", async () => {
    const held = new HeldRead()
    const { scheduler, brain, hooks } = make_scheduler([[{ view_id: "summaries", title: "S", edition: null, next_edition: null, read_for: SEVEN, visit_minutes: null }]], held.run.bind(held))
    brain.content_wanted.mockResolvedValue([{ item_id: "a1", url: "https://a.example/1", video: false }])
    await scheduler.tick()
    await vi.waitFor(() => expect(hooks.summarize).toHaveBeenCalledTimes(1))
    held.release()
    await scheduler.idle()
  })
})

describe("Scheduler packs", () => {
  it("looks at the pack channel before anything is read, and gives up after its timeout", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.update_packs.mockResolvedValueOnce({ status: "installed pack v3" })
    await scheduler.packs_first()
    expect(hooks.packs).toHaveBeenCalledWith("installed pack v3")
    await scheduler.tick()
    expect(brain.update_packs).toHaveBeenCalledTimes(1)
    const slow = make_scheduler([[]])
    slow.brain.update_packs.mockReturnValueOnce(new Promise(() => {}))
    const started = Date.now()
    await slow.scheduler.packs_first(50)
    expect(Date.now() - started).toBeLessThan(2_000)
  })

  it("asks the pack channel every half hour, so a kill switch lands within the hour, and reports what it found", async () => {
    vi.useFakeTimers()
    const { scheduler, brain, hooks } = make_scheduler([[]])
    brain.update_packs.mockResolvedValueOnce({ status: "installed pack v2" }).mockRejectedValueOnce(new Error("brain gone"))
    await scheduler.tick()
    await vi.waitFor(() => expect(hooks.packs).toHaveBeenCalledWith("installed pack v2"))
    // This scheduler ticks every second (a minute in the app): 29 ticks on it has not asked again, 31 on it has.
    vi.setSystemTime(Date.now() + 29 * 1_000)
    await scheduler.tick()
    expect(brain.update_packs).toHaveBeenCalledTimes(1)
    vi.setSystemTime(Date.now() + 2 * 1_000)
    await scheduler.tick()
    await vi.waitFor(() => expect(hooks.failed).toHaveBeenCalledWith("The pack channel could not be checked: brain gone"))
  })
})

describe("a form made ahead of its time", () => {
  const FRIDAY_8 = "2027-01-01T08:00:00Z"
  const PODCAST = "A ten minute podcast, ready Friday at 8"

  it("is made once when its ready time is due, and that time is marked whether it worked or not", async () => {
    const due = schedule({ view_id: "papers", next_edition: null, form: PODCAST, form_due: FRIDAY_8 })
    const { scheduler, brain, hooks } = make_scheduler([[due], [{ ...due, form_due: null }]])
    let release: () => void = () => {}
    hooks.make_ahead.mockImplementationOnce(() => new Promise<void>((resolve) => (release = resolve)))
    await scheduler.tick()
    // Still being made when the next look comes: it is not started a second time.
    hooks.make_ahead.mockClear()
    brain.schedule.mockResolvedValueOnce([due])
    await scheduler.tick()
    expect(hooks.make_ahead).not.toHaveBeenCalled()
    release()
    await scheduler.idle()
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.make_ahead).not.toHaveBeenCalled()
    expect(brain.form_made).toHaveBeenCalledWith("papers", FRIDAY_8)
    expect(hooks.read).not.toHaveBeenCalled()
    expect(hooks.failed).not.toHaveBeenCalled()
  })

  it("says so when it cannot be made, marks the time and does not try again every minute", async () => {
    const { scheduler, brain, hooks } = make_scheduler([[schedule({ view_id: "papers", next_edition: null, form: PODCAST, form_due: FRIDAY_8 })], [schedule({ view_id: "papers", next_edition: null, form: PODCAST, form_due: null })]])
    hooks.make_ahead.mockRejectedValueOnce(new Error("nothing to make it from"))
    await scheduler.tick()
    await scheduler.idle()
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.failed).toHaveBeenCalledExactlyOnceWith("papers could not be made into A ten minute podcast, ready Friday at 8 ahead of time: nothing to make it from")
    expect(brain.form_made).toHaveBeenCalledExactlyOnceWith("papers", FRIDAY_8)
    expect(hooks.make_ahead).toHaveBeenCalledTimes(1)
  })

  it("leaves a view alone whose form has no time due", async () => {
    const { scheduler, hooks } = make_scheduler([[schedule({ form: PODCAST, form_due: null }), schedule({ view_id: "plain" })]])
    await scheduler.tick()
    await scheduler.idle()
    expect(hooks.make_ahead).not.toHaveBeenCalled()
  })
})
