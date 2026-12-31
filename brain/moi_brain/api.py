"""HTTP API the shell calls. Thin on purpose: every handler delegates to the Brain."""

import base64
import hmac
import uuid
from datetime import datetime
from operator import attrgetter
from typing import Annotated, Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from moi_brain.apps import AppError, Capability
from moi_brain.brain import SEARCH_LIMIT, AppAccess, Brain, CollectionInfo, ContentWanted, FormAsk, LibraryRules, LookupStart, OwnerLock, SiteInfo, ViewFile, VoiceState, MineRequest, MomentKind, Overview, PageSource, PeopleReply, SearchHit, ShopStart, ViewPage, ViewSchedule, WatchReport
from moi_brain.content import MAX_CONTENT
from moi_brain.watch import MAX_WATCH_TEXT
from moi_brain.mirror import Mirror
from moi_brain.compile import BadInput, ViewInfo, check_view_id
from moi_brain.config import KeepDays, ModelChange, ModelInfo
from moi_brain.edits import EditScope, Proposal, StaleProposal
from moi_brain.library import LibraryRow
from moi_brain.extractors import ExtractorSpec
from moi_brain.actions import ActionDecision, ActionRequest, ActionResult
from moi_brain.agents import AgentKind, AgentRun
from moi_brain.answers import Answer
from moi_brain.health import RunReport, Verdict
from moi_brain.lens_gen import LensVerdict
from moi_brain.items import Event, Item, ViewItem
from moi_brain.llm import LlmError, PrivacyBlocked
from moi_brain.rank import PAGE_SIZE
from moi_brain.onboarding import Connection, Filter, Onboarding, Preview, SaveView, Source, connect, reading_mode
from moi_brain.forms import MAX_SCENES, Sheet
from moi_brain.renditions import MAX_SHOTS
from moi_brain.relay import CALL_TIMEOUT_SECONDS, RelayError
from moi_brain.renditions import Rendition
from moi_brain.storage import Kept, StorageReport
from moi_brain.tools import TOOLS, ToolError, install

router = APIRouter()
LensKind = Literal["feed", "article", "listing"]
MAX_SKELETON = 250_000
MAX_LENS_HTML = 400_000
MAX_SCREENSHOT = 12_000_000
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def get_brain(request: Request) -> Brain:
    return request.app.state.brain


def check_token(request: Request, x_moi_token: Annotated[str | None, Header()] = None) -> None:
    """Every request carries the shell's token, compared in constant time and names this server as its host,
    so a web page that rebinds a domain name to 127.0.0.1 is turned away too."""
    if not hmac.compare_digest((x_moi_token or "").encode(), request.app.state.token.encode()):
        raise HTTPException(status_code=401, detail="bad token")
    allowed_hosts = request.app.state.allowed_hosts
    if allowed_hosts and request.headers.get("host") not in allowed_hosts:
        raise HTTPException(status_code=421, detail="wrong host")


BrainDep = Annotated[Brain, Depends(get_brain)]


class KeepRequest(BaseModel):
    """How long what was read is kept: a number of days, or none for forever."""

    keep_days: KeepDays | None


class RefreshRequest(BaseModel):
    view_id: str
    force: bool = False


class RefreshResponse(BaseModel):
    page_sources: list[PageSource]


class IngestRequest(BaseModel):
    source_id: str
    records: list[dict[str, Any]]
    page_url: str | None = None
    view_id: str | None = None
    kind: LensKind = "listing"


class IngestResponse(BaseModel):
    items: list[Item]
    # Positions of records the source had stored before this call.
    already: list[int] = Field(default_factory=list)
    view_items: list[ViewItem] = Field(default_factory=list)
    lens_stale: bool = False
    layout_hash: str = ""
    # A page you turned into your own: what it pushed that was left out, in one line; empty when nothing was.
    note: str = ""


class FollowsRequest(BaseModel):
    list_url: str
    records: list[dict[str, Any]] = Field(max_length=5000)


