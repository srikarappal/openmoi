"""Integration: the HTTP API with real files, SQLite and the fake outside world."""

import threading
from datetime import datetime, timedelta
from functools import partial
from unittest.mock import Mock

import httpx
from conftest import TOKEN, wait_until_refreshed
from fastapi.testclient import TestClient

from moi_brain.api import create_app
from moi_brain.brain import FEED_INTERVAL, SEEN_KEEP, Brain, utc_now
from moi_brain.feeds import FeedError
from moi_brain.items import Event

X_RECORDS = [
    {"native_id": "1000", "url": "https://x.com/maya/status/1000", "author_name": "Maya R", "author_handle": "maya", "text": "Post number 0 from maya"},
    {"native_id": "1001", "url": "/bob/status/1001", "author_handle": "bob", "text": "Post number 1 from bob about the election"},
    {"native_id": "1002", "url": "https://x.com/no_words/status/1002"},
]


def page_ids(page: dict) -> list[str]:
    return [view_item["item"]["native_id"] for view_item in page["items"]]


class ExtractorStub:
    """Answers every extractor lookup with one spec."""

    def __init__(self, spec):
        self.spec = spec

    def __call__(self, domain: str, page_type: str):
        return self.spec


def half_a_day_later() -> datetime:
    return utc_now() + SEEN_KEEP + timedelta(minutes=1)


def shown_item_ids(client: TestClient) -> list[str]:
    return [view_item["item"]["item_id"] for view_item in client.post("/view/feed", json={}).json()["items"]]


def test_token_is_required(brain):
    anonymous = TestClient(create_app(brain, TOKEN))
    assert anonymous.get("/health").status_code == 401
    assert anonymous.get("/health", headers={"x-moi-token": "wrong"}).status_code == 401
    health = anonymous.get("/health", headers={"x-moi-token": TOKEN}).json()
    assert health["status"] == "ok" and len(health["boot"]) == 32


def test_view_changes_wake_after_refresh_even_when_the_wait_starts_late(client):
    revision = client.post("/view/feed", json={}).json()["revision"]
    client.post("/refresh", json={"view_id": "feed"})
    page = wait_until_refreshed(client)
    assert page["revision"] > revision
    assert client.post("/changes", json={"revision": revision, "timeout_ms": 1000}).json() == page["revision"]
    assert client.post("/changes", json={"revision": page["revision"], "timeout_ms": 1}).json() == page["revision"]
    assert client.post("/changes", json={"revision": revision, "timeout_ms": 30001}).status_code == 422


def test_views_lists_the_feed(client):
    assert client.get("/views").json() == [{"view_id": "feed", "title": "Feed"}]


def test_refresh_returns_page_sources_and_reads_feeds_in_the_background(client):
    response = client.post("/refresh", json={"view_id": "feed"}).json()
    [x_source] = response["page_sources"]
    assert x_source["source_id"] == "x"
    assert x_source["start_url"] == "https://x.com/home"
    assert x_source["spec"]["item_root"] == "div[role='article']:has(> a[href*='/status/']), article[data-testid='tweet']"
    assert x_source["budget"] == {"page_loads": 1, "scroll_steps": 5, "min_step_interval_ms": 1500, "daily_steps": 200}
    page = wait_until_refreshed(client)
    sources = {view_item["item"]["source_id"] for view_item in page["items"]}
    assert sources == {"rss:tech", "rss:news", "youtube:veritasium"}
    native_ids = page_ids(page)
    assert native_ids.count("tech1") == 1
    assert "news1" in native_ids and "SHORT00001B" in native_ids
    assert page["caught_up"] is True
    assert page["summary"] == "Reading X, 1 YouTube channel and 2 RSS feeds."
    tech1 = next(view_item["item"] for view_item in page["items"] if view_item["item"]["native_id"] == "tech1")
    assert "utm_source" not in tech1["url"]


def test_recent_feeds_are_not_refetched_unless_forced(client, services):
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    count = len(services.requests)
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    assert len(services.requests) == count
    client.post("/refresh", json={"view_id": "feed", "force": True})
    wait_until_refreshed(client)
    assert len(services.requests) > count


def blocked_feed(released):
    assert released.wait(timeout=5)
    return []


def test_parallel_feed_jobs_share_work_and_publish_fast_results_first(brain):
    released = threading.Event()
    slow = Mock(side_effect=partial(blocked_feed, released))
    entry = ("rss:slow", "slow", slow)
    job = brain.queue_feed(entry, False, 0)
    try:
        assert job and brain.queue_feed(entry, True, 0) is job
        fast = brain.queue_feed(("rss:fast", "fast", list), False, 0)
        assert fast
        fast.result(timeout=3)
        assert brain.source_status[("rss:fast", "fast")] == "ok"
        assert not job.done()
    finally:
        released.set()
        job.result(timeout=3)
    assert slow.call_count == 1


