"""Lens files: the default lens plus numbered generated versions per view."""

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel

from moi_brain.fields import DETAIL_ENTRY
from moi_brain.files import write_atomic

# The first onboarding release froze a complete copy of the stock lens. Only exact copies follow updates.
ORIGINAL_TEMPLATE = "c3f934c355fa983535f8c121d798bc525de5f7b3cb09512940fb1c84720377a3"
STOCK_BODY = re.compile(r'<body data-layout="(list|grid)"(?: data-details="[a-z0-9_= ]+"| data-weight)?>')
# The first onboarding release marked its one detail with an attribute of its own.
FIRST_DETAIL = (" data-weight", ' data-details="weight_text"')
SITE_PREFIX = "site_"
LENS_KINDS = ("feed", "article", "listing")


class LensPointer(BaseModel):
    """Which version is live and which layout text the live lens was made for."""

    version: int = 0
    layout_hash: str | None = None


def lens_key(view_id: str, kind: str) -> str:
    """The folder of a view's lens; "@" cannot appear in a view id, so feed_article and feed@article never meet."""
    return view_id if kind == "feed" else f"{view_id}@{kind}"


def form_lens_key(view_id: str, kind: str, name: str) -> str:
    """The folder of the lens that draws a view in an open form (a newspaper, a table): feed@as_newspaper. No lens
    kind starts with "as_", so a form never meets a kind."""
    return f"{lens_key(view_id, kind)}@as_{name}"


class LensStore:
    def __init__(self, default_path: Path, lenses_dir: Path):
        self.default_path = default_path
        self.lenses_dir = lenses_dir
        self.move_old_folders()

    def move_old_folders(self) -> None:
        """Mine lenses used to live in site_<domain>_<kind>; they move to the folder lens_key names now."""
        for kind in LENS_KINDS[1:]:
            for folder in self.lenses_dir.glob(f"{SITE_PREFIX}*_{kind}"):
                target = self.lenses_dir / lens_key(folder.name.removesuffix(f"_{kind}"), kind)
                if folder.is_dir() and not target.exists():
                    folder.rename(target)

    def pointer(self, key: str) -> LensPointer:
        try:
            return LensPointer.model_validate_json((self.lenses_dir / key / "current.json").read_text())
        except (OSError, ValueError):
            return LensPointer()

    def html(self, key: str) -> str:
        version = self.pointer(key).version
        path = self.lenses_dir / key / f"v{version}.html"
        if not version or not path.exists():
            return self.default_path.read_text()
        html = path.read_text()
        body = STOCK_BODY.search(html)
        if not body:
            return html
        # A stock version needs only its display options. Never rebase a user designed lens.
        if html == body.group() or hashlib.sha256(STOCK_BODY.sub("<body>", html, count=1).encode()).hexdigest() == ORIGINAL_TEMPLATE:
            return self.default_path.read_text().replace("<body>", body.group().replace(*FIRST_DETAIL), 1)
        return html

    def save_default(self, key: str, layout: str, layout_hash: str, details: tuple[str, ...] = ()) -> int:
        """A stock version: the layout and the details each card shows, as the fields declare them."""
        if layout not in ("list", "grid") or not all(DETAIL_ENTRY.fullmatch(entry) for entry in details):
            raise ValueError("Unknown default layout")
        attribute = f' data-details="{" ".join(details)}"' if details else ""
        return self.save(key, f'<body data-layout="{layout}"{attribute}>', layout_hash)

    def versions(self, key: str) -> list[int]:
        return sorted(int(path.stem[1:]) for path in (self.lenses_dir / key).glob("v*.html") if path.stem[1:].isdigit())

    def save(self, key: str, html: str, layout_hash: str) -> int:
        """Store html as the next version and make it live."""
        folder = self.lenses_dir / key
        folder.mkdir(parents=True, exist_ok=True)
        version = max(self.versions(key), default=0) + 1
        write_atomic(folder / f"v{version}.html", html)
        self.write_pointer(key, LensPointer(version=version, layout_hash=layout_hash))
        return version

    def rollback(self, key: str, layout_hash: str) -> int:
        """Make the version before the live one current; 0 means back to the default lens."""
        current = self.pointer(key).version
        earlier = [version for version in self.versions(key) if version < current]
        version = max(earlier, default=0)
        self.write_pointer(key, LensPointer(version=version, layout_hash=layout_hash))
        return version

    def is_stale(self, key: str, layout: str, layout_hash: str) -> bool:
        """A non empty layout that the live lens was not made for."""
        return bool(layout.strip()) and self.pointer(key).layout_hash != layout_hash

    def write_pointer(self, key: str, pointer: LensPointer) -> None:
        write_atomic(self.lenses_dir / key / "current.json", json.dumps(pointer.model_dump(), indent=2))
