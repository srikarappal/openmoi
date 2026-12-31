"""The Brain composes storage, sources, compilation, ranking and lenses behind one object."""

import hashlib
import json
import queue
import shutil
import re
import sys
import os
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from itertools import batched
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from operator import itemgetter
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field, ValidationError

from moi_brain.compile import VIEW_ID, AppRef, BadInput, CompiledView, Compiler, Judgment, Rule, ViewInfo, check_view_id, less_name
from moi_brain.agents import AgentKind, AgentRun, AgentRunner, Budget, ComposerReply, ItemSummary, PlanDraft, PlanStep, composer_messages, load_runs, plan_expiry, planner_messages, summary_messages
from moi_brain.actions import KINDS, RATE_CAPS, RATE_WINDOW, UNDO_SECONDS, ActionAnchor, ActionDecision, ActionKind, ActionRequest, ActionResult, AuditLog, new_request_id, plain_url, policy_flag, state_key
from moi_brain.answers import MAX_SOURCES, Answer, AnswerReply, answer_prompt, cited
from moi_brain.backup import CONFIRM, WipeRefused, export_everything, mark_wipe
from moi_brain.apps import (
    MAIL_BATCH,
    MAIL_FIRST,
    ORDER_DAYS,
    WHY,
    AppError,
    Capability,
    MacHelper,
    app_location,
    mail_batch,
    mail_kind_of,
    mail_records,
    permission_text,
    read_app,
    start_of_day,
)
from moi_brain.collections import READ_LATER, collection_name, collection_title, export_json, export_markdown, is_collection_name
from moi_brain.content import ContentSummary, caption_allowed, is_video, offline_blocks, summary_extra, summary_prompt, transcript_text
from moi_brain.config import KEEP_CHOICES, KeepDays, ModelChange, ModelInfo, Paths, Settings, apply_model_change, ensure_home, model_info, pack_channel, save_settings
from moi_brain.editions import LEAD, LOCAL_LEAD, Edition, EditionBook
from moi_brain.enrich import enriched
from moi_brain.edits import VIEW_SECTIONS, EditScope, Editor, Proposal
from moi_brain.extractor_gen import generate_spec
from moi_brain.exports import SOURCE_IDS, read_export
from moi_brain.extractors import ExtractorSpec, ExtractorStore, page_domain, path_pattern_for
from moi_brain.files import read_json, read_text, write_atomic
from moi_brain.forms import FORMS, MAX_ITEM_TEXT, MAX_LONG_ITEM_TEXT, MAX_ONE_ITEM_TEXT, MAX_SCENES, MAX_SCRIPT_ITEMS, FormSpec, OpenForm, Ready, Scene, Script, Sheet, chapter_count, latest_ready, asked_language, lens_script_ask, open_form, parse_form, script_messages, sheet_messages
from moi_brain.google import GoogleAccount, GoogleError
from moi_brain.health import HealthBook, OracleReply, RunReport, Verdict, oracle_prompt
from moi_brain.feeds import YOUTUBE_BASE, FeedError, FeedFetcher, read_takeout
from moi_brain.journal import matching_lines, roll_up
from moi_brain.renditions import Rendition, Renditions
from moi_brain.items import (
    Detail,
    HANDLE,
    JUDGED_PREFIX,
    Event,
    Item,
    Mention,
    Related,
    ViewItem,
    is_private_host,
    normalize,
    page_source_id,
    parse_time,
    profile_handle,
    rss_source_id,
    site_host,
    source_name,
    watch_source_id,
    youtube_source_id,
)
from moi_brain.lens_gen import LensVerdict, form_layout, generate_form_lens, generate_lens, judge_lens
from moi_brain.lenses import LENS_KINDS, SITE_PREFIX, LensStore, form_lens_key, lens_key
from moi_brain.llm import Gateway, LlmError
from moi_brain.mashups import (
    FOUND,
    MentionFinder,
    PeopleSuggestion,
    as_related,
    best_match,
    collapse_products,
    day_related,
    enrich_related,
    in_source,
    link_line,
    people_links,
    people_suggestions,
    person_groups,
    search_words,
)
from moi_brain.md import parse_sections, replace_section, section_text
from moi_brain.memory import JOURNAL_DAYS, TOPIC_FILES, Memory
from moi_brain.mirror import MAX_DAYS, DayCount, HiddenCount, Mirror, build_mirror, day_counts
from moi_brain.packs import PackError, install, installed_pack, merged_policy, public_key, verified_pack
from moi_brain.policy import Mode, load_policy, policy_for
from moi_brain.rank import PAGE_SIZE, Circles, Order, applies, kept_share, rank
from moi_brain.ranker import Ranker, features
from moi_brain.relay import RelayHub
from moi_brain.storage import PACE_WINDOW, KeepChoice, Kept, StorageReport, folder_bytes, pace, settles_at
from moi_brain.store import Store, rewritten
from moi_brain.tag import Tagger, is_judged, rule_topics, watch_judgments, watch_list
from moi_brain import tools
from moi_brain.honest import is_paid, left_out, real_total, without_pushes
from moi_brain.travel import PLACE_NAME, Travel, places, with_place
from moi_brain.written import Writer, Writing, shown
from moi_brain.shop import MAX_QUERY, ShopState, parse_price, price_note, product_key, search_urls, shop_source_id
from moi_brain.library import Followed, LibraryEntry, LibraryRow, changes_words, read_index, rule_changes, rule_lines, with_rules
from moi_brain.sharing import MAX_IMPORT, clean_import, people_names, session_reads, share_text, view_name
from moi_brain.stories import CLUSTER_WINDOW, UPDATE_KEY, Updater, assign_clusters, make_vectors, story_key, story_text
from moi_brain.vectors import HASHED, cosine, packed, unpacked
from moi_brain.watch import change_item, changed_lines, watch_lines

# A read scrolls a source page step by step at human pace; daily_steps caps how far it scrolls each source per day.
PILOT_BUDGET = {"page_loads": 1, "scroll_steps": 5, "min_step_interval_ms": 1500, "daily_steps": 200}
FEED_INTERVAL = timedelta(minutes=5)
SLOW_FEED_SECONDS = 5
# One read of Mail asks for this many batches at most; a message passed over is remembered a little longer than Mail
# is looked back.
MAIL_BATCHES = 10
SKIP_MARGIN_DAYS = 10
VIEW_WINDOW = timedelta(days=7)
# What you saw stays in the view this long, so a new look or a reload shows the same feed instead of an empty one.
SEEN_KEEP = timedelta(hours=12)
# A following list is read again after this long; who you follow changes slowly.
FOLLOWS_EVERY = timedelta(days=7)
# A form that is to be ready at a time starts being made this long before, and one whose time passed while openMoi
# was not running is still made when you are back within this long.
FORM_LEAD = timedelta(minutes=10)
FORM_MISSED = timedelta(hours=20)
# A view that keeps getting items has the script of its open form written again this often at most.
SHEET_REST = timedelta(minutes=30)
PLACES_FILE = "places.md"
NO_SUCH_PLACE = 'openMoi does not know where "{to}" is. Say it once: /place desk 525 Market St, San Francisco.'
NOBODY_KNOWN = "Rules about people you know have no one to go on yet: add a Following source, or people to memory/people.md."
MIRROR_EVERY = timedelta(days=7)
SUBSCRIPTIONS_EVERY = timedelta(days=1)
# Items a summarize rule wants are summarized while they are this fresh and unseen.
CONTENT_WINDOW = timedelta(hours=48)
# When an item last could not be read or summarized; it is tried again a day later.
CONTENT_FAILED = "summary_failed_at"
CONTENT_RETRY = timedelta(hours=24)
OFFLINE_KEY = "offline_at"
OFFLINE_FAILED = "offline_failed_at"
MAX_EXPORT = 1000
MAX_VIEW_FILE_CHARS = 200_000
STILL_COMPILING = ": still compiling"
MAX_HIGHLIGHT = 1000
WHITESPACE = re.compile(r"\s+")
MomentKind = Literal["visit", "extended", "early"]
X_DOMAIN = "x.com"
HTTP_TIMEOUT = 15.0
SEARCH_LIMIT = 20
MAX_SEARCH = 100
# Search reads this many candidates per result wanted, by words and by meaning, before ordering them.
SEARCH_DEPTH = 5
# The newest vectors searched by meaning; older items are still found by their words.
MAX_VECTOR_SCAN = 20_000
TEXT_WEIGHT = 0.6


def utc_now() -> datetime:
    return datetime.now(UTC)


def form_due(ready: Ready, now: datetime, made_for: object) -> datetime | None:
    """The ready time a form is to be made for now: the one just ahead (making starts FORM_LEAD before it) or the
    last one that passed while openMoi was not running, unless that was made already or is too long ago to matter."""
    due = latest_ready(ready, now.astimezone() + FORM_LEAD)
    try:
        made = made_for is not None and datetime.fromisoformat(str(made_for)) == due
    except ValueError:
        made = False
    return None if made or now.astimezone() - due > FORM_MISSED else due


def group_notes(page: list[ViewItem]) -> list[ViewItem]:
    """A page whose first card of each group says what the group holds on it: "3 posts from 3 sites". A page with no
    groups is given back as it is."""
    holds: dict[str, tuple[int, set[str]]] = {}
    for entry in page:
        if entry.group:
            count, sites = holds.get(entry.group, (0, set()))
            holds[entry.group] = (count + 1, sites | {source_name(entry.item.source_id)})
    if not holds:
        return page
    noted: list[ViewItem] = []
    last = None
    for entry in page:
        if entry.group and entry.group != last:
            count, sites = holds[entry.group]
            entry = entry.model_copy(update={"group_note": f"{count} post{'' if count == 1 else 's'} from {len(sites)} site{'' if len(sites) == 1 else 's'}"})
        last = entry.group
        noted.append(entry)
    return noted


def held_words(hours: float) -> str:
    """How long a story was kept back, as people say it: a day, 6 hours, 3 days."""
    if hours % 24 == 0:
        return "a day" if hours == 24 else f"{int(hours // 24)} days"
    return "an hour" if hours == 1 else f"{hours:g} hours"


def whole_text(item: Item) -> str:
    """Everything an item says: the article read in full when it was (its reader blocks), its summary, its own words."""
    try:
        blocks = json.loads(item.extra.get("blocks", "[]"))
        read = "\n".join(str(block.get("text", "")) for block in blocks if isinstance(block, dict) and block.get("text"))
    except ValueError:
        read = ""
    return read or "\n".join(part for part in (item.extra.get("summary"), item.text) if part)


def numbered_script(draft: Script, title: str, entries: list[ViewItem]) -> Script:
    """A script as kept: the numbers the model was given for the items become the items themselves."""
    scenes = [
        scene.model_copy(update={"items": [], "item_ids": [entries[number - 1].item.item_id for number in scene.items if 1 <= number <= len(entries)]})
        for scene in draft.scenes
    ]
    return Script(title=draft.title or title, scenes=scenes)


class OwnerLock(BaseModel):
    """openMoi held to one view until this Mac's owner opens it, and how much of the day's time in it is used."""

    view_id: str
    since: datetime
    # The day (YYYY-MM-DD, your clock) the minutes were used on.
    day: str = ""
    used_minutes: int = Field(default=0, ge=0, le=24 * 60)


class LibraryRules(BaseModel):
    """The rules of one library file, in the order written: one may be taken by its number."""

    name: str
    title: str
    rules: list[str]


class ViewFile(BaseModel):
    """A view's own file as it is on disk, with what reading it warned about."""

    view_id: str
    title: str
    path: str
    text: str
    warnings: list[str] = Field(default_factory=list)


class SiteInfo(BaseModel):
    """A site a view reads as you: what it is called and the page it is read at, where you would sign in."""

    source_id: str
    name: str
    start_url: str


class VoiceState(BaseModel):
    """Which voice reads aloud: a human one you installed, or the Mac's own; and what to tell you about it."""

    human: bool
    can_install: bool = False
    message: str


class FormAsk(BaseModel):
    """What asking for a view in some form comes to: its cards, a form openMoi makes by declared steps (a video, a
    digest) or an open form, drawn by a lens written for it."""

    kind: Literal["cards", "made", "open"]
    words: str = ""
    # The language the ask names ("in Spanish"), as said back; empty when it names none.
    language: str = ""
    # An open form: the fingerprint of the ask and whether its lens is still to be written for this view.
    made_for: str = ""
    stale: bool = False


class PageSource(BaseModel):
    """A source the shell reads inside your session in a reader tab. Without a spec the shell makes one from the page."""

    source_id: str
    page_type: str
    start_url: str
    spec: ExtractorSpec | None
    budget: dict[str, int]
    # Posts come newest first, so reaching what was read before means nothing newer was missed.
    chronological: bool = False
    # "follows": a page listing accounts you follow, read into who you know rather than into items.
    # "watch": a page whose text is compared with its last look.
    purpose: Literal["items", "follows", "watch"] = "items"
    # "assist": read only while you browse the page yourself in Chrome, never by a reader tab.
    mode: Mode = "pilot"
    # Also read the JSON the page fetches by itself (rung 2, openMoi's own session only).
    capture: bool = False


class ContentWanted(BaseModel):
    """An item to read in full: for a summarize rule (an article, or a video whose transcript is read), or for an
    offline copy of an article you saved to Read later."""

    item_id: str
    url: str
    video: bool
    purpose: Literal["summary", "offline"] = "summary"


class Lookup(BaseModel):
    """A name a post mentions that you asked to look up in a mentions view's store."""

    item_id: str
    entity: str
    asked_at: datetime


class LookupState(BaseModel):
    lookups: dict[str, list[Lookup]] = Field(default_factory=dict)
    # Lookups asked per "site day" (amazon.com 2026-11-12), against the daily cap.
    asked: dict[str, int] = Field(default_factory=dict)


class LookupStart(BaseModel):
    view_id: str
    entity: str
    site: str


class AppAccess(BaseModel):
    """What macOS lets openMoi read now, per app, and what the last request found."""

    status: dict[str, str] = Field(default_factory=dict)
    message: str = ""


class PeopleReply(BaseModel):
    """A link between accounts that look like one person, as a change to people.md for you to confirm, and how many
    more suggestions there are."""

    proposal: Proposal | None = None
    suggestion: PeopleSuggestion | None = None
    more: int = 0


class ShopStart(BaseModel):
    view_id: str
    query: str
    # A Shop view was made for this, from its template.
    created: bool = False


class CollectionInfo(BaseModel):
    name: str
    title: str
    count: int
    # Views that read this collection.
    views: list[str] = Field(default_factory=list)


class WatchAlert(BaseModel):
    view_id: str
    title: str
    text: str
    # False when the model was not answering, so the change could not be checked against the view's rules.
    checked: bool = True


class WatchReport(BaseModel):
    changed: bool
    alert: WatchAlert | None = None


class SearchHit(BaseModel):
    item: Item
    score: float


class Changes:
    """A completion during a read must wake the next wait too."""

    def __init__(self) -> None:
        self.condition = threading.Condition()
        self.revision = 0

    def publish(self) -> None:
        with self.condition:
            self.revision += 1
            self.condition.notify_all()

    def wait(self, revision: int, timeout: float) -> int:
        with self.condition:
            self.condition.wait_for(lambda: self.revision != revision, timeout)
            return self.revision


class ViewPage(BaseModel):
    revision: int
    view_id: str
    # The view's name as you wrote it.
    title: str = ""
    items: list[ViewItem]
    has_more: bool
    refreshing: bool
    caught_up: bool
    summary: str
    warnings: list[str]
    version: str
    layout_hash: str
    lens_stale: bool = False
    # The words of the view's Form section when it names a form openMoi makes ("A two minute video"); else empty.
    form: str = ""
    # The words of the view's Form section when it names any other form (a newspaper): the view is drawn that way.
    # Stale says the lens for it is still to be written.
    open_form: str = ""
    open_form_hash: str = ""
    open_form_stale: bool = False
    # Words are still being written for items on this page (a rewritten headline, a translation).
    writing: bool = False
    # Today, for this view: how many items its sources showed, how many passed its rules and what each hide rule took.
    today: DayCount = Field(default_factory=DayCount)
    hidden: list[HiddenCount] = Field(default_factory=list)
    # How the view is piled now, when you asked at a touch: "topic" or "person"; empty as it comes.
    piled: str = ""
    # The language the view is shown in, when it is not its own.
    language: str = ""
    # Per source, the share of its items your rules let through, so the shell reads enough ahead.
    keep_rate: dict[str, float] = Field(default_factory=dict)
    # Feeds still being fetched for this view, apart from tagging.
    reading: bool = False
    # A view with editions: the one on show and when the next comes out.
    edition: datetime | None = None
    next_edition: datetime | None = None


class ViewSchedule(BaseModel):
    """A view with a Time section: its editions, a read due now and how long a visit lasts."""

    view_id: str
    title: str
    edition: datetime | None
    next_edition: datetime | None
    read_for: datetime | None
    visit_minutes: int | None
    # A form the view makes ahead by itself ("A podcast, ready Friday at 8"): its words, and the ready time whose
    # making is due now.
    form: str = ""
    form_due: datetime | None = None


class PassiveRecords(BaseModel):
    """Records the extension read from a page you browsed yourself."""

    event: Literal["passive_records"]
    source_id: str
    page_url: str
    records: list[dict[str, Any]] = Field(max_length=200)