class LensGenerateRequest(BaseModel):
    view_id: str
    kind: LensKind = "feed"
    last_error: str | None = Field(default=None, max_length=2000)
    # The words of an open form (a newspaper, a table): the lens is written for that form, not for the Layout.
    form: str = Field(default="", max_length=300)


class FormAskRequest(BaseModel):
    view_id: str
    kind: LensKind = "feed"
    words: str = Field(min_length=1, max_length=300)


class SheetRequest(BaseModel):
    view_id: str
    kind: LensKind = "feed"
    form: str = Field(min_length=1, max_length=300)
    # The items the form is of when it is not the whole view: a page you turned into your own, or one item.
    item_ids: list[str] = Field(default_factory=list, max_length=200)


class LockRequest(BaseModel):
    view_id: str


class LockUsedRequest(BaseModel):
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    minutes: int = Field(ge=0, le=24 * 60)


class OwnerRequest(BaseModel):
    # What macOS says openMoi is asking for, in its own dialog.
    reason: str = Field(min_length=1, max_length=120)


class LibraryRequest(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_]{0,39}$")


class LibraryRuleRequest(LibraryRequest):
    view_id: str
    number: int = Field(ge=1, le=999)


class LibraryAtRequest(BaseModel):
    # The https address of a library's index; none for the shipped library alone.
    url: str | None = Field(default=None, max_length=500)


class ViewFileRequest(BaseModel):
    # The whole file as typed in the app.
    text: str


class PileRequest(BaseModel):
    view_id: str
    # How to pile the view: by topic, by person, or as it comes (empty).
    by: Literal["topic", "person", ""] = ""


class PlaceRequest(BaseModel):
    # What you call it ("desk") and where it is.
    name: str = Field(min_length=1, max_length=40)
    address: str = Field(min_length=3, max_length=200)


class LanguageRequest(BaseModel):
    view_id: str
    # A language by name ("Spanish"); empty for the view's own words.
    language: str = Field(default="", max_length=60)


class LensAcceptRequest(BaseModel):
    view_id: str
    kind: LensKind = "feed"
    html: str = Field(min_length=1, max_length=MAX_LENS_HTML)
    # The Layout hash the lens was generated for; without it, the Layout's hash now.
    layout_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{8,64}$")
    form: str = Field(default="", max_length=300)


class LensJudgeRequest(BaseModel):
    view_id: str
    kind: LensKind = "feed"
    # A PNG screenshot of the lens with made up items, base64.
    screenshot: str = Field(min_length=1, max_length=MAX_SCREENSHOT)
    form: str = Field(default="", max_length=300)


class ExtractorGenerateRequest(BaseModel):
    url: str
    skeleton: str = Field(min_length=1, max_length=MAX_SKELETON)
    last_error: str | None = Field(default=None, max_length=2000)


class SpecResponse(BaseModel):
    spec: ExtractorSpec | None


class RelayCallRequest(BaseModel):
    op: Literal["open", "run", "close", "url"]
    args: dict[str, Any] = Field(default_factory=dict)
    timeout_s: float = Field(default=CALL_TIMEOUT_SECONDS, gt=0, le=120)


class RelayTrustRequest(BaseModel):
    extension_id: str = Field(pattern=r"^[a-z]{32}$")


class RelayPoll(BaseModel):
    revision: int
    status: dict[str, Any]
    events: list[MineRequest]


class ChangeRequest(BaseModel):
    channel: Literal["views", "relay"] = "views"
    revision: int = Field(ge=0)
    timeout_ms: int = Field(ge=1, le=30_000)


class ViewRequest(BaseModel):
    exclude_ids: list[str] = Field(default_factory=list)
    limit: int = Field(default=PAGE_SIZE, ge=1, le=500)


class EventsRequest(BaseModel):
    events: list[Event]


class EditRequest(BaseModel):
    view_id: str
    text: str = Field(min_length=1, max_length=2000)
    item_id: str | None = None
    scope: EditScope = "any"


