import { describe, expect, it } from "vitest"
import { detail_words, filter_rule, type FilterOption } from "../../src/shared/onboarding"
import { SAMPLES, STARTER_SOURCES } from "../../src/shared/setup_catalog"

const PRICE: FilterOption = { key: "price_usd:above", label: "Hide USD prices above", ask: "Maximum price in dollars", example: "1500", sentence: "Hide USD prices above ${value}", number: true }
const WORD: FilterOption = { key: "text", label: "Hide items containing", ask: "Word or phrase", example: "e.g. sponsored", sentence: 'Hide items containing "{value}"', number: false }

describe("a filter the brain offers", () => {
  it("writes its sentence with your answer, a number without what people type around it", () => {
    expect(filter_rule(PRICE, "$1,500")).toBe("Hide USD prices above $1500")
    expect(filter_rule(PRICE, "39.50")).toBe("Hide USD prices above $39.50")
    expect(filter_rule(WORD, "  sponsored ")).toBe('Hide items containing "sponsored"')
  })

  it("writes nothing for no answer", () => {
    expect(filter_rule(PRICE, "about a thousand")).toBe("")
    expect(filter_rule(WORD, "   ")).toBe("")
  })
})

describe("a detail on a card", () => {
  it("is the field's own words, or a bare number and what it counts", () => {
    expect(detail_words({ weight_text: "2.6 lb" }, "weight_text")).toBe("2.6 lb")
    expect(detail_words({ score: "512" }, "score=points")).toBe("512 points")
    expect(detail_words({}, "score=points")).toBe("")
  })
})

describe("the setup catalog", () => {
  it("starts from secure addresses of sites and feeds, each named once", () => {
    expect(new Set(STARTER_SOURCES.map((source) => source.name)).size).toBe(STARTER_SOURCES.length)
    for (const source of STARTER_SOURCES) expect(new URL(source.url).protocol).toBe("https:")
    expect(STARTER_SOURCES.filter((source) => source.kind === "rss").map((source) => source.name)).toEqual(["Ars Technica"])
  })

  it("is not one kind of page: mail, feeds and a store search all show what a rule does", () => {
    expect(SAMPLES.map((sample) => sample.site)).toEqual(["Mail", "Facebook", "X", "Instagram", "Shopping"])
    for (const sample of SAMPLES) {
      // A sample teaches only when its rule keeps some rows, drops others and says why the site showed the dropped ones.
      expect(sample.rows.some((row) => row.kept)).toBe(true)
      const dropped = sample.rows.filter((row) => !row.kept)
      expect(dropped.length).toBeGreaterThan(0)
      expect(dropped.every((row) => row.tag)).toBe(true)
      expect(new Set(sample.rows.map((row) => row.text)).size).toBe(sample.rows.length)
    }
  })
})
