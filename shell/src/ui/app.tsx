// The chrome UI: view and web tabs, the address bar and the side panel.
import { useEffect, useRef, useState, type CSSProperties, type DragEvent, type FormEvent, type MouseEvent } from "react"
import type { SetupReply, SetupRequest } from "../shared/onboarding"
import { Brand, Setup } from "./setup"
import { createRoot } from "react-dom/client"
import { linked_parts, matching_commands } from "../shared/commands"
import { draft_note, draft_state, type FileSheet } from "../shared/file_sheet"
import { KEEP_STOPS, keep_action, keep_effects, keep_label, keep_now, keep_size, size_words } from "../shared/storage"
import type { ActionDecision, Activity, AgentRun, ChatEntry, GateChoice, OmniHit, ShellCommand, ShellState, StopScreen, StorageSheet } from "../shared/types"

interface ShellBridge {
  setup(request: SetupRequest): Promise<SetupReply>
  command(command: ShellCommand): void
  get_state(): Promise<ShellState>
  on_state(listener: (state: ShellState) => void): void
}

declare global {
  interface Window {
    shell: ShellBridge
  }
}

// What you type in the address bar searches your own items once you pause this long.
const OMNIBOX_DELAY_MS = 200
// A new action on the confirm sheet takes its buttons this long to wake, so a double click on Confirm never confirms
// the next one too.
const SHEET_SETTLE_MS = 600

function send(command: ShellCommand): void {
  window.shell.command(command)
}

function TopBar({ state }: { state: ShellState }) {
  const active_tab = state.active.kind === "tab" ? state.tabs.find((tab) => state.active.kind === "tab" && tab.tab_id === state.active.tab_id) : undefined
  const [address, set_address] = useState(state.address)
  const [typed, set_typed] = useState(false)
  useEffect(() => set_address(state.address), [state.address])
  // What you type searches your own items and views first, once you pause.
  useEffect(() => {
    if (!typed) return
    const timer = setTimeout(() => send({ type: "omnibox", text: address }), OMNIBOX_DELAY_MS)
    return () => clearTimeout(timer)
  }, [address, typed])
  const submit = (event: FormEvent) => {
    event.preventDefault()
    set_typed(false)
    if (address.trim()) send({ type: "navigate", url: address.trim() })
  }
  return (
    <header className="top">
      <Brand />
      <nav className="tabs" aria-label="Views and tabs">
        {state.views.filter((view) => !state.lock || view.view_id === state.lock.view_id).map((view) => (
          <button
            key={view.view_id}
            className={state.active.kind === "view" && state.active.view_id === view.view_id ? "tab view active" : "tab view"}
            onClick={() => send({ type: "open_view", view_id: view.view_id })}
          >
            {view.title}
          </button>
        ))}
        {!state.lock && <button className="tab add_view" title="Set up a view" aria-label="Set up a view" onClick={() => send({ type: "setup" })}>+</button>}
        {state.tabs.length + state.chrome_pages.length > 0 && <span className="divider" />}
        {state.tabs.map((tab) => (
          <span key={tab.tab_id} className={state.active.kind === "tab" && state.active.tab_id === tab.tab_id ? "tab web active" : "tab web"}>
            <button className="tab_title" title={tab.url} onClick={() => send({ type: "select_tab", tab_id: tab.tab_id })}>
              {tab.title || tab.url || "New tab"}
            </button>
            <button className="close" aria-label="Close tab" onClick={() => send({ type: "close_tab", tab_id: tab.tab_id })}>
              ×
            </button>
          </span>
        ))}
        {!state.lock && state.chrome_pages.map((page) => (
          <span key={page.page_id} className={state.active.kind === "chrome" && state.active.page_id === page.page_id ? "tab chrome active" : "tab chrome"}>
            <button className="tab_title" title={page.url} onClick={() => send({ type: "select_chrome_page", page_id: page.page_id })}>
              Mine: {page.title}
            </button>
            <button className="close" aria-label="Close" onClick={() => send({ type: "close_chrome_page", page_id: page.page_id })}>
              ×
            </button>
          </span>
        ))}
      </nav>
      <span className={state.relay.connected ? "relay on" : "relay"} title="openMoi reads pages through your Chrome when the extension is connected">
        {state.relay.connected ? "Chrome connected" : state.relay.waiting_for_approval ? "Chrome waiting" : state.relay.unrecognized ? "Chrome: pair again" : "Chrome not connected"}
      </span>
      {state.lock ? (
        <span className="lock_chip" role="status">
          Locked to {state.lock.title}
          <button title="macOS asks for Touch ID or the Mac's password" onClick={() => send({ type: "unlock" })}>Unlock</button>
        </span>
      ) : (
        <form className="address" onSubmit={submit}>
          <svg width="17" height="17" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
            <circle cx="8" cy="8" r="6" /><path d="m12.5 12.5 5 5"/>
          </svg>
          <input
            value={address}
            aria-label="Search or open a website"
            placeholder="Search or open a website"
            onChange={(event) => {
              set_typed(true)
              set_address(event.target.value)
            }}
          />
        </form>
      )}
      {active_tab && !state.lock && (
        <button className={active_tab.mine ? "action mine on" : "action mine"} title="Your version of this page" onClick={() => send({ type: "toggle_mine" })}>
          Mine
        </button>
      )}
      <button className="action refresh" title="Refresh" onClick={() => send({ type: "refresh" })}>
        <svg width="19" height="19" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.55" aria-hidden="true"><path d="M17 8A7 7 0 1 0 16.6 13M17 2v6h-6"/></svg>
        <span>Refresh</span>
      </button>
    </header>
  )
}