class NewViewRequest(BaseModel):
    view_id: str = Field(min_length=1, max_length=60)
    title: str | None = Field(default=None, max_length=80)


class ProposalRequest(BaseModel):
    proposal_id: str


class ImportRequest(BaseModel):
    name: str = Field(default="", max_length=200)
    text: str | None = Field(default=None, max_length=200_000)
    url: str | None = Field(default=None, max_length=2000)


class HistoryRequest(BaseModel):
    name: str = Field(max_length=200)
    text: str = Field(max_length=20_000_000)


class ShareRequest(BaseModel):
    view_id: str


class ContentRequest(BaseModel):
    item_id: str
    purpose: Literal["summary", "note", "offline"]
    title: str = Field(default="", max_length=500)
    text: str = Field(default="", max_length=MAX_CONTENT * 2)
    caption_url: str | None = Field(default=None, max_length=2000)


class WatchReportRequest(BaseModel):
    url: str
    title: str = Field(default="", max_length=500)
    text: str = Field(max_length=MAX_WATCH_TEXT * 5)


class MomentRequest(BaseModel):
    view_id: str
    kind: MomentKind


class ScheduleDoneRequest(BaseModel):
    view_id: str
    edition: datetime


class FormMadeRequest(BaseModel):
    view_id: str
    # The ready time the form was made for.
    ready: datetime


# Which brain process answers: a new one after a restart has a new boot.
BOOT = uuid.uuid4().hex


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "boot": BOOT}


@router.get("/setup")
def setup_status(request: Request) -> bool:
    return request.app.state.setup.marker.exists()


@router.post("/setup/model")
def setup_model(body: Connection, brain: BrainDep) -> ModelInfo:
    return connect(brain, body)


@router.post("/setup/mode")
def setup_mode(body: Source, brain: BrainDep) -> str:
    return reading_mode(brain, body.url)


@router.post("/setup/source")
def setup_source(body: Source, request: Request) -> Preview:
    return request.app.state.setup.read(body)


@router.post("/setup/filter")
def setup_filter(body: Filter, request: Request) -> Preview:
    return request.app.state.setup.filter(body)


@router.post("/setup/save")
def setup_save(body: SaveView, request: Request) -> ViewInfo:
    return request.app.state.setup.save(body)


@router.post("/setup/close")
def setup_close(request: Request) -> None:
    setup = request.app.state.setup
    with setup.lock:
        setup.draft = None
        setup.marker.unlink(missing_ok=True)


@router.get("/views")
def list_views(brain: BrainDep) -> list[ViewInfo]:
    return brain.compiler.view_infos()


@router.post("/views")
def create_view(body: NewViewRequest, brain: BrainDep) -> ViewInfo:
    return brain.create_view(body.view_id, body.title)


@router.get("/model")
def model_settings(brain: BrainDep) -> ModelInfo:
    return brain.model_settings()


@router.post("/model")
def update_model(body: ModelChange, brain: BrainDep) -> ModelInfo:
    return brain.update_model(body)


@router.get("/storage")
def storage(brain: BrainDep) -> StorageReport:
    return brain.storage()


@router.post("/storage")
def keep(body: KeepRequest, brain: BrainDep) -> Kept:
    return brain.keep(body.keep_days)


@router.get("/overview/{view_id}")
def overview(view_id: str, brain: BrainDep) -> Overview:
    return brain.overview(view_id)


@router.post("/refresh")
def refresh(body: RefreshRequest, brain: BrainDep) -> RefreshResponse:
    return RefreshResponse(page_sources=brain.start_refresh(body.view_id, body.force))


@router.post("/ingest")
def ingest(body: IngestRequest, brain: BrainDep) -> IngestResponse:
    if body.view_id is None:
        already = brain.already_stored(body.source_id, body.records, body.page_url)
        return IngestResponse(items=brain.ingest(body.source_id, body.records, body.page_url), already=already)
    items, view_items, note = brain.ingest_page(body.view_id, body.source_id, body.records, body.page_url)
    stale, layout_hash = brain.lens_state(body.view_id, body.kind)
    return IngestResponse(items=items, view_items=view_items, lens_stale=stale, layout_hash=layout_hash, note=note)


