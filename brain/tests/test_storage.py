"""The Keep setting: nothing openMoi read is deleted unless you choose a number of days. The storage report says
what it takes on disk, what each choice would hold and what it would delete."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from conftest import wait_until_refreshed

from moi_brain.config import KEEP_CHOICES, Settings
from moi_brain.items import Event, normalize
from moi_brain.storage import MEASURED_FROM, TYPICAL_ITEM_BYTES, folder_bytes, pace, settles_at
from moi_brain.store import Store

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)


def aged(native_id: str, days_old: float, source_id: str = "rss:a", now: datetime = NOW, text: str = ""):
    """An item a source listed days_old days ago and never since."""
    record = {"native_id": native_id, "url": f"https://example.com/{source_id}/{native_id}", "title": f"title {native_id}", "text": text}
    return normalize(source_id, record, now - timedelta(days=days_old))


def refresh(client) -> None:
    """One whole refresh of the feed view, which is when what passed the days chosen is dropped."""
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)


def rows(store: Store, table: str) -> int:
    return store.connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_each_choice_of_days_takes_only_what_is_older(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    store.upsert_items([aged("week", 10), aged("month", 40), aged("season", 100), aged("today", 0)])
    assert [store.expirable(NOW, timedelta(days=days)) for days in (90, 60, 30, 7)] == [1, 1, 2, 3]
    assert store.expire(NOW, timedelta(days=60)) == 1
    assert sorted(item.native_id for item in store.items_for_sources(["rss:a"], NOW - timedelta(days=365))) == ["month", "today", "week"]


def test_what_you_opened_or_saved_and_your_own_history_is_never_taken(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    opened, saved, history, plain = aged("opened", 400), aged("saved", 400), aged("mine", 400, "history:facebook"), aged("plain", 400)
    store.upsert_items([opened, saved, history, plain])
    store.add_events([Event(view_id="feed", item_id=opened.item_id, event_kind="open")], NOW)
    store.add_to_collection("Read later", saved.item_id, NOW)
    assert store.kept(NOW - timedelta(days=14)) == (4, 3, 0, NOW - timedelta(days=400))
    assert store.expirable(NOW, timedelta(days=7)) == 1
    assert store.expire(NOW, timedelta(days=7)) == 1
    assert store.get_item(plain.item_id) is None
    assert all(store.get_item(item.item_id) for item in (opened, saved, history))


def test_what_belongs_to_a_deleted_item_goes_with_it(tmp_path):
    store = Store(tmp_path / "db.sqlite")
    old, fresh = aged("old", 40), aged("fresh", 1)
    store.upsert_items([old, fresh])
    store.save_vectors({old.item_id: ("hash", b"\x01"), fresh.item_id: ("hash", b"\x02")})
    store.add_mentions("shop:store", {old.item_id: ["a kettle"], fresh.item_id: ["a lamp"]}, NOW)
    assert [rows(store, table) for table in ("items_search", "vectors", "entity_links", "mention_checks")] == [2, 2, 2, 2]
    assert store.expire(NOW, timedelta(days=30)) == 1
    assert [rows(store, table) for table in ("items_search", "vectors", "entity_links", "mention_checks")] == [1, 1, 1, 1]
    assert [item.item_id for item, _ in store.search("title", 5)] == [fresh.item_id]


def test_compacting_gives_the_deleted_space_back(tmp_path):
    db = tmp_path / "db.sqlite"
    store = Store(db)
    store.upsert_items([aged(f"old{index}", 40, text="word " * 400) for index in range(300)])
    store.compact()
    full, used = db.stat().st_size, store.used_bytes()
    assert used == full
    assert store.expire(NOW, timedelta(days=30)) == 300
    # Deleted rows leave their pages free inside the file until it is compacted.
    assert store.used_bytes() < used / 3 and db.stat().st_size >= full
    store.compact()
    assert db.stat().st_size < full / 3 and db.stat().st_size == store.used_bytes()
    assert store.upsert_items([aged("after", 0)])


def test_the_pace_is_measured_from_your_own_store_once_it_holds_enough():
    oldest = NOW - timedelta(days=100)
    assert pace(1_000_000, 500, 140, oldest, NOW) == (10.0, 2000.0)
    # Under two weeks on record: the days there are.
    assert pace(1_000_000, 500, 20, NOW - timedelta(days=4), NOW) == (5.0, 2000.0)
    assert pace(1_000_000, MEASURED_FROM - 1, 7, NOW - timedelta(hours=3), NOW) == (7.0, TYPICAL_ITEM_BYTES)
    assert pace(40_000, 0, 0, None, NOW) == (0.0, TYPICAL_ITEM_BYTES)


def test_forever_grows_by_a_year_of_reading_and_days_hold_near_their_window():
    assert settles_at(None, 1_000_000, 50, 10.0, 2000.0) == 1_000_000 + 10 * 2000 * 365
    assert settles_at(30, 1_000_000, 50, 10.0, 2000.0) == (50 + 300) * 2000
    assert [settles_at(days, 5_000_000, 0, 100.0, 6000.0) for days in (90, 60, 30, 7)] == [54_000_000, 36_000_000, 18_000_000, 4_200_000]


def test_folder_sizes_count_every_file_below(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "one.mp4").write_bytes(b"x" * 1000)
    (tmp_path / "a" / "b" / "two.m4a").write_bytes(b"x" * 234)
    assert folder_bytes(tmp_path) == 1234
    assert folder_bytes(tmp_path / "missing") == 0


def test_settings_saved_before_the_choice_existed_keep_forever():
    assert Settings.model_validate_json("{}").keep_days is None
    assert KEEP_CHOICES == (None, 90, 60, 30, 7)


def test_nothing_is_deleted_unless_you_choose_days(client, brain):
    now = datetime.now(UTC)
    ancient = aged("ancient", 400, now=now)
    brain.store.upsert_items([ancient])
    refresh(client)
    assert brain.store.get_item(ancient.item_id) is not None
    report = client.get("/storage").json()
    assert report["keep_days"] is None
    assert [choice["days"] for choice in report["choices"]] == [None, 90, 60, 30, 7]
    assert [choice["removes"] for choice in report["choices"]] == [0, 1, 1, 1, 1]
    assert report["items"] >= 1 and report["read_bytes"] > 0 and report["oldest"].startswith(f"{now - timedelta(days=400):%Y-%m-%d}")
    # Forever is the size now plus a year at your pace; no choice of days is said to hold more than forever does.
    forever, *windows = [choice["settles_at"] for choice in report["choices"]]
    assert forever >= report["read_bytes"] and windows == sorted(windows, reverse=True) and forever >= windows[0]


def test_choosing_days_deletes_now_and_from_then_on_and_forever_stops_it(client, brain, paths):
    now = datetime.now(UTC)
    old, recent = aged("old", 45, now=now), aged("recent", 20, now=now)
    brain.store.upsert_items([old, recent])
    kept = client.post("/storage", json={"keep_days": 30}).json()
    report = kept["report"]
    assert kept["removed"] == 1 and report["keep_days"] == 30 and json.loads(paths.settings_file.read_text())["keep_days"] == 30
    assert brain.store.get_item(old.item_id) is None and brain.store.get_item(recent.item_id) is not None
    assert [choice["removes"] for choice in report["choices"]] == [0, 0, 0, 0, 1]
    # From then on every refresh drops what has passed the days chosen.
    late = aged("late", 31, now=now)
    brain.store.upsert_items([late])
    refresh(client)
    assert brain.store.get_item(late.item_id) is None
    # Back to forever: nothing more goes. What went stays gone.
    forever = client.post("/storage", json={"keep_days": None}).json()
    assert forever["removed"] == 0 and forever["report"]["keep_days"] is None
    again = aged("again", 500, now=now)
    brain.store.upsert_items([again])
    refresh(client)
    assert brain.store.get_item(again.item_id) is not None and brain.store.get_item(old.item_id) is None


@pytest.mark.parametrize("asked", [45, 0, -7, "30", 1.5])
def test_only_the_days_offered_are_accepted(client, brain, asked):
    assert client.post("/storage", json={"keep_days": asked}).status_code == 422
    assert brain.gateway.settings.keep_days is None


def test_the_report_counts_what_you_made_apart_from_what_was_read(client, paths):
    made = paths.renditions / "feed"
    made.mkdir(parents=True)
    (made / "20261228_film.mp4").write_bytes(b"x" * 5000)
    report = client.get("/storage").json()
    assert report["made_bytes"] == 5000 and report["read_bytes"] > 0 and report["other_bytes"] > 0
    assert client.get("/overview/feed").json()["storage"]["made_bytes"] == 5000