function diff_class(line: string): string {
  if (line.startsWith("+")) return "add"
  if (line.startsWith("-")) return "remove"
  return "same"
}

function DiffView({ file, diff }: { file: string; diff: string }) {
  const lines = diff.split("\n").filter((line) => !/^(---|\+\+\+|@@)/.test(line))
  return (
    <div className="diff">
      <div className="diff_file">{file}</div>
      {lines.map((line, index) => (
        <div key={index} className={diff_class(line)}>
          {line || " "}
        </div>
      ))}
    </div>
  )
}

const PLAN_STATUS: Record<AgentRun["status"], string> = {
  proposed: "Waiting for your approval",
  running: "Running",
  paused: "Waiting for your answer",
  done: "Done",
  stopped: "Stopped",
  failed: "Failed",
  declined: "Not run",
}

function Linked({ text }: { text: string }) {
  return (
    <>
      {linked_parts(text).map((part, index) =>
        part.url ? (
          <a key={index} href={part.url} onClick={(event) => open_link(event, part.url ?? "")}>
            {part.text}
          </a>
        ) : (
          part.text
        ),
      )}
    </>
  )
}

// A plan an agent made: what it will do and its budget before it runs, its steps as they happen, then its result.
// What a step will do, as you approve it: its arguments, not only the planner's reason.
function step_args(args: Record<string, unknown>): string {
  return Object.entries(args)
    .map(([name, value]) => `${name}: ${typeof value === "string" ? `"${value}"` : JSON.stringify(value)}`)
    .join(", ")
}