@router.post("/follows")
def follows(body: FollowsRequest, brain: BrainDep) -> dict[str, int]:
    return {"stored": brain.add_follows(body.list_url, body.records)}


@router.post("/changes")
def wait_for_change(body: ChangeRequest, brain: BrainDep) -> int:
    changes = brain.relay_changes if body.channel == "relay" else brain.changes
    return changes.wait(body.revision, body.timeout_ms / 1000)


@router.post("/view/{view_id}")
def view_page(view_id: str, body: ViewRequest, brain: BrainDep) -> ViewPage:
    return brain.view_page(view_id, body.exclude_ids, body.limit)


@router.post("/view/{view_id}/early")
def open_early(view_id: str, brain: BrainDep) -> dict[str, str]:
    brain.open_early(view_id)
    return {"status": "open"}


@router.post("/import")
def import_view(body: ImportRequest, brain: BrainDep) -> Proposal:
    return brain.import_view(body.name, body.text, body.url)


@router.post("/google/connect")
def google_connect(brain: BrainDep) -> dict[str, str]:
    return {"auth_url": brain.google_connect()}


@router.get("/google/status")
def google_status(brain: BrainDep) -> dict[str, Any]:
    return brain.google_status()


@router.post("/packs/update")
def update_packs(brain: BrainDep) -> dict[str, str]:
    return {"status": brain.update_packs()}


@router.post("/history")
def import_history(body: HistoryRequest, brain: BrainDep) -> dict[str, Any]:
    source_id, stored = brain.import_history(body.name, body.text)
    return {"source_id": source_id, "stored": stored}


@router.post("/share")
def share_view(body: ShareRequest, brain: BrainDep) -> dict[str, str]:
    return {"path": brain.share_view(body.view_id)}


@router.get("/content/wanted")
def content_wanted(brain: BrainDep, limit: int = 5) -> list[ContentWanted]:
    return brain.content_wanted(min(max(limit, 1), 20))


class ContentResponse(BaseModel):
    status: str
    # The item with its summary, so an open view can show it in place.
    item: Item | None = None


@router.post("/content")
def add_content(body: ContentRequest, brain: BrainDep) -> ContentResponse:
    status = brain.add_content(body.item_id, body.purpose, body.title, body.text, body.caption_url)
    return ContentResponse(status=status, item=brain.store.get_item(body.item_id) if status in ("summarized", "saved") else None)


class SaveRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    item_id: str = Field(min_length=1, max_length=200)
    saved: bool = True


class CollectionViewRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class ExportRequest(BaseModel):
    format: Literal["md", "json"] = "md"
    collection: str | None = Field(default=None, max_length=60)
    view_id: str | None = None


class HighlightRequest(BaseModel):
    item_id: str = Field(min_length=1, max_length=200)
    quote: str = Field(default="", max_length=5000)
    note: str = Field(default="", max_length=5000)


class AgentRequest(BaseModel):
    kind: AgentKind
    request: str = Field(min_length=1, max_length=2000)


class AgentAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)


@router.post("/agents")
def plan_agent(body: AgentRequest, brain: BrainDep) -> AgentRun:
    return brain.plan_agent(body.kind, body.request)


@router.get("/agents")
def agent_runs(brain: BrainDep) -> list[AgentRun]:
    return sorted(brain.agent_runs.values(), key=attrgetter("created_at"), reverse=True)[:50]


@router.get("/agents/due")
def agents_due(brain: BrainDep) -> list[str]:
    return brain.agents_due()


@router.get("/agents/{plan_id}")
def agent_run(plan_id: str, brain: BrainDep) -> AgentRun:
    return brain.agent_run(plan_id)


class ApproveRequest(BaseModel):
    # Let a hosted model read item text for this run only.
    cloud: bool = False


