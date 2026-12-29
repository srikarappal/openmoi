// A storage report as the brain sends it, for tests: eight weeks of light reading, kept forever.
import type { StorageReport } from "../../src/shared/types"

export const REPORT: StorageReport = {
  keep_days: null,
  read_bytes: 3_100_000,
  made_bytes: 1_400_000,
  other_bytes: 5_200_000,
  items: 464,
  held: 12,
  oldest: "2026-11-04T18:00:00+00:00",
  bytes_a_day: 55_000,
  choices: [
    { days: null, settles_at: 23_175_000, removes: 0 },
    { days: 90, settles_at: 5_030_000, removes: 0 },
    { days: 60, settles_at: 3_380_000, removes: 1 },
    { days: 30, settles_at: 1_730_000, removes: 212 },
    { days: 7, settles_at: 465_000, removes: 391 },
  ],
}
