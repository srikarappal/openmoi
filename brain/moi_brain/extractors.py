"""Extractor specs: the JSON programs that turn a page into raw records."""

import re
from fnmatch import fnmatch
from operator import attrgetter
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, Field

from moi_brain.actions import ActionAnchor
from moi_brain.files import write_atomic

UNSAFE_NAME = re.compile(r"[^\w.]+")


class FieldRule(BaseModel):
    select: str
    take: str = "text"
    transform: str | None = None
    optional: bool = False
    nth: int = 0
    # Tried when this rule finds nothing: a post's picture may be a photo, a video's poster or a link card's image.
    otherwise: "FieldRule | None" = None


class Pagination(BaseModel):
    kind: Literal["none", "scroll"] = "none"
    step_px: int = 900


class ExtractorSpec(BaseModel):
    domain: str
    path_pattern: str = "/"
    page_type: str = "listing"
    version: int = 1
    start_url: str | None = None
    item_root: str
    native_id: FieldRule | None = None
    fields: dict[str, FieldRule]
    pagination: Pagination = Field(default_factory=Pagination)
    # Where each action's control is on this kind of page, for the action executor.
    action_anchors: dict[str, ActionAnchor] = Field(default_factory=dict)


def page_domain(url: str) -> str:
    return (urlparse(url).hostname or "").removeprefix("www.")


def looks_like_id(segment: str) -> bool:
    return any(character.isdigit() for character in segment) or len(segment) > 24


def path_pattern_for(url: str) -> str:
    """One spec per kind of page: '/' for a home page, else up to two path segments as a glob.

    /s?k=lamp becomes /s*, /r/python/top becomes /r/python* and an id like segment is globbed,
    so /dp/B0001 becomes /dp*.
    """
    segments = [segment for segment in urlparse(url).path.split("/") if segment]
    if not segments:
        return "/"
    kept = segments[:1] + [segment for segment in segments[1:2] if not looks_like_id(segment)]
    return f"/{'/'.join(kept)}*"


def spec_matches(spec: ExtractorSpec, url: str) -> bool:
    path = urlparse(url).path or "/"
    return spec.domain == page_domain(url) and fnmatch(path, spec.path_pattern)


def newest(specs: list[ExtractorSpec]) -> ExtractorSpec | None:
    return max(specs, key=attrgetter("version"), default=None)


def spec_file_name(spec: ExtractorSpec) -> str:
    key = UNSAFE_NAME.sub("_", f"{spec.domain}_{spec.path_pattern}").strip("_")
    return f"{key}.v{spec.version}.json"


def readable_spec(path: Path) -> ExtractorSpec | None:
    try:
        return ExtractorSpec.model_validate_json(path.read_text())
    except (OSError, ValueError):
        return None


class ExtractorStore:
    """Handwritten specs ship with the app; generated specs live in .moi/extractors with numbered versions."""

    def __init__(self, builtin_dir: Path, generated_dir: Path, pack_dir: Path | None = None):
        self.builtin_dir = builtin_dir
        self.generated_dir = generated_dir
        self.pack_dir = pack_dir

    def specs(self) -> list[ExtractorSpec]:
        """Every readable spec: shipped, from the installed pack, then generated; a damaged file is skipped (the page's
        spec is made again when needed)."""
        pack = sorted(self.pack_dir.glob("*.json")) if self.pack_dir else []
        paths = [*sorted(self.builtin_dir.glob("*.json")), *pack, *sorted(self.generated_dir.glob("*.json"))]
        return [spec for spec in (readable_spec(path) for path in paths) if spec]

    def for_page_type(self, domain: str, page_type: str) -> ExtractorSpec | None:
        return newest([spec for spec in self.specs() if spec.domain == domain and spec.page_type == page_type])

    def for_url(self, url: str) -> ExtractorSpec | None:
        return newest([spec for spec in self.specs() if spec_matches(spec, url)])

    def versions(self, url: str) -> list[ExtractorSpec]:
        """Every spec for this page, newest first."""
        return sorted((spec for spec in self.specs() if spec_matches(spec, url)), key=attrgetter("version"), reverse=True)

    def save(self, spec: ExtractorSpec) -> ExtractorSpec:
        """Store a spec as the next version for its domain and path pattern."""
        same_key = [known for known in self.specs() if (known.domain, known.path_pattern) == (spec.domain, spec.path_pattern)]
        current = newest(same_key)
        saved = spec.model_copy(update={"version": current.version + 1 if current else 1})
        write_atomic(self.generated_dir / spec_file_name(saved), saved.model_dump_json(indent=2))
        return saved
