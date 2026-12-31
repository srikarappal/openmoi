"""The library: other people's view files to browse, take whole, take one rule from and follow as they change.

A library is an index (a list of files, with who wrote each and what it is for) and the files it names. openMoi ships
one; a second may be named in settings by its https address. A file from a library is untrusted text and is handled as
any shared view: only a view's own sections are kept and nothing is written before you confirm.
"""

import re
from datetime import datetime

from pydantic import BaseModel, Field, ValidationError

from moi_brain.md import BULLET, bullets, parse_sections, replace_section, section_text

MAX_ENTRIES = 200
NAME = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}$")
FILE_NAME = re.compile(r"^[a-z0-9][a-z0-9_]{0,39}\.md$")


class LibraryEntry(BaseModel):
    name: str
    title: str
    by: str = ""
    about: str = ""
    # A file shipped with openMoi, by its name in the library folder; else the https address of the file.
    file: str = ""
    url: str = ""


class LibraryIndex(BaseModel):
    entries: list[LibraryEntry] = Field(default_factory=list)


class Followed(BaseModel):
    """A library file you took: the view it became and its text as it was then, to tell later what changed."""

    name: str
    view_id: str
    text: str
    taken_at: datetime


class LibraryRow(BaseModel):
    """One file of the library as it is listed: what it is, and where you stand with it."""

    name: str
    title: str
    by: str = ""
    about: str = ""
    # The view of yours it became, when you took it.
    view_id: str = ""
    # Rules it gained and lost since you took it.
    added: list[str] = Field(default_factory=list)
    removed: list[str] = Field(default_factory=list)


def read_index(text: str) -> list[LibraryEntry]:
    """An index's entries that have a usable name and a place to read the file from, the first of each name; anything
    else is left out, and an index that cannot be read has none."""
    try:
        index = LibraryIndex.model_validate_json(text)
    except ValidationError:
        return []
    kept: dict[str, LibraryEntry] = {}
    for entry in index.entries:
        if NAME.fullmatch(entry.name) and (FILE_NAME.fullmatch(entry.file) or entry.url.startswith("https://")):
            kept.setdefault(entry.name, entry)
    return list(kept.values())[:MAX_ENTRIES]


def rule_lines(text: str) -> list[str]:
    """The rules of a view's text, one a line, as written."""
    _, sections = parse_sections(text)
    return bullets(section_text(sections, "rules"))


def rule_key(line: str) -> str:
    """A rule as compared: case, spacing and a last full stop do not make two rules of one."""
    return " ".join(line.lower().split()).rstrip(".")


def rule_changes(before: str, now: str) -> tuple[list[str], list[str]]:
    """The rules a file gained and the rules it lost between two of its texts."""
    old = {rule_key(line): line for line in rule_lines(before)}
    new = {rule_key(line): line for line in rule_lines(now)}
    return [line for key, line in new.items() if key not in old], [line for key, line in old.items() if key not in new]


def with_rules(view_text: str, added: list[str], removed: list[str] | None = None) -> str:
    """A view's text with rules added at the end of its Rules and others taken out of them. A rule the view has
    already is not added twice; the rest of the file is left as it is."""
    _, sections = parse_sections(view_text)
    gone = {rule_key(line) for line in removed or []}
    kept = [line for line in section_text(sections, "rules").splitlines() if not ((found := BULLET.match(line)) and rule_key(found.group(1)) in gone)]
    have = {rule_key(found.group(1)) for line in kept if (found := BULLET.match(line))}
    new: list[str] = []
    for line in added:
        if rule_key(line) not in have:
            have.add(rule_key(line))
            new.append(f"* {line}")
    return replace_section(view_text, "Rules", "\n".join([*kept, *new]))


def changes_words(added: list[str], removed: list[str]) -> str:
    """What changed, in a few words: "2 rules added, 1 taken out"."""
    parts = [f"{len(added)} {'rule' if len(added) == 1 else 'rules'} added"] if added else []
    if removed:
        parts.append(f"{len(removed)} taken out")
    return ", ".join(parts)
