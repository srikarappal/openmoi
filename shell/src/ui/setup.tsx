import { Component, useState, type FormEvent, type ReactNode } from "react"
import { detail_words, filter_rule, type Layout, type Provider, type SetupPreview, type SetupRequest, type SetupState } from "../shared/onboarding"
import { SAMPLES, STARTER_SOURCES } from "../shared/setup_catalog"
import type { ModelInfo } from "../shared/types"

const chapters = ["Welcome", "Connect your AI", "Choose a source", "First look", "Personalize", "Make it yours", "Ready"]
const numbers = ["1", "1.1", "2", "3", "4", "5", "6"]
const defaults = { ollama: "llama3", openai: "gpt-4.1-mini", openrouter: "openai/gpt-4.1-mini" }
// The rule you write in your own words, for a model on this device to read.
const OWN_RULE = "custom"

function Arrow({ back = false }) {
  return <svg aria-hidden="true" width="21" height="18" viewBox="0 0 21 18" fill="none" stroke="currentColor" strokeWidth="1.5">
    <path d={back ? "M20 9H2m7-7L2 9l7 7" : "M1 9h18m-7-7 7 7-7 7"} />
  </svg>
}

export function Brand() {
  return <div className="setup_brand">
    <svg aria-hidden="true" viewBox="0 0 40 40" width="35" height="35" fill="currentColor">
      <circle cx="20" cy="20" r="12" />
      <ellipse cx="20" cy="20" rx="20" ry="7" transform="rotate(-33 20 20)" fill="none" stroke="currentColor" strokeWidth="1.8" />
    </svg>openMoi
  </div>
}

function Next({ children, onClick, disabled }: { children: ReactNode; onClick?: () => void; disabled?: boolean }) {
  return <button className="setup_next" type={onClick ? "button" : "submit"} disabled={disabled} onClick={onClick}>{children}<Arrow /></button>
}

// A sample page beside your view of it: every sample in the catalog is drawn the same way.
function Example({ start }: { start: () => void }) {
  const [chosen, set_chosen] = useState(0)
  const [ruled, set_ruled] = useState(true)
  const sample = SAMPLES[chosen]
  return <section className="sample_spread">
    <h1>Any site, <em>your rules.</em></h1>
    <p>Pick a page and switch its rule off and on. These are samples: nothing leaves your device.</p>
    <div className="setup_switch sample_sites" role="group" aria-label="Sample pages">
      {SAMPLES.map((each, index) => <button key={each.site} type="button" aria-pressed={index === chosen} onClick={() => set_chosen(index)}>{each.site}</button>)}
    </div>
    <div className="side_by_side">
      <div><h2>{sample.theirs}</h2>
        {sample.rows.map(row => <div key={row.text} className="sample_row">
          <span>{row.tag && <small>{row.tag}</small>}{row.text}{row.from && <small>{row.from}</small>}</span>{row.figure && <b>{row.figure}</b>}
        </div>)}
      </div>
      <div><h2>Your view</h2>
        {sample.rows.filter(row => row.kept || !ruled).map(row => <div key={row.text} className="sample_row">
          <span>{row.text}{row.from && <small>{row.from}</small>}</span>{row.note && <small>{row.note}</small>}{row.figure && <b>{row.figure}</b>}
        </div>)}
        <label className="sample_rule"><input type="checkbox" checked={ruled} onChange={() => set_ruled(!ruled)} />{sample.rule}</label>
      </div>
    </div>
    <Next onClick={start}>Get started</Next>
  </section>
}

type Send = (request: SetupRequest) => void

