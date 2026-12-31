"""Compile a view's .md file into the JSON the brain runs on every open.

Sources and layout are read deterministically. Rules in plain words are turned into
flat JSON by the fast model, cached by the hash of every file they depend on.
"""

import hashlib
import json
import re
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, field_validator

from moi_brain.collections import COLLECTION_PREFIX, collection_name, is_collection_name
from moi_brain.config import Paths
from moi_brain.feeds import CHANNEL_ID, read_takeout
from moi_brain.fields import FIELDS, WORD_SENTENCE, filter_of, rule_fields
from moi_brain.forms import FORMS, FormSpec, OpenForm, asked_language, open_form, parse_form
from moi_brain.files import read_text, write_atomic
from moi_brain.items import (
    JUDGED_PREFIX,
    MAIL_ORDERS,
    page_source_id,
    rss_source_id,
    watch_source_id,
    youtube_source_id,
)
from moi_brain.lenses import SITE_PREFIX
from moi_brain.llm import Gateway, LlmError
from moi_brain.md import bullets, parse_sections, section_text
from moi_brain.timed import timed
from moi_brain.memory import Memory

VIEW_ID = re.compile(r"^[\w.-]+$")
# Bump when compiled views change meaning, so caches from an older openMoi are compiled again.
COMPILER_VERSION = "18"
# A bullet line of a view file: its mark, then its words.
BULLET = re.compile(r"^(\s*[*-]\s+)(.+?)\s*$")
# A line of words that is no heading and no comment.
PLAIN_LINE = re.compile(r"^(\s*)((?!#|<!--)\S.*?)\s*$")
URL = re.compile(r"https?://[^\s,<>\"]+[^\s,<>\".;:)]")
HANDLE = re.compile(r"@[\w.-]*\w")
# A page whose posts come newest first (a Following tab, a chronological list) can be read until it reaches what was read before.
NEWEST_FIRST = re.compile(r"newest first|chronological|in order", re.IGNORECASE)
# "No exploring" or "no surprises" in Rules turns off the explore slot (one in ten items from outside your top topics).
NO_EXPLORE = re.compile(r"\b(?:no|without|stop|turn off)\s+(?:explor\w*|surprises?)", re.IGNORECASE)
# "(assist)" reads a page only while you browse it yourself; "(pilot)" lets a reader tab read it.
READ_MODE = re.compile(r"\b(assist|pilot)\b", re.IGNORECASE)
X_LINE = re.compile(r"^(x|twitter)\b", re.IGNORECASE)
# Sites a Sources line may name alone ("Instagram", "TikTok", "YouTube home"): the page each is read at, signed in as
# you, in openMoi's own session. Such a line is the same as a Page line with that address.
SITE_PAGES = {
    "instagram": "https://www.instagram.com/",
    "linkedin": "https://www.linkedin.com/feed/",
    "tiktok": "https://www.tiktok.com/following",
    "youtube home": "https://www.youtube.com/",
    "facebook": "https://www.facebook.com/",
    "reddit": "https://www.reddit.com/",
}
DEFAULT_BOOST = 3.0
QUERY_SLOT = "{query}"
# Stores a Shop line may name instead of giving an address.
STORES = {"amazon": "https://www.amazon.com/s?k={query}"}
# How deep all, any and not may nest, and how many parts one all or any may have.
MAX_NESTING = 4
MAX_PARTS = 12
GROUP_FIELDS = ("source_id", "author_handle", "topic", "media_kind", "lang")
RuleAction = Literal["hide", "boost", "demote", "limit", "pin", "group_by", "summarize", "summarize_only", "note", "rewrite", "show", "sort", "hold"]
# How long a hold rule keeps an item back when it does not say.
HOLD_HOURS = 24.0
MAX_HOLD_HOURS = 24.0 * 14
JudgmentAnswer = Literal["yes_no", "number", "text", "date", "travel_minutes"]
# Fields a show or sort rule may name besides the declared ones and the judged ones.
PLAIN_NUMBERS = ("age_hours", "reading_minutes")
MAX_LABEL = 30
MAX_UNIT = 10
REWRITE_TARGETS = ("title", "text")
MAX_REWRITE_ASK = 300
# Rules that only make sense for some items: without a when they are dropped.
NEEDS_WHEN = ("hide", "boost", "demote", "limit", "pin")
FIXED_FIELDS = (*FIELDS, "source_id", "author_handle", "author_in", "topic", "media_kind", "text", "age_hours", "lang", "reading_minutes", "ragebait")
JUDGMENT_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
MAX_JUDGMENT_NAME = 40
# The names of the questions "Less ..." lines ask start with this.
LESS_PREFIX = "less_"
# "Less <a kind of item>." in a view's Rules or in dislikes.md: fewer items of that kind, whoever they are from.
LESS_LINE = re.compile(r"less\s+(?:of\s+|like:?\s+)?(.{3,100}?)[.!\s]*", re.IGNORECASE)
LESS_NEEDS_MODEL = re.compile(r"\d|\b(unless|except|than|per|a day|from)\b", re.IGNORECASE)
LESS_WEIGHT = 3.0
MAX_QUESTION = 200
CLOCK = re.compile(r"\b(\d{1,2}):(\d{2})\s*([ap])\.?m\b\.?|\b(\d{1,2}):(\d{2})\b|\b(\d{1,2})\s*([ap])\.?m\b\.?|\b(noon|midnight)\b")
EDITION_COUNT = re.compile(r"\b(\d+)\s+(?:items|posts|stories|things|cards)\b")
DURATION = re.compile(r"\b(\d+)\s*(minutes?|mins?|hours?|hrs?)\b")
MAX_EDITION_SIZE = 500
# A watched page is looked at this often unless its line says otherwise, and never more often than every five minutes.
WATCH_EVERY_MINUTES = 60
MIN_WATCH_MINUTES = 5
EVERY = re.compile(r"\bevery\s+(\d+)?\s*(minutes?|mins?|hours?|hrs?|days?)\b", re.IGNORECASE)
MAX_VISIT_MINUTES = 600
RETRY_AFTER_SECONDS = 60.0
MatchKind = Literal["union", "same_story", "same_person", "same_product", "mentions", "enrich", "time_window"]
# Kinds that join two of a view's sources: the lead's items show; the target's are looked up for them or attached.
PAIRED_KINDS = ("mentions", "enrich")
# What a recipe costs in page loads, said before you confirm it: only mentions ever reads more pages, and only when you ask.
MATCH_COST = {"mentions": "Opening it reads no store pages; each Look up you press reads one search page."}
MATCH_PROMPT = """You read how a view of openMoi, a personal feed reader, combines its sources, written in plain words.
Reply with one JSON object: {"kind": "<kind>", "lead": <source or null>, "target": <source or null>, "summary": "<one short sentence>"}.
kind is one of:
* "same_story": items about the same story across sources, side by side ("each story with its articles and videos").
* "same_person": items by one person across networks, one stream per person ("my friends everywhere", "a creator hub").
* "same_product": listings of one product across stores, cheapest first ("a price board").
* "mentions": items of the lead source that mention things (products, places, titles) looked up in the target source
  ("products my friends post about, looked up on Amazon": lead is the friends' source, target the store).
* "enrich": items of the target source attached to each item of the lead source ("each product with its review videos":
  lead is the store, target the video source).
* "time_window": items grouped around times such as meetings.
* "union": anything else, all items in one stream.
lead and target are names from the given sources, only for mentions and enrich; else null."""
RULES_PROMPT = """You turn rules written in plain words into JSON for openMoi, a personal feed reader.
Reply with one JSON object: {"rules": [<rule>, ...], "judgments": [<judgment>, ...], "summary": "<one short sentence>"}.

A rule is {"when": <when>, "unless": <when or null>, "do": <action>, "weight": <number>, "count_per_day": <integer or null>, "group_field": <field or null>, "target": "title", "text" or null, "ask": <what to write, or null>, "field": <field or null>, "label": <a word or two, or null>, "unit": <a short unit or null>, "ascending": true or false, "hours": <number or null>}.
An action is "hide", "boost", "demote", "limit", "pin", "group_by", "summarize", "summarize_only", "note", "rewrite", "show", "sort" or "hold".
A when is a condition, or {"all": [<when>, ...]} (every part holds), {"any": [<when>, ...]} (at least one holds) or
{"not": <when>}. Use a plain condition whenever one is enough; nest only when the words need it ("hide politics unless it
is from Ars or from someone I know" is unless {"any": [source Ars, author_in known]}).
A condition is {"field": <field>, "op": "eq" | "in" | "contains" | "gt" | "lt", "value": <string, number or list of strings>}.
Fields:
* source_id: where an item comes from. Use one of the given sources, or "x", "youtube" or "rss" for a whole family.
* author_handle: a handle without @, such as maya.
* author_in: who the author is to the person: "people" (named in their people file), "following" (an account they follow),
  "known" (either) or "stranger" (neither). Use eq. "Only people I know" hides author_in stranger.
* topic: one short lowercase word such as politics, crypto or sports. Items are tagged with every topic you use.
* media_kind: image, short_video, long_video or video. Shorts and reels are short_video.
* text: words in the title or text; use op contains.
* age_hours: hours since publishing; use gt or lt.
* lang: the item's language as a two letter code such as en or es; use eq or in.
* reading_minutes: minutes it takes to read; use gt or lt ("no long reads" hides reading_minutes gt 10).
* ragebait: 0 to 1, how much it reads like rage bait; use gt ("hide rage bait" may hide ragebait gt 0.5).
<declared fields>
* judged:<name>: the answer to a question a model answers for every item, for what no field above can say: an event, a job
  change, a price or rent, pets allowed, written to make people angry. Declare each one you use in "judgments" as
  {"name": "<lowercase_name>", "question": "<a question about one item>", "answer": "yes_no", "number", "text", "date" or "travel_minutes"}.
  A yes_no answer is "yes", "no" or "unknown": test it with eq. A number answer (a price, rent, a count) is tested with gt or lt.
  A text answer is a few words read from the item ("What battery life did the test measure?"): show it, or test it with contains.
  A date answer is one day (when a bill is due, a deadline, the day of an event): tested with gt or lt against a number of
  days from today, so "due within a week" keeps judged:due lt 8 and a day gone by is below 0.
  A travel_minutes answer is how long it takes from where the item is to a place of the person's: also give "to", the place
  in their own words ("my desk", "home", "the school"), and "by": "driving", "transit" or "walking" (driving unless they
  say); the question asks where the item is ("Where is this flat? Reply with its address, or its neighbourhood and
  city."). It is a number of minutes, tested with gt or lt.
  To keep only items with a property ("only events"), hide the ones judged "no". When one rule keeps several kinds
  ("only events and birthdays"), declare one judgment whose question covers them all ("Is this about an event or a
  birthday?"), so a single hide rule keeps every one of them.

"hide", "no" and "never" mean do hide. "first" or "always show" mean boost with weight 10; "more of" means boost with weight 3.
"less of" or "lower" means demote with weight 3. "pin" or "always on top" means pin. "at most N a day" means limit with
count_per_day N. "group by source" (or author, topic, media, language) means group_by with group_field source_id
(author_handle, topic, media_kind, lang) and when null. "only summaries of" means summarize_only: the card shows the
summary in place of the item's own text.
"summarize" reads the whole article or video and puts a short summary on its card ("summarize videos over 20 minutes":
when media_kind eq long_video). "note" writes a short note into the journal about items the person opens ("take notes on
what I read"). For these two "when" may be null, meaning every item.
"rewrite" has a writer put new words in place of an item's title or its text, with the site's own words one click away:
target says which part and ask says exactly what to write, as an instruction to that writer ("State the fact this
headline withholds, in at most 14 words", "Say this in plain words a ten year old follows"). "Headlines that say what
happened", "no clickbait, just tell me" and "rewrite ... as ..." are rewrite rules of the title. when may be null,
meaning every item: the writer leaves alone what is fine already, so a kind of headline to fix needs no judgment.
"show" puts a field's value on each card under a short label: field is a declared field or judged:<name>, label a word or
two ("commute", "due", "battery") and unit what a number counts ("min", "h"), or null. "Add the commute to my desk" is a
travel_minutes judgment and a show rule for it. "sort" orders the whole view by a field, smallest first when ascending
is true: "cheapest first", "shortest commute first", "what is due soonest first". For both "when" may be null.
"hold" keeps a story back until it is some hours old, so it comes once, with what was learned since: hours says how
long ("hold the news a day" is hours 24, "nothing younger than six hours" is hours 6). when may be null.
"unless" or "except" becomes the unless condition.
Test source_id only when the rule names a whole source ("no X", "at most 20 from YouTube"). A kind of item ("likes and
trending notifications", "job posts", "ads") is a judgment, never a whole source. For example "Hide likes and trending
notifications" is the judgment {"name": "like_or_trend", "question": "Is this a like or a trending topic rather than a reply
or a mention?", "answer": "yes_no"} with a rule that hides judged:like_or_trend eq yes.
view_rules apply to this view. likes are boosts with weight 3 on that topic, author or source; dislikes are hides.
Skip lines that are not rules. The summary describes every rule in plain words.""".replace("<declared fields>", rule_fields())