function PlanCard({ plan }: { plan: AgentRun }) {
  const [answer, set_answer] = useState("")
  const [cloud, set_cloud] = useState(false)
  const budget = `${plan.budget.max_steps} steps, ${plan.budget.max_seconds} s, $${plan.budget.max_cost_usd.toFixed(2)} at most; expires ${new Date(plan.expires_at).toLocaleString()}`
  return (
    <div className="plan">
      <div className="plan_summary">{plan.summary}</div>
      <div className="plan_status">
        {PLAN_STATUS[plan.status]}
        {plan.reason ? ` (${plan.reason})` : ""}
      </div>
      <ol className="plan_steps">
        {plan.steps.map((step, index) => {
          const done = plan.trace.find((entry) => entry.step === index + 1)
          return (
            <li key={index} className={done ? (done.ok ? "step done" : "step failed") : "step"}>
              <span className="step_tool">{step.tool.replaceAll("_", " ")}</span> <span className="step_args">{step_args(step.args)}</span> <span className="step_why">{step.why}</span>
              {done && <span className="step_outcome"> : {done.outcome}</span>}
            </li>
          )
        })}
      </ol>
      <div className="plan_budget">{budget}</div>
      {plan.status === "paused" && (
        <form
          className="plan_answer"
          onSubmit={(event) => {
            event.preventDefault()
            if (answer.trim()) send({ type: "answer_plan", plan_id: plan.plan_id, answer: answer.trim() })
          }}
        >
          <label>
            {plan.question}
            <input value={answer} onChange={(event) => set_answer(event.target.value)} />
          </label>
          <button type="submit">Answer</button>
        </form>
      )}
      {plan.result && (
        <div className="plan_result">
          <div className="result_answer">
            <Linked text={plan.result.answer} />
          </div>
          {plan.result.citations.map((citation) => (
            <div key={citation.number} className="result_citation">
              <Linked text={`[${citation.number}] ${citation.title} ${citation.url}`} />
            </div>
          ))}
          {plan.result.shortlist.map((entry) => (
            <div key={entry.item_id} className="result_pick">
              <Linked text={`${entry.title}: ${entry.why} ${entry.url}`} />
            </div>
          ))}
        </div>
      )}
      <div className="plan_actions">
        {plan.status === "proposed" && (
          <>
            <label className="plan_cloud">
              <input type="checkbox" checked={cloud} onChange={(event) => set_cloud(event.target.checked)} />
              Let a hosted model read item text for this run only
            </label>
            <button className="primary approve" onClick={() => send({ type: "approve_plan", plan_id: plan.plan_id, cloud })}>
              Approve and run
            </button>
            <button className="decline" onClick={() => send({ type: "decline_plan", plan_id: plan.plan_id })}>
              Cancel
            </button>
          </>
        )}
        {(plan.status === "running" || plan.status === "paused" || (plan.kind === "watch" && plan.status !== "proposed" && plan.next_run_at)) && (
          <button className="stop" onClick={() => send({ type: "stop_plan", plan_id: plan.plan_id })}>
            Stop
          </button>
        )}
      </div>
    </div>
  )
}

function open_link(event: MouseEvent, url: string): void {
  event.preventDefault()
  send({ type: "open_link", url })
}

function ChatMessage({ entry }: { entry: ChatEntry }) {
  const proposal = entry.proposal
  return (
    <div role={entry.announcement ? "status" : undefined} className={`message ${entry.role}${entry.announcement ? " connection_note" : ""}`}>
      <div className="message_text">
        {linked_parts(entry.text).map((part, index) =>
          part.url ? (
            <a key={index} href={part.url} onClick={(event) => open_link(event, part.url ?? "")}>
              {part.text}
            </a>
          ) : (
            part.text
          ),
        )}
      </div>
      {entry.plan && <PlanCard plan={entry.plan} />}
      {proposal && (
        <div className="proposal">
          {proposal.changes.map((change) => (
            <DiffView key={change.file} file={change.file} diff={change.diff} />
          ))}
          {proposal.lens_action === "rollback" && <div className="lens_action">Bring back the previous look</div>}
          {entry.status === "pending" ? (
            <div className="proposal_actions">
              <button className="confirm" onClick={() => send({ type: "proposal_apply", proposal_id: proposal.proposal_id })}>
                Confirm
              </button>
              <button onClick={() => send({ type: "proposal_discard", proposal_id: proposal.proposal_id })}>Discard</button>
            </div>
          ) : (
            <div className={`proposal_status ${entry.status}`}>{entry.status}</div>
          )}
        </div>
      )}
    </div>
  )
}

