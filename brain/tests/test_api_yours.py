"""Integration for M2: rules from plain words, chat edits, less like this, tagging and the journal."""

import json
import time
from datetime import UTC, datetime, timedelta

from conftest import wait_until_refreshed

from moi_brain.config import Settings, Slot


def refreshed_page(client) -> dict:
    client.post("/refresh", json={"view_id": "feed"})
    return wait_until_refreshed(client)


def titles(page: dict) -> list[str]:
    return [view_item["item"]["title"] or view_item["item"]["text"] for view_item in page["items"]]


def ingest_x(client) -> None:
    records = [
        {"native_id": "1", "url": "https://x.com/bob/status/1", "author_handle": "bob", "text": "Bob says hi"},
        {"native_id": "2", "url": "https://x.com/maya/status/2", "author_handle": "maya", "text": "Maya at the market", "published_at": (datetime.now(UTC) - timedelta(days=3)).isoformat()},
    ]
    client.post("/ingest", json={"source_id": "x", "records": records})


def test_new_items_are_tagged_with_watched_topics(client):
    page = refreshed_page(client)
    topics = {view_item["item"]["native_id"]: view_item["item"]["topics"] for view_item in page["items"]}
    assert topics["tech1"] == ["technology"]
    assert topics["tech2"] == ["politics"]
    assert topics["news1"] == ["politics"]
    assert topics["tech3"] == ["science"]


def test_chat_edit_proposes_a_diff_and_applying_changes_the_feed(client, paths):
    page = refreshed_page(client)
    assert "One minute physics trick" in titles(page)
    proposal = client.post("/edit", json={"view_id": "feed", "text": "No shorts, hide politics"}).json()
    [change] = proposal["changes"]
    assert change["file"] == "views/feed.md"
    assert "+* No shorts." in change["diff"] and "+* Hide politics." in change["diff"]
    assert "No shorts" not in (paths.views / "feed.md").read_text()
    applied = client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]}).json()
    assert applied["proposal_id"] == proposal["proposal_id"]
    after = client.post("/view/feed", json={}).json()
    shown = titles(after)
    assert "One minute physics trick" not in shown
    assert not [title for title in shown if "Election" in title or "Senate" in title]
    assert "New laptop chip doubles battery life" in shown
    assert after["summary"] == "Reading X, 1 YouTube channel and 2 RSS feeds. No shorts; Hide politics."
    assert after["version"] != page["version"]


def test_hand_edits_work_the_same_as_chat_edits(client, paths):
    refreshed_page(client)
    ingest_x(client)
    view = (paths.views / "feed.md").read_text().replace("## Rules\n", "## Rules\n* Posts from @maya always first.\n")
    (paths.views / "feed.md").write_text(view)
    page = client.post("/view/feed", json={}).json()
    first = page["items"][0]
    assert first["item"]["author_handle"] == "maya"
    assert first["reasons"][0] == "boost: author maya"
    assert all(view_item["reasons"] for view_item in page["items"])


def test_less_like_this_names_the_kind_and_items_like_it_from_anyone_sink(client, paths):
    """Less like this blocks neither the author nor the exact words. The view gets one plain line naming the kind of
    item; the card pressed counts as that kind at once and the model then judges every other item by its meaning."""
    page = refreshed_page(client)
    other = {"native_id": "9", "url": "https://x.com/zoe/status/9", "author_handle": "zoe", "text": "Queue around the block at our local bakery again"}
    client.post("/ingest", json={"source_id": "x", "records": [other]})
    bakery = next(view_item["item"] for view_item in page["items"] if view_item["item"]["title"].startswith("Local bakery"))
    dislikes = (paths.memory / "dislikes.md").read_text()
    proposal = client.post("/edit", json={"view_id": "feed", "text": "Less like this: Local bakery wins national prize", "item_id": bakery["item_id"]}).json()
    [change] = proposal["changes"]
    assert change["file"] == "views/feed.md"
    assert [line for line in change["diff"].splitlines() if line[:1] in "+-" and line[:3] not in ("+++", "---")] == ["+* Less local bakery stories."]
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    assert (paths.memory / "dislikes.md").read_text() == dislikes
    # The card you pressed is deprioritized right away, with no model call in between.
    now = {view_item["item"]["title"] or view_item["item"]["text"]: view_item["reasons"] for view_item in client.post("/view/feed", json={"limit": 100}).json()["items"]}
    assert now["Local bakery wins national prize"][0] == "less: local bakery stories"
    deadline = time.monotonic() + 10
    page = client.post("/view/feed", json={"limit": 100}).json()
    while time.monotonic() < deadline and not any(view_item["reasons"][0].startswith("less:") for view_item in page["items"] if view_item["item"]["text"] == other["text"]):
        time.sleep(0.05)
        page = client.post("/view/feed", json={"limit": 100}).json()
    shown = titles(page)
    # Both are still there, last: the one pressed and the one like it from someone else, in other words.
    assert set(shown[-2:]) == {"Local bakery wins national prize", other["text"]}
    assert [view_item["reasons"][0] for view_item in page["items"][-2:]] == ["less: local bakery stories"] * 2
    assert not [view_item for view_item in page["items"][:-2] if any(reason.startswith("less:") for reason in view_item["reasons"])]


def test_a_rule_on_a_new_topic_retags_recent_items(client, paths):
    refreshed_page(client)
    view = (paths.views / "feed.md").read_text().replace("## Rules\n", "## Rules\n* Hide solar.\n")
    (paths.views / "feed.md").write_text(view)
    page = client.post("/view/feed", json={}).json()
    assert page["refreshing"] is True
    deadline = time.monotonic() + 5
    while page["refreshing"] and time.monotonic() < deadline:
        time.sleep(0.05)
        page = client.post("/view/feed", json={}).json()
    assert "How solar panels got cheap" not in titles(page)