@router.post("/agents/{plan_id}/approve")
def approve_agent(plan_id: str, brain: BrainDep, body: ApproveRequest | None = None) -> AgentRun:
    return brain.approve_agent(plan_id, body.cloud if body else False)


@router.post("/agents/{plan_id}/decline")
def decline_agent(plan_id: str, brain: BrainDep) -> AgentRun:
    return brain.decline_agent(plan_id)


@router.post("/agents/{plan_id}/stop")
def stop_agent(plan_id: str, brain: BrainDep) -> AgentRun:
    return brain.stop_agent(plan_id)


@router.post("/agents/{plan_id}/answer")
def answer_agent(plan_id: str, body: AgentAnswer, brain: BrainDep) -> AgentRun:
    return brain.answer_agent(plan_id, body.answer)


@router.get("/proposals/{proposal_id}")
def proposal(proposal_id: str, brain: BrainDep) -> Proposal:
    found = brain.editor.proposals.get(proposal_id)
    if found is None:
        raise HTTPException(status_code=404, detail="no such proposal")
    return found


@router.get("/actions/pending")
def pending_actions(brain: BrainDep) -> list[ActionDecision]:
    return brain.pending_plan_actions()


@router.post("/actions/check")
def check_action(body: ActionRequest, brain: BrainDep) -> ActionDecision:
    return brain.check_action(body)


@router.post("/actions/result")
def action_result(body: ActionResult, brain: BrainDep) -> dict[str, Any]:
    return {"recorded": True, "item": brain.action_result(body)}


@router.get("/actions/log")
def action_log(brain: BrainDep, limit: int = 50) -> list[dict[str, Any]]:
    return brain.audit.entries()[-min(max(limit, 1), 500):]


class ShopRequest(BaseModel):
    query: str = Field(min_length=1, max_length=200)
    view_id: str | None = None


@router.post("/shop")
def shop(body: ShopRequest, brain: BrainDep) -> ShopStart:
    return brain.shop(body.query, body.view_id)


class DeleteRequest(BaseModel):
    confirm: str = Field(max_length=40)


@router.post("/data/export")
def export_data(brain: BrainDep) -> dict[str, str]:
    return {"path": brain.export_everything()}


@router.post("/data/delete")
def delete_data(body: DeleteRequest, brain: BrainDep) -> dict[str, str]:
    return {"status": brain.delete_everything(body.confirm)}


class LookupRequest(BaseModel):
    view_id: str = Field(min_length=1, max_length=100)
    item_id: str = Field(min_length=1, max_length=100)
    entity: str = Field(min_length=1, max_length=100)


@router.post("/lookup")
def lookup(body: LookupRequest, brain: BrainDep) -> LookupStart:
    return brain.lookup(body.view_id, body.item_id, body.entity)


class AllowRequest(BaseModel):
    capability: Capability


class RenditionRequest(BaseModel):
    view_id: str
    # The form in plain words: "a two minute video", "read it to me", "a digest".
    words: str = Field(min_length=1, max_length=300)
    item_ids: list[str] = Field(default_factory=list, max_length=100)


class RenditionStep(BaseModel):
    # The pictures the lens engine drew for its step, by file name: for a film, each scene's words and each of its
    # shots, then the closing card.
    drawn: list[str] = Field(default_factory=list, max_length=MAX_SCENES * (1 + MAX_SHOTS) + 1)


class ToolInstall(BaseModel):
    name: Literal[tuple(TOOLS)]  # type: ignore[valid-type]


class ToolInstalled(BaseModel):
    installed: bool
    message: str


@router.get("/apps")
def apps(brain: BrainDep) -> AppAccess:
    return brain.app_access()


@router.post("/apps/allow")
def allow_app(body: AllowRequest, brain: BrainDep) -> AppAccess:
    return brain.allow_app(body.capability)


@router.post("/rendition")
def start_rendition(body: RenditionRequest, brain: BrainDep) -> Rendition:
    return brain.renditions.start(check_view_id(body.view_id), body.words, body.item_ids)


