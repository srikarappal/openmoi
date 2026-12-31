"""Piles: a view grouped by topic or by person at a touch, each group saying what it holds ("3 posts from 3 sites"),
with nothing written to the view's file."""

import time
from datetime import UTC, datetime, timedelta

from moi_brain.brain import group_notes
from moi_brain.items import Item, ViewItem

NOW = datetime.now(UTC)


def entry(number: int, source_id: str, group: str | None) -> ViewItem:
    item = Item(item_id=f"i{number}", source_id=source_id, native_id=str(number), url=f"https://x.example/{number}", kind="post", title=f"Item {number}", fetched_at=NOW)
    return ViewItem(item=item, group=group)


def record(native: str, title: str, minutes: int, author: str = "") -> dict:
    return {"native_id": native, "url": f"https://x.example/{native}", "title": title, "published_at": (NOW - timedelta(minutes=minutes)).isoformat(), **({"author_name": author} if author else {})}


def settled(client, view_id: str = "news") -> dict:
    deadline = time.monotonic() + 10
    while True:
        page = client.post(f"/view/{view_id}", json={}).json()
        if not page["refreshing"] or time.monotonic() > deadline:
            return page
        time.sleep(0.05)


def groups(page: dict) -> list[tuple[str | None, str, str]]:
    return [(entry["group"], entry["group_note"], entry["item"]["title"]) for entry in page["items"]]


def test_the_first_card_of_a_group_says_what_the_group_holds():
    page = [entry(1, "x", "Maya Chen"), entry(2, "rss:blog", "Maya Chen"), entry(3, "youtube:UC1", "Maya Chen"), entry(4, "x", "Sam Lee"), entry(5, "x", None)]
    noted = group_notes(page)
    assert [item.group_note for item in noted] == ["3 posts from 3 sites", "", "", "1 post from 1 site", ""]
    # A page with no groups is left as it is.
    plain = [entry(1, "x", None), entry(2, "x", None)]
    assert group_notes(plain) == plain


def test_a_view_is_piled_by_topic_or_person_at_a_touch_and_goes_back(client, paths):
    (paths.views / "news.md").write_text("# News\n\n## Sources\n* RSS: https://a.example/rss\n* RSS: https://b.example/rss\n")
    client.post("/ingest", json={"source_id": "rss:a", "records": [record("a1", "Senate debates the election budget", 1, "Maya Chen"), record("a2", "A tour of the new space telescope images", 4, "Sam Lee")]})
    client.post("/ingest", json={"source_id": "rss:b", "records": [record("b1", "Election results are in", 2, "Maya Chen"), record("b2", "Local bakery wins national prize", 3, "Sam Lee")]})
    page = settled(client)
    assert page["piled"] == "" and all(group is None and note == "" for group, note, _ in groups(page))
    assert client.post("/pile", json={"view_id": "news", "by": "topic"}).json() == {"piled": "topic"}
    piled = settled(client)
    assert piled["piled"] == "topic"
    by_topic = {group: note for group, note, _ in groups(piled) if note}
    assert by_topic["politics"] == "2 posts from 2 sites"
    # Each pile's items are together, in the order their best item comes.
    labels = [group for group, _, _ in groups(piled)]
    assert labels == sorted(labels, key=labels.index)
    assert client.post("/pile", json={"view_id": "news", "by": "person"}).json() == {"piled": "person"}
    by_person = {group: note for group, note, _ in groups(settled(client)) if note}
    assert any(note == "2 posts from 2 sites" for note in by_person.values()) and len(by_person) == 2
    # The file is untouched, and asking for none gives the view back as it comes.
    assert "group" not in (paths.views / "news.md").read_text().lower()
    assert client.post("/pile", json={"view_id": "news", "by": ""}).json() == {"piled": ""}
    assert all(group is None for group, _, _ in groups(settled(client)))
    assert client.post("/pile", json={"view_id": "news", "by": "price"}).status_code == 422