class BadInput(ValueError):
    """A request named something that cannot exist, such as a view id with a slash."""


def judgment_name(raw: object) -> object:
    """A model's "Pets Allowed" or "pets-allowed" read as pets_allowed; anything else is left for validation to refuse."""
    return re.sub(r"[^a-z0-9_]+", "_", raw.strip().lower()).strip("_") if isinstance(raw, str) else raw


class Judgment(BaseModel):
    """A question the tagging pass answers for every item, so a rule can test what no fixed field says.
    Views that use one name share its answers: the first view to declare the name sets the question."""

    name: str = Field(pattern=JUDGMENT_NAME.pattern)
    question: str = Field(min_length=3, max_length=MAX_QUESTION)
    answer: JudgmentAnswer = "yes_no"
    # A travel_minutes answer: the place of yours the minutes lead to, in the rule's own words, and how you go.
    to: str = Field(default="", max_length=120)
    by: Literal["driving", "transit", "walking"] = "driving"

    @field_validator("name", mode="before")
    @classmethod
    def plain_name(cls, name: object) -> object:
        return judgment_name(name)

    @field_validator("question", mode="before")
    @classmethod
    def short_question(cls, question: object) -> object:
        return question.strip()[:MAX_QUESTION] if isinstance(question, str) else question


def plain_value(value: object) -> object:
    """A rule value as answers are stored: true is "yes", 2800.0 is "2800"; text and lists of text stay as they are."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int | float):
        return str(int(value)) if float(value).is_integer() else str(value)
    if isinstance(value, list):
        return [plain_value(entry) for entry in value]
    return value


class Condition(BaseModel):
    field: str
    op: Literal["eq", "in", "contains", "gt", "lt"]
    value: str | list[str]

    @field_validator("value", mode="before")
    @classmethod
    def as_stored(cls, value: object) -> object:
        return plain_value(value)

    @field_validator("field")
    @classmethod
    def known_field(cls, field: str) -> str:
        """A fixed field, or judged:<name> for a judgment the view declares."""
        if field.startswith(JUDGED_PREFIX):
            field = f"{JUDGED_PREFIX}{judgment_name(field.removeprefix(JUDGED_PREFIX))}"
        if field in FIXED_FIELDS or (field.startswith(JUDGED_PREFIX) and JUDGMENT_NAME.fullmatch(field.removeprefix(JUDGED_PREFIX))):
            return field
        raise ValueError(f"unknown field: {field}")


class AllOf(BaseModel):
    """Every part holds."""

    model_config = ConfigDict(extra="forbid", validate_by_name=True, serialize_by_alias=True)
    every: list["When"] = Field(alias="all", min_length=1, max_length=MAX_PARTS)


class AnyOf(BaseModel):
    """At least one part holds."""

    model_config = ConfigDict(extra="forbid", validate_by_name=True, serialize_by_alias=True)
    some: list["When"] = Field(alias="any", min_length=1, max_length=MAX_PARTS)


class NotOf(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_by_name=True, serialize_by_alias=True)
    negated: "When" = Field(alias="not")


def when_kind(value: object) -> str:
    """Which shape a when has: a condition, or all, any or not around more of them."""
    if isinstance(value, dict):
        return next((key for key in ("all", "any", "not") if key in value), "condition")
    return {AllOf: "all", AnyOf: "any", NotOf: "not"}.get(type(value), "condition")


When = Annotated[
    Annotated[Condition, Tag("condition")] | Annotated[AllOf, Tag("all")] | Annotated[AnyOf, Tag("any")] | Annotated[NotOf, Tag("not")],
    Discriminator(when_kind),
]
AllOf.model_rebuild()
AnyOf.model_rebuild()
NotOf.model_rebuild()


def parts_of(when: When) -> list[When]:
    if isinstance(when, AllOf):
        return when.every
    if isinstance(when, AnyOf):
        return when.some
    return [when.negated] if isinstance(when, NotOf) else []


def nesting(when: When | None) -> int:
    return 0 if when is None or isinstance(when, Condition) else 1 + max(nesting(part) for part in parts_of(when))


def leaf_conditions(when: When | None) -> list[Condition]:
    """Every condition inside a when, however nested."""
    if when is None:
        return []
    if isinstance(when, Condition):
        return [when]
    return [leaf for part in parts_of(when) for leaf in leaf_conditions(part)]


class Rule(BaseModel):
    # null for summarize, summarize_only, note and group_by rules means every item.
    when: When | None = None
    unless: When | None = None
    do: RuleAction
    weight: float = 0.0
    count_per_day: int | None = None
    group_field: str | None = None
    # A rewrite rule: the part of the item new words take the place of, and what to write, as said to the writer.
    target: str | None = None
    ask: str | None = None
    # A show or sort rule: the field shown on each card, or the one the view is ordered by; how a card names it,
    # what its number counts and, for a sort, whether the smallest comes first.
    field: str | None = None
    label: str | None = None
    unit: str | None = None
    ascending: bool = True
    # A hold rule: how old a story has to be before it shows.
    hours: float | None = None
    # A rule that ends by itself ("tonight", "until Friday"): the moment it stops holding.
    until: datetime | None = None

    @field_validator("when", "unless")
    @classmethod
    def shallow(cls, when: When | None) -> When | None:
        if nesting(when) > MAX_NESTING:
            raise ValueError(f"all, any and not nest at most {MAX_NESTING} deep")
        return when

    def conditions(self) -> list[Condition]:
        return leaf_conditions(self.when) + leaf_conditions(self.unless)


class TimeSpec(BaseModel):
    """A view's Time section: when its editions come out, how big they are and how long one visit lasts."""

    editions: list[str] = Field(default_factory=list)  # "07:00" on your clock, sorted
    edition_size: int | None = None
    visit_minutes: int | None = None


