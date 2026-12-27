// The stage's own address: the host serves the page it wrote for a rendition and the rendition's file, to the
// player's session only. A file is served only when it is one openMoi made, inside the renditions folder.
import { promises as fs } from "node:fs"
import { homedir } from "node:os"
import path from "node:path"
import { byte_range, stage_html, stage_url } from "../shared/stage_doc"
import type { Rendition } from "../shared/types"

const MAX_SHOWN = 20
const shown = new Map<string, Rendition>()
let tokens = ""

function renditions_root(): string {
  return path.join(process.env.MOI_HOME || path.join(homedir(), "openMoi"), "renditions")
}

export function configure_stage(lens_tokens: string): void {
  tokens = lens_tokens
}

// Puts a rendition on the stage; the address its page loads from.
export function stage(rendition: Rendition): string {
  shown.delete(rendition.rendition_id)
  shown.set(rendition.rendition_id, rendition)
  for (const stale of [...shown.keys()].slice(0, Math.max(0, shown.size - MAX_SHOWN))) shown.delete(stale)
  return stage_url(rendition.rendition_id)
}

function refused(status: number): Response {
  return new Response("", { status })
}

async function media(rendition: Rendition, range: string | null): Promise<Response> {
  const file = path.resolve(rendition.file)
  if (!file.startsWith(`${path.resolve(renditions_root())}${path.sep}`)) return refused(403)
  const handle = await fs.open(file, "r").catch(() => null)
  if (!handle) return refused(404)
  try {
    const { size } = await handle.stat()
    const part = byte_range(range, size)
    if (!part) return new Response("", { status: 416, headers: { "content-range": `bytes */${size}` } })
    const body = Buffer.alloc(part.end - part.start + 1)
    await handle.read(body, 0, body.length, part.start)
    const whole = !range && body.length === size
    return new Response(body, {
      status: whole ? 200 : 206,
      headers: {
        "content-type": rendition.media_type,
        "content-length": String(body.length),
        "accept-ranges": "bytes",
        ...(whole ? {} : { "content-range": `bytes ${part.start}-${part.end}/${size}` }),
      },
    })
  } finally {
    await handle.close()
  }
}

// moi-stage://rendition/<id>/ is the page, moi-stage://rendition/<id>/media the file.
export async function serve_stage(request: Request): Promise<Response> {
  const url = new URL(request.url)
  const [rendition_id, part = ""] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent)
  const rendition = url.hostname === "rendition" ? shown.get(rendition_id ?? "") : undefined
  if (!rendition) return refused(404)
  if (part === "media") return media(rendition, request.headers.get("range"))
  if (part) return refused(404)
  return new Response(stage_html(rendition, tokens), { status: 200, headers: { "content-type": "text/html; charset=utf-8" } })
}