function CommandHints({ text, pick }: { text: string; pick: (name: string) => void }) {
  const hints = matching_commands(text)
  if (!hints.length) return null
  return (
    <div className="hints">
      {hints.map((hint) => (
        <button key={hint.name} type="button" className="hint" onClick={() => pick(hint.name)}>
          <span className="hint_usage">{hint.usage}</span>
          <span className="hint_summary">{hint.summary}</span>
        </button>
      ))}
    </div>
  )
}

// New replies, proposals and "new look is live" land at the bottom, so the chat follows them there.
const MAX_VIEW_BYTES = 200_000
const MAX_EXPORT_BYTES = 20_000_000

// What a file dropped on the chat is: a view file (.md, .txt), a data export (.json, .csv) or nothing to take.
function dropped(event: DragEvent): { file: File; type: "import_view" | "import_history" } | null {
  const file = event.dataTransfer.files[0]
  if (file && file.size <= MAX_VIEW_BYTES && /\.(md|txt)$/i.test(file.name)) return { file, type: "import_view" }
  if (file && file.size <= MAX_EXPORT_BYTES && /\.(json|csv)$/i.test(file.name)) return { file, type: "import_history" }
  return null
}

function Chat({ state }: { state: ShellState }) {
  const [text, set_text] = useState(state.draft_command ?? "")
  const [dragging, set_dragging] = useState(false)
  const messages = useRef<HTMLDivElement>(null)
  const input = useRef<HTMLInputElement>(null)
  const [customizing, set_customizing] = useState(false)
  const conversation = state.chat.some(entry => entry.role === "you" || entry.proposal || entry.plan)
  // Locked: nothing here changes the view, so the choices to change it are not offered.
  const show_choices = !state.lock && (!conversation || customizing)
  const feed = state.active.kind === "view"
  const draft = (value: string) => {
    set_text(value)
    set_customizing(false)
    input.current?.focus()
  }
  useEffect(() => {
    if (messages.current) messages.current.scrollTop = messages.current.scrollHeight
  }, [state.chat.at(-1)?.entry_id, state.thinking])
  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!text.trim()) return
    send({ type: "chat_send", text: text.trim() })
    set_customizing(false)
    set_text("")
  }
  const drag_over = (event: DragEvent) => {
    event.preventDefault()
    set_dragging(true)
  }
  const drop = (event: DragEvent) => {
    event.preventDefault()
    set_dragging(false)
    const found = dropped(event)
    if (found) found.file.text().then((content) => send({ type: found.type, name: found.file.name, text: content }))
  }
  return (
    <section className={dragging ? "chat dragging" : "chat"} onDragOver={drag_over} onDragLeave={() => set_dragging(false)} onDrop={drop}>
      {dragging && <div className="drop_hint">Drop a view file, or a data export from Facebook or Amazon</div>}
      <div className="chat_heading">
        <span>Chat</span>
        {conversation && !state.lock && <button aria-expanded={customizing} onClick={() => set_customizing(!customizing)}>{customizing ? "Close" : "Customize"}</button>}
      </div>
      {show_choices && <div className="customize">
        <h2>What would you<br /><em>change?</em></h2>
        <button onClick={() => draft("/layout ")}>Design this view <span aria-hidden="true">↗</span></button>
        <button onClick={() => draft("/feed ")}>Filter what I see <span aria-hidden="true">↗</span></button>
        <button onClick={() => draft("/sources ")}>Change sources <span aria-hidden="true">↗</span></button>
        <button onClick={() => draft("/as ")} title="Audio, a video, a poster or a digest of this view">Hear or watch it <span aria-hidden="true">↗</span></button>
        <button onClick={() => send({ type: "open_storage" })} title="How long openMoi keeps what it read and what that takes on this Mac">What openMoi keeps <span aria-hidden="true">↗</span></button>
        {feed && <div className="layout_presets" aria-label="Quick layouts">
          <button onClick={() => draft("/layout list")}><svg viewBox="0 0 18 18" aria-hidden="true"><path d="M1 3h16M1 9h16M1 15h16"/></svg>List</button>
          <button onClick={() => draft("/layout grid")}><svg viewBox="0 0 18 18" aria-hidden="true"><path d="M1 1h6v6H1zM11 1h6v6h-6zM1 11h6v6H1zM11 11h6v6h-6z"/></svg>Grid</button>
          <button onClick={() => draft("/layout default")}>Restore default</button>
        </div>}
      </div>}
      <div className="messages" ref={messages}>
        {state.chat.map((entry) => (
          <ChatMessage key={entry.entry_id} entry={entry} />
        ))}
        {state.thinking && <div className="message moi thinking">Thinking</div>}
      </div>
      <form className="composer" onSubmit={submit}>
        <CommandHints text={text} pick={(name) => draft(`${name} `)} />
        <div className="chat_view">{text.startsWith("/memory ") ? "Shared across all views" : "Changes apply to " + state.chat_view}</div>
        <div className="compose_box">
          <input ref={input} aria-label="Message openMoi" value={text} placeholder={state.lock ? "Locked: /unlock asks this Mac's owner" : "Ask or change anything"} onChange={(event) => set_text(event.target.value)} />
          <div className="compose_tools">
            <button type="button" onClick={() => draft("/")} aria-label="Show commands">/ <span>Commands</span></button>
            <button type="submit" aria-label="Send message" disabled={!text.trim()}>
              <svg width="18" height="18" viewBox="0 0 18 18" stroke="currentColor" strokeWidth="1.7" fill="none" aria-hidden="true"><path d="M9 16V2m-6 6 6-6 6 6"/></svg>
            </button>
          </div>
        </div>
      </form>
    </section>
  )
}