class WatchRef(BaseModel):
    url: str
    every_minutes: int = WATCH_EVERY_MINUTES


def watch_minutes(rest: str) -> int:
    """"every 30 minutes", "every 2 hours", "every day" or nothing (once an hour)."""
    match = EVERY.search(rest)
    if match is None:
        return WATCH_EVERY_MINUTES
    unit = match.group(2).lower()
    scale = 60 * 24 if unit.startswith("d") else 60 if unit.startswith("h") else 1
    return max(int(match.group(1) or 1) * scale, MIN_WATCH_MINUTES)


HISTORIES = ("facebook", "amazon")


AppName = Literal["calendar", "mail", "notes", "files"]
# "Calendar: next 7 days", "Calendar: this week".
CALENDAR_DAYS = re.compile(r"\b(?:next\s+(\d{1,2})\s+days?|(this\s+)?week)\b", re.IGNORECASE)


class AppRef(BaseModel):
    """An app on this Mac a view reads: Calendar some days ahead, Mail (newsletters, orders or the inbox), Notes, or
    folders you opted into."""

    app: AppName
    # Mail: "newsletters", "orders" or "inbox" (the mail written to you).
    what: str = ""
    days: int = Field(default=1, ge=1, le=31)
    folders: list[str] = Field(default_factory=list)

    @property
    def source_id(self) -> str:
        """Mail newsletters and orders apart; each set of folders its own source, so a view sees only the folders
        it names."""
        if self.app == "mail":
            return MAIL_ORDERS if self.what == "orders" else "app:inbox" if self.what == "inbox" else "app:mail"
        if self.app == "files":
            return f"app:files:{hashlib.sha256(chr(10).join(sorted(self.folders)).encode()).hexdigest()[:12]}"
        return f"app:{self.app}"


