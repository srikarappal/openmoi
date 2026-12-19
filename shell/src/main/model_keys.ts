import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { safeStorage } from "electron"

const variables = { openai: "OPENAI_API_KEY", openrouter: "OPENROUTER_API_KEY" } as const
const home = process.env.MOI_HOME || path.join(homedir(), "openMoi")
const folder = path.join(home, ".moi")

function can_encrypt(): boolean {
  return safeStorage.isEncryptionAvailable() && (process.platform !== "linux" || safeStorage.getSelectedStorageBackend() !== "basic_text")
}

// Only the brain child receives the decrypted keys. Never expose them through UI state or a command log.
export function model_keys(): Record<string, string> {
  const keys: Record<string, string> = {}
  if (existsSync(path.join(home, ".delete_everything"))) return keys
  for (const [provider, variable] of Object.entries(variables)) {
    const file = path.join(folder, provider + ".key")
    if (!existsSync(file) || !can_encrypt()) continue
    try {
      keys["MOI_SETUP_" + variable] = safeStorage.decryptString(readFileSync(file))
    } catch {
      console.warn("Could not unlock the saved model key. Reconnect the provider in setup.")
    }
  }
  return keys
}

export function encrypt_key(key: string): Buffer {
  if (!can_encrypt()) throw new Error("Unlock your system key store or choose a local model.")
  return safeStorage.encryptString(key)
}

export function store_key(provider: string, encrypted: Buffer): void {
  if (provider !== "openai" && provider !== "openrouter") throw new Error("Unknown model provider.")
  mkdirSync(folder, { recursive: true, mode: 0o700 })
  const file = path.join(folder, provider + ".key")
  writeFileSync(file + ".tmp", encrypted, { mode: 0o600 })
  renameSync(file + ".tmp", file)
}