@router.post("/rendition/{rendition_id}/step")
def rendition_step(rendition_id: str, body: RenditionStep, brain: BrainDep) -> Rendition:
    return brain.renditions.step(rendition_id, body.drawn)


@router.get("/renditions")
def renditions(brain: BrainDep, view_id: str | None = None) -> list[Rendition]:
    return brain.renditions.listed(check_view_id(view_id) if view_id else None)


@router.post("/tools/install")
def install_tool(body: ToolInstall) -> ToolInstalled:
    """Installs one declared tool with its own declared command: asked for by you, from the prompt that named it."""
    try:
        return ToolInstalled(installed=True, message=install(body.name))
    except ToolError as error:
        return ToolInstalled(installed=False, message=str(error))


@router.post("/people/suggest")
def people_suggest(brain: BrainDep) -> PeopleReply:
    return brain.people_reply()


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@router.post("/ask")
def ask(body: AskRequest, brain: BrainDep) -> Answer:
    return brain.ask(body.question)


@router.post("/collections")
def save_item(body: SaveRequest, brain: BrainDep) -> CollectionInfo:
    return brain.save_item(body.name, body.item_id, body.saved)


@router.post("/collections/view")
def collection_view(body: CollectionViewRequest, brain: BrainDep) -> ViewInfo:
    return brain.collection_view(body.name)


@router.get("/collections")
def collections(brain: BrainDep) -> list[CollectionInfo]:
    return brain.collections()


@router.post("/export")
def export(body: ExportRequest, brain: BrainDep) -> dict[str, str]:
    return {"path": str(brain.export(body.format, body.collection, body.view_id))}


@router.post("/highlight")
def highlight(body: HighlightRequest, brain: BrainDep) -> dict[str, str]:
    return {"line": brain.highlight(body.item_id, body.quote, body.note)}


@router.get("/watches/due")
def watches_due(brain: BrainDep) -> list[PageSource]:
    return brain.watches_due()


@router.post("/watches/report")
def watch_report(body: WatchReportRequest, brain: BrainDep) -> WatchReport:
    return brain.watch_report(body.url, body.title, body.text)


@router.post("/moments")
def moments(body: MomentRequest, brain: BrainDep) -> dict[str, str]:
    brain.add_moment(body.view_id, body.kind)
    return {"status": "recorded"}


@router.get("/mirror")
def mirror(brain: BrainDep, days: int = 7) -> Mirror:
    return brain.mirror(days)


@router.get("/mirror/weekly")
def weekly_mirror(brain: BrainDep) -> Mirror | None:
    return brain.weekly_mirror()


@router.get("/search")
def search(brain: BrainDep, q: str, limit: int = SEARCH_LIMIT) -> list[SearchHit]:
    return brain.search(q, limit)


@router.get("/schedule")
def schedule(brain: BrainDep) -> list[ViewSchedule]:
    return brain.schedules()


@router.post("/schedule/done")
def schedule_done(body: ScheduleDoneRequest, brain: BrainDep) -> dict[str, str]:
    brain.schedule_done(body.view_id, body.edition)
    return {"status": "done"}


@router.post("/schedule/form_made")
def form_made(body: FormMadeRequest, brain: BrainDep) -> dict[str, str]:
    brain.form_made(body.view_id, body.ready)
    return {"status": "done"}


@router.post("/events")
def events(body: EventsRequest, brain: BrainDep) -> dict[str, Any]:
    brain.record_events(body.events)
    return {"recorded": len(body.events), "notes": brain.notes_wanted(body.events)}


@router.post("/edit")
def edit(body: EditRequest, brain: BrainDep) -> Proposal:
    return brain.propose_edit(body.view_id, body.text, body.item_id, body.scope)


@router.post("/edit/apply")
def apply_edit(body: ProposalRequest, brain: BrainDep, background: BackgroundTasks) -> Proposal:
    proposal = brain.apply_edit(body.proposal_id)
    background.add_task(brain.compile_edit, proposal.view_id)
    return proposal