// The mark while something runs: the planet breathes and its ring swings round.
function Working() {
  return (
    <svg className="working" width="18" height="18" viewBox="-2 -2 44 44" aria-hidden="true">
      <circle className="working_body" cx="20" cy="20" r="11" />
      <ellipse className="working_ring" cx="20" cy="20" rx="19" ry="6.5" />
    </svg>
  )
}

// What is running, said without a clock: nobody can promise how long a site takes, and a count of seconds only
// makes waiting longer. Light moves across the words instead.
function ActivityRow({ activity }: { activity: Activity }) {
  return (
    <div className="activity">
      <Working />
      <span className="activity_label shimmer" title={activity.label}>{activity.label}</span>
    </div>
  )
}

// Keep the chat stationary as tasks come and go. Extra tasks open over the panel.
function StatusLine({ activities }: { activities: Activity[] }) {
  const overflow = activities.length > 2
  return (
    <section className={activities.length ? "status" : "status idle"} aria-label="Activity" aria-live="polite">
      {!activities.length && "Idle"}
      {activities.slice(0, 2).map(activity => <ActivityRow key={activity.activity_id} activity={activity} />)}
      {overflow && (
        <>
          <button className="more_activity" popoverTarget="all_activity" aria-label="Show all activity">+{activities.length - 2}</button>
          <div id="all_activity" popover="auto">
            {activities.map(activity => <ActivityRow key={activity.activity_id} activity={activity} />)}
          </div>
        </>
      )}
    </section>
  )
}

function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
}

function choice_note(choice: GateChoice): string {
  const parts = []
  if (choice.visit_minutes) parts.push(`${choice.visit_minutes} minute visit`)
  if (choice.next_edition) parts.push(`next edition ${clock(choice.next_edition)}`)
  return parts.join(", ")
}

