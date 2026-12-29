"""How much of this Mac openMoi takes and how long it keeps what it read: the numbers behind the Keep setting.

Nothing is deleted unless you choose a number of days. The sizes are estimates from your own pace: how many items a
day came in over the last two weeks and what one costs on disk with its search index and vector.
"""

from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel

from moi_brain.config import KeepDays

PACE_WINDOW = timedelta(days=14)
# What one item costs on disk before a store holds enough of them to measure its own.
TYPICAL_ITEM_BYTES = 6_000
MEASURED_FROM = 50


class KeepChoice(BaseModel):
    """One stop of the Keep setting."""

    days: KeepDays | None
    # About what the items take with this choice: a year from now when nothing is deleted, else once the days are full.
    settles_at: int
    # Items choosing it deletes right away.
    removes: int


class StorageReport(BaseModel):
    keep_days: KeepDays | None
    # What openMoi read from your sites and apps, the audio and video it made for you and the rest of its folder.
    read_bytes: int
    made_bytes: int
    other_bytes: int
    items: int
    # Items no choice deletes: the ones you opened or saved and your own history.
    held: int
    oldest: datetime | None
    # About what a day of reading adds.
    bytes_a_day: int
    choices: list[KeepChoice]


class Kept(BaseModel):
    """What changing the Keep setting did: how many items it deleted there and then, and the report after."""

    removed: int
    report: StorageReport


def folder_bytes(folder: Path) -> int:
    """The size of every file under a folder; one that goes away while counting counts for nothing."""
    total = 0
    for path in folder.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def pace(read_bytes: int, items: int, recent: int, oldest: datetime | None, now: datetime) -> tuple[float, float]:
    """Items a day over the pace window (or since the first one, when that is sooner) and the bytes one takes."""
    item_bytes = read_bytes / items if items >= MEASURED_FROM else float(TYPICAL_ITEM_BYTES)
    days = min(PACE_WINDOW, now - oldest) / timedelta(days=1) if oldest else 0.0
    return recent / max(days, 1.0), item_bytes


def settles_at(days: int | None, read_bytes: int, held: int, items_a_day: float, item_bytes: float) -> int:
    """About what the items take: a year from now when nothing is deleted, else the kept days plus what is never deleted."""
    if days is None:
        return round(read_bytes + items_a_day * item_bytes * 365)
    return round((held + items_a_day * days) * item_bytes)