class MineRequest(BaseModel):
    """You pressed Mine on a page in Chrome."""

    event: Literal["mine"]
    handle: str
    url: str
    title: str = ""


class Overview(BaseModel):
    """Everything /settings shows: the view's sections, memory, models, Chrome and where the files live."""

    home: str
    view_id: str
    view_file: str
    sections: dict[str, str]
    memory: dict[str, str]
    model: ModelInfo
    relay: dict[str, Any]
    storage: StorageReport


# (source id, the feed or channel it reads, the reader): two feeds on one site share a source id but not a reader.
FeedReader = tuple[str, str, Callable[[], list[dict[str, Any]]]]
MAX_RELAY_EVENTS = 50
MAX_RELAY_INBOX = 200
# A Look up you asked for waits this long for its store's search page before the name counts as not there.
LOOKUP_WAIT = timedelta(minutes=10)
MAX_LOOKUPS = 10
# Lookups one site gets a day, whatever the views; each reads one search page and scrolls at most once.
MAX_LOOKUPS_PER_DAY = 20
LOOKUP_STEPS = 1
# Names matched against what openMoi already holds, per open of a mentions view.
MAX_RESOLVE = 30
PEOPLE_WINDOW = timedelta(days=30)
DAY_BOARD_NEEDS = "A Day board needs Calendar in its Sources, such as * Calendar: today."
# Items from other sources a Day board looks through for each meeting: the last two days.
DAY_WINDOW = timedelta(days=2)
NEW_VIEW = "# {title}\n\n## Sources\n\n## Rules\n\n## Layout\n"