def opted_folder(raw: str) -> str | None:
    """A folder you may opt into: inside your home folder, not the home folder itself; else None."""
    home = Path.home().resolve()
    try:
        folder = Path(raw.strip()).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return str(folder) if folder != home and folder.is_relative_to(home) else None


def app_refs(key: str, rest: str) -> tuple[list[AppRef], list[str]]:
    """The apps a source line names: Calendar, Mail (newsletters, orders), Notes or Files (folders in your home)."""
    if key == "calendar":
        match = CALENDAR_DAYS.search(rest)
        days = int(match.group(1)) if match and match.group(1) else 7 if match else 1
        return [AppRef(app="calendar", days=max(1, min(days, 31)))], []
    if key == "mail":
        wanted = [what for what in ("newsletters", "orders", "inbox") if what in rest.lower()] or ["newsletters"]
        return [AppRef(app="mail", what=what) for what in wanted], []
    if key == "notes":
        return [AppRef(app="notes")], []
    folders = [part.strip() for part in rest.split(",") if part.strip()]
    kept = [found for part in folders if (found := opted_folder(part))]
    warnings = [f"Files: {part} is not a folder inside your home folder, so it is not read." for part in folders if not opted_folder(part)]
    if not folders:
        warnings.append("Files needs the folders to read, such as Files: ~/Documents/Papers")
    return ([AppRef(app="files", folders=kept)] if kept else []), warnings


class SourceRef(BaseModel):
    source_id: Literal["x", "youtube", "rss", "page", "history", "collection", "shop", "app"]
    page_type: str | None = None
    channels: list[str] = Field(default_factory=list)
    feeds: list[str] = Field(default_factory=list)
    # Any site's feed page (Instagram, Facebook, a YouTube home): read in a tab that keeps scrolling as you do.
    pages: list[str] = Field(default_factory=list)
    # The pages among them whose posts come newest first.
    ordered: list[str] = Field(default_factory=list)
    # Pages listing the accounts you follow, read about once a week to know who is a stranger.
    following: list[str] = Field(default_factory=list)
    # Your own history from data exports you dropped on the chat: "facebook", "amazon".
    histories: list[str] = Field(default_factory=list)
    # Lists of items you keep: "read_later", "watch_later" or any name you saved items under.
    collections: list[str] = Field(default_factory=list)
    # Store search addresses with {query} where your words go, searched when you shop.
    stores: list[str] = Field(default_factory=list)
    # How a page asks to be read, when its line says: "assist" or "pilot".
    modes: dict[str, Literal["pilot", "assist"]] = Field(default_factory=dict)
    # Pages watched for changes: a change becomes an item your rules judge, and an alert if they keep it.
    watches: list[WatchRef] = Field(default_factory=list)
    # Apps on this Mac, read through moi_mac_helper.
    apps: list[AppRef] = Field(default_factory=list)


class MatchSpec(BaseModel):
    """How a view combines its sources beyond a union (its Match section)."""

    kind: MatchKind = "union"
    # For mentions and enrich: the source whose items show, and the one looked up for them or attached to them, as a
    # source id or family ("x", "page:facebook.com", "youtube", "shop:amazon.com").
    lead: str | None = Field(default=None, max_length=200)
    target: str | None = Field(default=None, max_length=200)
    summary: str = Field(default="", max_length=300)


def form_words(text: str) -> str:
    """A view's Form section as one line of words, without its comments and bullet marks."""
    return " ".join(line.lstrip("*- ").strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("<!--"))


def parse_form_section(text: str) -> tuple[FormSpec | None, OpenForm | None]:
    """A view's Form section: a form openMoi makes beside the cards (a digest, audio, a video), or any other form (a
    newspaper, a table), which is how the view itself is drawn. No model reads the section; cards, or nothing
    written, is no form at all."""
    words = form_words(text)
    spec = parse_form(words)
    if spec is None:
        return None, open_form(words)
    return (spec if FORMS[spec.form].steps else None), None


def less_name(kind: str) -> str:
    """The name a kind of item is judged under: less_boasting_about_getting_rich."""
    return f"{LESS_PREFIX}{judgment_name(kind)}"[:MAX_JUDGMENT_NAME].strip("_")


