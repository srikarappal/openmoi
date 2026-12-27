"""One local draft for the desktop setup window. Publish only the preview the user approved."""

import os
import re
import threading
import uuid
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field, SecretStr

from moi_brain.brain import VIEW_WINDOW, Brain, needs_tags
from moi_brain.compile import URL, BadInput, CompiledView, ViewInfo
from moi_brain.config import ModelChange, ModelInfo, changed_slot
from moi_brain.feeds import FeedError
from moi_brain.fields import DetailOption, FilterOption, detail_options, filter_options
from moi_brain.files import read_text, write_atomic
from moi_brain.items import Item, ViewItem, normalize, page_source_id, rss_source_id
from moi_brain.policy import policy_for
from moi_brain.rank import rank
from moi_brain.tag import watch_list


class Connection(BaseModel):
    provider: Literal["current", "ollama", "openai", "openrouter"]
    model: str = Field(default="", max_length=200)
    key: SecretStr = SecretStr("")


def connect(brain: Brain, body: Connection) -> ModelInfo:
    """Probe with synthetic input only. Never include a provider response or a credential in an error."""
    settings = brain.gateway.settings
    slot = settings.fast
    change = None
    key = ""
    if body.provider != "current":
        if not body.model.strip():
            raise BadInput("Enter a model name.")
        change = ModelChange(provider=body.provider, model=body.model.strip(), privacy_mode="local" if body.provider == "ollama" else "hybrid")
        slot = changed_slot("fast", slot, change)
        key = body.key.get_secret_value().strip()
    elif settings.local_only and not slot.is_local:
        raise BadInput("Choose a local model or change your privacy settings first.")
    headers = {"x-moi-task": "connection_test"}
    if slot.api_key_env:
        credential = key or os.environ.get(slot.api_key_env)
        if not credential:
            raise BadInput("Enter your provider key.")
        headers["authorization"] = f"Bearer {credential}"
    sample = {"model": slot.model, "messages": [{"role": "user", "content": "Reply with the word ready."}]}
    try:
        reply = brain.http.post(f"{slot.base_url.rstrip('/')}/chat/completions", headers=headers, json=sample, timeout=30, follow_redirects=False)
        reply.raise_for_status()
        if not reply.json()["choices"][0]["message"]["content"]:
            raise BadInput("The model returned an empty response.")
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        hint = "Check that the local server is running and the model is installed." if slot.is_local else "Check your provider key, model name and credits."
        raise BadInput(f"Could not reach the model. {hint}") from error
    if not change:
        return brain.model_settings()
    if key and slot.api_key_env:
        os.environ[slot.api_key_env] = key
    return brain.update_model(change)


class Source(BaseModel):
    kind: Literal["page", "rss"]
    url: str = Field(max_length=2000)
    records: list[dict[str, Any]] = Field(default_factory=list, max_length=100)


class Preview(BaseModel):
    token: str
    items: list[ViewItem]
    hidden: list[Item]
    summary: str
    mode: str
    # What the setup window can offer for these items: filters that need no model and details a layout can show.
    filters: list[FilterOption]
    details: list[DetailOption]


class Filter(BaseModel):
    token: str
    rule: str = Field(max_length=500)


class SaveView(BaseModel):
    token: str
    title: str = Field(min_length=1, max_length=80)
    layout: Literal["list", "grid"]
    # Declared fields to show on each card, by name.
    details: list[str] = Field(default_factory=list, max_length=8)


def single_line(text: str) -> str:
    if len(text.splitlines()) > 1 or "<!--" in text or "\x00" in text:
        raise BadInput("Use one line of plain text.")
    return text.strip()


def reading_mode(brain: Brain, url: str) -> str:
    try:
        address = urlparse(url)
    except ValueError as error:
        raise BadInput("Choose a valid web address.") from error
    if not URL.fullmatch(url) or not address.hostname or address.username is not None or address.fragment:
        raise BadInput("Choose a web address without credentials.")
    policy = policy_for(brain.policies, url)
    if policy.status != "active":
        raise BadInput("Reading this site is currently disabled.")
    return policy.mode


@dataclass
class Draft:
    source: Source
    items: list[Item]
    rule: str = ""
    token: str = ""
    compiled: CompiledView | None = None

    def markdown(self, title: str, layout: str, rule: str) -> str:
        label = "RSS" if self.source.kind == "rss" else "Page"
        bullet = f"* {rule}" if rule else ""
        return f"# {title}\n\n## Sources\n* {label}: {self.source.url}\n\n## Rules\n{bullet}\n\n## Layout\n{layout}\n"