function ModelForm({ model, send, later, busy }: { model: ModelInfo; send: Send; later: () => void; busy: boolean }) {
  const slot = model.fast
  const use_current = slot.provider !== "ollama" || model.smart.model !== slot.model || model.smart.base_url !== slot.base_url
  const [provider, set_provider] = useState<Provider>(use_current ? "current" : "ollama")
  const hosted = provider === "current" ? !slot.local : provider !== "ollama"
  const ready = provider === slot.provider && slot.key_ready
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    send({ type: "model", provider, model: String(data.get("model") || "").trim(), key: String(data.get("key") || "").trim() })
  }
  return <form onSubmit={submit} autoComplete="off">
    <h1>Connect <em>your AI.</em></h1>
    <p>Run a model on this device or use your own API key. For hosted models, your provider bills you directly.</p>
    <label>Provider<select value={provider} onChange={event => set_provider(event.target.value as Provider)}>
      {use_current && <option value="current">Current settings · {slot.model}</option>}
      <option value="ollama">Ollama · On this device</option>
      <option value="openai">OpenAI</option>
      <option value="openrouter">OpenRouter</option>
    </select></label>
    {provider !== "current" && <div key={provider}>
      <label>Model<input name="model" maxLength={200} required defaultValue={provider === slot.provider ? slot.model : defaults[provider]} spellCheck={false} /></label>
      {hosted && <label>API key<input name="key" type="password" autoComplete="off" required={!ready} placeholder={ready ? "Leave blank to keep your saved key" : "Paste your provider key"} /></label>}
    </div>}
    <p className="setup_note">The test sends only “Reply with the word ready.” {provider === "current" ? "Your existing privacy settings stay in effect." : hosted ? "Your key is encrypted on this device. Website text stays private." : "Start Ollama with the model installed."}</p>
    <div className="setup_actions"><Next>{busy ? "Testing…" : "Test and connect"}</Next>
      <button type="button" className="quiet" onClick={later}>Set up later</button>
    </div>
  </form>
}

function SourceForm({ send, busy, connected }: { send: Send; busy: boolean; connected: boolean }) {
  const [rss, set_rss] = useState(false)
  const [url, set_url] = useState("")
  return <form onSubmit={event => { event.preventDefault(); send({ type: rss ? "rss" : "browse", url }) }}>
    <h1>Start with <em>one source.</em></h1>
    <p>{connected ? "Your AI is connected. " : ""}Choose a page you visit often. Sign in directly on the site if needed. Your login stays in the browser.</p>
    <div className="setup_sources">
      {STARTER_SOURCES.map(source => <button key={source.name} type="button" onClick={() => send({ type: source.kind === "rss" ? "rss" : "browse", url: source.url })}>
        <strong>{source.name}</strong><small>{source.description}</small><Arrow />
      </button>)}
    </div>
    <div className="setup_switch">
      <button type="button" aria-pressed={!rss} onClick={() => set_rss(false)}>Website</button>
      <button type="button" aria-pressed={rss} onClick={() => set_rss(true)}>RSS feed</button>
    </div>
    <div className="address_entry">
      <input aria-label="Source address" placeholder={rss ? "Paste a public feed URL" : "Paste a website URL"} required value={url} onChange={event => set_url(event.target.value)} />
      <Next>{busy ? "Opening…" : rss ? "Read feed" : "Open site"}</Next>
    </div>
  </form>
}

interface Progress {
  step: number
  example: boolean
  busy: boolean
  error: string
  model: ModelInfo
  connected: boolean
  preview?: SetupPreview
  host: string
  title: string
  website: boolean
  layout: Layout
  // The fields each card shows and the filter being tried, both by the names the brain offered.
  details: string[]
  filter: string
  value: string
  applied: string
  hidden: boolean
}

function rule_text({ filter, value, preview }: Progress): string {
  if (filter === OWN_RULE) return value.trim()
  const option = preview?.filters.find(each => each.key === filter)
  return option ? filter_rule(option, value) : ""
}

function Results({ progress, toggle, open }: { progress: Progress; toggle: () => void; open: () => void }) {
  const { preview, host, website, hidden, step, title, layout } = progress
  if (!preview) return null
  const items = hidden ? preview.hidden : preview.items.map(entry => entry.item)
  const shown = step === 5 ? preview.details.filter(option => progress.details.includes(option.name)) : []
  return <aside className="setup_results" aria-label="View preview">
    <div className="setup_origin"><span>{host}</span>
      <button className="quiet" onClick={open}>View original ↗</button>
    </div>
    <h2>{step === 5 && title.trim() ? title : host.replace(/^www\./, "")}</h2>
    <div className="result_stats" aria-live="polite">
      {preview.items.length} visible
      {preview.hidden.length > 0 && <button onClick={toggle} className="quiet">{hidden ? "Show visible" : `See ${preview.hidden.length} hidden`}</button>}
    </div>
    <div className={"result_items " + (step === 5 ? layout : "list")} key={preview.token + hidden} tabIndex={0}>
      {items.map((item, index) => {
        const details = shown.map(option => detail_words(item.extra, option.shown)).filter(Boolean).join(" · ")
        return <article key={item.item_id}>
          <span className="item_number">{String(index + 1).padStart(2, "0")}</span>
          <div>{item.title || item.text || item.url}
            {item.author_name && <small>{item.author_name}</small>}
          </div>
          {(item.extra.price_text || details) && <strong>{item.extra.price_text}{details && <small>{details}</small>}</strong>}
        </article>
      })}
      {!items.length && <p>This rule hides everything. Try a different filter.</p>}
    </div>
    <small>{website ? "Website" : "RSS"} · {preview.mode === "pilot" ? "Background refresh available" : "Refresh while visiting the site"}</small>
  </aside>
}