def less_rule(line: str) -> tuple[Rule, Judgment] | None:
    """A line such as "Less boasting about getting rich." as a question the tagging pass answers for every item, by
    meaning, with a demote of the items judged yes. It compiles without a model, so less like this works the same
    whatever model is linked; the model's part is to judge each item. A single topic word ("less politics"), a number
    or a condition ("less than 5 a day", "less crypto unless from Ars") is left to the model that compiles the other
    rules."""
    found = LESS_LINE.fullmatch(line.strip())
    if not found or LESS_NEEDS_MODEL.search(found.group(1)) or len(found.group(1).split()) < 2:
        return None
    kind = found.group(1).strip()
    judgment = Judgment(name=less_name(kind), question=f'Is this item an example of "{kind}"? Go by what it is about and how it is said, not by exact words.')
    return Rule(do="demote", when=Condition(field=f"{JUDGED_PREFIX}{judgment.name}", op="eq", value="yes"), weight=LESS_WEIGHT), judgment


def as_bullets(lines: list[str]) -> str:
    return "\n".join(f"* {line}" for line in lines)


def quick_filter(text: str) -> Rule | None:
    """Simple filters offered during setup work without sending content to a model."""
    if found := WORD_SENTENCE.fullmatch(text):
        return Rule(do="hide", when=Condition(field="text", op="contains", value=found.group(1)))
    if declared := filter_of(text):
        field, op, number = declared
        return Rule(do="hide", when=Condition(field=field, op=op, value=number))
    return None


class CompiledView(BaseModel):
    view_id: str
    title: str
    file_hash: str
    sources: list[SourceRef] = Field(default_factory=list)
    match: MatchSpec = Field(default_factory=MatchSpec)
    rules: list[Rule] = Field(default_factory=list)
    judgments: list[Judgment] = Field(default_factory=list)
    time: TimeSpec = Field(default_factory=TimeSpec)
    # One item in ten from outside your top topics, once ranking has learned what you like.
    explore: bool = True
    layout: str = ""
    # The form the view comes in besides its cards (a digest, audio, a video), when its Form section names one.
    form: FormSpec | None = None
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)

    @property
    def layout_hash(self) -> str:
        return hashlib.sha256(self.layout.encode()).hexdigest()

    def source_ids(self) -> list[str]:
        return source_ids(self.sources)


class RulesDraft(BaseModel):
    rules: list[Rule] = Field(default_factory=list)
    judgments: list[Judgment] = Field(default_factory=list)
    summary: str = ""


class ViewInfo(BaseModel):
    view_id: str
    title: str


def check_view_id(view_id: str) -> str:
    if not VIEW_ID.fullmatch(view_id):
        raise BadInput(f"bad view id: {view_id}")
    return view_id


def parse_sources(body: str, takeout_channels: list[str]) -> tuple[list[SourceRef], list[str]]:
    """Bullets such as 'X home timeline', 'YouTube: @a, @b', 'RSS: https://...', 'Page: https://... (newest first)' or a bare feed URL."""
    has_x, channels, feeds, pages, ordered, following, watches, histories, collections, stores, warnings = False, [], [], [], [], [], [], [], [], [], []
    apps: list[AppRef] = []
    modes: dict[str, Literal["pilot", "assist"]] = {}
    for line in bullets(body):
        label, _, rest = line.partition(":")
        key = label.strip().lower()
        if URL.fullmatch(line.strip()) or key == "rss":
            feeds += URL.findall(line)
        elif key == "youtube":
            found = takeout_channels if "subscriptions" in rest.lower() else HANDLE.findall(rest) + CHANNEL_ID.findall(rest)
            channels += found
            if not found:
                warnings.append(f"No YouTube channels found in: {line}")
        elif key == "page":
            found_pages = URL.findall(rest)
            pages += found_pages
            if NEWEST_FIRST.search(URL.sub("", rest)):
                ordered += found_pages
            if mode := READ_MODE.search(URL.sub("", rest)):
                modes |= {page: "assist" if mode.group(1).lower() == "assist" else "pilot" for page in found_pages}
            if not found_pages:
                warnings.append(f"No page address found in: {line}")
        elif key == "history":
            found_histories = [name for name in HISTORIES if name in rest.lower()]
            histories += found_histories
            if not found_histories:
                warnings.append(f"No history openMoi knows in: {line} (facebook or amazon)")
        elif key == "shop":
            named = [STORES[part.strip().lower()] for part in URL.sub("", rest).split(",") if part.strip().lower() in STORES]
            addresses = URL.findall(rest)
            stores += named + [address for address in addresses if QUERY_SLOT in address]
            warnings += [f"A Shop address needs {QUERY_SLOT} where your words go: {address}" for address in addresses if QUERY_SLOT not in address]
            if not named and not addresses:
                warnings.append(f"No store found in: {line} (amazon, or an address with {QUERY_SLOT})")
        elif key == "collection":
            found_collections = [name for part in rest.split(",") if is_collection_name(name := collection_name(part))]
            collections += found_collections
            if not found_collections:
                warnings.append(f"No collection named in: {line}")
        elif key == "watch":
            found_watches = URL.findall(rest)
            watches += [WatchRef(url=url, every_minutes=watch_minutes(URL.sub("", rest))) for url in found_watches]
            if not found_watches:
                warnings.append(f"No page address found in: {line}")
        elif key == "following":
            found_lists = URL.findall(rest)
            following += found_lists
            if not found_lists:
                warnings.append(f"No page address found in: {line}")
        elif key in ("calendar", "mail", "notes", "files"):
            found_apps, app_warnings = app_refs(key, rest)
            apps += found_apps
            warnings += app_warnings
        elif X_LINE.match(line):
            has_x = True
        elif line.strip().lower() in SITE_PAGES:
            pages.append(SITE_PAGES[line.strip().lower()])
        else:
            warnings.append(f"Unknown source line: {line}")
    sources = [SourceRef(source_id="x", page_type="home_timeline")] if has_x else []
    if channels:
        sources.append(SourceRef(source_id="youtube", channels=list(dict.fromkeys(channels))))
    if feeds:
        sources.append(SourceRef(source_id="rss", feeds=list(dict.fromkeys(feeds))))
    if histories:
        sources.append(SourceRef(source_id="history", histories=list(dict.fromkeys(histories))))
    if collections:
        sources.append(SourceRef(source_id="collection", collections=list(dict.fromkeys(collections))))
    if stores:
        sources.append(SourceRef(source_id="shop", stores=list(dict.fromkeys(stores))))
    if apps:
        folders = list(dict.fromkeys(folder for app in apps for folder in app.folders))
        files = [AppRef(app="files", folders=folders)] if folders else []
        merged = {app.source_id: app for app in [*apps, *files] if app.app != "files" or app.folders == folders}
        sources.append(SourceRef(source_id="app", apps=list(merged.values())))
    if pages or following or watches:
        unique_watches = list({watch.url: watch for watch in watches}.values())
        sources.append(
            SourceRef(
                source_id="page",
                pages=list(dict.fromkeys(pages)),
                ordered=list(dict.fromkeys(ordered)),
                following=list(dict.fromkeys(following)),
                watches=unique_watches,
                modes=modes,
            )
        )
    return sources, warnings