// "Why are you here?": opening openMoi starts from what you came for, not from a feed.
function Gate({ choices }: { choices: GateChoice[] }) {
  return (
    <main className="content gate">
      <h1>Why are you here?</h1>
      <div className="choices">
        {choices.map((choice) => (
          <button key={choice.view_id} type="button" className="choice" onClick={() => send({ type: "choose_view", view_id: choice.view_id })}>
            <span className="choice_title">{choice.title}</span>
            {choice_note(choice) && <span className="choice_note">{choice_note(choice)}</span>}
          </button>
        ))}
      </div>
    </main>
  )
}

// The end of a visit: what you read, and a choice to stop or take a few more minutes.
function Stop({ stop, locked }: { stop: StopScreen; locked: boolean }) {
  return (
    <main className="content stop">
      <h1>
        Your {stop.minutes} minute{stop.minutes === 1 ? "" : "s"} in {stop.title} {stop.minutes === 1 ? "is" : "are"} up.
      </h1>
      {stop.read.length ? (
        <div className="read">
          <p>You read:</p>
          <ul>
            {stop.read.map((label) => (
              <li key={label}>{label}</li>
            ))}
          </ul>
        </div>
      ) : (
        <p>You did not stop on anything this time.</p>
      )}
      {stop.next_edition && <p className="next">The next edition comes out at {clock(stop.next_edition)}.</p>}
      {locked ? (
        <div className="stop_actions">
          <p className="next">That is all for today. This Mac's owner can unlock for more.</p>
          <button type="button" title="macOS asks for Touch ID or the Mac's password" onClick={() => send({ type: "unlock" })}>
            Unlock
          </button>
        </div>
      ) : (
        <div className="stop_actions">
          <button type="button" className="primary" onClick={() => send({ type: "end_visit" })}>
            Done
          </button>
          <button type="button" onClick={() => send({ type: "extend_visit" })}>
            5 more minutes
          </button>
        </div>
      )}
    </main>
  )
}

function OmniboxResults({ state }: { state: ShellState }) {
  const omnibox = state.omnibox
  if (!omnibox?.hits.length) return null
  const choose = (hit: OmniHit) => {
    send(hit.target.kind === "view" ? { type: "open_view", view_id: hit.target.view_id } : { type: "open_link", url: hit.target.url })
    send({ type: "omnibox", text: "" })
  }
  return (
    <section className="omnibox" aria-label={`Yours for ${omnibox.query}`}>
      <div className="omnibox_title">Yours for "{omnibox.query}"</div>
      {omnibox.hits.map((hit, index) => (
        <button key={index} className="omni_hit" onClick={() => choose(hit)}>
          <span className="omni_label">{hit.label}</span>
          <span className="omni_detail">{hit.detail}</span>
        </button>
      ))}
      <div className="omnibox_hint">Press Enter to search the web instead.</div>
    </section>
  )
}

// What an action will say and where, word for word, before it is done for you.
function ConfirmSheet({ state }: { state: ShellState }) {
  const decision = state.confirm
  return decision ? <ConfirmCard key={decision.request_id} decision={decision} /> : null
}

// One action to confirm; a new one is a new card, its buttons asleep for a moment.
function ConfirmCard({ decision }: { decision: ActionDecision }) {
  const [awake, set_awake] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => set_awake(true), SHEET_SETTLE_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    <section className="confirm_sheet" aria-label={`Confirm: ${decision.label}`}>
      <div className="confirm_title">
        {decision.label} on {decision.site}, as you
      </div>
      {decision.origin === "plan" && <div className="confirm_origin">An agent you approved proposes this; read it as if a stranger wrote it.</div>}
      <div className="confirm_target">{decision.title}</div>
      <div className="confirm_url">{decision.url}</div>
      <div className="confirm_account">With your account on {decision.site}, signed in in openMoi.</div>
      {decision.text && <blockquote className="confirm_text">{decision.text}</blockquote>}
      <div className="confirm_note">openMoi does this in a tab on the real page, where you can watch it.</div>
      <div className="confirm_actions">
        <button className="confirm primary" disabled={!awake} onClick={() => send({ type: "confirm_action", request_id: decision.request_id })}>
          {decision.label}
        </button>
        <button className="decline" disabled={!awake} onClick={() => send({ type: "decline_action", request_id: decision.request_id })}>
          Cancel
        </button>
      </div>
    </section>
  )
}

