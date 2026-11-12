// Names people read: a source id such as page:instagram.com/feed is "instagram.com" wherever openMoi talks to you.
const APPS: Record<string, string> = { calendar: "Calendar", mail: "Mail", notes: "Notes", files: "your files" }

function host_of(rest: string): string {
  return rest.split(/[/?]/)[0] || rest
}

export function source_name(source_id: string): string {
  const [family, ...parts] = source_id.split(":")
  const rest = parts.join(":")
  if (family === "x" && !rest) return "X"
  if (family === "youtube") return rest ? `YouTube @${rest}` : "YouTube"
  // A page keeps its path (x.com/i/lists/42 is not x.com/home); a store's search does not (its words are noise).
  if (family === "page" || family === "watch") return rest.replace(/\/$/, "") || source_id
  if (family === "shop" || family === "site") return host_of(rest) || source_id
  if (family === "rss") return rest || "RSS"
  if (family === "app") return APPS[rest.split(":")[0]] ?? rest
  if (family === "history") return rest === "mail" ? "your orders in Mail" : `your ${rest} history`
  if (family === "collection") return rest.replaceAll("_", " ")
  return source_id
}