def clock_time(match: re.Match[str]) -> str | None:
    """One time of day as HH:MM, or None for something like 25:00 or 13pm."""
    if match.group(8):
        return "12:00" if match.group(8) == "noon" else "00:00"
    if match.group(1) or match.group(6):
        hour, minute, half = int(match.group(1) or match.group(6)), int(match.group(2) or 0), match.group(3) or match.group(7)
        if not 1 <= hour <= 12 or minute > 59:
            return None
        hour = hour % 12 + (12 if half == "p" else 0)
    else:
        hour, minute = int(match.group(4)), int(match.group(5))
        if hour > 23 or minute > 59:
            return None
    return f"{hour:02d}:{minute:02d}"


def parse_time_section(body: str) -> tuple[TimeSpec, list[str]]:
    """Lines such as "Editions at 7:00 and 6pm", "Each edition has 15 items" or "A visit lasts 10 minutes"."""
    editions: list[str] = []
    size, visit, warnings = None, None, []
    for line in bullets(body):
        text = line.lower()
        if "edition" in text:
            times = [clock_time(match) for match in CLOCK.finditer(text)]
            count = EDITION_COUNT.search(text)
            if None in times or not (times or count):
                warnings.append(f"No time of day or size found in: {line}")
            editions += [found for found in times if found]
            size = min(int(count.group(1)), MAX_EDITION_SIZE) if count else size
        elif "visit" in text or "session" in text:
            duration = DURATION.search(text)
            if duration is None:
                warnings.append(f"No length found in: {line}")
                continue
            minutes = int(duration.group(1)) * (60 if duration.group(2).startswith("h") else 1)
            visit = min(max(minutes, 1), MAX_VISIT_MINUTES)
        else:
            warnings.append(f"Time line not understood: {line}")
    return TimeSpec(editions=sorted(set(editions)), edition_size=size or None, visit_minutes=visit), warnings


def source_ids(sources: list[SourceRef]) -> list[str]:
    ids = []
    for source in sources:
        if source.source_id == "x":
            ids.append("x")
        ids += [youtube_source_id(channel) for channel in source.channels]
        ids += [rss_source_id(feed) for feed in source.feeds]
        ids += [f"history:{name}" for name in source.histories]
        ids += [f"{COLLECTION_PREFIX}{name}" for name in source.collections]
        ids += [page_source_id(page) for page in source.pages]
        ids += [watch_source_id(watch.url) for watch in source.watches]
        ids += [app.source_id for app in source.apps]
    return list(dict.fromkeys(ids))


def match_sources(sources: list[SourceRef]) -> list[str]:
    """The names a Match section may join: each source, its family (youtube for every channel) and each store."""
    ids = source_ids(sources)
    families = [source_id.split(":", 1)[0] for source_id in ids if source_id.startswith("youtube:")]
    stores = [f"shop:{(urlparse(store).hostname or '').removeprefix('www.')}" for source in sources for store in source.stores]
    return list(dict.fromkeys([*ids, *families, *stores]))


def match_messages(match_text: str, names: list[str]) -> list[dict[str, str]]:
    return [{"role": "system", "content": MATCH_PROMPT}, {"role": "user", "content": json.dumps({"match": match_text, "sources": names})}]


def checked_match(draft: MatchSpec, names: list[str]) -> tuple[MatchSpec, list[str]]:
    """The match as far as this view's sources allow: mentions and enrich need two different sources of the view."""
    if draft.kind not in PAIRED_KINDS:
        return draft.model_copy(update={"lead": None, "target": None}), []
    if draft.lead not in names or draft.target not in names or draft.lead == draft.target:
        return MatchSpec(), [f"Match: {draft.kind.replace('_', ' ')} needs two of this view's sources, one whose items show and one to look things up in."]
    return draft, []


def judged_names(rule: Rule) -> set[str]:
    """The judgments a rule needs answered: the ones it tests and the one it shows or sorts by."""
    fields = [condition.field for condition in rule.conditions()] + ([rule.field] if rule.field else [])
    return {field.removeprefix(JUDGED_PREFIX) for field in fields if field.startswith(JUDGED_PREFIX)}


def numbered_field(field: str | None) -> bool:
    """A field a show or sort rule may name: a declared number, a plain one or a judged answer."""
    return bool(field) and (field in FIELDS or field in PLAIN_NUMBERS or field.startswith(JUDGED_PREFIX))


def weighted(rule: Rule) -> Rule:
    """A boost or demote by a positive weight: a boost of -2 lowers items, so it is a demote by 2."""
    do = "demote" if rule.do == "demote" or rule.weight < 0 else "boost"
    return rule.model_copy(update={"do": do, "weight": abs(rule.weight) or DEFAULT_BOOST})


def usable_rules(rules: list[Rule], judgments: list[Judgment] | None = None) -> tuple[list[Rule], list[Judgment]]:
    """Rules that can run, with the judgments they use: a boost or demote without a weight gets the default and a boost
    by a negative weight is a demote; a limit without a count is dropped, so is a group_by without a field it can group
    by and a rule testing a judgment nobody declared; a judgment no rule tests is never asked."""
    declared = {judgment.name: judgment for judgment in reversed(judgments or [])}
    usable = []
    for rule in rules:
        if (rule.do == "limit" and not rule.count_per_day) or not judged_names(rule) <= declared.keys():
            continue
        if (rule.when is None and rule.do in NEEDS_WHEN) or (rule.do == "group_by" and rule.group_field not in GROUP_FIELDS):
            continue
        if rule.do == "rewrite" and (rule.target not in REWRITE_TARGETS or not 3 <= len((rule.ask or "").strip()) <= MAX_REWRITE_ASK):
            continue
        if rule.do in ("show", "sort") and not numbered_field(rule.field):
            continue
        if rule.do == "show":
            rule = rule.model_copy(update={"label": " ".join((rule.label or "").split())[:MAX_LABEL], "unit": " ".join((rule.unit or "").split())[:MAX_UNIT]})
        if rule.do == "hold":
            rule = rule.model_copy(update={"hours": min(rule.hours, MAX_HOLD_HOURS) if rule.hours and rule.hours > 0 else HOLD_HOURS})
        usable.append(weighted(rule) if rule.do in ("boost", "demote") else rule)
    used = set().union(*(judged_names(rule) for rule in usable))
    return usable, [declared[name] for name in sorted(used)]