def test_opening_an_item_writes_the_journal_that_chat_edits_see(client, paths, services):
    page = refreshed_page(client)
    item = page["items"][0]["item"]
    client.post("/events", json={"events": [{"view_id": "feed", "item_id": item["item_id"], "event_kind": "open"}]})
    [journal] = list(paths.journal.glob("*.md"))
    line = f"opened: {item['title']} ({item['url']})"
    assert line in journal.read_text()
    client.post("/edit", json={"view_id": "feed", "text": "more like what I opened today"})
    request = json.loads(services.model_calls("edit")[-1]["payload"]["messages"][1]["content"])
    assert request["recent_journal"][-1].endswith(line)


def test_a_refresh_drops_old_items_you_never_opened_only_once_you_chose_days(client, brain):
    stale = {"native_id": "old", "url": "https://x.com/z/status/9", "text": "Ancient post", "published_at": "2026-11-01T00:00:00Z"}
    [item] = client.post("/ingest", json={"source_id": "x", "records": [stale]}).json()["items"]
    forty_days_ago = (brain.clock() - timedelta(days=40)).isoformat()
    with brain.store.lock, brain.store.connection:
        brain.store.connection.execute("UPDATE items SET fetched_at = ?, listed_at = ? WHERE item_id = ?", (forty_days_ago, forty_days_ago, item["item_id"]))
    refreshed_page(client)
    assert brain.store.get_item(item["item_id"]) is not None
    brain.gateway.settings = brain.gateway.settings.model_copy(update={"keep_days": 30})
    refreshed_page(client)
    assert brain.store.get_item(item["item_id"]) is None


def test_stale_unknown_and_discarded_proposals_are_refused(client, paths):
    proposal = client.post("/edit", json={"view_id": "feed", "text": "no shorts"}).json()
    (paths.views / "feed.md").write_text((paths.views / "feed.md").read_text() + "\n")
    stale = client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    assert stale.status_code == 409
    assert stale.json()["kind"] == "stale"
    assert "changed since" in stale.json()["detail"]
    assert client.post("/edit/apply", json={"proposal_id": "unknown"}).status_code == 400
    discarded = client.post("/edit", json={"view_id": "feed", "text": "no shorts"}).json()
    assert client.post("/edit/discard", json={"proposal_id": discarded["proposal_id"]}).json() == {"status": "discarded"}
    assert client.post("/edit/apply", json={"proposal_id": discarded["proposal_id"]}).status_code == 400
    assert client.post("/edit", json={"view_id": "feed", "text": ""}).status_code == 422


def test_edits_need_a_local_model_unless_you_allow_hosted(client, brain):
    brain.gateway.settings = Settings(fast=Slot(base_url="https://models.example.com/v1", model="big"), smart=brain.gateway.settings.smart)
    blocked = client.post("/edit", json={"view_id": "feed", "text": "no shorts"})
    assert blocked.status_code == 409
    assert blocked.json()["kind"] == "privacy"


def test_model_outage_reports_an_llm_error(client, services):
    services.queue_model_reply("edit", None)
    failed = client.post("/edit", json={"view_id": "feed", "text": "no shorts"})
    assert failed.status_code == 502
    assert failed.json()["kind"] == "llm"


def test_rollback_moves_the_lens_pointer(client, brain):
    brain.lenses.save("feed", "<p>one</p>", "h1")
    brain.lenses.save("feed", "<p>two</p>", "h2")
    proposal = client.post("/edit", json={"view_id": "feed", "text": "previous look please"}).json()
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    assert client.get("/lens/feed").text == "<p>one</p>"


def test_items_show_at_once_unless_topic_rules_need_their_tags(client, paths, services):
    services.model_delay = 0.6
    ingest_x(client)
    assert len(client.post("/view/feed", json={}).json()["items"]) == 2
    view = (paths.views / "feed.md").read_text().replace("## Rules\n", "## Rules\n* Hide politics.\n")
    (paths.views / "feed.md").write_text(view)
    client.post("/ingest", json={"source_id": "x", "records": [{"native_id": "3", "url": "https://x.com/c/status/3", "text": "Election day"}]})
    held = client.post("/view/feed", json={}).json()
    assert held["refreshing"] is True
    assert "Election day" not in titles(held)
    deadline = time.monotonic() + 10
    page = held
    while page["refreshing"] and time.monotonic() < deadline:
        time.sleep(0.05)
        page = client.post("/view/feed", json={}).json()
    assert "Election day" not in titles(page)
    assert {"Bob says hi", "Maya at the market"} <= set(titles(page))


def test_untagged_items_still_show_when_tagging_is_down(client, paths, services):
    view = (paths.views / "feed.md").read_text().replace("## Rules\n", "## Rules\n* Hide politics.\n")
    (paths.views / "feed.md").write_text(view)
    client.post("/view/feed", json={})
    for _ in range(3):
        services.queue_model_reply("tag", None)
    ingest_x(client)
    deadline = time.monotonic() + 5
    page = client.post("/view/feed", json={}).json()
    while page["refreshing"] and time.monotonic() < deadline:
        time.sleep(0.05)
        page = client.post("/view/feed", json={}).json()
    assert {"Bob says hi", "Maya at the market"} <= set(titles(page))
    assert any(warning.startswith("Topic tagging paused") for warning in page["warnings"])