def test_reading_history_prioritizes_feeds_and_failed_sources_back_off(brain):
    [item] = brain.store_records("rss:tech", [X_RECORDS[0]], tag_now=True)
    brain.record_events([Event(view_id="feed", item_id=item.item_id, event_kind="open")] * 2)
    assert brain.store.source_interest(utc_now() - timedelta(days=7))["rss:tech"] == 10
    key = ("rss:tech", "tech")
    brain.fetched_at[key] = utc_now() - FEED_INTERVAL
    assert brain.queue_feed((*key, list), False, 0) is None
    failed = brain.queue_feed((*key, Mock(side_effect=FeedError("offline"))), False, 10)
    assert failed
    failed.result(timeout=3)
    brain.fetched_at[key] -= FEED_INTERVAL
    assert brain.queue_feed((*key, list), False, 10) is None
    recovered = brain.queue_feed((*key, list), True, 10)
    assert recovered
    recovered.result(timeout=3)
    assert key not in brain.feed_failures


def test_slow_feed_rests_longer_until_a_fast_read(brain, monkeypatch):
    key = ("rss:tech", "tech")
    monkeypatch.setattr("moi_brain.brain.SLOW_FEED_SECONDS", 0)
    brain.refresh_source(key, list)
    brain.fetched_at[key] -= 2 * FEED_INTERVAL
    assert brain.queue_feed((*key, list), False, 10) is None
    monkeypatch.setattr("moi_brain.brain.SLOW_FEED_SECONDS", 5)
    brain.refresh_source(key, list)
    assert key not in brain.slow_feeds


def test_an_edit_replaces_only_changed_analysis_and_stale_answers_cannot_overwrite_it(brain, monkeypatch):
    tagging = Mock(wraps=brain.tagger.tag_batch)
    monkeypatch.setattr(brain.tagger, "tag_batch", tagging)
    original = X_RECORDS[0]
    [first] = brain.store_records("x", [original], tag_now=True)
    brain.store.add_mentions("shop", {first.item_id: ["camera"]}, utc_now())
    brain.store_records("x", [original], tag_now=True)
    assert not brain.store.unchecked_for_mentions([first.item_id], "shop")
    assert tagging.call_count == 1
    revised = {**original, "text": "This post now covers sourdough bread"}
    [updated] = brain.store_records("x", [revised], tag_now=True)
    assert updated.item_id == first.item_id
    assert brain.store.unchecked_for_mentions([first.item_id], "shop") == [first.item_id]
    assert not brain.store.mentions_of([first.item_id], "shop").get(first.item_id)
    assert tagging.call_count == 2
    brain.store.update_tags([first.model_copy(update={"topics": ["stale"]})])
    [cached] = brain.store_records("x", [revised], tag_now=True)
    assert cached.text == revised["text"] and cached.tagged
    assert "stale" not in cached.topics
    assert tagging.call_count == 2


def test_ingest_normalizes_page_records_into_the_view(client):
    items = client.post("/ingest", json={"source_id": "x", "records": X_RECORDS, "page_url": "https://x.com/home"}).json()["items"]
    assert [item["native_id"] for item in items] == ["1000", "1001"]
    assert items[1]["url"] == "https://x.com/bob/status/1001"
    assert items[0]["kind"] == "post"
    page = client.post("/view/feed", json={}).json()
    assert set(page_ids(page)) == {"1000", "1001"}
    again = client.post("/ingest", json={"source_id": "x", "records": X_RECORDS, "page_url": "https://x.com/home"}).json()["items"]
    assert len(again) == 2
    without_page = client.post("/ingest", json={"source_id": "x", "records": X_RECORDS}).json()["items"]
    assert [item["native_id"] for item in without_page] == ["1000"]
    assert len(client.post("/view/feed", json={}).json()["items"]) == 2


def test_seen_items_stay_for_half_a_day_then_leave_and_open_is_recorded(client, brain):
    client.post("/ingest", json={"source_id": "x", "records": X_RECORDS})
    page = client.post("/view/feed", json={}).json()
    first_id = page["items"][0]["item"]["item_id"]
    events = [{"view_id": "feed", "item_id": first_id, "event_kind": "seen"}, {"view_id": "feed", "item_id": first_id, "event_kind": "open"}]
    assert client.post("/events", json={"events": events}).json() == {"recorded": 2, "notes": []}
    assert first_id in shown_item_ids(client)
    brain.clock = half_a_day_later
    assert first_id not in shown_item_ids(client)
    assert client.get("/debug").json()["store"]["events"] == {"seen": 1, "open": 1}


def test_exclusion_paging(client):
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    first = client.post("/view/feed", json={"limit": 4}).json()
    assert first["has_more"] is True
    assert first["caught_up"] is False
    second = client.post("/view/feed", json={"limit": 4, "exclude_ids": [view_item["item"]["item_id"] for view_item in first["items"]]}).json()
    assert not set(page_ids(first)) & set(page_ids(second))