export class Setup extends Component<{ state: SetupState }, Progress> {
  state: Progress = {
    step: 0, example: false, busy: false, error: "", model: this.props.state.model, connected: false,
    title: "", host: "", layout: "list", filter: "text", website: false, details: [], value: "", applied: "", hidden: false,
  }

  go = (step: number) => this.setState({ step, error: "", example: false, hidden: false })

  send = async (request: SetupRequest) => {
    if (this.state.busy) return
    this.setState({ busy: true, error: "" })
    try {
      const reply = await window.shell.setup(request)
      if (reply.error) return this.setState({ error: reply.error })
      if (reply.model) this.setState({ model: reply.model, connected: true, step: 2 })
      if (reply.preview && request.type === "filter") {
        this.setState({ preview: reply.preview, applied: request.rule, value: request.rule ? this.state.value : "", hidden: false })
      } else if (reply.preview && reply.host) {
        // A number these items state (a price, a score) is the first thing offered to filter on; else a word.
        const filter = reply.preview.filters.find(option => option.number)?.key ?? "text"
        this.setState({
          preview: reply.preview, step: 3, host: reply.host, website: request.type === "read",
          details: [], title: reply.host.replace(/^www\./, ""), layout: "list", filter, value: "", applied: "", hidden: false,
        })
      }
      if (reply.saved) this.setState({ step: 6, title: reply.saved.title })
    } catch {
      this.setState({ error: "Could not reach openMoi. Please try again." })
    } finally {
      this.setState({ busy: false })
    }
  }

  personalize(preview: SetupPreview) {
    const { filter, value, applied, busy, connected, model } = this.state
    const rule = rule_text(this.state)
    const dirty = rule !== applied
    const option = preview.filters.find(each => each.key === filter)
    return <form onSubmit={event => {
      event.preventDefault()
      if (dirty) this.send({ type: "filter", token: preview.token, rule })
      else this.go(5)
    }}>
      <h1>What would<br />you <em>change?</em></h1>
      <p>Try a rule and see exactly what it keeps.</p>
      <label>Rule<select value={filter} onChange={event => this.setState({ filter: event.target.value, value: "" })}>
        {preview.filters.map(each => <option key={each.key} value={each.key}>{each.label}</option>)}
        {connected && model.fast.local && <option value={OWN_RULE}>Write my own rule with AI</option>}
      </select></label>
      <label>{option?.ask ?? "Your instruction"}
        <input maxLength={450} value={value} onChange={event => this.setState({ value: event.target.value })}
          type={option?.number ? "number" : "text"} min="0" step="0.01"
          placeholder={option?.example ?? "People I know first"} />
      </label>
      {applied && <p className="setup_note">{preview.summary || applied} · <button className="quiet" type="button" onClick={() => this.send({ type: "filter", token: preview.token, rule: "" })}>Undo</button></p>}
      <div className="setup_actions"><Next disabled={!dirty && !preview.items.length}>{busy ? "Applying…" : dirty ? "Preview rule" : applied ? "Keep rule" : "Keep all"}</Next></div>
    </form>
  }