def rules_prompt(rules_text: str, likes: str, dislikes: str, sources: list[str]) -> list[dict[str, str]]:
    payload = {"view_rules": bullets(rules_text), "likes": bullets(likes), "dislikes": bullets(dislikes), "sources": sources}
    return [{"role": "system", "content": RULES_PROMPT}, {"role": "user", "content": json.dumps(payload)}]


def describe_sources(sources: list[SourceRef]) -> str:
    parts = []
    for source in sources:
        if source.source_id == "x":
            parts.append("X")
        if source.channels:
            parts.append(f"{len(source.channels)} YouTube channel{'s' if len(source.channels) != 1 else ''}")
        if source.feeds:
            parts.append(f"{len(source.feeds)} RSS feed{'s' if len(source.feeds) != 1 else ''}")
        if source.pages:
            parts.append(f"{len(source.pages)} page{'s' if len(source.pages) != 1 else ''}")
        if source.following:
            parts.append(f"{len(source.following)} following list{'s' if len(source.following) != 1 else ''}")
        if source.histories:
            parts.append(f"your {' and '.join(source.histories)} history")
        if source.watches:
            parts.append(f"{len(source.watches)} watched page{'s' if len(source.watches) != 1 else ''}")
    if not parts:
        return "No sources yet."
    listed = parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"
    return f"Reading {listed}."


def cached_view(cache: Path) -> CompiledView | None:
    try:
        return CompiledView.model_validate_json(cache.read_text())
    except (OSError, ValueError):
        return None


def utc_now() -> datetime:
    return datetime.now(UTC)


