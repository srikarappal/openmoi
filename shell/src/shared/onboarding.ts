import type { Item, ModelInfo, ViewInfo, ViewItem } from "./types"

export type Provider = "current" | "ollama" | "openai" | "openrouter"
export type Layout = "list" | "grid"

export interface SetupPreview {
  token: string
  items: ViewItem[]
  hidden: Item[]
  summary: string
  mode: "assist" | "pilot"
}

export type SetupRequest =
  | { type: "model"; provider: Provider; model: string; key: string }
  | { type: "browse"; url: string }
  | { type: "original" }
  | { type: "back" }
  | { type: "read" }
  | { type: "rss"; url: string }
  | { type: "filter"; rule: string; token: string }
  | { type: "save"; title: string; layout: Layout; weight: boolean; token: string }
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