def test_broken_sources_show_up_as_warnings(client, paths, services):
    (paths.views / "feed.md").write_text(f"# Feed\n## Sources\n* RSS: {services.base_url}/rss/broken.xml\n* Mastodon\n")
    client.post("/refresh", json={"view_id": "feed"})
    page = wait_until_refreshed(client)
    assert page["warnings"] == ["Unknown source line: Mastodon", f"broken: {services.base_url}/rss/broken.xml is not a readable feed"]


def test_lens_and_bad_view_ids(client):
    html = client.get("/lens/feed").text
    assert "moi.on_render" in html
    assert client.get("/lens/feed", params={"kind": "listing"}).status_code == 200
    assert client.get("/lens/feed", params={"kind": "nope"}).status_code == 422
    bad = client.post("/view/..%2Fsecrets", json={})
    assert bad.status_code in (400, 404)
    assert client.get("/lens/bad view").status_code == 400


def test_new_view_files_become_tabs_without_a_restart(client, paths):
    (paths.views / "tech.md").write_text("# Tech\n## Sources\n* RSS: https://feeds.arstechnica.com/arstechnica/index\n")
    assert [view["view_id"] for view in client.get("/views").json()] == ["feed", "tech"]
    assert client.post("/view/tech", json={}).json()["summary"] == "Reading 1 RSS feed."


def test_debug_reports_sources(client):
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    debug = client.get("/debug").json()
    assert debug["sources"]["rss:tech"] == "ok"
    assert debug["store"]["items"]["youtube:veritasium"] == 3
    assert debug["refreshing"] == []


def test_a_refresh_already_running_is_not_started_twice(client, brain, services):
    brain.refreshing.add("feed")
    client.post("/refresh", json={"view_id": "feed"})
    assert not [request for request in services.requests if request["path"].startswith("/rss/")]
    brain.refreshing.discard("feed")


def test_an_extractor_without_a_start_page_is_not_read(client, brain, monkeypatch):
    spec = brain.extractors.for_page_type("x.com", "home_timeline")
    monkeypatch.setattr(brain.extractors, "for_page_type", ExtractorStub(spec.model_copy(update={"start_url": ""})))
    assert client.post("/refresh", json={"view_id": "feed"}).json()["page_sources"] == []
    wait_until_refreshed(client)


def broken_records(source_id: str, records: list[dict]) -> None:
    raise ValueError(f"bad record from {source_id}")


def test_one_source_that_breaks_while_storing_does_not_stop_the_others(client, brain, monkeypatch):
    monkeypatch.setattr(brain, "store_records", broken_records)
    client.post("/refresh", json={"view_id": "feed"})
    page = wait_until_refreshed(client)
    assert page["refreshing"] is False
    assert len([warning for warning in page["warnings"] if "could not be stored: bad record" in warning]) >= 3


def verge_feeds(request: httpx.Request) -> httpx.Response:
    """Two feeds on www.theverge.com, each with one story."""
    name = "reviews" if "reviews" in request.url.path else "news"
    feed = (
        f'<rss version="2.0"><channel><title>Verge</title><item><guid>{name}1</guid><title>{name} story</title>'
        f"<link>https://www.theverge.com/{name}/1</link></item></channel></rss>"
    )
    return httpx.Response(200, text=feed, headers={"content-type": "application/rss+xml"})


def test_two_feeds_on_one_site_are_both_read_on_a_normal_refresh(paths, settings):
    (paths.views / "feed.md").write_text("# Feed\n\n## Sources\n* RSS: https://www.theverge.com/rss/index.xml, https://www.theverge.com/rss/reviews/index.xml\n")
    brain = Brain(paths, settings, http=httpx.Client(transport=httpx.MockTransport(verge_feeds)))
    try:
        brain.refresh_feeds("feed", brain.compiler.compiled("feed"), False)
        assert sorted(entry.item.title for entry in brain.view_page("feed", []).items) == ["news story", "reviews story"]
        assert brain.status_by_source() == {"rss:theverge": "ok"}
    finally:
        brain.http.close()



def test_a_post_first_read_without_its_picture_gains_it_from_a_later_read(client):
    post = {"native_id": "1", "url": "https://x.com/maya/status/1", "text": "Photo day"}
    client.post("/ingest", json={"source_id": "x", "records": [post]})
    again = client.post("/ingest", json={"source_id": "x", "records": [{**post, "image_url": "https://pbs.twimg.com/media/a.jpg"}]}).json()["items"]
    assert again[0]["image_url"] == "https://pbs.twimg.com/media/a.jpg"
    [shown] = client.post("/view/feed", json={}).json()["items"]
    assert shown["item"]["image_url"] == "https://pbs.twimg.com/media/a.jpg"
    client.post("/ingest", json={"source_id": "x", "records": [{**post, "image_url": "https://pbs.twimg.com/media/other.jpg"}]})
    assert client.post("/view/feed", json={}).json()["items"][0]["item"]["image_url"] == "https://pbs.twimg.com/media/a.jpg"