class Compiler:
    """Caches compiled views by the hash of every file they read; a failed rules compile retries after a minute.

    Each view has its own lock, so a slow model compiling one view never holds up the others."""

    def __init__(self, paths: Paths, gateway: Gateway, memory: Memory, subscriptions: Callable[[], list[str]] | None = None, clock: Callable[[], datetime] | None = None):
        self.paths = paths
        # What time it is, for rules that end by themselves.
        self.clock = clock or utc_now
        self.gateway = gateway
        self.memory = memory
        # Channel ids "YouTube: subscriptions" stands for: your Google account's, else a Takeout file's.
        self.subscriptions = subscriptions or self.takeout_channels
        self.locks_lock = threading.Lock()
        self.locks: dict[str, threading.Lock] = {}
        self.failures: dict[str, tuple[str, float, CompiledView]] = {}

    def takeout_channels(self) -> list[str]:
        return read_takeout(self.paths.takeout)

    def view_ids(self) -> list[str]:
        return [path.stem for path in sorted(self.paths.views.glob("*.md")) if VIEW_ID.fullmatch(path.stem)]

    def view_infos(self) -> list[ViewInfo]:
        """Views shown as tabs: every views/*.md except per site files, Feed first."""
        infos = []
        for view_id in self.view_ids():
            if not view_id.startswith(SITE_PREFIX):
                title, _ = parse_sections(self.view_text(view_id))
                infos.append(ViewInfo(view_id=view_id, title=title or view_id))
        return [info for info in infos if info.view_id == "feed"] + [info for info in infos if info.view_id != "feed"]

    def all_compiled(self, use_model: bool = True) -> list[CompiledView]:
        """Every view; one that another thread is compiling right now comes as last compiled instead of waiting.
        Without use_model a stale view comes with its rules as last compiled: enough for its sources."""
        return [self.compiled(view_id, wait=False, use_model=use_model) for view_id in self.view_ids()]

    def view_lock(self, view_id: str) -> threading.Lock:
        with self.locks_lock:
            return self.locks.setdefault(view_id, threading.Lock())

    def view_text(self, view_id: str) -> str:
        path = self.paths.views / f"{check_view_id(view_id)}.md"
        return read_text(path)

    def open_form(self, view_id: str) -> OpenForm | None:
        """Any other form a view's Form section names (a newspaper, a table), which is how the view itself is drawn.
        Read from the file as it is now: opening a view never waits for a compile."""
        return parse_form_section(section_text(parse_sections(self.view_text(view_id))[1], "form"))[1]

    def form_language(self, view_id: str) -> tuple[str, str] | None:
        """The language a view's Form section names ("A newspaper in Spanish"): as said back, and its code."""
        return asked_language(form_words(section_text(parse_sections(self.view_text(view_id))[1], "form")))

    def input_hash(self, view_text: str) -> str:
        """Everything a compiled view depends on, plus the compiler's version, so a cached view made by an older
        openMoi (say with source ids named differently) is compiled again."""
        parts = [COMPILER_VERSION, view_text, "\n".join(self.subscriptions()), self.memory.likes(), self.memory.dislikes()]
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()

    def compiled(self, view_id: str, wait: bool = True, use_model: bool = True) -> CompiledView:
        """The compiled view, recompiling only when one of its input files changed.

        A cache file that is damaged (a crash mid write, an older format) counts as missing and is rebuilt.
        Without wait, a view busy compiling elsewhere comes back as last compiled, or with its rules still to come."""
        view_text = self.pinned_text(view_id, self.view_text(view_id))
        file_hash = self.input_hash(view_text)
        cache = self.paths.compiled / f"{view_id}.json"
        if not use_model:
            cached = cached_view(cache)
            return cached if cached and cached.file_hash == file_hash else self.compile(view_id, view_text, file_hash, cached, use_model=False)[0]
        lock = self.view_lock(view_id)
        if not lock.acquire(blocking=wait):
            return cached_view(cache) or self.compile(view_id, view_text, file_hash, None, use_model=False)[0]
        try:
            previous = cached_view(cache)
            if previous and previous.file_hash == file_hash:
                return previous
            failure = self.failures.get(view_id)
            if failure and failure[0] == file_hash and time.monotonic() - failure[1] < RETRY_AFTER_SECONDS:
                return failure[2]
            compiled, succeeded = self.compile(view_id, view_text, file_hash, previous)
            if succeeded:
                write_atomic(cache, compiled.model_dump_json(indent=2))
                self.failures.pop(view_id, None)
            else:
                self.failures[view_id] = (file_hash, time.monotonic(), compiled)
            return compiled
        finally:
            lock.release()

    def compile(
        self, view_id: str, view_text: str, file_hash: str, previous: CompiledView | None, use_model: bool = True
    ) -> tuple[CompiledView, bool]:
        title, sections = parse_sections(view_text)
        sources, warnings = parse_sources(section_text(sections, "sources"), self.subscriptions())
        time, time_warnings = parse_time_section(section_text(sections, "time"))
        warnings += time_warnings
        try:
            if not use_model:
                raise LlmError("still compiling")
            rules, judgments, rules_summary = self.compile_rules(section_text(sections, "rules"), sources)
            succeeded = True
        except LlmError as error:
            rules, judgments, rules_summary, succeeded = (previous.rules if previous else []), (previous.judgments if previous else []), "", False
            warnings.append(f"Rules not updated: {error}")
        match_text = section_text(sections, "match").strip()
        try:
            if match_text and not use_model:
                raise LlmError("still compiling")
            match, match_warnings = self.compile_match(match_text, sources)
            warnings += match_warnings
        except LlmError as error:
            match, succeeded = (previous.match if previous else MatchSpec()), False
            warnings.append(f"Match not updated: {error}")
        form, _ = parse_form_section(section_text(sections, "form"))
        compiled = CompiledView(
            view_id=view_id,
            title=title or view_id,
            file_hash=file_hash,
            sources=sources,
            match=match,
            rules=rules,
            judgments=judgments,
            time=time,
            explore=not any(NO_EXPLORE.search(line) for line in bullets(section_text(sections, "rules"))),
            layout=section_text(sections, "layout"),
            form=form,
            summary=" ".join(part for part in (describe_sources(sources), match.summary, MATCH_COST.get(match.kind, ""), rules_summary) if part),
            warnings=warnings,
        )
        return compiled, succeeded

    def compile_match(self, match_text: str, sources: list[SourceRef]) -> tuple[MatchSpec, list[str]]:
        """The Match section in plain words as a match kind; none written is a union, with no model call."""
        if not match_text:
            return MatchSpec(), []
        names = match_sources(sources)
        draft = self.gateway.complete_json("fast", "compile_match", match_messages(match_text[:2000], names), True, MatchSpec)
        return checked_match(draft, names)

    def compile_rules(self, rules_text: str, sources: list[SourceRef]) -> tuple[list[Rule], list[Judgment], str]:
        """The rules of a view. Lines that end by themselves ("(until 2027-01-01 06:00)") are compiled apart, each
        end on its own, so the end lands on exactly their rules; a line whose end has passed is not compiled at
        all. Your likes and dislikes go with the lines that have no end."""
        now = self.clock().astimezone()
        lines = [timed(line, now) for line in bullets(rules_text)]
        rules, judgments, summary = self.compile_lines([words for words, end, _ in lines if end is None], bullets(self.memory.dislikes()), self.memory.likes(), sources)
        for end in sorted({end for _, end, _ in lines if end is not None and end > now}):
            ending, asked_then, said = self.compile_lines([words for words, line_end, _ in lines if line_end == end], [], "", sources)
            rules += [rule.model_copy(update={"until": end}) for rule in ending]
            judgments += asked_then
            summary = " ".join(part for part in (summary, f"{said} (until {end:%b} {end.day}, {end:%H:%M})" if said else "") if part)
        asked = {judgment.name: judgment for judgment in judgments}
        return rules, [asked[name] for name in sorted(asked)], summary

    def compile_lines(self, view_lines: list[str], disliked: list[str], likes: str, sources: list[SourceRef]) -> tuple[list[Rule], list[Judgment], str]:
        """Lines that ask for less of a kind of item compile here, without a model; the rest go to it together."""
        less = {line: found for line in [*view_lines, *disliked] if (found := less_rule(line))}
        rules, judgments, summary = self.compile_other_rules(
            as_bullets([line for line in view_lines if line not in less]), as_bullets([line for line in disliked if line not in less]), likes, sources
        )
        asked = {judgment.name: judgment for judgment in [*judgments, *(judgment for _, judgment in less.values())]}
        return [*rules, *(rule for rule, _ in less.values())], [asked[name] for name in sorted(asked)], " ".join(part for part in (summary, *less) if part)

    def pinned_text(self, view_id: str, view_text: str) -> str:
        """The view's file with every rule line that names its end in passing ("tonight") carrying the end written
        out instead. The file is saved when a line changed: the end is in plain sight and reading the file again
        never moves it."""
        now = self.clock().astimezone()
        lines = view_text.split("\n")
        in_rules = changed = False
        # Rules are bullet lines, or plain lines when the section has no bullet at all.
        bulleted = any(BULLET.match(line) for line in section_text(parse_sections(view_text)[1], "rules").splitlines())
        for number, line in enumerate(lines):
            if line.startswith("## "):
                in_rules = line[3:].strip().lower() == "rules"
                continue
            found = BULLET.match(line) if bulleted else PLAIN_LINE.match(line)
            if in_rules and found is not None and (pinned := timed(found.group(2), now)[2]) != found.group(2):
                lines[number], changed = f"{found.group(1)}{pinned}", True
        if not changed:
            return view_text
        write_atomic(self.paths.views / f"{view_id}.md", "\n".join(lines))
        return "\n".join(lines)

    def compile_other_rules(self, rules_text: str, dislikes: str, likes: str, sources: list[SourceRef]) -> tuple[list[Rule], list[Judgment], str]:
        if not (bullets(likes) or bullets(dislikes)):
            lines = bullets(rules_text)
            if not lines:
                return [], [], ""
            if len(lines) == 1:
                rule = quick_filter(lines[0])
                if rule:
                    return [rule], [], lines[0]
        prompt = rules_prompt(rules_text, likes, dislikes, source_ids(sources))
        draft = self.gateway.complete_json("fast", "compile_rules", prompt, True, RulesDraft)
        rules, judgments = usable_rules(draft.rules, draft.judgments)
        return rules, judgments, draft.summary.strip()