  page() {
    const { first } = this.props.state
    const { step, example, model, busy, preview, layout, title, connected, details } = this.state
    if (example) return <Example start={() => this.go(1)} />
    if (step === 0) return <section className="welcome_copy">
      <h1>What would you<br />change about<br /><em>your internet?</em></h1>
      <p>Bring the sites you love into one place.<br />You decide what stays, what goes and how it looks.</p>
      <div className="setup_actions">
        <Next onClick={() => this.go(1)}>Get started</Next>
        <button className="quiet" onClick={() => this.setState({ example: true })}>See an example</button>
      </div>
    </section>
    if (step === 1) return <ModelForm send={this.send} model={model} busy={busy} later={() => this.go(2)} />
    if (step === 2) return <SourceForm send={this.send} busy={busy} connected={connected} />
    if (!preview) return null
    if (step === 3) return <section>
      <h1>A first look <br /><em>at your view.</em></h1>
      <p>Here’s what openMoi could read. Check the original anytime or choose what you want to see here.</p>
      <div className="setup_actions"><Next onClick={() => this.go(4)}>Personalize</Next></div>
    </section>
    if (step === 4) return this.personalize(preview)
    if (step === 5) return <form onSubmit={event => { event.preventDefault(); this.send({ type: "save", token: preview.token, title, layout, details }) }}>
      <h1>Make it <em>yours.</em></h1>
      <p>Your view, rules and layout will be saved on this device.</p>
      <label>View name<input value={title} maxLength={80} required onChange={event => this.setState({ title: event.target.value })} /></label>
      <div className="setup_switch layout_options">{(["list", "grid"] as const).map(mode =>
        <button key={mode} type="button" aria-pressed={layout === mode} onClick={() => this.setState({ layout: mode })}>
          <svg width="18" height="18" viewBox="0 0 18 18" stroke="currentColor" fill="none" aria-hidden="true">
            <path d={mode === "list" ? "M1 3h16M1 9h16M1 15h16" : "M1 1h6v6H1zM11 1h6v6h-6zM1 11h6v6H1zM11 11h6v6h-6z"} />
          </svg>{mode === "grid" ? "Grid" : "List"}
        </button>)}
      </div>
      {preview.details.map(option => <label key={option.name} className="sample_rule">
        <input type="checkbox" checked={details.includes(option.name)}
          onChange={event => this.setState({ details: event.target.checked ? [...details, option.name] : details.filter(name => name !== option.name) })} />Show {option.label} on each card
      </label>)}
      <div className="setup_actions">
        <Next disabled={!title.trim()}>{busy ? "Saving…" : "Save view"}</Next>
        <button type="button" className="quiet" onClick={() => this.setState({ layout: "list", details: [] })}>Restore default</button>
      </div>
    </form>
    return <section>
      <h1>{first ? "Your first view" : "Your new view"}<br /><em>is ready.</em></h1>
      <p>“{title}” is saved. Open it now or start a request in chat. You’ll review the plan before anything runs.</p>
      <div className="setup_actions"><Next onClick={() => this.send({ type: "finish" })}>Open view</Next></div>
      <div className="setup_actions">
        <button className="quiet" onClick={() => this.send({ type: "finish", expand: "sources" })}>Add another source</button>
        <button className="quiet" onClick={() => this.send({ type: "finish", expand: "watch" })}>Schedule a task</button>
      </div>
    </section>
  }

  render() {
    const { first, host } = this.props.state
    const { step, example, busy, error, preview } = this.state
    const reading = step >= 3 && step <= 5
    if (host) return <main className="setup site_reader">
      <button disabled={busy} onClick={() => this.send({ type: "back" })}><Arrow back /> Back</button>
      <div><strong>{host}</strong>
        {error ? <div role="alert">{error}</div> : <small>{host === "Could not load this page" ? "Go back to check the address or try another site." : step === 2 ? "Sign in on the site if needed, then open the page you want to read." : "Return to your preview with Back."}</small>}
      </div>
      {step === 2 && <Next disabled={busy || !this.props.state.ready} onClick={() => this.send({ type: "read" })}>{busy ? "Reading…" : "Use this page"}</Next>}
    </main>
    return <main className={"setup " + (reading || example ? "paper" : step === 1 || step === 2 ? "inset" : "landscape")}>
      <div className="scenery" aria-hidden="true" />
      <header>
        <Brand />
        {step < 6 && <button className="setup_exit" disabled={busy} onClick={() => this.send({ type: "finish" })}>{first ? "Use starter feed" : "Cancel"}</button>}
      </header>
      <div className={"setup_body" + (reading ? " reading" : "")}>
        <fieldset key={step + String(example)} disabled={busy}>
          {this.page()}
          {error && <div role="alert">{error}</div>}
        </fieldset>
        {reading && preview && <Results progress={this.state} toggle={() => this.setState({ hidden: !this.state.hidden })}
          open={() => this.send({ type: "original" })} />}
      </div>
      <footer>
        {(example || (step > 0 && step < 6)) && <button disabled={busy} onClick={() => this.go(example ? 0 : step - 1)}><Arrow back /> Back</button>}
        <div className="chapter" aria-label={`Step ${numbers[step]} of 6`}>
          {chapters.map((chapter, index) => <i key={chapter} className={index <= step ? "lit" : ""} />)}
        </div>
        <span>{numbers[step]} &nbsp; {example ? "Example" : chapters[step]}</span>
      </footer>
    </main>
  }
}