@router.post("/edit/discard")
def discard_edit(body: ProposalRequest, brain: BrainDep) -> dict[str, str]:
    brain.editor.discard(body.proposal_id)
    return {"status": "discarded"}


@router.get("/lens/{view_id}", response_class=HTMLResponse)
def lens(view_id: str, brain: BrainDep, kind: LensKind = "feed", form: Annotated[str | None, Query(max_length=300)] = None) -> str:
    return brain.lens_html(view_id, kind, form)


@router.post("/form/ask")
def form_ask(body: FormAskRequest, brain: BrainDep) -> FormAsk:
    return brain.form_ask(body.view_id, body.kind, body.words)


@router.get("/views/{view_id}/file")
def view_file(view_id: str, brain: BrainDep) -> ViewFile:
    return brain.view_file(view_id)


@router.post("/views/{view_id}/file")
def save_view_file(view_id: str, body: ViewFileRequest, brain: BrainDep) -> ViewFile:
    return brain.save_view_file(view_id, body.text)


@router.get("/lock")
def owner_lock(brain: BrainDep) -> OwnerLock | None:
    return brain.owner_lock()


@router.post("/lock")
def lock_to(body: LockRequest, brain: BrainDep) -> OwnerLock:
    return brain.lock_to(check_view_id(body.view_id))


@router.post("/lock/used")
def lock_used(body: LockUsedRequest, brain: BrainDep) -> OwnerLock | None:
    return brain.lock_used(body.day, body.minutes)


@router.post("/lock/open")
def lock_open(brain: BrainDep) -> dict[str, str]:
    brain.lock_open()
    return {"status": "open"}


@router.get("/owner")
def owner_can(brain: BrainDep) -> dict[str, bool]:
    return {"can": brain.mac.owner_can()}


@router.post("/owner/ask")
def owner_ask(body: OwnerRequest, brain: BrainDep) -> dict[str, bool]:
    """Whether this Mac's owner said yes in the system's dialog; a Mac that cannot ask says no."""
    try:
        return {"owner": brain.mac.owner_ask(body.reason)}
    except AppError:
        return {"owner": False}


@router.get("/library")
def library(brain: BrainDep) -> list[LibraryRow]:
    return brain.library()


@router.get("/library/{name}/rules")
def library_rules(name: str, brain: BrainDep) -> LibraryRules:
    return brain.library_rules(name)


@router.post("/library/take")
def library_take(body: LibraryRequest, brain: BrainDep) -> Proposal:
    return brain.library_take(body.name)


@router.post("/library/rule")
def library_rule(body: LibraryRuleRequest, brain: BrainDep) -> Proposal:
    return brain.library_rule(check_view_id(body.view_id), body.name, body.number)


@router.post("/library/update")
def library_update(body: LibraryRequest, brain: BrainDep) -> Proposal:
    return brain.library_update(body.name)


@router.post("/library/at")
def library_at(body: LibraryAtRequest, brain: BrainDep) -> list[LibraryRow]:
    return brain.library_at(body.url)


@router.get("/sites")
def sites(brain: BrainDep) -> list[SiteInfo]:
    return brain.sites()


@router.get("/voice")
def voice(brain: BrainDep) -> VoiceState:
    return brain.voice()


@router.post("/voice/install")
def install_voice(brain: BrainDep) -> VoiceState:
    return brain.install_voice()


@router.post("/form/sheet")
def form_sheet(body: SheetRequest, brain: BrainDep) -> Sheet:
    return brain.form_sheet(body.view_id, body.kind, body.form, body.item_ids)


@router.post("/pile")
def pile(body: PileRequest, brain: BrainDep) -> dict[str, str]:
    return {"piled": brain.pile(body.view_id, body.by)}


@router.post("/memory/place")
def set_place(body: PlaceRequest, brain: BrainDep) -> dict[str, str]:
    return brain.set_place(body.name, body.address)