class Onboarding:
    def __init__(self, brain: Brain):
        self.brain = brain
        self.marker = brain.paths.state / "welcome"
        self.draft: Draft | None = None
        self.lock = threading.Lock()

    def read(self, source: Source) -> Preview:
        reading_mode(self.brain, source.url)
        source_id = page_source_id(source.url)
        if source.kind == "rss":
            source_id = rss_source_id(source.url)
            try:
                source.records = self.brain.fetcher.fetch_rss(source.url)[:100]
            except (FeedError, httpx.HTTPError) as error:
                raise BadInput("Could not read that feed. Check the RSS address.") from error
        now = self.brain.clock()
        records = [normalize(source_id, raw, now, source.url) for raw in source.records]
        items = {item.url: item for item in records if item and (item.published_at or now) >= now - VIEW_WINDOW}
        if not items:
            raise BadInput("No recent items found. Try another page or a feed with items from the last week.")
        with self.lock:
            self.draft = Draft(source, list(items.values()))
            return self.preview(self.draft, "")

    def current(self, token: str) -> Draft:
        if not token or not self.draft or token != self.draft.token:
            raise BadInput("This preview has expired. Read the source again.")
        return self.draft

    def filter(self, body: Filter) -> Preview:
        with self.lock:
            return self.preview(self.current(body.token), single_line(body.rule))

    def preview(self, draft: Draft, rule: str) -> Preview:
        brain = self.brain
        text = draft.markdown("Preview", "", rule)
        compiled, ok = brain.compiler.compile("preview", text, brain.compiler.input_hash(text), None)
        if draft.items[0].source_id not in compiled.source_ids():
            raise BadInput("This address cannot be used as a source. Try a simpler link.")
        if not ok or (rule and not compiled.rules):
            raise BadInput("Could not apply that rule. Check model access or try a simpler filter.")
        items = draft.items
        if needs_tags(compiled):
            if not brain.gateway.settings.fast.is_local and not brain.gateway.content_allowed("tag"):
                raise BadInput("This rule needs item text. Try a word filter or use a local model.")
            items = brain.tagger.tag(items, watch_list([compiled]), compiled.judgments)
            if any(not item.tagged for item in items):
                raise BadInput("The model could not evaluate these items. Try a simpler filter.")
        ranked, _ = rank(items, compiled.rules, brain.clock(), limit=len(items), circles=brain.circles(), learned=brain.ranker)
        shown = {entry.item.item_id for entry in ranked}
        draft.rule = rule
        draft.compiled = compiled
        draft.token = uuid.uuid4().hex
        extras = [item.extra for item in items]
        return Preview(token=draft.token, items=ranked, hidden=[item for item in items if item.item_id not in shown],
                       summary=compiled.summary, mode=reading_mode(brain, draft.source.url),
                       filters=filter_options(extras), details=detail_options(extras))

    def save(self, body: SaveView) -> ViewInfo:
        with self.lock:
            draft = self.current(body.token)
            title = single_line(body.title)
            if not title or not draft.compiled:
                raise BadInput("Give your view a name.")
            paths = self.brain.paths
            reading_mode(self.brain, draft.source.url)
            starter = paths.views / "feed.md"
            fresh = self.marker.exists() and read_text(starter) == read_text(paths.templates / "views" / "feed.md")
            slug = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "view"
            view_id = "feed" if fresh else f"my_{slug}"
            suffix = 2
            while not fresh and (paths.views / f"{view_id}.md").exists():
                view_id = f"my_{slug}_{suffix}"
                suffix += 1
            offered = {option.name: option for option in detail_options([item.extra for item in draft.items])}
            if any(name not in offered for name in body.details):
                raise BadInput("Choose details this source has.")
            chosen = [offered[name] for name in dict.fromkeys(body.details)]
            layout = "Grid" if body.layout == "grid" else "List"
            if chosen:
                layout += f" with {' and '.join(option.label for option in chosen)} on each card"
            text = draft.markdown(title, layout, draft.rule)
            compiled = draft.compiled.model_copy(update={"view_id": view_id, "title": title, "layout": layout, "file_hash": self.brain.compiler.input_hash(text)})
            self.brain.store_records(draft.items[0].source_id, draft.source.records, draft.source.url)
            self.brain.lenses.save_default(view_id, body.layout, compiled.layout_hash, tuple(option.shown for option in chosen))
            write_atomic(paths.compiled / f"{view_id}.json", compiled.model_dump_json(indent=2))
            write_atomic(paths.views / f"{view_id}.md", text)
            self.marker.unlink(missing_ok=True)
            self.draft = None
            return ViewInfo(view_id=view_id, title=title)