def url_prefix(url: str) -> str:
    """The part of a page URL a passive source matches on: no query, no fragment."""
    parts = urlparse(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def end_process() -> None:
    """Ends the brain at once, after everything was deleted: the shell's supervisor starts a fresh one."""
    os._exit(0)


def wants_offline_copy(item: Item) -> bool:
    """An article or link saved to read later that has no copy of its own yet: a post or product is read where it
    is, and an article read in reader mode keeps the richer copy it has."""
    return item.kind in ("article", "link") and OFFLINE_KEY not in item.extra and "blocks" not in item.extra and not is_video(item.url)


def recently_failed(item: Item, now: datetime, key: str = CONTENT_FAILED) -> bool:
    """An item whose full read or summary (or offline copy, by its key) failed less than a day ago."""
    try:
        return now - datetime.fromisoformat(item.extra.get(key, "")) < CONTENT_RETRY
    except ValueError:
        return False


def edition_items(
    size: int,
    edition: Edition,
    entries: list[tuple[Item, datetime | None]],
    items: list[Item],
    shown: list[str],
    rules: list[Rule],
    now: datetime,
    long_seen: set[str],
    circles: Circles,
) -> list[Item]:
    """An edition's own items: what it already showed you or you saw since it came out, then the best of the rest up to its
    size. Those stay members on a reload, so reading the whole edition never empties it and never lets more in."""
    present = {item.item_id for item in items}
    fixed = ({item.item_id for item, seen_at in entries if seen_at and seen_at >= edition.at} | set(shown)) & present
    best, _ = rank(items, rules, now, long_seen | fixed, max(size - len(fixed), 0), circles=circles)
    members = fixed | {entry.item.item_id for entry in best}
    return [item for item in items if item.item_id in members]


def needs_tags(compiled: CompiledView) -> bool:
    """A view whose rules test topics or judgments shows an item only once the tagging pass has looked at it."""
    return bool(rule_topics(compiled.rules) or compiled.judgments)


def seen_long_ago(entries: list[tuple[Item, datetime | None]], seen_before: datetime) -> set[str]:
    """Ids of items you saw before seen_before: they still count toward daily limits but are not shown again."""
    return {item.item_id for item, seen_at in entries if seen_at and seen_at < seen_before}


class Brain:
    def __init__(
        self,
        paths: Paths,
        settings: Settings,
        http: httpx.Client | None = None,
        youtube_base: str = YOUTUBE_BASE,
        clock: Callable[[], datetime] = utc_now,
        settings_problems: list[str] | None = None,
        mac_helper: Path | None = None,
    ):
        ensure_home(paths)
        self.paths = paths
        self.clock = clock
        self.settings_problems = list(settings_problems or [])
        self.http = http or httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=True)
        self.store = Store(paths.db)
        self.editions = EditionBook(paths.editions)
        self.gateway = Gateway(settings, paths.llm_log, self.http)
        self.fetcher = FeedFetcher(self.http, paths.channel_cache, youtube_base)
        self.youtube_base = youtube_base
        self.memory = Memory(paths)
        self.google = GoogleAccount(paths.google_tokens, self.http)
        self.compiler = Compiler(paths, self.gateway, self.memory, self.subscriptions, self.clock)
        self.changes = Changes()
        self.writer = Writer(self.store, self.gateway, self.changes.publish)
        # The language you asked a view to be shown in (/as Spanish) since openMoi started; empty for its own words.
        self.languages: dict[str, str] = {}
        # How you asked a view to be piled at a touch since openMoi started: "topic" or "person".
        self.piles: dict[str, str] = {}
        # Library files offered to you and not yet confirmed, by the proposal that offers each.
        self.library_pending: dict[str, Followed] = {}
        self.mac = MacHelper(mac_helper)
        self.travel = Travel(self.mac, self.places_text, paths.travel_times)
        self.tagger = Tagger(self.store, self.gateway, paths.tagging_state, self.watch_list, self.watch_judgments, self.changes.publish, self.travel)
        self.updater = Updater(self.store, self.gateway, self.changes.publish)
        self.mention_finder = MentionFinder(self.store, self.gateway, self.clock, self.changes.publish)
        # Names a held search found nothing for, by (target, item, name): what the target held then.
        self.held_misses: dict[tuple[str, str, str], tuple[str, int]] = {}
        self.editor = Editor(paths, self.gateway)
        self.extractors = ExtractorStore(paths.builtin_extractors, paths.extractors, paths.packs / "extractors")
        self.policies = merged_policy(load_policy(paths.site_policy), installed_pack(paths.packs))
        self.health = HealthBook(paths.extractor_health)
        self.audit = AuditLog(paths.state / "actions.jsonl")
        self.agent_runs: dict[str, AgentRun] = load_runs(paths.state / "agents")
        self.runners: dict[str, AgentRunner] = {}
        self.plan_decisions: dict[str, ActionDecision] = {}
        # Approve, stop, answer and decline of plans, one at a time.
        self.agent_lock = threading.Lock()
        self.close_waiting_plan_actions("openMoi restarted before you confirmed")
        self.ranker = Ranker(paths.ranker)
        self.lenses = LensStore(paths.default_lens, paths.lenses)
        self.renditions = Renditions(paths, self.script_items, self.write_script, self.clock)
        self.relay_changes = Changes()
        self.relay = RelayHub(paths.relay_trust, self.queue_relay_event, self.relay_config, self.relay_changes.publish)
        self.relay_events: deque[MineRequest] = deque(maxlen=MAX_RELAY_EVENTS)
        # Events from Chrome are handled off the relay's socket thread, which also carries the replies calls wait for.
        self.relay_inbox: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=MAX_RELAY_INBOX)
        threading.Thread(target=self.relay_worker, daemon=True).start()
        self.passive_batches = 0
        self.lock = threading.Lock()
        self.journal_lock = threading.Lock()
        self.refreshing: set[str] = set()
        self.source_status: dict[tuple[str, str], str] = {}
        self.fetched_at: dict[tuple[str, str], datetime] = {}
        self.feed_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="feeds")
        self.feed_jobs: dict[tuple[str, str], Future[None]] = {}
        self.feed_failures: dict[tuple[str, str], int] = {}
        self.slow_feeds: set[tuple[str, str]] = set()

    def start_refresh(self, view_id: str, force: bool = False) -> list[PageSource]:
        """Refresh feed sources in a background thread; returns the page sources the shell should read."""
        compiled = self.compiler.compiled(view_id)
        with self.lock:
            already_running = view_id in self.refreshing
            self.refreshing.add(view_id)
        if not already_running:
            threading.Thread(target=self.refresh_feeds, args=(view_id, compiled, force), daemon=True).start()
        self.relay.push_config()
        return self.page_sources(compiled)

    def refresh_feeds(self, view_id: str, compiled: CompiledView, force: bool) -> None:
        """Drops items past the days you chose to keep (none by default), then reads every feed source not read in the
        last few minutes."""
        try:
            if keep_days := self.gateway.settings.keep_days:
                self.store.expire(self.clock(), timedelta(days=keep_days))
            self.roll_up_journal()
            interest = self.store.source_interest(self.clock() - timedelta(days=7))
            readers = sorted(self.feed_readers(compiled), key=lambda entry: -interest.get(entry[0], 0))
            jobs = [self.queue_feed(entry, force, interest.get(entry[0], 0)) for entry in readers]
            self.refresh_subscriptions()
            for job in jobs:
                if job:
                    job.result()
        finally:
            with self.lock:
                self.refreshing.discard(view_id)
            self.changes.publish()

    def queue_feed(self, entry: FeedReader, force: bool, interest: int) -> Future[None] | None:
        """Share outstanding reads across views. A manual refresh skips the interval, never the shared job."""
        source_id, location, reader = entry
        key = (source_id, location)
        with self.lock:
            running = self.feed_jobs.get(key)
            if running and not running.done():
                return running
            last = self.fetched_at.get(key)
            failures = self.feed_failures.get(key, 0)
            # Two opens or ten impressions in a week earn the shortest interval. Slow feeds wait at least 20 minutes.
            interval = 1 if interest >= 10 or source_id.startswith("app:") else 2 if interest else 3
            delay = max(interval, 4 if key in self.slow_feeds else 1, 2 ** failures)
            if not force and last and self.clock() - last < FEED_INTERVAL * delay:
                return None
            job = self.feed_pool.submit(self.refresh_source, key, reader)
            self.feed_jobs[key] = job
            return job

    def refresh_source(self, key: tuple[str, str], reader: Callable[[], list[dict[str, Any]]]) -> None:
        source_id, location = key
        started = time.monotonic()
        try:
            records = reader()
            slow = time.monotonic() - started >= SLOW_FEED_SECONDS
            self.store_records(source_id, records)
            status = "ok"
        except FeedError as error:
            status = str(error)
        except AppError as error:
            status = permission_text(location.split(":")[0], error.kind, str(error))
        except Exception as error:
            print(f"refresh of {source_id} failed: {error!r}", file=sys.stderr)
            status = f"could not be stored: {error}"
        with self.lock:
            self.source_status[key] = status
            self.fetched_at[key] = self.clock()
            if status == "ok":
                self.feed_failures.pop(key, None)
                if slow:
                    self.slow_feeds.add(key)
                else:
                    self.slow_feeds.discard(key)
            else:
                self.feed_failures[key] = min(4, self.feed_failures.get(key, 0) + 1)
        self.changes.publish()

    def feed_readers(self, compiled: CompiledView) -> list[FeedReader]:
        readers: list[FeedReader] = []
        for source in compiled.sources:
            readers += [(youtube_source_id(channel), channel, partial(self.fetcher.fetch_youtube, channel)) for channel in source.channels]
            readers += [(rss_source_id(feed), feed, partial(self.fetcher.fetch_rss, feed)) for feed in source.feeds]
            readers += [(app.source_id, app_location(app), partial(self.read_app_source, app)) for app in source.apps]
        return readers

    def read_app_source(self, ref: AppRef) -> list[dict[str, Any]]:
        """An app's records now; for Calendar, which events are current in that window (today, or some days), so a
        moved or deleted one leaves the views reading it. Files are read only once you allowed them."""
        if ref.app == "files" and not self.files_allowed():
            raise AppError("permission", "Files are not allowed yet")
        if ref.app == "mail" and ref.what == "inbox" and not self.inbox_allowed():
            raise AppError("permission", "Your inbox is not allowed yet")
        if ref.app == "mail":
            return self.read_mail(ref)
        records = read_app(self.mac, ref, self.clock())
        if ref.app == "calendar":
            with self.lock:
                windows = read_json(self.paths.state / "calendar.json", {})
                windows = windows if isinstance(windows, dict) else {}
                windows[str(ref.days)] = [record["native_id"] for record in records]
                write_atomic(self.paths.state / "calendar.json", json.dumps(windows))
        return records

    def read_mail(self, ref: AppRef) -> list[dict[str, Any]]:
        """Mail, newest first and a few messages at a time: each batch is stored and shown before the next is asked
        for, so the latest mail is on screen within seconds however large the mailbox is. A message read once is
        never asked for again, whether it was kept or turned out to be another kind of mail."""
        what, now = mail_kind_of(ref), self.clock()
        skip_file = self.paths.state / "mail_skipped.json"
        every = read_json(skip_file, {})
        every = every if isinstance(every, dict) else {}
        horizon = (now - timedelta(days=ORDER_DAYS + SKIP_MARGIN_DAYS)).isoformat()
        skipped = {str(message_id): str(seen) for message_id, seen in (every.get(what) or {}).items() if str(seen) >= horizon}
        known = {item.native_id for item, _ in self.store.items_with_seen([ref.source_id], now - timedelta(days=ORDER_DAYS + SKIP_MARGIN_DAYS)) if item.native_id}
        for batch in range(MAIL_BATCHES):
            messages, passed, more = mail_batch(self.mac, what, now, sorted(known | set(skipped)), MAIL_FIRST if batch == 0 else MAIL_BATCH)
            records = mail_records(messages, what)
            kept = {record["native_id"] for record in records}
            for message_id in [*passed, *(message["id"] for message in messages if message.get("id") and message["id"] not in kept)]:
                skipped[message_id] = now.isoformat()
            if records:
                self.store_records(ref.source_id, records)
                self.changes.publish()
            known |= kept
            if not more or not (messages or passed):
                break
        with self.lock:
            latest = read_json(skip_file, {})
            write_atomic(skip_file, json.dumps({**(latest if isinstance(latest, dict) else {}), what: skipped}), private=True)
        return []

    def current_events(self, days: int) -> set[str] | None:
        """The native ids of events in the last read of a Calendar window, or None before its first one."""
        found = read_json(self.paths.state / "calendar.json", {})
        ids = found.get(str(days)) if isinstance(found, dict) else None
        return set(ids) if isinstance(ids, list) else None

    def files_allowed(self) -> bool:
        return bool(read_json(self.paths.state / "apps.json", {}).get("files"))

    def inbox_allowed(self) -> bool:
        """The mail written to you is read only once you said /allow inbox, whatever macOS already lets Mail show."""
        return bool(read_json(self.paths.state / "apps.json", {}).get("inbox"))

    def app_access(self) -> AppAccess:
        files = "allowed" if self.files_allowed() else "not_asked"
        try:
            status = self.mac.status()
        except AppError as error:
            return AppAccess(message=str(error))
        inbox = status.get("mail", "not_asked") if self.inbox_allowed() else "not_asked"
        return AppAccess(status={**status, "files": files, "inbox": inbox})

    def allow_app(self, capability: Capability) -> AppAccess:
        """You said /allow for one app: macOS asks you, once, for read access to it alone. Files are openMoi's own
        switch: once on, the next read may make macOS ask about a protected folder (Documents, Desktop), right then."""
        if capability == "files":
            write_atomic(self.paths.state / "apps.json", json.dumps({**read_json(self.paths.state / "apps.json", {}), "files": True}))
            return AppAccess(status={"files": "allowed"}, message=f"openMoi can read files now, {WHY['files']} macOS may ask about a protected folder such as Documents.")
        # Your inbox is Mail to macOS: it asks about Mail while openMoi keeps its own yes for the mail written to you.
        app = "mail" if capability == "inbox" else capability
        try:
            # Mail may be readable already (for newsletters): macOS is then not asked a second time.
            status = "allowed" if capability == "inbox" and self.mac.status().get("mail") == "allowed" else self.mac.allow(app)
        except AppError as error:
            return AppAccess(message=str(error))
        if status == "allowed":
            if capability == "inbox":
                write_atomic(self.paths.state / "apps.json", json.dumps({**read_json(self.paths.state / "apps.json", {}), "inbox": True}))
            message = f"openMoi can read {'your inbox' if capability == 'inbox' else capability} now, {WHY[capability]}"
        elif status == "not_running":
            message = f"Open {app.title()} once, then say /allow {capability} again."
        else:
            message = f"{app.title()} access is {status.replace('_', ' ')}. Turn it on in System Settings, Privacy and Security, then refresh."
        return AppAccess(status={capability: status}, message=message)

    def script_items(self, view_id: str, item_ids: list[str], at_most: int = MAX_SCRIPT_ITEMS) -> tuple[str, list[ViewItem]]:
        """What a form of a view is made from: the view's name and what it shows now, as your rules left it, or
        only the items named."""
        compiled = self.compiler.compiled(check_view_id(view_id))
        page = self.view_page(view_id, [], at_most * 4 if item_ids else at_most)
        entries = [entry for entry in page.items if not item_ids or entry.item.item_id in item_ids][:at_most]
        if item_ids and not entries:
            # A page you turned into your own (Mine) is in no view's sources: its items are taken as named.
            stored = self.store.get_items(item_ids[:at_most])
            entries = [ViewItem(item=stored[item_id]) for item_id in item_ids[:at_most] if item_id in stored]
        # A site with no file of its own is called by its address, as everywhere else.
        return (compiled.title.removeprefix(SITE_PREFIX) if compiled.title == view_id else compiled.title), entries

    def script_given(self, entries: list[ViewItem], each: int = MAX_ITEM_TEXT) -> list[dict[str, Any]]:
        """What a script writer is given of each item, under a number and never with an address. One item alone
        (an article, a lecture) comes whole; several come with their summaries or the start of their words, more
        of them (each) for a long form."""
        alone = len(entries) == 1
        return [
            {
                "n": number,
                "from": source_name(entry.item.source_id),
                "author": entry.item.author_name or entry.item.author_handle or "",
                "title": (entry.item.title or "")[:200],
                "text": whole_text(entry.item)[:MAX_ONE_ITEM_TEXT] if alone else (whole_text(entry.item) if each > MAX_ITEM_TEXT else entry.item.extra.get("summary") or entry.item.text or "")[:each],
            }
            for number, entry in enumerate(entries, start=1)
        ]

    def write_script(self, title: str, spec: FormSpec, entries: list[ViewItem]) -> Script:
        """The script every form is made from. The model is given numbers for the items and never their addresses;
        what it says about them comes back as numbers too. Up to five minutes is one model call. A longer form is
        written a chapter at a time, each from items of its own, so an hour is as dense as a minute and no call
        has to hold it all."""
        form = FORMS[spec.form]
        chapters = chapter_count(form, spec.seconds)
        if chapters == 1:
            draft = self.gateway.complete_json("fast", "script", script_messages(title, spec, self.script_given(entries)), True, Script)
            return numbered_script(draft.model_copy(update={"scenes": draft.scenes[: 1 if form.one_scene else MAX_SCENES]}), title, entries)
        scenes: list[Scene] = []
        named = ""
        size = -(-len(entries) // chapters)
        for number, part in enumerate(batched(entries, size), start=1):
            place = "the opening: greet once and say what is coming" if number == 1 else "the last part: close it" if number * size >= len(entries) else "a middle part: carry straight on, with no greeting and no goodbye"
            chapter = spec.model_copy(update={"seconds": spec.seconds // chapters, "words": f"{spec.words} (part {number} of {chapters}, {place})"})
            draft = self.gateway.complete_json("fast", "script", script_messages(title, chapter, self.script_given(list(part), MAX_LONG_ITEM_TEXT)), True, Script)
            named = named or draft.title
            scenes += numbered_script(draft.model_copy(update={"scenes": draft.scenes[:MAX_SCENES]}), title, list(part)).scenes
        return Script(title=named or title, scenes=scenes)

    def form_sheet(self, view_id: str, kind: str, form: str, item_ids: list[str]) -> Sheet:
        """What the lens of an open form asked to have written from the items it draws: a script, written once for
        these items and kept; nothing when the lens draws from the items alone. A view that keeps getting items
        has its script written again no more often than SHEET_REST; items named one by one are their own set."""
        asked = self.asked_form(form)
        check_view_id(view_id)
        wanted = None if self.form_stale(view_id, kind, asked) else lens_script_ask(self.lenses.html(form_lens_key(view_id, kind, asked.name)))
        if wanted is None:
            return Sheet()
        title, entries = self.script_items(view_id, item_ids)
        if not entries:
            return Sheet()
        language = self.view_language(view_id)
        words = f"{asked.words} in {language[0]}" if language else asked.words
        made_of = sorted([entry.item.item_id, entry.item.title or "", len(whole_text(entry.item))] for entry in entries)
        # One form asked two ways ("Flashcards", "flashcards") is one ask; another language is another.
        ask = f"{asked.made_for}|{language[0] if language else ''}"
        made_from = hashlib.sha256(json.dumps([ask, wanted.model_dump(), made_of]).encode()).hexdigest()
        kept_file = self.paths.sheets / f"{view_id}@{kind}@{asked.name}.json"
        kept = read_json(kept_file, {})
        now = self.clock()
        try:
            fresh = not item_ids and now - datetime.fromisoformat(kept["written_at"]) < SHEET_REST
            if kept["made_from"] == made_from or (fresh and kept["ask"] == ask):
                return Sheet(script=Script.model_validate(kept["script"]))
        except (KeyError, TypeError, ValueError):
            pass
        draft = self.gateway.complete_json("fast", "script", sheet_messages(title, words, wanted, self.script_given(entries)), True, Script)
        script = numbered_script(draft.model_copy(update={"scenes": draft.scenes[: wanted.scenes]}), title, entries)
        write_atomic(kept_file, json.dumps({"made_from": made_from, "ask": ask, "written_at": now.isoformat(), "script": script.model_dump()}))
        return Sheet(script=script)

    def judgment_conflicts(self, compiled: CompiledView) -> list[str]:
        """A question this view names that another view already asks differently: one name, one set of answers."""
        shared = {judgment.name: judgment for judgment in self.watch_judgments()}
        return [
            f'The question "{judgment.name}" is answered as another view asks it ("{shared[judgment.name].question}"); give it another name in one of the views.'
            for judgment in compiled.judgments
            if judgment.name in shared and shared[judgment.name] != judgment
        ]

    def usable_versions(self, url: str) -> list[ExtractorSpec]:
        """A page's specs, newest first, without those the oracle rejected for reading something else."""
        return [spec for spec in self.extractors.versions(url) if not self.health.health(spec.domain, spec.path_pattern, spec.version).rejected]

    def best_spec(self, url: str) -> ExtractorSpec | None:
        """The newest spec for a page that is not failing its health check, else the newest one not rejected."""
        versions = self.usable_versions(url)
        healthy = [spec for spec in versions if self.health.health(spec.domain, spec.path_pattern, spec.version).status != "failing"]
        return (healthy or versions or [None])[0]

    def previous_specs(self, url: str, version: int) -> list[ExtractorSpec]:
        """Earlier versions of a page's spec, newest first, at most two: the first fallback when a spec drifts."""
        return [spec for spec in self.usable_versions(url) if spec.version < version][:2]

    def report_extractor(self, report: RunReport) -> Verdict:
        """One run of a spec, judged. A new spec's first run also goes to the model, which says whether its items are
        the page's main items; a model that cannot be asked leaves that check out."""
        oracle_problem = ""
        if report.samples and self.health.is_new(report):
            try:
                answer = self.gateway.complete_json("fast", "oracle", oracle_prompt(report.domain, report.path_pattern, report.samples), True, OracleReply)
                oracle_problem = "" if answer.main_items else f"the items look like {answer.why.strip() or 'something other than the page items'}"
            except LlmError:
                oracle_problem = ""
        return self.health.record(report, oracle_problem)

    def watch_source(self, url: str) -> PageSource:
        return PageSource(source_id=watch_source_id(url), page_type="watch", start_url=url, spec=None, budget=self.budget_for(url), purpose="watch", mode=policy_for(self.policies, url).mode)

    def readable_in_a_tab(self, url: str) -> bool:
        """A web page openMoi may open in a reader tab of its own: its site is active and not assist only. An item
        from an app on this Mac never is."""
        if not url.startswith(("https://", "http://")):
            return False
        policy = policy_for(self.policies, url)
        return policy.status == "active" and policy.mode == "pilot"

    def policy_warnings(self, compiled: CompiledView) -> list[str]:
        """Pages of this view that the site policy turned off, said once per site."""
        urls = [page for source in compiled.sources for page in [*source.pages, *source.following, *(watch.url for watch in source.watches)]]
        if any(source.source_id == "x" for source in compiled.sources):
            urls.append(f"https://{X_DOMAIN}/home")
        stopped = {site_host(url): policy_for(self.policies, url).status for url in urls if policy_for(self.policies, url).status != "active"}
        return [f"{site} is {status} by the site policy, so openMoi does not read it." for site, status in stopped.items()]

    def budget_for(self, url: str) -> dict[str, int]:
        return {**PILOT_BUDGET, "daily_steps": policy_for(self.policies, url).daily_steps}

    def sites(self) -> list[SiteInfo]:
        """Every site some view reads as you, in openMoi's own session: once each, with the page it is read at."""
        found: dict[str, SiteInfo] = {}
        for compiled in self.compiler.all_compiled(use_model=False):
            for source in self.page_sources(compiled):
                if source.purpose == "items" and not source.source_id.startswith("shop:"):
                    found.setdefault(source.source_id, SiteInfo(source_id=source.source_id, name=source_name(source.source_id), start_url=source.start_url))
        return sorted(found.values(), key=lambda site: site.name.lower())

    def page_sources(self, compiled: CompiledView) -> list[PageSource]:
        """Pages to read in your session, each by its site's policy: a removed site is never read; a page's own
        line may choose assist or pilot."""
        found = []
        for source in compiled.sources:
            if source.source_id != "x":
                continue
            spec = self.extractors.for_page_type(X_DOMAIN, source.page_type or "home_timeline")
            if spec and spec.start_url and policy_for(self.policies, spec.start_url).status == "active":
                policy = policy_for(self.policies, spec.start_url)
                found.append(PageSource(source_id="x", page_type=spec.page_type, start_url=spec.start_url, spec=spec, budget=self.budget_for(spec.start_url), mode=policy.mode))
        lookups = self.lookup_urls(compiled)
        for url in [*self.shop_urls(compiled), *lookups]:
            if policy_for(self.policies, url).status == "active":
                budget = {**self.budget_for(url), "scroll_steps": LOOKUP_STEPS} if url in lookups else self.budget_for(url)
                found.append(PageSource(source_id=shop_source_id(url), page_type="listing", start_url=url, spec=self.best_spec(url), budget=budget, mode=policy_for(self.policies, url).mode))
        for source in compiled.sources:
            for page in source.pages:
                policy = policy_for(self.policies, page)
                if policy.status != "active":
                    continue
                found.append(
                    PageSource(
                        source_id=page_source_id(page),
                        page_type="listing",
                        start_url=page,
                        spec=self.best_spec(page),
                        budget=self.budget_for(page),
                        chronological=page in source.ordered,
                        mode=source.modes.get(page, policy.mode),
                        capture=policy.capture,
                    )
                )
            for watch in source.watches:
                if policy_for(self.policies, watch.url).status == "active":
                    found.append(self.watch_source(watch.url))
            for page in source.following:
                if policy_for(self.policies, page).status != "active":
                    continue
                read_at = self.store.list_read_at(page)
                if read_at is None or self.clock() - read_at >= FOLLOWS_EVERY:
                    spec = self.best_spec(page)
                    found.append(
                        PageSource(
                            source_id=page_source_id(page),
                            page_type="following",
                            start_url=page,
                            spec=spec,
                            budget=self.budget_for(page),
                            purpose="follows",
                            mode=policy_for(self.policies, page).mode,
                        )
                    )
        return found

    def passive_sources(self) -> list[PageSource]:
        """Page sources of every view, which the extension reads whenever you browse them yourself."""
        found = {
            source.source_id: source
            for compiled in self.compiler.all_compiled(use_model=False)
            for source in self.page_sources(compiled)
            if source.purpose == "items"
        }
        return list(found.values())

    def relay_config(self) -> dict[str, Any]:
        passive = [
            {"source_id": source.source_id, "url_prefix": url_prefix(source.start_url), "spec": source.spec.model_dump()}
            for source in self.passive_sources()
            if source.spec
        ]
        return {"passive": passive}

    def queue_relay_event(self, message: dict[str, Any]) -> None:
        """A flood of passive batches drops the newest rather than growing without end; a Mine press, which is cheap
        and which you are waiting for, goes straight through."""
        if message.get("event") == "mine":
            self.on_relay_event(message)
            return
        try:
            self.relay_inbox.put_nowait(message)
        except queue.Full:
            print("relay inbox full, dropping an event", file=sys.stderr)

    def relay_worker(self) -> None:
        while True:
            message = self.relay_inbox.get()
            try:
                self.on_relay_event(message)
            except Exception as error:
                print(f"relay event failed: {error!r}", file=sys.stderr)

    def on_relay_event(self, message: dict[str, Any]) -> None:
        """Passive records from a known source page are ingested; Mine requests wait for the app."""
        try:
            if message.get("event") == "mine":
                self.relay_events.append(MineRequest.model_validate(message))
                self.relay_changes.publish()
                return
            records = PassiveRecords.model_validate(message)
        except ValidationError:
            return
        source = next((source for source in self.passive_sources() if source.source_id == records.source_id), None)
        if source and records.page_url.startswith(url_prefix(source.start_url)):
            self.ingest(records.source_id, records.records, records.page_url)
            self.passive_batches += 1
            self.relay_changes.publish()

    def take_relay_events(self) -> list[MineRequest]:
        """Pops the waiting Mine requests one by one, so one that arrives meanwhile is never lost."""
        events = []
        while self.relay_events:
            events.append(self.relay_events.popleft())
        return events

    def relay_status(self) -> dict[str, Any]:
        return {**self.relay.status(), "passive_batches": self.passive_batches}

    def store_records(self, source_id: str, records: list[dict[str, Any]], page_url: str | None = None, tag_now: bool = False) -> list[Item]:
        """Normalize and store; new items are tagged by the background worker, or right away when tag_now is set.

        Returns every item in record order, new or already known.
        """
        now = self.clock()
        normalized = [normalize(source_id, record, now, page_url) for record in records]
        items = list({item.item_id: item for item in normalized if item}.values())
        known = self.store.get_items([item.item_id for item in items])
        # Stable source ids can acquire new words. Only new or edited bodies need vectors, clusters and tags.
        edited = {item.item_id for item in items if (old := known.get(item.item_id)) and (old.title, old.text) != (item.title, item.text)}
        for item_id in edited:
            del known[item_id]
        if rewritten(source_id):
            known = {item.item_id: item for item in items if item.item_id in known}
        new_items = [enriched(item) for item in items if item.item_id not in known]
        recent = self.store.items_since(now - CLUSTER_WINDOW) if new_items else []
        if edited:
            recent = [(item, seen_at) for item, seen_at in recent if item.item_id not in edited]
        kind, vectors = self.item_vectors(new_items, [item for item, _ in recent])
        fresh = assign_clusters(new_items, [item for item, _ in recent], vectors, {item.item_id for item, seen_at in recent if seen_at})
        if tag_now:
            fresh, known = self.tag_now(fresh, known)
        stored = {item.item_id: item for item in self.store.upsert_items([*known.values(), *fresh], listed_at=now, edited=edited)}
        prices = [(product_key(item), price.amount, price.symbol) for item in items if (price := parse_price(item.extra.get("price_text", "")))]
        if prices:
            self.store.record_prices(prices, now)
        # A product listed again at another price shows the price it has now.
        for item in items:
            stored_item = known.get(item.item_id)
            if stored_item and item.extra.get("price_text") and item.extra["price_text"] != stored_item.extra.get("price_text"):
                self.store.update_extra(item.item_id, {"price_text": item.extra["price_text"]})
                known[item.item_id] = stored_item.model_copy(update={"extra": {**stored_item.extra, "price_text": item.extra["price_text"]}})
        # A post first read before its picture had loaded gains it from a later read.
        for item in items:
            stored_item = known.get(item.item_id)
            if stored_item and item.image_url and not stored_item.image_url:
                self.store.fill_picture(item.item_id, item.image_url, item.media_kind)
                known[item.item_id] = stored_item.model_copy(update={"image_url": item.image_url, "media_kind": stored_item.media_kind or item.media_kind})
        self.store.save_vectors({item.item_id: (kind, packed(vectors[item.item_id])) for item in fresh if item.item_id in stored})
        self.check_updates(list(stored.values()), recent)
        if not tag_now:
            self.tagger.enqueue(list(stored.values()))
        same_url = self.store.items_by_url(source_id, [item.url for item in fresh if item.item_id not in stored])
        found = [known.get(item.item_id) or stored.get(item.item_id) or same_url.get(item.url) for item in items]
        return [item for item in found if item]

    def item_vectors(self, new_items: list[Item], recent: list[Item]) -> tuple[str, dict[str, list[float]]]:
        """Vectors of new items, made now, with the stored ones of recent items made the same way."""
        if not new_items:
            return HASHED, {}
        kind, made = make_vectors(self.gateway, [story_text(item) for item in new_items], "embed_items")
        vectors = {item_id: unpacked(data) for item_id, data in self.store.vectors_of([item.item_id for item in recent], kind).items()}
        return kind, vectors | {item.item_id: vector for item, vector in zip(new_items, made, strict=True)}

    def search(self, query: str, limit: int = SEARCH_LIMIT) -> list[SearchHit]:
        """Items matching your words by bm25, reordered by how close their vectors are to the query's; with an
        embedding model, items that say it in other words are found too."""
        limit = min(max(limit, 1), MAX_SEARCH)
        by_words = self.store.search(query, limit * SEARCH_DEPTH)
        best_words = max((score for _, score in by_words), default=0.0)
        text_scores = {item.item_id: score / best_words if best_words > 0 else 0.0 for item, score in by_words}
        found = {item.item_id: item for item, _ in by_words}
        kind, (query_vector,) = make_vectors(self.gateway, [query], "embed_query")
        stored = self.store.vectors_of(list(found), kind)
        if kind != HASHED:
            stored |= self.store.vectors_by_kind(kind, MAX_VECTOR_SCAN)
        closeness = {item_id: max(cosine(query_vector, unpacked(data)), 0.0) for item_id, data in stored.items()}
        if kind != HASHED:
            nearest = sorted(closeness, key=closeness.__getitem__, reverse=True)[: limit * SEARCH_DEPTH]
            found |= self.store.get_items([item_id for item_id in nearest if item_id not in found])
        scores = {item_id: TEXT_WEIGHT * text_scores.get(item_id, 0.0) + (1 - TEXT_WEIGHT) * closeness.get(item_id, 0.0) for item_id in found}
        # One hit per link: the same story from two sources shows once, its best scored copy.
        by_url: dict[str, str] = {}
        for item_id in sorted(found, key=scores.__getitem__, reverse=True):
            if scores[item_id] > 0:
                by_url.setdefault(found[item_id].url, item_id)
        return [SearchHit(item=found[item_id], score=round(scores[item_id], 4)) for item_id in list(by_url.values())[:limit]]

    def with_actions(self, ranked: list[ViewItem]) -> list[ViewItem]:
        """Each item's actions openMoi can take for you: its page's spec knows the control and its site allows it."""
        found = []
        anchors: dict[tuple[str, str], list[str]] = {}
        for view_item in ranked:
            url = view_item.item.url
            policy = policy_for(self.policies, url)
            if policy.status != "active" or not any(policy.writes.values()):
                found.append(view_item)
                continue
            kind_of_page = (page_domain(url), path_pattern_for(url))
            if kind_of_page not in anchors:
                spec = self.best_spec(url)
                anchors[kind_of_page] = list(spec.action_anchors) if spec else []
            actions = [action for action in anchors[kind_of_page] if KINDS.get(action) and KINDS[action].tier < 3 and policy.writes.get(policy_flag(action))]
            found.append(view_item.model_copy(update={"item": view_item.item.model_copy(update={"available_actions": actions})}) if actions else view_item)
        return found

    def with_price_notes(self, ranked: list[ViewItem]) -> list[ViewItem]:
        """Products whose price you saw on other days say how this one compares: the lowest you saw, or that it is."""
        priced = {view_item.item.item_id: price for view_item in ranked if (price := parse_price(view_item.item.extra.get("price_text", "")))}
        if not priced:
            return ranked
        history = self.store.price_history([product_key(view_item.item) for view_item in ranked if view_item.item.item_id in priced])
        noted = []
        for view_item in ranked:
            note = price_note(priced[view_item.item.item_id], history.get(product_key(view_item.item), [])) if view_item.item.item_id in priced else ""
            noted.append(view_item.model_copy(update={"item": view_item.item.model_copy(update={"extra": {**view_item.item.extra, "price_note": note}})}) if note else view_item)
        return noted

    def check_updates(self, stored: list[Item], recent: list[tuple[Item, datetime | None]]) -> None:
        """A new copy of a story you saw goes to the update pass, compared with the copy you saw last. A copy of a link
        you saw is seen already and needs no comparing."""
        seen: dict[str, tuple[datetime, str]] = {}
        seen_urls = {item.url for item, seen_at in recent if seen_at}
        for item, seen_at in recent:
            if seen_at and seen_at >= seen.get(story_key(item), (seen_at, ""))[0]:
                seen[story_key(item)] = (seen_at, item.item_id)
        pairs = [(seen[story_key(item)][1], item.item_id) for item in stored if story_key(item) in seen and item.url not in seen_urls]
        if pairs:
            self.updater.enqueue(pairs)

    def tag_now(self, fresh: list[Item], known: dict[str, Item]) -> tuple[list[Item], dict[str, Item]]:
        """Tags new items and any stored ones the background worker has not reached yet, so a page shown at once is
        filtered by every rule; stored ones get their tags saved right away."""
        topics, judgments = self.watch_list(), self.watch_judgments()
        waiting = [item for item in known.values() if not item.tagged or not is_judged(item, judgments)]
        tagged = {item.item_id: item for item in self.tagger.tag([*fresh, *waiting], topics, judgments) if item.tagged}
        self.store.update_tags([tagged[item.item_id] for item in waiting if item.item_id in tagged])
        return [tagged.get(item.item_id, item) for item in fresh], {item_id: tagged.get(item_id, item) for item_id, item in known.items()}

    def watch_list(self) -> list[str]:
        return watch_list(self.compiler.all_compiled())

    def watch_judgments(self) -> list[Judgment]:
        return watch_judgments(self.compiler.all_compiled())

    def retag_if_needed(self) -> None:
        views = self.compiler.all_compiled()
        self.tagger.ensure_current(watch_list(views), self.clock(), watch_judgments(views))

    def already_stored(self, source_id: str, records: list[dict[str, Any]], page_url: str | None = None) -> list[int]:
        """Positions of the records this source had stored before, by id or by URL: a reader of a newest first page
        stops once it reaches them."""
        normalized = [normalize(source_id, record, self.clock(), page_url) for record in records]
        items = [item for item in normalized if item]
        known = set(self.store.get_items([item.item_id for item in items]))
        known_urls = set(self.store.items_by_url(source_id, [item.url for item in items]))
        return [index for index, item in enumerate(normalized) if item and (item.item_id in known or item.url in known_urls)]

    def add_follows(self, list_url: str, records: list[dict[str, Any]]) -> int:
        """Accounts from a page listing who you follow; each becomes known on its own site."""
        accounts = [account for record in records if (account := profile_handle(record, list_url))]
        return self.store.add_follows(list_url, accounts, self.clock())

    def content_wanted(self, limit: int = 5) -> list[ContentWanted]:
        """Fresh unseen items a view's summarize rules want, newest first; one that failed once is not asked for again.
        A summarize_only item is wanted even once seen: its card waits for the summary; so is an item you keep in a
        collection the view reads, however old. Articles saved to Read later without a copy of their own come after
        them, for reading offline."""
        now = self.clock()
        circles = self.circles()
        found: dict[str, tuple[datetime, ContentWanted]] = {}
        for view_id in self.compiler.view_ids():
            compiled = self.compiler.compiled(view_id)
            # A rewritten headline says what the article says, so the article is read for it too.
            rules = [rule for rule in compiled.rules if rule.do in ("summarize", "summarize_only", "rewrite")]
            if not rules:
                continue
            kept = [(item, None) for item, _, _ in self.store.collection_items([name for source in compiled.sources for name in source.collections])]
            for item, seen_at in [*self.store.items_with_seen(compiled.source_ids(), now - CONTENT_WINDOW), *kept]:
                if "summary" in item.extra or recently_failed(item, now) or item.source_id.startswith("history:") or not self.readable_in_a_tab(item.url):
                    continue
                matching = [rule for rule in rules if applies(rule, item, now, circles)]
                if matching and (not seen_at or any(rule.do == "summarize_only" for rule in matching)):
                    found[item.item_id] = (item.published_at or item.fetched_at, ContentWanted(item_id=item.item_id, url=item.url, video=is_video(item.url)))
        newest = [wanted for _, wanted in sorted(found.values(), key=itemgetter(0), reverse=True)]
        for item, _, _ in self.store.collection_items([READ_LATER]):
            if item.item_id in found or not wants_offline_copy(item) or recently_failed(item, now, OFFLINE_FAILED) or not self.readable_in_a_tab(item.url):
                continue
            newest.append(ContentWanted(item_id=item.item_id, url=item.url, video=False, purpose="offline"))
        return newest[:limit]

    def add_content(self, item_id: str, purpose: Literal["summary", "note", "offline"], title: str, text: str, caption_url: str | None) -> str:
        """The full text of an item, or its video's captions: a summary on its card, a note in today's journal, or an
        offline copy kept with the item (no model needed). Returns what happened: summarized, noted, saved, empty or
        the model's problem."""
        item = self.store.get_item(item_id)
        if item is None:
            raise BadInput("That item is gone.")
        if purpose == "offline":
            if not wants_offline_copy(item):
                return "saved"
            blocks = offline_blocks(text)
            if not blocks:
                self.store.update_extra(item_id, {OFFLINE_FAILED: self.clock().isoformat()})
                return "empty"
            self.store.update_extra(item_id, {"blocks": json.dumps(blocks), OFFLINE_KEY: self.clock().isoformat()})
            return "saved"
        if caption_url and caption_allowed(caption_url, self.youtube_base):
            text = self.captions(caption_url) or text
        if not text.strip():
            if purpose == "summary":
                self.store.update_extra(item_id, {CONTENT_FAILED: self.clock().isoformat()})
            return "empty"
        try:
            summary = self.gateway.complete_json("fast", "summarize", summary_prompt(item, title, text), True, ContentSummary)
        except LlmError as error:
            if purpose == "summary":
                self.store.update_extra(item_id, {CONTENT_FAILED: self.clock().isoformat()})
            return f"failed: {error}"
        if purpose == "summary":
            self.store.update_extra(item_id, summary_extra(summary))
            return "summarized"
        line = WHITESPACE.sub(" ", f"note: {title or item.title or item.url}: {summary.summary}").strip()
        self.memory.append_journal(self.clock(), f"{line} ({item.url})")
        return "noted"

    def ask(self, question: str) -> Answer:
        """Your question answered from the items you were shown and your journal, with citations. Nothing found means
        no model call at all."""
        items = [hit.item for hit in self.search(question, MAX_SOURCES)]
        journal = matching_lines(self.paths.journal, question, MAX_SOURCES)
        if not items and not journal:
            return Answer(answer="Nothing you read or noted matches that.")
        reply = self.gateway.complete_json("fast", "ask", answer_prompt(question, items, journal), True, AnswerReply)
        return cited(reply, items).model_copy(update={"kept": self.store.kept(self.clock())[0]})

    def shop_urls(self, compiled: CompiledView) -> list[str]:
        """The store pages a view reads for what it last shopped for; none before you shop."""
        query = self.shop_state().queries.get(compiled.view_id, "")
        return search_urls([store for source in compiled.sources for store in source.stores], query) if query else []

    def shop_state(self) -> ShopState:
        try:
            return ShopState.model_validate(read_json(self.paths.state / "shop.json", {}))
        except ValueError:
            return ShopState()

    def shop(self, query: str, view_id: str | None = None) -> ShopStart:
        """Shopping for your words: in the view given when it has stores, else the first view that does, else a new
        Shop view from its template. The view then reads each store's search page for them."""
        query = WHITESPACE.sub(" ", query).strip()[:MAX_QUERY]
        if not query:
            raise BadInput("Say what to shop for, such as /shop desk lamp.")
        views = self.compiler.all_compiled(use_model=False)
        shopping = [compiled.view_id for compiled in views if any(source.stores for source in compiled.sources)]
        created = False
        if view_id in shopping:
            chosen = view_id
        elif shopping:
            chosen = shopping[0]
        else:
            chosen, created = self.create_view("shop", "Shop").view_id, True
        with self.lock:
            state = self.shop_state()
            state.queries[chosen] = query
            write_atomic(self.paths.state / "shop.json", state.model_dump_json())
        return ShopStart(view_id=chosen, query=query, created=created)

    def lookup_state(self) -> LookupState:
        try:
            return LookupState.model_validate(read_json(self.paths.state / "lookups.json", {}))
        except ValueError:
            return LookupState()

    def save_lookups(self, state: LookupState) -> None:
        write_atomic(self.paths.state / "lookups.json", state.model_dump_json())

    def store_search(self, compiled: CompiledView, entity: str) -> str | None:
        """The search page of the store a mentions view looks names up in, for one name; None when its target is no
        store of the view."""
        target = compiled.match.target or ""
        stores = [store for source in compiled.sources for store in source.stores if f"shop:{page_domain(store)}" == target]
        urls = search_urls(stores[:1], entity)
        return urls[0] if urls else None

    def lookup_urls(self, compiled: CompiledView) -> list[str]:
        """The store search pages for the names you asked to look up in this view, read like any page source."""
        if compiled.match.kind != "mentions":
            return []
        urls = [self.store_search(compiled, lookup.entity) for lookup in self.lookup_state().lookups.get(compiled.view_id, [])]
        return list(dict.fromkeys(url for url in urls if url))

    def lookup(self, view_id: str, item_id: str, entity: str) -> LookupStart:
        """You pressed Look up on a name a post mentions: its store's search page is read for it (one page, within the
        site's budget), once; the view then shows what it found."""
        compiled = self.compiler.compiled(check_view_id(view_id))
        match = compiled.match
        if match.kind != "mentions" or not match.target:
            raise BadInput("Only a view that looks up what posts mention can look things up.")
        item = self.store.get_item(item_id)
        if item is None or not in_source(item.source_id, match.lead or ""):
            raise BadInput("That item is not one of this view's posts.")
        waiting = [entry for entry, target_id, _, resolved_at in self.store.mentions_of([item_id], match.target).get(item_id, []) if not target_id and not resolved_at]
        if entity not in waiting:
            raise BadInput("That post names nothing like that still to look up.")
        url = self.store_search(compiled, entity)
        if url is None:
            raise BadInput(f"{match.target} is not a store this view can search.")
        day = f"{page_domain(url)} {self.clock().astimezone():%Y-%m-%d}"
        with self.lock:
            state = self.lookup_state()
            pending = state.lookups.setdefault(view_id, [])
            if not any(entry.item_id == item_id and entry.entity == entity for entry in pending):
                if len(pending) >= MAX_LOOKUPS:
                    raise BadInput(f"{MAX_LOOKUPS} lookups are waiting already; try again in a few minutes.")
                if state.asked.get(day, 0) >= MAX_LOOKUPS_PER_DAY:
                    raise BadInput(f"That is {MAX_LOOKUPS_PER_DAY} lookups on {page_domain(url)} today; try again tomorrow.")
                pending.append(Lookup(item_id=item_id, entity=entity, asked_at=self.clock()))
                state.asked = {key: count for key, count in state.asked.items() if key.endswith(day[-10:])} | {day: state.asked.get(day, 0) + 1}
                self.save_lookups(state)
        return LookupStart(view_id=view_id, entity=entity, site=page_domain(url))

    def settle_lookups(self, compiled: CompiledView, now: datetime) -> None:
        """Every lookup still waiting for this view, whether its post shows now or not: one whose name was resolved
        meanwhile (or is gone) leaves; one whose search came back is matched against it; one with nothing back in time
        is not there. A name is looked up at most once."""
        target = compiled.match.target or ""
        with self.lock:
            pending = list(self.lookup_state().lookups.get(compiled.view_id, []))
        settled = set()
        for asked in pending:
            entries = self.store.mentions_of([asked.item_id], target).get(asked.item_id, [])
            current = next((entry for entry in entries if entry[0] == asked.entity), None)
            if current is None or current[1] or current[3]:
                settled.add((asked.item_id, asked.entity))
                continue
            url = self.store_search(compiled, asked.entity)
            candidates = self.store.items_from_family(shop_source_id(url), 20) if url else []
            if candidates or now - asked.asked_at > LOOKUP_WAIT:
                best = best_match(asked.entity, candidates)
                self.store.resolve_mention(asked.item_id, asked.entity, target, best[0].item_id if best else None, best[1] if best else 0.0, now)
                settled.add((asked.item_id, asked.entity))
        if settled:
            with self.lock:
                state = self.lookup_state()
                state.lookups[compiled.view_id] = [entry for entry in state.lookups.get(compiled.view_id, []) if (entry.item_id, entry.entity) not in settled]
                self.save_lookups(state)

    def resolve_held(self, compiled: CompiledView, links: dict[str, list[tuple[str, str | None, float, datetime | None]]], now: datetime) -> None:
        """Names no one asked to look up are matched against what the target source already holds: searched among its
        items only, and a name that found nothing is searched again only once the source has new items."""
        target = compiled.match.target or ""
        newest = self.store.family_state(target)
        if newest is None:
            return
        tried = 0
        for item_id, entries in links.items():
            for entity, target_id, _, resolved_at in entries:
                key = (target, item_id, entity)
                if target_id or resolved_at or self.held_misses.get(key) == newest:
                    continue
                if tried >= MAX_RESOLVE:
                    return
                tried += 1
                held = [item for item, _ in self.store.search(search_words(entity), 40, family=target)]
                if best := best_match(entity, held):
                    self.store.resolve_mention(item_id, entity, target, best[0].item_id, best[1], now)
                else:
                    self.held_misses[key] = newest

    def mention_cards(self, compiled: CompiledView, items: list[Item], now: datetime) -> tuple[list[Item], dict[str, list[Related]], dict[str, list[Mention]]]:
        """For a mentions recipe: the lead source's posts that name something, each with what it names: found in the
        target source, a possible match, being looked up, not there, or waiting for you to press Look up. Posts not read
        for names yet go to the mention finder in the background."""
        match = compiled.match
        target = match.target or ""
        lead = [item for item in items if in_source(item.source_id, match.lead or "")]
        ids = [item.item_id for item in lead]
        unread = self.store.unchecked_for_mentions(ids, target)
        if unread:
            self.mention_finder.enqueue(target, unread)
        self.settle_lookups(compiled, now)
        self.resolve_held(compiled, self.store.mentions_of(ids, target), now)
        links = self.store.mentions_of(ids, target)
        found = self.store.get_items([target_id for entries in links.values() for _, target_id, _, _ in entries if target_id])
        asked = {(entry.item_id, entry.entity) for entry in self.lookup_state().lookups.get(compiled.view_id, [])}
        searchable = self.store_search(compiled, "x") is not None
        cards, related, mentions = [], {}, {}
        for item in lead:
            named = links.get(item.item_id, [])
            if not named:
                continue
            cards.append(item)
            for entity, target_id, confidence, resolved_at in named:
                listing = found.get(target_id or "")
                if listing:
                    status = "found" if confidence >= FOUND else "possible"
                    label = f"mentions: {entity}" if status == "found" else f"possible match for: {entity}"
                    related.setdefault(item.item_id, []).append(as_related(listing, label))
                else:
                    status = "not_found" if resolved_at else "looking" if (item.item_id, entity) in asked else "unresolved"
                mentions.setdefault(item.item_id, []).append(Mention(entity=entity, status=status, can_look_up=status == "unresolved" and searchable))
        return cards, related, mentions

    def current_calendar(self, compiled: CompiledView, items: list[Item], now: datetime) -> list[Item]:
        """Calendar events still on for this view: in the last read of its own window, starting before that window
        ends and not over before today began."""
        windows = [app.days for source in compiled.sources for app in source.apps if app.app == "calendar"]
        if not windows:
            return [item for item in items if item.source_id != "app:calendar"]
        days = max(windows)
        current = self.current_events(days)
        today = start_of_day(now)
        until = start_of_day(today + timedelta(days=days, hours=12))
        kept = []
        for item in items:
            if item.source_id == "app:calendar":
                end, start = parse_time(item.extra.get("end")), item.published_at
                if (current is not None and item.native_id not in current) or (end and end < today) or (start and start >= until):
                    continue
            kept.append(item)
        return kept

    def enrich_page(self, ranked: list[ViewItem], target: str) -> dict[str, list[Related]]:
        """For an enrich recipe: items of the target source about each card, from what openMoi already read."""
        attached = {}
        for view_item in ranked:
            lead = view_item.item
            held = [item for item, _ in self.store.search(search_words(lead.title or lead.text or ""), 40, family=target)]
            if found := enrich_related(lead, held):
                attached[lead.item_id] = found
        return attached

    def people_reply(self) -> PeopleReply:
        """The best suggestion of accounts that look like one person, as a change to people.md you confirm or not."""
        links = people_links(self.memory.topic_text("people.md"))
        suggestions = people_suggestions([item for item, _ in self.store.items_since(self.clock() - PEOPLE_WINDOW)], links)
        if not suggestions:
            return PeopleReply()
        best = suggestions[0]
        where = ", ".join(f"{site} (@{handle})" for site, handle in best.accounts)
        reply = f"{best.name} on {where} look like one person. Link them in people.md?"
        old = read_text(self.paths.memory / "people.md")
        proposal = self.editor.propose_text("memory/people.md", f"{old.rstrip()}\n{link_line(best)}\n", reply, self.compiler.view_ids()[0], old)
        return PeopleReply(proposal=proposal, suggestion=best, more=len(suggestions) - 1)

    def check_action(self, request: ActionRequest) -> ActionDecision:
        """The gate: an action you asked for on an item, checked against its tier, its origin, the site's write flags,
        the rate cap and whether openMoi knows where its control is. Every request and its decision is audited; an
        allowed one comes back with the control to use, to confirm first (tier 2) or to undo within seconds (tier 1)."""
        kind = KINDS.get(request.action)
        if kind is None:
            raise BadInput(f"openMoi does not know the action {request.action}.")
        item = self.store.get_item(request.item_id)
        if item is None:
            raise BadInput("That item is gone.")
        now = self.clock()
        site = page_domain(item.url)
        text = request.text.strip()
        spec = self.best_spec(item.url) if plain_url(item.url) else None
        anchor = spec.action_anchors.get(request.action) if spec else None
        # The check and its audit entry are one step, so two requests at once cannot both pass a rate cap with one
        # place left.
        with self.audit.lock:
            reason = self.action_refusal(request, kind, item.url, text, now)
            if reason is None and anchor is None:
                reason = f"openMoi does not know where to {kind.label.lower()} on {site} yet."
            decision = self.audited_decision(request, kind, item, text, reason, anchor, now)
        return decision

    def audited_decision(self, request: ActionRequest, kind: ActionKind, item: Item, text: str, reason: str | None, anchor: ActionAnchor | None, now: datetime) -> ActionDecision:
        """The gate's answer for a request, written to the audit log."""
        site = page_domain(item.url)
        allowed = reason is None
        decision = ActionDecision(
            request_id=new_request_id(),
            action=request.action,
            label=kind.label,
            tier=kind.tier,
            allowed=allowed,
            confirm=allowed and (kind.tier >= 2 or request.origin == "plan"),
            undo_seconds=UNDO_SECONDS if allowed and kind.tier == 1 and request.origin == "gesture" else 0,
            reason=reason or "",
            url=item.url,
            title=WHITESPACE.sub(" ", item.title or item.text or item.url).strip()[:200],
            site=site,
            text=text,
            anchor=anchor if allowed else None,
            origin=request.origin,
            plan_id=request.plan_id if request.origin == "plan" else None,
        )
        self.audit.append({
            "kind": "request", "at": now.astimezone(UTC).isoformat(), "request_id": decision.request_id, "action": request.action, "tier": kind.tier,
            "item_id": item.item_id, "url": item.url, "site": site, "origin": request.origin, "plan_id": request.plan_id, "allowed": allowed,
            "reason": decision.reason, "text": text,
        })
        return decision

    def action_refusal(self, request: ActionRequest, kind: ActionKind, url: str, text: str, now: datetime) -> str | None:
        """Why the gate refuses a request, or None when it may go on."""
        site = page_domain(url)
        if kind.tier == 3:
            return f"openMoi never does this for you. The page is open: {kind.label.lower()} there yourself if you want to."
        if not plain_url(url):
            return "openMoi acts only through a plain web link, and this item's link is not one."
        if request.origin == "plan":
            run = self.agent_runs.get(request.plan_id or "")
            if run is None or run.status not in ("running", "paused", "done"):
                return "No plan you approved asks for this."
            if now > run.expires_at:
                return "The plan that asks for this has expired."
            if request.item_id not in run.refs and not any(step.tool == "propose_action" and step.args.get("item_id") == request.item_id for step in run.steps):
                return "The plan asks for this on an item it never found."
        if kind.needs_text and not text:
            return f"Write what to say first: {kind.label.lower()} needs your words."
        if not kind.needs_text and text:
            return f"{kind.label} takes no text."
        policy = policy_for(self.policies, f"https://{site}/")
        if policy.status != "active":
            return f"{site} is {policy.status} in the site policy."
        if not policy.writes.get(policy_flag(request.action)):
            return f"Actions are off for {site}: turn on {policy_flag(request.action)} under writes in policy/sites.json."
        cap = RATE_CAPS[kind.tier]
        if self.audit.recent_requests(site, kind.tier, (now - RATE_WINDOW).astimezone(UTC)) >= cap:
            return f"That makes more than {cap} in an hour on {site}; try again later."
        return None

    def action_result(self, result: ActionResult) -> Item | None:
        """What became of an allowed request: done (the page shows it worked), failed, undone in time, or declined
        at the confirm sheet. A done action is remembered on its item; the item comes back for the lens."""
        with self.audit.lock:
            request = self.audit.request(result.request_id)
            if request is None or not request.get("allowed"):
                raise BadInput("No allowed action has that id.")
            if self.audit.outcome(result.request_id) is not None:
                raise BadInput("That action has its outcome already.")
            self.audit.append({"kind": "result", "at": self.clock().astimezone(UTC).isoformat(), "request_id": result.request_id, "outcome": result.outcome, "detail": result.detail})
        item_id, action = str(request["item_id"]), str(request["action"])
        if result.outcome == "done":
            self.store.update_extra(item_id, {state_key(action): "no" if action.startswith("un") and policy_flag(action) != action else "yes"})
        item = self.store.get_item(item_id)
        return self.with_actions([ViewItem(item=item)])[0].item if item else None

    def plan_agent(self, kind: AgentKind, request: str) -> AgentRun:
        """A plan for a task in your words, for you to approve: the smart model sees the request, your memory files and
        your view names, never web text. Steps it may not take are left out and said so."""
        now = self.clock()
        memory = {name: self.memory.topic_text(name) for name in TOPIC_FILES}
        views = self.compiler.view_ids()
        draft = self.gateway.complete_json("smart", "agent_plan", planner_messages(kind, request, memory, views, now), True, PlanDraft)
        steps, dropped = self.checked_steps(draft.steps, views, draft.budget)
        run = AgentRun(
            plan_id=uuid.uuid4().hex, kind=kind, request=request, summary=draft.summary or f"{kind}: {request}", steps=steps, budget=draft.budget,
            created_at=now, expires_at=plan_expiry(kind, now), reason="; ".join(dropped),
        )
        self.save_run(run)
        return run

    def checked_steps(self, steps: list[PlanStep], views: list[str], budget: Budget) -> tuple[list[PlanStep], list[str]]:
        """The steps a plan may take: within its step budget, known views, actions of tier 2 at most on real items (or
        on the result's first pick). The rest are left out."""
        kept, dropped = [], []
        for step in steps:
            problem = ""
            view_id = step.args.get("view_id")
            item_id = step.args.get("item_id")
            if len(kept) >= budget.max_steps:
                problem = f"beyond its budget of {budget.max_steps} steps"
            elif step.tool in ("search_store", "open_source_page") and view_id is not None and view_id not in views:
                problem = f"there is no view {view_id}"
            elif step.tool == "build_view" and not VIEW_ID.fullmatch(str(step.args.get("view_id", ""))):
                problem = "a new view needs a plain name"
            elif step.tool == "propose_action":
                kind = KINDS.get(str(step.args.get("action", "")))
                if kind is None or kind.tier > 2:
                    problem = f"an agent may not {step.args.get('action')}"
                elif item_id and self.store.get_item(str(item_id)) is None:
                    problem = "an action on an item that is not there"
            elif step.tool == "open_source_page" and view_id is None:
                problem = "which view to read"
            if problem:
                dropped.append(f"left out {step.tool}: {problem}")
            else:
                kept.append(step)
        return kept, dropped

    def save_run(self, run: AgentRun) -> None:
        self.agent_runs[run.plan_id] = run
        write_atomic(self.paths.state / "agents" / f"{run.plan_id}.json", run.model_dump_json())

    def agent_run(self, plan_id: str) -> AgentRun:
        run = self.agent_runs.get(plan_id)
        if run is None:
            raise BadInput("No plan has that id.")
        return run

    def approve_agent(self, plan_id: str, cloud: bool = False) -> AgentRun:
        """You approved the plan: it runs now, marked running before its thread starts, so a second approve or a Stop
        sees it. A standing task you approved runs again when it is due, each run starting fresh."""
        with self.agent_lock:
            run = self.agent_run(plan_id)
            again = run.kind == "watch" and run.status in ("done", "failed", "stopped") and run.next_run_at is not None
            if run.status != "proposed" and not again:
                raise BadInput(f"That plan is {run.status}.")
            if self.clock() > run.expires_at:
                raise BadInput("That plan has expired; ask again.")
            run.trace, run.result, run.refs, run.notices, run.proposal_ids, run.action_ids = [], None, [], [], [], []
            run.status, run.reason, run.question, run.answer, run.cost_usd, run.runs = "running", "", "", "", 0.0, run.runs + 1
            # Each approval says it again: a run you let read with a hosted model never lends that to a later run.
            run.cloud = cloud
            self.save_run(run)
            runner = AgentRunner(self, run)
            self.runners[plan_id] = runner
            runner.start()
            return run

    def decline_agent(self, plan_id: str) -> AgentRun:
        with self.agent_lock:
            run = self.agent_run(plan_id)
            if run.status == "proposed":
                run.status = "declined"
                self.save_run(run)
            return run

    def stop_agent(self, plan_id: str) -> AgentRun:
        """Stop ends a run now, ends a standing task for good and withdraws the actions it left on your confirm sheet."""
        with self.agent_lock:
            run = self.agent_run(plan_id)
            if plan_id in self.runners:
                self.runners[plan_id].stop()
            if run.status == "proposed":
                run.status, run.reason = "declined", "you stopped it"
            elif run.kind == "watch" and run.status in ("done", "failed", "stopped"):
                run.status, run.reason = "stopped", "you stopped it"
            run.next_run_at = None
            self.save_run(run)
            self.close_waiting_plan_actions("you stopped the agent", plan_id)
            return run

    def answer_agent(self, plan_id: str, answer: str) -> AgentRun:
        with self.agent_lock:
            run = self.agent_run(plan_id)
            if run.status != "paused" or plan_id not in self.runners:
                raise BadInput("That plan is not waiting for an answer.")
            self.runners[plan_id].give_answer(answer)
            return run

    def agents_due(self) -> list[str]:
        """Standing tasks whose next run is due and whose plan has not expired; only your Stop or the plan's expiry ends
        one, not a run that failed or ran out of budget."""
        now = self.clock()
        return [
            run.plan_id
            for run in self.agent_runs.values()
            if run.kind == "watch" and run.status in ("done", "failed", "stopped") and run.next_run_at and run.next_run_at <= now < run.expires_at
        ]

    def find_items(self, query: str, view_id: str | None, limit: int) -> list[Item]:
        if view_id and not query:
            return [view_item.item for view_item in self.view_page(view_id, [], limit).items]
        hits = [hit.item for hit in self.search(query, limit * 3)] if query else []
        if view_id:
            wanted = set(self.compiler.compiled(view_id).source_ids())
            hits = [item for item in hits if item.source_id in wanted or any(item.source_id.startswith(f"{source}:") for source in wanted)]
        return hits[:limit]

    def get_item(self, item_id: str) -> Item | None:
        return self.store.get_item(item_id)

    def summarize_item(self, item: Item) -> ItemSummary:
        return self.gateway.complete_json("fast", "agent_read", summary_messages(item), True, ItemSummary)

    def compose(self, run: AgentRun, sources: list[dict[str, object]]) -> ComposerReply:
        return self.gateway.complete_json("smart", "agent_compose", composer_messages(run.kind, run.request, sources, run.answer), True, ComposerReply)

    def spent(self) -> float:
        """What this thread's model calls have cost so far."""
        return self.gateway.spent()

    def cloud_for_this_thread(self, on: bool) -> None:
        self.gateway.cloud_for_this_thread(on)

    def propose_view(self, view_id: str, description: str) -> str:
        return self.propose_edit(view_id, description, None, "view").proposal_id

    def propose_memory(self, request: str) -> str:
        return self.propose_edit(self.compiler.view_ids()[0], request, None, "memory").proposal_id

    def refresh_view(self, view_id: str) -> str:
        pages = self.start_refresh(view_id)
        return f"reading {view_id} again; {len(pages)} pages are read while you use openMoi"

    def plan_action(self, run: AgentRun, item_id: str, action: str, text: str) -> str:
        """An action a plan proposes, through the gate as origin plan: allowed ones wait on your confirm sheet."""
        decision = self.check_action(ActionRequest(item_id=item_id, action=action, text=text, origin="plan", plan_id=run.plan_id))
        self.plan_decisions[decision.request_id] = decision
        return decision.request_id

    def pending_plan_actions(self) -> list[ActionDecision]:
        """Allowed actions agents proposed that have no outcome yet, from runs not stopped or expired: for the confirm
        sheet, and checked again when you confirm one."""
        now = self.clock()
        done = {str(entry.get("request_id")) for entry in self.audit.entries() if entry.get("kind") == "result"}
        live = {plan_id for plan_id, run in self.agent_runs.items() if run.status in ("running", "paused", "done") and now <= run.expires_at}
        return [decision for request_id, decision in self.plan_decisions.items() if decision.allowed and request_id not in done and decision.plan_id in live]

    def close_waiting_plan_actions(self, why: str, plan_id: str | None = None) -> None:
        """Declines the allowed plan actions still waiting for you (of one plan, or all of them), so none is left
        half open: at a restart they are gone from the sheet, and after Stop they must not run."""
        with self.audit.lock:
            entries = self.audit.entries()
            done = {entry.get("request_id") for entry in entries if entry.get("kind") == "result"}
            waiting = [
                entry for entry in entries
                if entry.get("kind") == "request" and entry.get("allowed") and entry.get("origin") == "plan" and entry.get("request_id") not in done and (plan_id is None or entry.get("plan_id") == plan_id)
            ]
            for entry in waiting:
                self.audit.append({"kind": "result", "at": self.clock().astimezone(UTC).isoformat(), "request_id": entry["request_id"], "outcome": "declined", "detail": why})

    def notify(self, run: AgentRun, text: str) -> None:
        run.notices.append(text)
        self.save_run(run)

    def save_item(self, name: str, item_id: str, saved: bool = True) -> CollectionInfo:
        """Puts an item in a collection, or takes it out."""
        name = collection_name(name)
        if not is_collection_name(name):
            raise BadInput("A collection needs a name of letters and digits, such as read later.")
        if self.store.get_item(item_id) is None:
            raise BadInput("That item is gone.")
        if saved:
            self.store.add_to_collection(name, item_id, self.clock())
        else:
            self.store.remove_from_collection(name, item_id)
        return next(info for info in self.collections(include=name) if info.name == name)

    def collections(self, include: str | None = None) -> list[CollectionInfo]:
        """Every collection with items, and the views that read each."""
        counts = self.store.collection_counts()
        if include:
            counts.setdefault(include, 0)
        readers: dict[str, list[str]] = {}
        for compiled in self.compiler.all_compiled(use_model=False):
            for name in (name for source in compiled.sources for name in source.collections):
                readers.setdefault(name, []).append(compiled.view_id)
        return [CollectionInfo(name=name, title=collection_title(name), count=count, views=readers.get(name, [])) for name, count in sorted(counts.items())]

    def export(self, fmt: Literal["md", "json"], collection: str | None = None, view_id: str | None = None) -> Path:
        """A collection, or what a view shows now, as a Markdown or JSON file in exports/ of your openMoi folder."""
        now = self.clock()
        if collection:
            name = collection_name(collection)
            entries = [(item, added_at) for item, _, added_at in self.store.collection_items([name])]
            title, stem = collection_title(name), name
        elif view_id:
            page = self.view_page(check_view_id(view_id), [], MAX_EXPORT)
            entries = [(view_item.item, view_item.item.fetched_at) for view_item in page.items]
            title, stem = self.compiler.compiled(view_id).title, view_id
        else:
            raise BadInput("Say which collection or view to export.")
        text = export_markdown(title, entries, now) if fmt == "md" else export_json(title, entries, now)
        path = self.paths.home / "exports" / f"{stem}_{now.astimezone():%Y%m%d_%H%M%S}.{fmt}"
        path.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(path, text)
        return path

    def highlight(self, item_id: str, quote: str, note: str = "") -> str:
        """A passage you marked in something you read, with your note: a line in memory/highlights.md and today's
        journal, so chat can find it later."""
        item = self.store.get_item(item_id)
        if item is None:
            raise BadInput("That item is gone.")
        quote, note = WHITESPACE.sub(" ", quote).strip()[:MAX_HIGHLIGHT], WHITESPACE.sub(" ", note).strip()[:MAX_HIGHLIGHT]
        if not quote and not note:
            raise BadInput("Mark some text or write a note first.")
        title = WHITESPACE.sub(" ", item.title or item.text or item.url).strip()[:120]
        parts = [f'"{quote}"' if quote else "", f"note: {note}" if note else ""]
        line = f"highlight: {' '.join(part for part in parts if part)} from {title} ({item.url})"
        self.memory.add_highlight(self.clock(), line)
        self.memory.append_journal(self.clock(), line)
        return line

    def captions(self, caption_url: str) -> str:
        """A video's transcript from YouTube's caption address, or empty when it cannot be had."""
        try:
            response = self.http.get(caption_url, params={"fmt": "json3"})
            response.raise_for_status()
            return transcript_text(response.json())
        except (httpx.HTTPError, ValueError):
            return ""

    def notes_wanted(self, events: list[Event]) -> list[str]:
        """Items just opened that a note rule of their view covers."""
        now = self.clock()
        wanted = []
        opened = self.store.get_items([event.item_id for event in events if event.event_kind == "open" and event.item_id])
        for event in events:
            item = opened.get(event.item_id or "")
            if item is None or event.event_kind != "open" or not self.readable_in_a_tab(item.url):
                continue
            rules = [rule for rule in self.compiler.compiled(check_view_id(event.view_id)).rules if rule.do == "note"]
            if any(applies(rule, item, now, self.circles()) for rule in rules):
                wanted.append(item.item_id)
        return wanted

    def watches_due(self) -> list[PageSource]:
        """Watched pages whose time for another look has come, once each however many views watch them."""
        now = self.clock()
        due: dict[str, PageSource] = {}
        for compiled in self.compiler.all_compiled(use_model=False):
            for source in compiled.sources:
                for watch in source.watches:
                    last = self.store.watch_text(watch.url)
                    if policy_for(self.policies, watch.url).status != "active":
                        continue
                    if last is None or now - last[1] >= timedelta(minutes=watch.every_minutes):
                        due[watch.url] = self.watch_source(watch.url)
        return list(due.values())

    def watch_report(self, url: str, title: str, text: str) -> WatchReport:
        """A watched page's text now. The first look is the baseline; a change becomes the page's one change item, and an
        alert when a view that watches the page lets that item through its rules."""
        now = self.clock()
        lines = watch_lines(text)
        last = self.store.watch_text(url)
        before = last[0].splitlines() if last else None
        changed = before is not None and lines != before
        self.store.save_watch(url, "\n".join(lines), now, changed)
        if not changed:
            return WatchReport(changed=False)
        source_id = watch_source_id(url)
        added, removed = changed_lines(before or [], lines)
        item = enriched(change_item(source_id, url, title, added, removed, now))
        self.store.replace_item(item)
        kind, (vector,) = make_vectors(self.gateway, [story_text(item)], "embed_items")
        self.store.save_vectors({item.item_id: (kind, packed(vector))})
        alert = self.alert_for(item)
        self.tagger.enqueue([item])
        return WatchReport(changed=True, alert=alert)

    def alert_for(self, item: Item) -> WatchAlert | None:
        """The first view watching the page whose rules keep the change; topic and judged rules get it tagged at once.
        Each view's rules are waited for, so a compile running in another thread never lets an alert through unjudged."""
        watching = [view.view_id for view in self.compiler.all_compiled(use_model=False) if item.source_id in view.source_ids()]
        for view_id in watching:
            compiled = self.compiler.compiled(view_id)
            judged = item
            if needs_tags(compiled):
                [judged] = self.tagger.tag([item], self.watch_list(), self.watch_judgments())
                if not judged.tagged:
                    return WatchAlert(view_id=compiled.view_id, title=item.title or "", text=item.text or "", checked=False)
                self.store.update_tags([judged])
            ranked, _ = rank([judged], compiled.rules, self.clock(), circles=self.circles())
            if ranked:
                return WatchAlert(view_id=compiled.view_id, title=item.title or "", text=item.text or "")
        return None

    def circles(self) -> Circles:
        people = frozenset(handle.lstrip("@").lower() for handle in HANDLE.findall(self.memory.topic_text("people.md")))
        return Circles(people=people, following=self.store.follows())

    def ingest(self, source_id: str, records: list[dict[str, Any]], page_url: str | None = None) -> list[Item]:
        self.source_status[(source_id, source_id)] = "ok"
        return self.store_records(source_id, records, page_url)

    def ingest_page(self, view_id: str, source_id: str, records: list[dict[str, Any]], page_url: str | None) -> tuple[list[Item], list[ViewItem], str]:
        """A Mine page: its items in page order, filtered and boosted by the site view's rules, and one line saying
        what the page pushed that was left out. Results the page marks as paid for are not kept or drawn; lines
        that hurry you are taken out of what is shown; a price comes with the fees the page states beside it.

        Topic rules need tags before the page can be shown, so those pages are tagged right away.
        """
        compiled = self.compiler.compiled(check_view_id(view_id))
        unpaid = [record for record in records if not is_paid(record)]
        items = self.store_records(source_id, unpaid, page_url, tag_now=needs_tags(compiled))
        ranked, _ = rank(items, compiled.rules, self.clock(), limit=len(items), order="page", circles=self.circles())
        pushes: list[str] = []
        shown: list[ViewItem] = []
        for entry in ranked:
            title, in_title = without_pushes(entry.item.title or "")
            text, in_text = without_pushes(entry.item.text or "")
            total = real_total(entry.item)
            pushes += [*in_title, *in_text]
            if in_title or in_text or total:
                plain = entry.item.model_copy(update={"title": title or entry.item.title, "text": text or None})
                entry = entry.model_copy(update={"item": plain, "details": [*([total] if total else []), *entry.details]})
            shown.append(entry)
        return items, shown, left_out(len(records) - len(unpaid), pushes)

    def lens_state(self, view_id: str, kind: str) -> tuple[bool, str]:
        """Whether the lens for this view and kind is stale, plus the layout hash it should be built for."""
        compiled = self.compiler.compiled(check_view_id(view_id))
        return self.lenses.is_stale(lens_key(view_id, kind), compiled.layout, compiled.layout_hash), compiled.layout_hash

    def form_ask(self, view_id: str, kind: str, words: str) -> FormAsk:
        """What asking for a view in some form (/as) comes to. Any words that name no declared form are an open
        form; stale says its lens is still to be written for this view."""
        check_view_id(view_id)
        language = (asked_language(words) or ("", ""))[0]
        spec = parse_form(words)
        if spec is not None:
            return FormAsk(kind="made" if FORMS[spec.form].steps else "cards", words=spec.words, language=language)
        asked = open_form(words)
        if asked is None and language:
            # A language alone: the view's cards, in that language.
            return FormAsk(kind="cards", words=words.strip(), language=language)
        asked = self.asked_form(words)
        return FormAsk(kind="open", words=asked.words, language=language, made_for=asked.made_for, stale=self.form_stale(view_id, kind, asked))

    def asked_form(self, words: str) -> OpenForm:
        asked = open_form(words)
        if asked is None:
            raise BadInput("Say which form: /as a newspaper, /as a table, /as flashcards.")
        return asked

    def voice(self) -> VoiceState:
        """Which voice reads audio and video aloud, and whether a human one can be fetched."""
        human = tools.human_voice(self.paths.voice_marker) is not None
        free_gb = shutil.disk_usage(self.paths.home).free / 1024**3
        if human:
            return VoiceState(human=True, message="Audio and video are read aloud in a human voice (Orpheus), on this Mac.")
        room = f"this Mac has {free_gb:.0f} GB free, enough" if free_gb >= tools.VOICE_FREE_GB else f"this Mac has {free_gb:.0f} GB free and openMoi wants {tools.VOICE_FREE_GB:g} GB before it fetches one"
        return VoiceState(human=False, can_install=free_gb >= tools.VOICE_FREE_GB, message=f"Audio and video are read aloud by the voice of this Mac. A human voice (Orpheus, about {tools.VOICE_GB} GB, kept and run on this Mac) can be fetched with /voice install: {room}.")

    def install_voice(self) -> VoiceState:
        """Fetches the human voice, after you said so. Too little room, or a voice that would not speak, is said in
        words and changes nothing."""
        try:
            said = tools.install_voice(self.paths.voice_marker, shutil.disk_usage(self.paths.home).free)
        except tools.ToolError as error:
            return VoiceState(human=False, message=str(error))
        return VoiceState(human=True, message=said)

    def pile(self, view_id: str, by: str) -> str:
        """Piles a view by topic or by person from now until openMoi stops, or gives it back as it comes."""
        if by:
            self.piles[check_view_id(view_id)] = by
        else:
            self.piles.pop(check_view_id(view_id), None)
        self.changes.publish()
        return by

    def places_text(self) -> str:
        return read_text(self.paths.memory / PLACES_FILE)

    def set_place(self, name: str, address: str) -> dict[str, str]:
        """A place of yours that rules may name ("desk"), kept as a line of memory/places.md. Travel times that
        lead to it are worked out again for what your views show."""
        name, address = " ".join(name.lower().split()), " ".join(address.split())
        if not PLACE_NAME.fullmatch(name) or len(address) < 3:
            raise BadInput("Say a name and where it is: /place desk 525 Market St, San Francisco.")
        write_atomic(self.paths.memory / PLACES_FILE, with_place(self.places_text(), name, address))
        self.changes.publish()
        return places(self.places_text())

    def set_language(self, view_id: str, language: str) -> str:
        """The language a view is shown in from now until openMoi stops, as you asked (/as Spanish); no language
        means its own words again, whatever its file says. Returns the language as said back."""
        named = asked_language(language)
        if language.strip() and named is None:
            raise BadInput(f"openMoi does not know the language {language.strip()[:40]}.")
        self.languages[check_view_id(view_id)] = named[0] if named else ""
        self.changes.publish()
        return self.languages[view_id]

    def view_language(self, view_id: str) -> tuple[str, str] | None:
        """The language a view is shown in: the one you asked for, else the one its Form section names."""
        if view_id in self.languages:
            return asked_language(self.languages[view_id])
        return self.compiler.form_language(view_id)

    def released(self, items: list[Item], rules: list[Rule], now: datetime, circles: Circles) -> tuple[list[Item], dict[str, tuple[str, list[Detail]]]]:
        """What hold rules let through. A story is kept back until its first report is as old as the rule says;
        then it comes once, as its newest report, saying it was held and what changed since the first one. The
        second value is that for each such card: the reason and, once the update pass has compared the two
        reports, the detail."""
        holds = [rule for rule in rules if rule.do == "hold"]
        if not holds:
            return items, {}
        stories: dict[str, list[tuple[Item, float]]] = {}
        free: list[Item] = []
        for item in items:
            hours = max((rule.hours or 0.0 for rule in holds if applies(rule, item, now, circles)), default=0.0)
            if hours:
                stories.setdefault(story_key(item), []).append((item, hours))
            else:
                free.append(item)
        said: dict[str, tuple[str, list[Detail]]] = {}
        for reports in stories.values():
            in_order = sorted(reports, key=lambda report: report[0].published_at or report[0].fetched_at)
            (first, hours), newest = in_order[0], in_order[-1][0]
            if now - (first.published_at or first.fetched_at) < timedelta(hours=hours):
                continue
            changed = newest.extra.get(UPDATE_KEY) if newest.item_id != first.item_id else ""
            if changed is None:
                self.updater.enqueue([(first.item_id, newest.item_id)])
            free.append(newest)
            said[newest.item_id] = (f"held {held_words(hours)}", [Detail(label="since the first report", value=changed)] if changed else [])
        return free, said

    def view_writings(self, view_id: str, compiled: CompiledView) -> list[tuple[Rule | None, Writing]]:
        """What a view has written for its items, each with the rule that says for which: its language for every
        item, then the words of each rewrite rule."""
        language = self.view_language(view_id)
        translated = [(None, Writing(target=target, ask=f"Translate into {language[0]}.")) for target in ("title", "text")] if language else []
        rewrites = [(rule, Writing(target=rule.target, ask=rule.ask, wants_article=True)) for rule in compiled.rules if rule.do == "rewrite" and rule.target and rule.ask]
        return [*translated, *rewrites]

    def with_written(self, view_id: str, compiled: CompiledView, ranked: list[ViewItem], now: datetime, circles: Circles) -> tuple[list[ViewItem], bool]:
        """A page's items as the view shows them: with the words written for them in place of their own, and whether
        any are still being written. Only what the page shows is asked of the writer."""
        pairs = self.view_writings(view_id, compiled)
        if not pairs:
            return ranked, False
        language = self.view_language(view_id)
        page: list[ViewItem] = []
        waiting = False
        for view_item in ranked:
            item = view_item.item
            in_it_already = bool(language) and item.extra.get("lang") == language[1]
            writings = [writing for rule, writing in pairs if (not in_it_already if rule is None else applies(rule, item, now, circles))]
            waiting = self.writer.want([item], writings) or waiting
            as_shown, original = shown(item, writings)
            page.append(view_item.model_copy(update={"item": as_shown, "rewritten": original}) if original else view_item)
        return page, waiting

    def form_stale(self, view_id: str, kind: str, asked: OpenForm) -> bool:
        """No lens is kept for this view, kind and ask: none written yet, or one written for other words."""
        return self.lenses.pointer(form_lens_key(view_id, kind, asked.name)).layout_hash != asked.made_for

    def generate_lens(self, view_id: str, kind: str, last_error: str | None, form: str = "") -> tuple[str, str]:
        """A new lens and what to accept it under: for the view's Layout as it is now, the hash of that Layout; with
        form, for that open form, the fingerprint of the ask."""
        check_view_id(view_id)
        tokens = self.paths.lens_tokens.read_text() if self.paths.lens_tokens.exists() else ""
        if form:
            asked = self.asked_form(form)
            return generate_form_lens(self.gateway, asked.words, kind, self.paths.default_lens.read_text(), last_error, tokens), asked.made_for
        compiled = self.compiler.compiled(view_id)
        current = self.lenses.html(lens_key(view_id, kind))
        html = generate_lens(self.gateway, compiled.layout, kind, self.paths.default_lens.read_text(), last_error, current, tokens)
        return html, compiled.layout_hash

    def judge_lens(self, view_id: str, kind: str, screenshot: bytes, form: str = "") -> LensVerdict:
        if form:
            return judge_lens(self.gateway, form_layout(self.asked_form(form).words), kind, screenshot)
        compiled = self.compiler.compiled(check_view_id(view_id))
        return judge_lens(self.gateway, compiled.layout, kind, screenshot)

    def accept_lens(self, view_id: str, kind: str, html: str, layout_hash: str | None = None, form: str = "") -> int:
        """Makes a lens live, marked with the Layout it was made for: a Layout edited meanwhile still shows as stale.
        With form, the lens is kept as that open form of the view, marked with the ask."""
        if form:
            asked = self.asked_form(form)
            return self.lenses.save(form_lens_key(check_view_id(view_id), kind, asked.name), html, asked.made_for)
        compiled = self.compiler.compiled(check_view_id(view_id))
        key = lens_key(view_id, kind)
        if layout_hash and layout_hash != compiled.layout_hash and self.lenses.pointer(key).layout_hash == compiled.layout_hash:
            raise BadInput("A newer layout is already in use.")
        return self.lenses.save(key, html, layout_hash or compiled.layout_hash)

    def generate_extractor(self, url: str, skeleton: str, last_error: str | None) -> ExtractorSpec:
        return generate_spec(self.gateway, url, skeleton, last_error)

    def view_page(
        self, view_id: str, exclude_ids: list[str], limit: int = PAGE_SIZE, order: Order = "recency"
    ) -> ViewPage:
        compiled = self.compiler.compiled(view_id)
        self.retag_if_needed()
        page = self.view_snapshot(view_id, compiled, exclude_ids, limit, order)
        if not page.refreshing and page.revision != self.changes.revision:
            # A worker finished during ranking. Read once more without chasing a continuous stream of changes.
            page = self.view_snapshot(view_id, compiled, exclude_ids, limit, order)
            if page.revision != self.changes.revision:
                page.refreshing = True
                page.caught_up = False
        return page

    def view_snapshot(self, view_id: str, compiled: CompiledView, exclude_ids: list[str], limit: int, order: Order) -> ViewPage:
        revision = self.changes.revision
        now = self.clock()
        shop_ids = [shop_source_id(url) for url in self.shop_urls(compiled)]
        entries = self.store.items_with_seen([*compiled.source_ids(), *shop_ids], now - VIEW_WINDOW)
        # A view of nothing but stores lists products in each store's own order.
        if compiled.sources and all(source.source_id == "shop" for source in compiled.sources):
            order = "page"
        kept_names = [name for source in compiled.sources for name in source.collections]
        kept_entries = self.store.collection_items(kept_names)
        # What you keep, and what a store lists for what you shop for now, shows however long ago you saw it.
        kept = {item.item_id for item, _, _ in kept_entries} | {item.item_id for item, _ in entries if item.source_id in shop_ids}
        if kept_names:
            listed = {item.item_id for item, _ in entries}
            entries += [(item, seen_at) for item, seen_at, _ in kept_entries if item.item_id not in listed]
            # A view of nothing but collections lists them newest saved first.
            if all(source.source_id == "collection" for source in compiled.sources):
                order = "page"
        edition = self.editions.current(view_id, compiled.time, now) if compiled.time.editions else None
        if edition:
            entries = [(item, seen_at) for item, seen_at in entries if item.fetched_at <= edition.cutoff]
        items = [item for item, _ in entries]
        today, hidden = day_counts(items, compiled.rules, now, self.circles(), view_id)
        # What you keep in a collection stays until you take it out, seen or not.
        long_seen = seen_long_ago(entries, max(now - SEEN_KEEP, edition.at) if edition else now - SEEN_KEEP) - kept
        if needs_tags(compiled) and self.tagger.healthy:
            items = [item for item in items if item.tagged and is_judged(item, compiled.judgments)]
        circles = self.circles()
        if edition and compiled.time.edition_size:
            items = edition_items(compiled.time.edition_size, edition, entries, items, exclude_ids, compiled.rules, now, long_seen, circles)
        match = compiled.match
        related: dict[str, list[Related]] = {}
        mentions: dict[str, list[Mention]] = {}
        people = None
        if match.kind == "same_product":
            # A hidden listing is no product's card or "also at", and a product shown already keeps its card.
            visible = [item for item in items if not any(rule.do == "hide" and applies(rule, item, now, circles) for rule in compiled.rules)]
            items, related = collapse_products(visible, set(exclude_ids))
        elif match.kind == "same_person":
            people = person_groups(items, people_links(self.memory.topic_text("people.md")))
        elif match.kind == "mentions" and match.lead and match.target:
            items, related, mentions = self.mention_cards(compiled, items, now)
        elif match.kind == "enrich" and match.lead:
            items = [item for item in items if in_source(item.source_id, match.lead)]
        items = self.current_calendar(compiled, items, now)
        if match.kind == "time_window":
            events = [item for item in items if item.source_id == "app:calendar"]
            others = [item for item in items if item.source_id != "app:calendar" and (item.published_at or item.fetched_at) >= now - DAY_WINDOW]
            related = {event.item_id: found for event in events if (found := day_related(event, others))}
            items = events
        if items and all(item.source_id == "app:calendar" for item in items):
            items, order = sorted(items, key=lambda item: item.published_at or item.fetched_at), "page"
        seen = {item.item_id for item, seen_at in entries if seen_at}
        items, held = self.released(items, compiled.rules, now, circles)
        # Piled at a touch: by person as a same person recipe would, by topic as a group rule would, over whatever
        # the file says. Nothing is written to the file.
        piled = self.piles.get(view_id, "")
        if piled == "person":
            people = person_groups(items, people_links(self.memory.topic_text("people.md")))
        rules = [*compiled.rules, Rule(do="group_by", group_field="topic")] if piled == "topic" else compiled.rules
        ranked, has_more = rank(items, rules, now, set(exclude_ids) | long_seen, limit, order, circles, seen, self.ranker, compiled.explore, people, match.kind == "same_story")
        ranked = group_notes(ranked)
        if held:
            ranked = [entry.model_copy(update={"reasons": [*entry.reasons, held[entry.item.item_id][0]], "details": [*entry.details, *held[entry.item.item_id][1]]}) if entry.item.item_id in held else entry for entry in ranked]
        if match.kind == "enrich" and match.target:
            related = self.enrich_page(ranked, match.target)
        if related or mentions:
            ranked = [
                view_item.model_copy(update={"related": related.get(view_item.item.item_id, view_item.related), "mentions": mentions.get(view_item.item.item_id, [])})
                for view_item in ranked
            ]
        saved_in = self.store.collections_of([view_item.item.item_id for view_item in ranked])
        ranked = [view_item.model_copy(update={"collections": saved_in.get(view_item.item.item_id, [])}) for view_item in ranked]
        ranked = self.with_actions(self.with_price_notes(ranked))
        ranked, writing = self.with_written(view_id, compiled, ranked, now, circles)
        with self.lock:
            reading = view_id in self.refreshing
            refreshing = reading or self.tagger.busy or self.updater.busy or (compiled.match.kind == "mentions" and self.mention_finder.busy)
        source_ids = set(compiled.source_ids())
        current = {(source_id, location) for source_id, location, _ in self.feed_readers(compiled)} | {(source_id, source_id) for source_id in source_ids}
        problems = [f"{source_name(source_id)}: {status}" for source_id, status in self.status_by_source(current).items() if status != "ok"]
        if not self.tagger.healthy:
            problems.append(self.tagger.status)
        if not self.writer.healthy:
            problems.append(self.writer.status)
        travels = [judgment for judgment in compiled.judgments if judgment.answer == "travel_minutes"]
        problems += [NO_SUCH_PLACE.format(to=judgment.to) for judgment in travels if not self.travel.target(judgment.to)]
        if travels and self.travel.problem:
            problems.append(f"Travel times are not worked out: {self.travel.problem}. Building the helper again adds them: sh helper/build.sh.")
        if circles.empty and any(condition.field == "author_in" for rule in compiled.rules for condition in rule.conditions()):
            problems.append(NOBODY_KNOWN)
        problems += self.policy_warnings(compiled) + self.judgment_conflicts(compiled)
        if match.kind == "time_window" and not any(app.app == "calendar" for source in compiled.sources for app in source.apps):
            problems.append(DAY_BOARD_NEEDS)
        opened = self.compiler.open_form(view_id)
        return ViewPage(
            revision=revision,
            view_id=view_id,
            title=compiled.title,
            items=ranked,
            has_more=has_more,
            refreshing=refreshing,
            caught_up=not has_more and not refreshing,
            summary=compiled.summary,
            warnings=[*compiled.warnings, *problems, *self.settings_problems],
            version=compiled.file_hash,
            layout_hash=compiled.layout_hash,
            lens_stale=self.lenses.is_stale(lens_key(view_id, "feed"), compiled.layout, compiled.layout_hash),
            # A form that is to be ready at a time is made by the schedule, not whenever the view is open.
            form=compiled.form.words if compiled.form and not compiled.form.ready else "",
            open_form=opened.words if opened else "",
            open_form_hash=opened.made_for if opened else "",
            open_form_stale=bool(opened) and self.form_stale(view_id, "feed", opened),
            writing=writing,
            language=(self.view_language(view_id) or ("", ""))[0],
            today=today,
            hidden=hidden,
            piled=piled,
            keep_rate=kept_share(items, compiled.rules, now, circles),
            reading=reading,
            edition=edition.at if edition else None,
            next_edition=edition.next_at if edition else None,
        )

    def schedules(self) -> list[ViewSchedule]:
        """Views with a Time section; read_for is set while an edition's read is due. Never asks the model."""
        now = self.clock()
        lead = LOCAL_LEAD if self.model_settings().fast.local else LEAD
        found = []
        made = read_json(self.paths.forms_made, {})
        for compiled in self.compiler.all_compiled(use_model=False):
            time = compiled.time
            ahead = compiled.form if compiled.form and compiled.form.ready else None
            if not (time.editions or time.visit_minutes or ahead):
                continue
            edition = self.editions.current(compiled.view_id, time, now) if time.editions else None
            found.append(
                ViewSchedule(
                    view_id=compiled.view_id,
                    title=compiled.title,
                    edition=edition.at if edition else None,
                    next_edition=edition.next_at if edition else None,
                    read_for=self.editions.due(compiled.view_id, time, now, lead) if time.editions else None,
                    visit_minutes=time.visit_minutes,
                    form=ahead.words if ahead else "",
                    form_due=form_due(ahead.ready, now, made.get(compiled.view_id)) if ahead and ahead.ready else None,
                )
            )
        return found

    def form_made(self, view_id: str, ready: datetime) -> None:
        """The form a view makes ahead was made for this ready time, or could not be: it is not tried again for it."""
        made = read_json(self.paths.forms_made, {})
        write_atomic(self.paths.forms_made, json.dumps({**(made if isinstance(made, dict) else {}), check_view_id(view_id): ready.isoformat()}))

    def open_early(self, view_id: str) -> None:
        """Show what arrived since the edition on show came out, now; it counts in the mirror as an early opening."""
        compiled = self.compiler.compiled(check_view_id(view_id))
        now = self.clock()
        edition = self.editions.current(view_id, compiled.time, now) if compiled.time.editions else None
        if edition is None:
            raise BadInput(f"{view_id} does not come out in editions")
        self.editions.open_early(view_id, edition.at, now)
        self.store.add_moment(view_id, "early", now)

    def add_moment(self, view_id: str, kind: MomentKind) -> None:
        self.store.add_moment(check_view_id(view_id), kind, self.clock())

    def mirror(self, days: int = 7) -> Mirror:
        now = self.clock()
        days = min(max(days, 1), MAX_DAYS)
        since = now - timedelta(days=days)
        views = self.compiler.all_compiled(use_model=False)
        return build_mirror(days, now, self.store.fetched_since(since), self.store.opened_since(since), views, self.watch_judgments(), self.circles(), self.store.moment_counts(since))

    def weekly_mirror(self) -> Mirror | None:
        """The last week's mirror, once a week. The first launch starts the week; a week with nothing to show stays quiet."""
        state = read_json(self.paths.mirror_state, None)
        shown = state.get("shown_at") if isinstance(state, dict) else None
        now = self.clock()
        try:
            started = datetime.fromisoformat(shown) if isinstance(shown, str) else None
        except ValueError:
            started = None
        if started is not None and now - started < MIRROR_EVERY:
            return None
        write_atomic(self.paths.mirror_state, json.dumps({"shown_at": now.isoformat()}))
        mirror = self.mirror(7)
        return mirror if state is not None and (mirror.sources or mirror.views) else None

    def schedule_done(self, view_id: str, edition: datetime) -> None:
        """The read for this edition finished; one that finished after the edition came out moves it to now."""
        self.editions.done(check_view_id(view_id), edition, self.clock())

    def record_events(self, events: list[Event]) -> None:
        """Store events, teach the ranker from them and give every item you open a line in today's journal."""
        now = self.clock()
        self.store.add_events(events, now)
        taught = self.store.get_items([event.item_id for event in events if event.item_id])
        self.ranker.learn((features(taught[event.item_id], now), event.event_kind) for event in events if event.item_id in taught)
        opened = self.store.get_items([event.item_id for event in events if event.event_kind == "open" and event.item_id])
        for item in opened.values():
            self.memory.append_journal(now, f"opened: {item.title or (item.text or '')[:80]} ({item.url})")

    def propose_edit(self, view_id: str, request: str, item_id: str | None, scope: EditScope = "any") -> Proposal:
        """Chat: the editor sees the last two weeks of the journal and older lines that share words with the request."""
        item = self.store.get_item(item_id) if item_id else None
        if item is not None:
            # A reaction to a card (less like this) is one line about that kind of item, never a free edit.
            return self.editor.propose_less(check_view_id(view_id), item)
        if scope == "layout" and not view_id.startswith(SITE_PREFIX):
            return self.propose_layout(check_view_id(view_id), request)
        older = matching_lines(self.paths.journal, request)
        return self.editor.propose(check_view_id(view_id), request, item, self.memory.journal_lines(self.clock()), scope, older)

    def propose_layout(self, view_id: str, request: str) -> Proposal:
        """An explicit layout description needs no journal, item text or personal preferences."""
        old = self.compiler.view_text(view_id)
        description = " ".join(request.splitlines()).strip()
        if not old or not description or description.startswith("## ") or "<!--" in description:
            raise BadInput("Describe the layout for an existing view in plain text.")
        stock: Literal["grid", "list"] | None = None
        if description.lower() in ("list", "grid", "default"):
            stock = "grid" if description.lower() == "grid" else "list"
            description = stock.title()
            reply = f"Use the {stock} layout for this view. Your sources and rules stay the same."
        else:
            reply = "Build this layout for this view? Your model will receive the design request and layout code."
        updated = replace_section(old, "Layout", description)
        return self.editor.propose_text(f"views/{view_id}.md", updated, reply, view_id, old, stock_layout=stock)

    def import_view(self, name: str, text: str | None, url: str | None) -> Proposal:
        """A view someone shared, from a dropped file or a link: cleaned to a view's own sections and proposed as a new
        view file you confirm. The proposal says which sources it would read in your session."""
        if url:
            text = self.fetch_shared(url)
        cleaned = clean_import(text or "")
        if cleaned is None:
            raise BadInput("That is not an openMoi view: it has no Sources or Rules section.")
        title, view_text = cleaned
        base = view_name(name or title)
        view_id = next(candidate for candidate in (base, *(f"{base}_{number}" for number in range(2, 100))) if not (self.paths.views / f"{candidate}.md").exists())
        reads = session_reads(view_text)
        reply = f"{title} as a new view, {view_id}. Its look is made fresh from its Layout."
        if reads:
            reply += f" It reads these in your own sessions: {'; '.join(reads)}."
        return self.editor.propose_file(view_id, view_text, reply)

    def library_entries(self) -> list[LibraryEntry]:
        """The files of the library: those openMoi ships, then those of the library named in settings. A library that
        cannot be reached adds nothing."""
        entries = {entry.name: entry for entry in read_index(read_text(self.paths.library / "index.json"))}
        address = self.gateway.settings.library_url
        if address:
            try:
                for entry in read_index(self.fetch_shared(address)):
                    entries.setdefault(entry.name, entry)
            except (BadInput, httpx.HTTPError):
                pass
        return list(entries.values())

    def library_entry(self, name: str) -> LibraryEntry:
        found = next((entry for entry in self.library_entries() if entry.name == name), None)
        if found is None:
            raise BadInput(f"The library has no file named {name}. /library lists them.")
        return found

    def library_text(self, entry: LibraryEntry) -> str:
        """A library file as a view's text: untrusted, so only a view's own sections are kept."""
        raw = read_text(self.paths.library / entry.file) if entry.file else self.fetch_shared(entry.url)
        cleaned = clean_import(raw)
        if cleaned is None:
            raise BadInput(f"{entry.title} is not an openMoi view: it has no Sources or Rules section.")
        return cleaned[1]

    def followed(self) -> dict[str, Followed]:
        """The library files you took whose view is still there, by the file's name."""
        kept = read_json(self.paths.library_state, {})
        found: dict[str, Followed] = {}
        for name, entry in (kept.items() if isinstance(kept, dict) else []):
            try:
                taken = Followed.model_validate(entry)
            except ValidationError:
                continue
            if (self.paths.views / f"{taken.view_id}.md").exists():
                found[name] = taken
        return found

    def library(self) -> list[LibraryRow]:
        """Every file of the library, and for the ones you took which rules they gained and lost since."""
        followed = self.followed()
        rows = []
        for entry in self.library_entries():
            taken = followed.get(entry.name)
            added: list[str] = []
            removed: list[str] = []
            if taken:
                try:
                    added, removed = rule_changes(taken.text, self.library_text(entry))
                except (BadInput, httpx.HTTPError):
                    added, removed = [], []
            rows.append(LibraryRow(name=entry.name, title=entry.title, by=entry.by, about=entry.about, view_id=taken.view_id if taken else "", added=added, removed=removed))
        return rows

    def library_rules(self, name: str) -> LibraryRules:
        entry = self.library_entry(name)
        return LibraryRules(name=entry.name, title=entry.title, rules=rule_lines(self.library_text(entry)))

    def library_take(self, name: str) -> Proposal:
        """A library file as a new view of yours, to confirm. Once you do, openMoi remembers its text to tell you
        later what its writer changed."""
        entry = self.library_entry(name)
        text = self.library_text(entry)
        proposal = self.import_view(entry.name, text, None)
        self.library_pending[proposal.proposal_id] = Followed(name=entry.name, view_id=proposal.view_id, text=text, taken_at=self.clock())
        return proposal

    def library_rule(self, view_id: str, name: str, number: int) -> Proposal:
        """One rule out of a library file, to add to a view of yours once you confirm."""
        entry = self.library_entry(name)
        rules = rule_lines(self.library_text(entry))
        if not 1 <= number <= len(rules):
            raise BadInput(f"{entry.title} has {len(rules)} {'rule' if len(rules) == 1 else 'rules'}; /library rules {name} numbers them.")
        old = self.compiler.view_text(view_id)
        if not old:
            raise BadInput(f"There is no view file for {view_id}.")
        title = parse_sections(old)[0] or view_id
        new = with_rules(old, [rules[number - 1]])
        if new == old:
            raise BadInput(f"{title} has that rule already.")
        return self.editor.propose_text(f"views/{view_id}.md", new, f'"{rules[number - 1]}" from {entry.title} to the rules of {title}.', view_id, old)

    def library_update(self, name: str) -> Proposal:
        """What a library file's writer changed since you took it, as a change to your view to confirm: rules they
        added are added, rules they took out go if you still have them as written. Your own rules stay."""
        entry = self.library_entry(name)
        taken = self.followed().get(name)
        if taken is None:
            raise BadInput(f"You have not taken {entry.title}. /library take {name} makes it a view of yours.")
        now_text = self.library_text(entry)
        added, removed = rule_changes(taken.text, now_text)
        if not added and not removed:
            raise BadInput(f"{entry.title} has not changed since you took it.")
        old = self.compiler.view_text(taken.view_id)
        title = parse_sections(old)[0] or taken.view_id
        new = with_rules(old, added, removed)
        seen = Followed(name=name, view_id=taken.view_id, text=now_text, taken_at=self.clock())
        if new == old:
            self.keep_followed(seen)
            raise BadInput(f"{title} has those changes already.")
        proposal = self.editor.propose_text(f"views/{taken.view_id}.md", new, f"what changed in {entry.title} to {title}: {changes_words(added, removed)}.", taken.view_id, old)
        self.library_pending[proposal.proposal_id] = seen
        return proposal

    def keep_followed(self, taken: Followed) -> None:
        kept = read_json(self.paths.library_state, {})
        write_atomic(self.paths.library_state, json.dumps({**(kept if isinstance(kept, dict) else {}), taken.name: taken.model_dump(mode="json")}))

    def library_at(self, url: str | None) -> list[LibraryRow]:
        """Names a second library by the https address of its index, or none; the library as it is then."""
        if url and is_private_host(urlparse(url).hostname or ""):
            raise BadInput("A library must be at a public https address.")
        settings = self.gateway.settings.model_copy(update={"library_url": url or None})
        try:
            settings = Settings.model_validate(settings.model_dump())
        except ValidationError as error:
            raise BadInput("A library's address must start with https://.") from error
        if url and not read_index(self.fetch_shared(url)):
            raise BadInput("That address holds no library index: a JSON file with entries, each with a name, a title and a url.")
        save_settings(self.paths, settings)
        self.gateway.settings = settings
        return self.library()

    def fetch_shared(self, url: str) -> str:
        """A shared view from a public https link: no redirects, nothing on this machine or your network, at most 20k."""
        if not url.startswith("https://"):
            raise BadInput("A shared view link must start with https://.")
        if is_private_host(urlparse(url).hostname or ""):
            raise BadInput("A shared view link must point to a public site.")
        try:
            with self.http.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    raise BadInput("That link redirects; use the address it leads to.")
                response.raise_for_status()
                if not response.headers.get("content-type", "text/plain").startswith(("text/", "application/octet-stream")):
                    raise BadInput("That link is not a text file.")
                text = ""
                for chunk in response.iter_text():
                    text += chunk
                    if len(text) >= MAX_IMPORT:
                        break
        except httpx.HTTPError as error:
            raise BadInput(f"Could not fetch {url}: {error}") from error
        return text[:MAX_IMPORT]

    def import_history(self, name: str, text: str) -> tuple[str, int]:
        """A data export you dropped (Facebook posts or events, Amazon orders): its records stored under its history
        source. Returns the source id and how many items it holds now."""
        found = read_export(name, text)
        if found is None:
            raise BadInput("That file is not a data export openMoi knows: Facebook's your_posts or your_events JSON, or Amazon's order history CSV.")
        kind, records = found
        items = self.store_records(SOURCE_IDS[kind], records)
        return SOURCE_IDS[kind], len({item.item_id for item in items})

    def subscriptions(self) -> list[str]:
        """The channels "YouTube: subscriptions" means: your Google account's (refreshed daily), else a Takeout file's."""
        cached = read_json(self.paths.google_subscriptions, {})
        channels = cached.get("channels") if isinstance(cached, dict) else None
        if self.google.connected and isinstance(channels, list):
            return [str(channel) for channel in channels]
        return read_takeout(self.paths.takeout)

    def roll_up_journal(self) -> list[str]:
        """Months that ended before the journal's two recent weeks become one summary each; one refresh at a time does it."""
        if not self.journal_lock.acquire(blocking=False):
            return []
        try:
            return roll_up(self.paths.journal, self.clock() - timedelta(days=JOURNAL_DAYS))
        finally:
            self.journal_lock.release()

    def refresh_subscriptions(self) -> None:
        """With Google connected, your subscriptions are read again once a day; a failure keeps the last list."""
        if not self.google.connected:
            return
        cached = read_json(self.paths.google_subscriptions, {})
        try:
            last = datetime.fromisoformat(cached.get("at", "")) if isinstance(cached, dict) else None
        except ValueError:
            last = None
        if last and self.clock() - last < SUBSCRIPTIONS_EVERY:
            return
        try:
            channels = self.google.youtube_subscriptions()
        except GoogleError as error:
            self.source_status[("youtube", "subscriptions")] = str(error)
            return
        self.source_status[("youtube", "subscriptions")] = "ok"
        write_atomic(self.paths.google_subscriptions, json.dumps({"at": self.clock().isoformat(), "channels": channels}))

    def google_connect(self) -> str:
        try:
            return self.google.start()
        except GoogleError as error:
            raise BadInput(str(error)) from error

    def google_status(self) -> dict[str, Any]:
        return {"connected": self.google.connected, "status": self.google.status, "client": bool(self.google.client_id)}

    def update_packs(self) -> str:
        """Fetch the pack channel's newest pack and install it if it is signed with openMoi's key and newer."""
        url = self.gateway.settings.pack_url or pack_channel(self.paths)
        if not url:
            return "no pack channel"
        key = public_key(self.paths.pack_key)
        if key is None:
            return "packs are off: openMoi ships without a pack key"
        try:
            data = self.http.get(url).raise_for_status().content
            signature = self.http.get(f"{url}.sig").raise_for_status().content
            pack = verified_pack(data, signature, key)
        except (httpx.HTTPError, PackError) as error:
            return f"pack refused: {error}"
        current = installed_pack(self.paths.packs)
        if current and current.pack_version >= pack.pack_version:
            return f"pack v{current.pack_version} is current"
        install(pack, self.paths.packs)
        self.policies = merged_policy(load_policy(self.paths.site_policy), pack)
        return f"installed pack v{pack.pack_version}"

    def export_everything(self) -> str:
        """Everything you have in openMoi as one zip in exports/, secrets left out."""
        return str(export_everything(self.paths, self.store.copy_to, self.clock()))

    def delete_everything(self, confirm: str) -> str:
        """Marks everything for deleting and ends this brain; the shell starts a new one, which deletes it all but
        exports/ and the packs before anything runs, then begins again from the templates. Only with the exact words,
        typed by you."""
        if confirm != CONFIRM:
            raise BadInput(f'Say exactly "{CONFIRM}" to delete everything.')
        try:
            mark_wipe(self.paths)
        except WipeRefused as error:
            raise BadInput(str(error)) from error
        threading.Timer(0.3, end_process).start()
        return "deleting"

    def share_view(self, view_id: str) -> str:
        """A copy of a view to send to someone, in ~/openMoi/shared, without people, following lists or watched pages."""
        text = self.compiler.view_text(check_view_id(view_id))
        if not text:
            raise BadInput(f"There is no views/{view_id}.md to share.")
        target = self.paths.home / "shared" / f"{view_id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        write_atomic(target, share_text(text, people_names(self.memory.topic_text("people.md"))))
        return str(target)

    def collection_view(self, name: str) -> ViewInfo:
        """A view that reads one collection, as a new tab: what you asked for by making a tab for it."""
        name = collection_name(name)
        if not is_collection_name(name):
            raise BadInput("A collection needs a name of letters and digits, such as read later.")
        path = self.paths.views / f"{name}.md"
        if path.exists():
            raise BadInput(f"views/{name}.md already exists")
        title = collection_title(name)
        write_atomic(path, f"# {title}\n\n## Sources\n* Collection: {title.lower()}\n\n## Rules\n\n## Layout\n")
        return ViewInfo(view_id=name, title=title)

    def create_view(self, view_id: str, title: str | None) -> ViewInfo:
        """A new empty view file, which becomes a new tab."""
        if check_view_id(view_id).startswith(SITE_PREFIX):
            raise BadInput("site_ views are made by Mine; pick another name")
        path = self.paths.views / f"{view_id}.md"
        if path.exists():
            raise BadInput(f"views/{view_id}.md already exists")
        # Watch, Read and Shop start from a template of their intent.
        intent = self.paths.templates / "intents" / f"{view_id}.md"
        path.write_text(intent.read_text() if intent.exists() else NEW_VIEW.format(title=title or view_id))
        return ViewInfo(view_id=view_id, title=title or view_id)

    def model_settings(self) -> ModelInfo:
        return model_info(self.gateway.settings)

    def update_model(self, change: ModelChange) -> ModelInfo:
        """Change a slot or the privacy switch; it is saved to .moi/config.json and used from the next call on."""
        settings = apply_model_change(self.gateway.settings, change)
        save_settings(self.paths, settings)
        self.gateway.settings = settings
        self.settings_problems = []
        self.tagger.retry_now()
        self.writer.retry_now()
        return model_info(settings)

    def storage(self) -> StorageReport:
        """What openMoi takes on this Mac, your pace and what each stop of the Keep setting would hold and delete."""
        now = self.clock()
        items, held, recent, oldest = self.store.kept(now - PACE_WINDOW)
        read_bytes, made_bytes = self.store.used_bytes(), folder_bytes(self.paths.renditions)
        items_a_day, item_bytes = pace(read_bytes, items, recent, oldest, now)
        choices = [
            KeepChoice(
                days=days,
                settles_at=settles_at(days, read_bytes, held, items_a_day, item_bytes),
                removes=self.store.expirable(now, timedelta(days=days)) if days else 0,
            )
            for days in KEEP_CHOICES
        ]
        return StorageReport(
            keep_days=self.gateway.settings.keep_days,
            read_bytes=read_bytes,
            made_bytes=made_bytes,
            other_bytes=max(0, folder_bytes(self.paths.home) - read_bytes - made_bytes),
            items=items,
            held=held,
            oldest=oldest,
            bytes_a_day=round(items_a_day * item_bytes),
            choices=choices,
        )

    def keep(self, keep_days: KeepDays | None) -> Kept:
        """Keep what was read forever (none) or for a number of days. Days take effect now: what is already older is
        deleted and its space given back; forever deletes nothing and brings nothing back."""
        settings = self.gateway.settings.model_copy(update={"keep_days": keep_days})
        save_settings(self.paths, settings)
        self.gateway.settings = settings
        removed = self.store.expire(self.clock(), timedelta(days=keep_days)) if keep_days else 0
        if removed:
            self.store.compact()
        return Kept(removed=removed, report=self.storage())

    def owner_lock(self) -> OwnerLock | None:
        """The lock, if openMoi is held to a view that is still there."""
        kept = read_json(self.paths.owner_lock, None)
        try:
            lock = OwnerLock.model_validate(kept) if kept else None
        except ValidationError:
            return None
        return lock if lock and (self.paths.views / f"{lock.view_id}.md").exists() else None

    def lock_to(self, view_id: str) -> OwnerLock:
        """Holds openMoi to one view. Who may open the lock is asked of the Mac by the shell, before and after."""
        if not self.compiler.view_text(view_id):
            raise BadInput(f"There is no view file for {view_id}.")
        lock = OwnerLock(view_id=view_id, since=self.clock())
        write_atomic(self.paths.owner_lock, lock.model_dump_json(), private=True)
        return lock

    def lock_used(self, day: str, minutes: int) -> OwnerLock | None:
        """Keeps how much of the day's time in the locked view is used, so quitting and opening again gives no more."""
        lock = self.owner_lock()
        if lock is None:
            return None
        used = lock.model_copy(update={"day": day, "used_minutes": min(max(minutes, 0), 24 * 60)})
        write_atomic(self.paths.owner_lock, used.model_dump_json(), private=True)
        return used

    def lock_open(self) -> None:
        self.paths.owner_lock.unlink(missing_ok=True)

    def refuse_if_locked(self, file: str) -> None:
        """A locked view's file is changed by nobody: not by a rule you confirm, not by the editor."""
        lock = self.owner_lock()
        if lock and file == f"views/{lock.view_id}.md":
            title = parse_sections(self.compiler.view_text(lock.view_id))[0] or lock.view_id
            raise BadInput(f"{title} is locked: that needs this Mac's owner. /unlock asks for Touch ID or the Mac's password.")

    def view_file(self, view_id: str) -> ViewFile:
        """The file of a view as it is now, for showing and editing it in the app. Its warnings come from reading the
        file alone: no model is asked, so this never waits."""
        text = self.compiler.view_text(view_id)
        if not text:
            raise BadInput(f"There is no view file for {view_id}.")
        title, _ = parse_sections(text)
        # A view not compiled yet says its rules are still to come: that is no fault of the file.
        warnings = [warning for warning in self.compiler.compiled(view_id, use_model=False).warnings if not warning.endswith(STILL_COMPILING)]
        return ViewFile(view_id=view_id, title=title or view_id, path=str(self.paths.views / f"{view_id}.md"), text=text, warnings=warnings)

    def save_view_file(self, view_id: str, text: str) -> ViewFile:
        """Writes a view's file as typed in the app: the same as saving it from any editor."""
        if not text.strip():
            raise BadInput("An empty file would leave the view with nothing to show. Keep at least its title line.")
        if len(text) > MAX_VIEW_FILE_CHARS:
            raise BadInput("That is too long for a view's file.")
        if not self.compiler.view_text(view_id):
            raise BadInput(f"There is no view file for {view_id}.")
        self.refuse_if_locked(f"views/{view_id}.md")
        write_atomic(self.paths.views / f"{view_id}.md", f"{text.rstrip()}\n")
        return self.view_file(view_id)

    def overview(self, view_id: str) -> Overview:
        _, sections = parse_sections(self.compiler.view_text(view_id))
        return Overview(
            home=str(self.paths.home),
            view_id=view_id,
            view_file=f"views/{view_id}.md",
            sections={name: section_text(sections, name) for name in VIEW_SECTIONS},
            memory={name: self.memory.topic_text(name) for name in TOPIC_FILES},
            model=self.model_settings(),
            relay=self.relay_status(),
            storage=self.storage(),
        )

    def apply_edit(self, proposal_id: str) -> Proposal:
        """Acknowledge the file write before model work. Rollback needs only the layout hash."""
        for change in self.editor.changes_of(proposal_id):
            self.refuse_if_locked(change.file)
        proposal = self.editor.apply(proposal_id)
        # A library file you said yes to is remembered as it was, to tell later what its writer changed.
        if taken := self.library_pending.pop(proposal_id, None):
            self.keep_followed(taken)
        if exemplar := self.editor.take_exemplar(proposal_id):
            # The card you pressed is of that kind by your own word, at once, before the model has judged the rest.
            self.store.update_extra(exemplar[0], {f"{JUDGED_PREFIX}{less_name(exemplar[1])}": "yes"})
        if proposal.stock_layout:
            compiled = self.compiler.compiled(proposal.view_id, use_model=False)
            self.lenses.save_default(proposal.view_id, proposal.stock_layout, compiled.layout_hash)
        elif proposal.lens_action == "rollback":
            compiled = self.compiler.compiled(proposal.view_id, use_model=False)
            for kind in LENS_KINDS:
                key = lens_key(proposal.view_id, kind)
                if self.lenses.pointer(key).version:
                    self.lenses.rollback(key, compiled.layout_hash)
        return proposal

    def compile_edit(self, view_id: str) -> None:
        self.compiler.compiled(view_id)
        self.retag_if_needed()

    def lens_html(self, view_id: str, kind: str, form: str | None = None) -> str:
        """The lens a view is drawn by. With form, the open form asked for (/as); without, the one its own Form
        section names. Cards, or a form whose lens is not written yet, is the view's usual lens."""
        check_view_id(view_id)
        asked = open_form(form) if form is not None else self.compiler.open_form(view_id)
        if asked is not None and not self.form_stale(view_id, kind, asked):
            return self.lenses.html(form_lens_key(view_id, kind, asked.name))
        return self.lenses.html(lens_key(view_id, kind))

    def status_by_source(self, current: set[tuple[str, str]] | None = None) -> dict[str, str]:
        """One status per source id; when several feeds share it, a problem with any of them wins over ok.
        With current, only feeds a view still lists count, so a feed you fixed or removed stops warning."""
        merged: dict[str, str] = {}
        for key, status in list(self.source_status.items()):
            if current is not None and key not in current:
                continue
            if status != "ok" or key[0] not in merged:
                merged[key[0]] = status
        return merged

    def debug(self) -> dict[str, Any]:
        with self.lock:
            refreshing = sorted(self.refreshing)
        return {
            "store": self.store.stats(),
            "sources": self.status_by_source(),
            "tagging": self.tagger.status,
            "relay": self.relay_status(),
            "ranker": {"events": self.ranker.state.events, "trained": self.ranker.trained},
            "refreshing": refreshing,
            "llm_calls": self.gateway.recent_calls(),
        }
