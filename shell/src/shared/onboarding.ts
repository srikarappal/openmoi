import type { Item, ModelInfo, ViewInfo, ViewItem } from "./types"

export type Provider = "current" | "ollama" | "openai" | "openrouter"
export type Layout = "list" | "grid"

// A filter the brain offers for the items it read: the sentence goes into the view's rules with your answer in
// place of {value} and runs without a model.
export interface FilterOption {
  key: string
  label: string
  ask: string
  example: string
  sentence: string
  number: boolean
}

// A field of these items a stock layout can show on each card: where its words are, then what a bare number counts
// ("weight_text", "score=points").
export interface DetailOption {
  name: string
  label: string
  shown: string
}

export interface SetupPreview {
  token: string
  items: ViewItem[]
  hidden: Item[]
  summary: string
  mode: "assist" | "pilot"
  filters: FilterOption[]
  details: DetailOption[]
}

// The rule a filter writes for your answer; a number loses what people type around it ("$1,500" is 1500).
export function filter_rule(option: FilterOption, answer: string): string {
  const value = option.number ? answer.replace(/[^0-9.]/g, "") : answer.trim()
  return value ? option.sentence.replace("{value}", value) : ""
}

// A detail as a card shows it: the field's own words, or a bare number and what it counts.
export function detail_words(extra: Record<string, string>, shown: string): string {
  const [key, counted] = shown.split("=")
  const words = extra[key] ?? ""
  return words && counted ? `${words} ${counted}` : words
}

export type SetupRequest =
  | { type: "model"; provider: Provider; model: string; key: string }
  | { type: "browse"; url: string }
  | { type: "original" }
  | { type: "back" }
  | { type: "read" }
  | { type: "rss"; url: string }
  | { type: "filter"; rule: string; token: string }
  | { type: "save"; title: string; layout: Layout; details: string[]; token: string }
  | { type: "finish"; expand?: "sources" | "watch" }

export interface SetupReply {
  model?: ModelInfo
  preview?: SetupPreview
  saved?: ViewInfo
  host?: string
  error?: string
}

export interface SetupState {
  first: boolean
  ready?: boolean
  model: ModelInfo
  host?: string
}
