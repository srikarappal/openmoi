"""How long it takes to get from where an item is to a place of yours (your desk, home, a school): asked of Apple
Maps on this Mac, once for each pair of places.

Your places are lines of memory/places.md ("* desk: 525 Market St, San Francisco"). A rule names one in plain words
("the commute to my desk"); the tagging pass reads where each item is and the minutes come from the Mac helper.
Nothing leaves this Mac but the two places, to Apple Maps.
"""

import json
import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from moi_brain.apps import AppError, MacHelper
from moi_brain.files import read_json, write_atomic

By = Literal["driving", "transit", "walking"]
PLACE_LINE = re.compile(r"^\s*[*-]\s*([^:]{1,40}):\s*(.+?)\s*$")
PLACE_NAME = re.compile(r"^[a-z][a-z0-9 ]{0,39}$")
# Words that read as an address by themselves: a street number, or a place and its town.
ADDRESS = re.compile(r"\d|,")
TRAVEL_TIMEOUT = 30.0
MAX_KEPT = 5000
HEADING = "# Places\n\nPlaces of yours that rules may name: the commute to my desk, the walk from home.\n\n"


def places(text: str) -> dict[str, str]:
    """Your places by name, in small letters, from the lines of places.md."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        match = PLACE_LINE.match(line)
        if match:
            found[match.group(1).strip().lower()] = match.group(2)
    return found


def with_place(text: str, name: str, address: str) -> str:
    """places.md with one place set: its line replaced, or added at the end."""
    kept = [line for line in text.splitlines() if not ((match := PLACE_LINE.match(line)) and match.group(1).strip().lower() == name)]
    body = "\n".join(kept).rstrip()
    return f"{body or HEADING.rstrip()}\n* {name}: {address}\n"


def destination(to: str, known: dict[str, str]) -> str | None:
    """Where a rule's words lead: a place of yours named in them ("my desk"), else the words themselves when they
    read as an address; None when there is no telling."""
    lowered = to.lower()
    for name, address in known.items():
        if re.search(rf"\b{re.escape(name)}\b", lowered):
            return address
    return to.strip() if ADDRESS.search(to) else None


class Travel:
    """Minutes between two places, from Apple Maps through the Mac helper, kept so each pair is asked once."""

    def __init__(self, mac: MacHelper, places_text: Callable[[], str], kept_file: Path):
        self.mac = mac
        self.places_text = places_text
        self.kept_file = kept_file
        self.lock = threading.Lock()
        # Why the last ask got no answer (the helper is missing, too old or offline); empty while it answers.
        self.problem = ""
        kept = read_json(kept_file, {})
        self.kept: dict[str, float | None] = kept if isinstance(kept, dict) else {}

    def target(self, to: str) -> str:
        """Where a rule's words lead now; empty when they name no place of yours and are no address either."""
        return destination(to, places(self.places_text())) or ""

    def minutes(self, place: str, to: str, by: str) -> float | None:
        """Minutes from a place an item names to a place of yours; None when either cannot be found. A pair Apple
        Maps knows no way between is kept as that; a helper that is missing or offline is asked again later."""
        target = self.target(to)
        if not target or not place.strip():
            return None
        key = f"{by}|{place.strip().lower()}|{target.lower()}"
        with self.lock:
            if key in self.kept:
                return self.kept[key]
        try:
            found = self.mac.run("travel", {"from": place.strip(), "to": target, "by": by}, TRAVEL_TIMEOUT)
            minutes: float | None = float(found["minutes"])
        except AppError as error:
            if error.kind != "not_found":
                self.problem = str(error) or error.kind
                return None
            minutes = None
        except (KeyError, TypeError, ValueError):
            self.problem = "the Mac helper answered something that is no travel time"
            return None
        self.problem = ""
        with self.lock:
            if len(self.kept) >= MAX_KEPT:
                self.kept.pop(next(iter(self.kept)))
            self.kept[key] = minutes
            write_atomic(self.kept_file, json.dumps(self.kept))
        return minutes