@router.post("/form/language")
def form_language(body: LanguageRequest, brain: BrainDep) -> dict[str, str]:
    return {"language": brain.set_language(body.view_id, body.language)}


@router.post("/lens/generate")
def generate_lens(body: LensGenerateRequest, brain: BrainDep) -> dict[str, str]:
    html, layout_hash = brain.generate_lens(body.view_id, body.kind, body.last_error, body.form)
    return {"html": html, "layout_hash": layout_hash}


@router.post("/lens/judge")
def judge_lens(body: LensJudgeRequest, brain: BrainDep) -> LensVerdict:
    try:
        screenshot = base64.b64decode(body.screenshot, validate=True)
    except ValueError as error:
        raise HTTPException(status_code=422, detail="the screenshot is not base64") from error
    if not screenshot.startswith(PNG_SIGNATURE):
        raise HTTPException(status_code=422, detail="the screenshot is not a PNG")
    return brain.judge_lens(body.view_id, body.kind, screenshot, body.form)


@router.post("/lens/accept")
def accept_lens(body: LensAcceptRequest, brain: BrainDep) -> dict[str, int]:
    return {"version": brain.accept_lens(body.view_id, body.kind, body.html, body.layout_hash, body.form)}


@router.get("/extractor")
def find_extractor(url: str, brain: BrainDep) -> SpecResponse:
    return SpecResponse(spec=brain.best_spec(url))


@router.get("/extractor/previous")
def previous_extractors(url: str, version: int, brain: BrainDep) -> list[ExtractorSpec]:
    return brain.previous_specs(url, version)


@router.post("/extractor/health")
def extractor_health(report: RunReport, brain: BrainDep) -> Verdict:
    return brain.report_extractor(report)


@router.post("/extractor/generate")
def generate_extractor(body: ExtractorGenerateRequest, brain: BrainDep) -> SpecResponse:
    return SpecResponse(spec=brain.generate_extractor(body.url, body.skeleton, body.last_error))


@router.post("/extractor/accept")
def accept_extractor(spec: ExtractorSpec, brain: BrainDep) -> SpecResponse:
    return SpecResponse(spec=brain.extractors.save(spec))


@router.get("/relay/poll")
def relay_poll(brain: BrainDep) -> RelayPoll:
    return RelayPoll(revision=brain.relay_changes.revision, status=brain.relay_status(), events=brain.take_relay_events())


@router.post("/relay/trust")
def relay_trust(body: RelayTrustRequest, brain: BrainDep) -> dict[str, Any]:
    brain.relay.trust(body.extension_id)
    return brain.relay_status()


@router.post("/relay/call")
def relay_call(body: RelayCallRequest, brain: BrainDep) -> dict[str, Any]:
    return {"result": brain.relay.call(body.op, body.args, body.timeout_s)}


@router.get("/debug")
def debug(brain: BrainDep) -> dict[str, Any]:
    return brain.debug()


def privacy_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(error), "kind": "privacy"})


def llm_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error), "kind": "llm"})


def relay_error(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(error), "kind": "relay"})


def stale_proposal(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": str(error), "kind": "stale"})


def bad_input(request: Request, error: Exception) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(error), "kind": "input"})


def create_app(brain: Brain, token: str, allowed_hosts: set[str] | None = None) -> FastAPI:
    if not token:
        raise ValueError("the brain needs a token; the shell sets MOI_TOKEN")
    app = FastAPI(title="moi_brain", dependencies=[Depends(check_token)])
    app.state.brain = brain
    app.state.setup = Onboarding(brain)
    app.state.token = token
    app.state.allowed_hosts = allowed_hosts
    app.include_router(router)
    app.add_exception_handler(PrivacyBlocked, privacy_error)
    app.add_exception_handler(LlmError, llm_error)
    app.add_exception_handler(BadInput, bad_input)
    app.add_exception_handler(StaleProposal, stale_proposal)
    app.add_exception_handler(RelayError, relay_error)
    return app
