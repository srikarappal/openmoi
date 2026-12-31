"""The receipt: what your sources showed you today, what passed your rules and what each rule took, in counts."""

import time
from datetime import UTC, datetime, timedelta

from moi_brain.compile import Condition, Rule
from moi_brain.items import Item
from moi_brain.mirror import DayCount, HiddenCount, day_counts

NOW = datetime.now(UTC)
NO_POLITICS = Rule(do="hide", when=Condition(field="topic", op="eq", value="politics"))
NO_SPORTS = Rule(do="hide", when=Condition(field="topic", op="eq", value="sports"))


def midnight() -> datetime:
    """The start of today on the clock the test runs by (the suite sets its own zone)."""
    return NOW.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)


def item_of(number: int, topics: list[str], fetched_at: datetime | None = None) -> Item:
    return Item(item_id=f"i{number}", source_id="rss:x", native_id=str(number), url=f"https://x.example/{number}", kind="article", title=f"Item {number}", topics=topics, tagged=True, fetched_at=fetched_at or midnight() + timedelta(seconds=number))


def record(native: str, title: str, at: datetime) -> dict:
    return {"native_id": native, "url": f"https://x.example/{native}", "title": title, "published_at": at.isoformat()}


def settled(client, view_id: str = "news") -> dict:
    deadline = time.monotonic() + 10
    while True:
        page = client.post(f"/view/{view_id}", json={}).json()
        if not page["refreshing"] or time.monotonic() > deadline:
            return page
        time.sleep(0.05)


def test_today_is_counted_from_midnight_on_your_clock_rule_by_rule():
    items = [item_of(1, ["politics"]), item_of(2, ["politics", "sports"]), item_of(3, ["science"]), item_of(4, []), item_of(5, ["politics"], midnight() - timedelta(hours=3))]
    today, hidden = day_counts(items, [NO_POLITICS, NO_SPORTS, Rule(do="pin", when=Condition(field="topic", op="eq", value="science"))], NOW, None, "news")
    # Four came today; two passed. An item two rules take counts for each of them.
    assert today == DayCount(listed=4, passed=2)
    assert hidden == [HiddenCount(rule="topic politics", count=2, view_id="news"), HiddenCount(rule="topic sports", count=1, view_id="news")]
    # A rule that took nothing is not listed, and one that ended takes nothing.
    ended = NO_POLITICS.model_copy(update={"until": NOW - timedelta(minutes=1)})
    assert day_counts(items, [ended, NO_SPORTS, Rule(do="hide", when=Condition(field="topic", op="eq", value="crypto"))], NOW, None) == (DayCount(listed=4, passed=3), [HiddenCount(rule="topic sports", count=1)])
    assert day_counts([], [NO_POLITICS], NOW, None) == (DayCount(), [])


def test_a_view_page_and_the_mirror_carry_today_s_receipt(client, paths):
    (paths.views / "news.md").write_text("# News\n\n## Sources\n* RSS: https://x.example/rss\n\n## Rules\n* No politics.\n")
    client.post("/ingest", json={"source_id": "rss:x", "records": [record("p1", "Senate debates the election budget", NOW), record("p2", "Election results are in", NOW), record("b1", "Local bakery wins national prize", NOW)]})
    page = settled(client)
    assert [entry["item"]["title"] for entry in page["items"]] == ["Local bakery wins national prize"]
    assert page["today"] == {"listed": 3, "kept": 0, "passed": 1}
    assert page["hidden"] == [{"rule": "topic politics", "count": 2, "view_id": "news"}]
    mirror = client.get("/mirror", params={"days": 7}).json()
    assert mirror["today"]["listed"] >= 3 and mirror["today"]["kept"] >= 1
    assert {"rule": "topic politics", "count": 2, "view_id": "news"} in mirror["hidden"]
    # A view with no hide rule has nothing to list.
    (paths.views / "plain.md").write_text("# Plain\n\n## Sources\n* RSS: https://x.example/rss\n")
    plain = settled(client, "plain")
    assert plain["today"]["listed"] == 3 and plain["today"]["passed"] == 3 and plain["hidden"] == []