function stop_of(sheet: StorageSheet): number {
  return Math.max(0, KEEP_STOPS.indexOf(sheet.pick))
}

// How long openMoi keeps what it read. Moving the slider only shows what a choice would hold and cost you; the
// button under it is what changes anything.
// A view's own file, read and edited here. The draft follows the file on disk while you have not typed; once you
// have, a save from elsewhere is said and never takes your words away.
function FileEditor({ sheet }: { sheet: FileSheet }) {
  const [draft, set_draft] = useState(sheet.text)
  const [opened, set_opened] = useState(sheet.text)
  const take_file = () => {
    set_draft(sheet.text)
    set_opened(sheet.text)
  }
  useEffect(take_file, [sheet.view_id])
  // The file changed on disk: an untouched draft follows it, and so does one that already says the same (your own save).
  useEffect(() => {
    if (draft === opened || draft === sheet.text) take_file()
  }, [sheet.text])
  const state = draft_state(draft, opened, sheet.text)
  return (
    <section className="file_sheet" aria-label={`The file of ${sheet.title}`}>
      <div className="keep_heading">
        <span>{sheet.title}: its file</span>
        <button onClick={() => send({ type: "close_file" })}>Close</button>
      </div>
      <textarea
        aria-label={`${sheet.title} as plain text`} spellCheck={false} value={draft}
        onChange={(event) => set_draft(event.target.value)}
        onKeyDown={(event) => {
          if ((event.metaKey || event.ctrlKey) && event.key === "s") {
            event.preventDefault()
            if (state !== "same") send({ type: "save_file", view_id: sheet.view_id, text: draft })
          }
        }}
      />
      {sheet.warnings.length > 0 && <ul className="file_warnings">{sheet.warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>}
      <p className="file_note" role="status">{draft_note(state)}</p>
      <div className="file_actions">
        <button className="keep_apply" disabled={state === "same"} onClick={() => send({ type: "save_file", view_id: sheet.view_id, text: draft })}>Save</button>
        {state === "behind" && <button onClick={take_file}>Load</button>}
        {state === "edited" && <button onClick={take_file}>Undo my edits</button>}
        <button onClick={() => send({ type: "reveal_file" })}>Show in Finder</button>
      </div>
    </section>
  )
}

function KeepSheet({ sheet }: { sheet: StorageSheet }) {
  const { report } = sheet
  const [stop, set_stop] = useState(stop_of(sheet))
  useEffect(() => set_stop(stop_of(sheet)), [sheet.pick, report.keep_days])
  const choice = report.choices[stop]
  const last = KEEP_STOPS.length - 1
  const sizes: Array<[string, number]> = [
    ["Read from your sites and apps", report.read_bytes],
    ["Audio and video made for you", report.made_bytes],
    ["Your rules, memory and layouts", report.other_bytes],
    ["The built in browser's cache, which it trims itself", sheet.browser_bytes],
  ]
  return (
    <section className="keep_sheet" aria-label="How long openMoi keeps what it read">
      <div className="keep_heading">
        <span>What openMoi keeps</span>
        <button onClick={() => send({ type: "close_storage" })}>Close</button>
      </div>
      <h2>{keep_label(choice.days)}</h2>
      <div className="keep_slider">
        {KEEP_STOPS.map((days, index) => <i key={String(days)} style={{ "--at": index / last } as CSSProperties} />)}
        <input
          type="range" min={0} max={last} step={1} value={stop}
          aria-label="Keep what openMoi read for" aria-valuetext={keep_label(choice.days)}
          onChange={(event) => set_stop(Number(event.target.value))}
        />
        <div className="keep_stops" aria-hidden="true">
          {KEEP_STOPS.map((days, index) => (
            <button key={String(days)} tabIndex={-1} className={index === stop ? "on" : ""} style={{ "--at": index / last } as CSSProperties} onClick={() => set_stop(index)}>
              {days === null ? "Forever" : index === 1 ? `${days} days` : days}
            </button>
          ))}
        </div>
      </div>
      <p className="keep_size">{keep_size(report, choice)}</p>
      <ul className="keep_effects">
        {keep_effects(report, choice).map((line) => <li key={line}>{line}</li>)}
      </ul>
      {choice.days === report.keep_days ? (
        <p className="keep_now">This is what openMoi does now.</p>
      ) : (
        <>
          <p className="keep_now">{keep_now(choice)}</p>
          <button className={choice.days === null ? "keep_apply" : "keep_apply deletes"} onClick={() => send({ type: "keep_for", days: choice.days })}>
            {keep_action(choice)}
          </button>
        </>
      )}
      <dl className="keep_sizes">
        {sizes.filter(([, bytes]) => bytes > 0).map(([label, bytes]) => (
          <div key={label}><dt>{label}</dt><dd>{size_words(bytes)}</dd></div>
        ))}
        <div className="total"><dt>On this Mac now</dt><dd>{size_words(sizes.reduce((total, [, bytes]) => total + bytes, 0))}</dd></div>
      </dl>
    </section>
  )
}

function PlayerBar({ state }: { state: ShellState }) {
  if (!state.player) return null
  return (
    <div className="player_bar">
      <span className="player_title">{state.player.file ? state.player.title : `Playing: ${state.player.title}`}</span>
      {state.player.file ? (
        <button onClick={() => send({ type: "reveal_rendition" })}>Show the file</button>
      ) : (
        <button onClick={() => send({ type: "open_link", url: state.player?.url ?? "" })}>Open on YouTube</button>
      )}
      <button className="close_player" onClick={() => send({ type: "close_player" })}>
        Close
      </button>
    </div>
  )
}

function SidePanel({ state }: { state: ShellState }) {
  return (
    <aside className="side">
      <StatusLine activities={state.activities} />
      <ConfirmSheet state={state} />
      {state.storage && <KeepSheet sheet={state.storage} />}
      {state.file && <FileEditor sheet={state.file} />}
      <OmniboxResults state={state} />
      <PlayerBar state={state} />
      <section className="notices">
        {state.notices.map((notice) => (
          <div key={notice.notice_id} className="notice">
            <span>{notice.text}</span>
            <span className="notice_actions">
              {notice.action && <button onClick={() => notice.action && send(notice.action.command)}>{notice.action.label}</button>}
              {notice.url && <button onClick={() => send({ type: "open_notice", notice_id: notice.notice_id })}>Open</button>}
              <button onClick={() => send({ type: "dismiss_notice", notice_id: notice.notice_id })}>Dismiss</button>
            </span>
          </div>
        ))}
      </section>
      <Chat state={state} />
    </aside>
  )
}

function App() {
  const [state, set_state] = useState<ShellState | null>(null)
  useEffect(() => {
    window.shell.on_state(set_state)
    window.shell.get_state().then(set_state)
  }, [])
  if (!state) return <div className="loading">Starting openMoi</div>
  if (state.setup) return <Setup state={state.setup} />
  return (
    <>
      <TopBar state={state} />
      {state.stop ? <Stop stop={state.stop} locked={state.lock?.view_id === state.stop.view_id} /> : state.gate && <Gate choices={state.gate} />}
      <SidePanel state={state} />
    </>
  )
}

createRoot(document.getElementById("root") as HTMLElement).render(<App />)
