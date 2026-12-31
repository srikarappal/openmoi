"""Integration for M3: generated lenses, generated extractors and Mine pages ranked by site views."""

import json
from datetime import UTC, datetime, timedelta

from conftest import TOKEN, wait_until_refreshed
from fastapi.testclient import TestClient
from helpers import FixedClock

from moi_brain.api import create_app
from moi_brain.brain import Brain

SHOP_RECORDS = [
    {"native_id": "B0001", "url": "/dp/B0001", "title": "Dimmable LED desk lamp with USB port", "extra.price_text": "$24.99"},
    {"native_id": "B0002", "url": "/dp/B0002", "title": "Architect clamp lamp, matte black"},
    {"native_id": "B0003", "url": "/dp/B0003", "title": "Election year mug"},
]


def set_layout(paths, layout: str) -> None:
    view = paths.views / "feed.md"
    view.write_text(view.read_text().replace("## Layout\n", f"## Layout\n{layout}\n"))


def test_layout_makes_the_lens_stale_until_a_generated_lens_is_accepted(client, paths, services):
    assert client.post("/view/feed", json={}).json()["lens_stale"] is False
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    set_layout(paths, "Two column magazine, big images.")
    assert client.post("/view/feed", json={}).json()["lens_stale"] is True
    html = client.post("/lens/generate", json={"view_id": "feed"}).json()["html"]
    assert html.startswith("<!doctype html>")
    assert "Look: Two column magazine, big images." in html
    assert services.model_calls("lens") == []
    [call] = services.model_calls("lens_patch")
    prompt = call["payload"]["messages"][1]["content"]
    assert "New laptop chip" not in prompt
    assert json.loads(prompt)["layout"] == "Two column magazine, big images."
    assert client.post("/lens/accept", json={"view_id": "feed", "html": html}).json() == {"version": 1}
    assert client.get("/lens/feed").text == html
    assert client.post("/view/feed", json={}).json()["lens_stale"] is False
    assert client.get("/debug").json()["llm_calls"][-1]["contained_user_content"] is False


def test_retry_passes_the_last_error_to_the_model(client, paths, services):
    set_layout(paths, "FIXABLE cards")
    broken = client.post("/lens/generate", json={"view_id": "feed"}).json()["html"]
    assert "Look:" not in broken
    fixed = client.post("/lens/generate", json={"view_id": "feed", "last_error": "0 of 30 items rendered"}).json()["html"]
    assert "Look: FIXABLE cards" in fixed
    assert json.loads(services.model_calls("lens_patch")[-1]["payload"]["messages"][1]["content"])["last_error"] == "0 of 30 items rendered"


def test_a_layout_the_patch_cannot_reach_is_written_whole(client, paths, services):
    for layout in ("REWRITE as a grid", "BADPATCH as a grid"):
        set_layout(paths, layout)
        html = client.post("/lens/generate", json={"view_id": "feed"}).json()["html"]
        assert f"Look: {layout}" in html
    assert len(services.model_calls("lens_patch")) == 2 and len(services.model_calls("lens")) == 2


def test_rollback_after_a_generated_lens_returns_to_the_default(client, paths):
    set_layout(paths, "Compact list.")
    html = client.post("/lens/generate", json={"view_id": "feed"}).json()["html"]
    client.post("/lens/accept", json={"view_id": "feed", "html": html})
    proposal = client.post("/edit", json={"view_id": "feed", "text": "bring back the previous look"}).json()
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    assert "Look:" not in client.get("/lens/feed").text
    assert client.post("/view/feed", json={}).json()["lens_stale"] is False


def test_extractor_lookup_generate_and_accept(client, services):
    url = f"{services.base_url}/pages/shop.html?k=desk+lamp"
    assert client.get("/extractor", params={"url": url}).json() == {"spec": None}
    spec = client.post("/extractor/generate", json={"url": url, "skeleton": '<div data-component-type="s-search-result">{t:12}</div>'}).json()["spec"]
    assert spec["domain"] == "127.0.0.1"
    assert spec["path_pattern"] == "/pages/shop.html*"
    assert spec["item_root"] == "[data-component-type='s-search-result']"
    assert client.get("/extractor", params={"url": url}).json() == {"spec": None}
    saved = client.post("/extractor/accept", json=spec).json()["spec"]
    assert saved["version"] == 1
    assert client.get("/extractor", params={"url": url}).json()["spec"] == saved
    assert client.get("/extractor", params={"url": f"{services.base_url}/pages/listing.html"}).json() == {"spec": None}
    again = client.post("/extractor/accept", json=spec).json()["spec"]
    assert again["version"] == 2


def test_extractor_generation_failures_are_llm_errors(client, services):
    services.queue_model_reply("extractor", json.dumps({"item_root": "li", "fields": {"title": {"select": "a"}}}))
    failed = client.post("/extractor/generate", json={"url": "https://e.com/", "skeleton": "<ul></ul>"})
    assert failed.status_code == 502
    assert "no url field" in failed.json()["detail"]
    assert client.post("/extractor/generate", json={"url": "https://e.com/", "skeleton": ""}).status_code == 422


def test_mine_ingest_keeps_page_order_and_applies_site_rules(client, paths):
    body = {"source_id": "site:shop.example", "records": SHOP_RECORDS, "page_url": "https://shop.example/s?k=lamp", "view_id": "site_shop.example"}
    first = client.post("/ingest", json=body).json()
    assert [view_item["item"]["native_id"] for view_item in first["view_items"]] == ["B0001", "B0002", "B0003"]
    assert first["view_items"][0]["item"]["url"] == "https://shop.example/dp/B0001"
    assert first["view_items"][0]["item"]["extra"]["price_text"] == "$24.99"
    assert first["view_items"][0]["item"]["extra"]["ragebait"] == "0.0"
    assert first["lens_stale"] is False
    (paths.views / "site_shop.example.md").write_text("# shop.example\n\n## Rules\n* Hide politics.\n\n## Layout\nCompact table.\n")
    second = client.post("/ingest", json={**body, "kind": "listing"}).json()
    assert [view_item["item"]["native_id"] for view_item in second["view_items"]] == ["B0001", "B0002"]
    assert second["lens_stale"] is True
    assert [view["view_id"] for view in client.get("/views").json()] == ["feed"]


def test_mine_lenses_are_per_kind(client, paths):
    (paths.views / "site_shop.example.md").write_text("# shop.example\n\n## Layout\nCompact table.\n")
    html = client.post("/lens/generate", json={"view_id": "site_shop.example", "kind": "listing"}).json()["html"]
    assert 'data-kind="listing"' in html
    client.post("/lens/accept", json={"view_id": "site_shop.example", "kind": "listing", "html": html})
    assert client.get("/lens/site_shop.example", params={"kind": "listing"}).text == html
    assert "Look:" not in client.get("/lens/site_shop.example", params={"kind": "article"}).text


def test_chat_on_a_site_view_creates_its_file(client, paths):
    proposal = client.post("/edit", json={"view_id": "site_shop.example", "text": "make it a compact table"}).json()
    [change] = proposal["changes"]
    assert change["file"] == "views/site_shop.example.md"
    client.post("/edit/apply", json={"proposal_id": proposal["proposal_id"]})
    assert (paths.views / "site_shop.example.md").read_text() == "# shop.example\n\n## Layout\nmake it a compact table\n"


def test_a_lens_keeps_the_layout_it_was_made_for_when_the_layout_changed_before_it_was_accepted(client, paths):
    set_layout(paths, "Two columns.")
    made = client.post("/lens/generate", json={"view_id": "feed"}).json()
    set_layout(paths, "Three columns.")
    assert client.post("/lens/accept", json={"view_id": "feed", "html": made["html"], "layout_hash": made["layout_hash"]}).json() == {"version": 1}
    assert client.post("/view/feed", json={}).json()["lens_stale"] is True
    again = client.post("/lens/generate", json={"view_id": "feed"}).json()
    assert again["layout_hash"] != made["layout_hash"]
    client.post("/lens/accept", json={"view_id": "feed", "html": again["html"], "layout_hash": again["layout_hash"]})
    assert client.post("/view/feed", json={}).json()["lens_stale"] is False
    assert client.post("/lens/accept", json={"view_id": "feed", "html": "<p>x</p>", "layout_hash": "not a hash!"}).status_code == 422


def test_explicit_layout_only_sends_design_to_the_model_after_confirmation(client, brain, paths, services):
    brain.memory.append_journal(brain.clock(), "private journal entry")
    original = (paths.views / "feed.md").read_text()
    body = {"view_id": "feed", "scope": "layout", "text": "make it a two column magazine"}
    proposed = client.post("/edit", json=body).json()
    assert not services.model_calls()
    assert (paths.views / "feed.md").read_text() == original
    assert client.post("/edit/apply", json={"proposal_id": proposed["proposal_id"]}).is_success
    made = client.post("/lens/generate", json={"view_id": "feed"}).json()
    assert "two column magazine" in made["html"]
    assert "private journal entry" not in str(services.model_calls())
    assert not services.model_calls("edit")
    grid = client.post("/edit", json={**body, "text": "grid"}).json()
    assert client.post("/edit/apply", json={"proposal_id": grid["proposal_id"]}).is_success
    assert client.post("/lens/accept", json={"view_id": "feed", **made}).status_code == 400
    assert '<body data-layout="grid">' in client.get("/lens/feed").text
    assert not client.post("/view/feed", json={}).json()["lens_stale"]


def set_form(paths, words: str) -> None:
    view = paths.views / "feed.md"
    view.write_text(f"{view.read_text().rstrip()}\n\n## Form\n* {words}\n")


def test_asking_for_a_form_says_whether_it_is_cards_made_by_steps_or_open(client):
    assert client.post("/form/ask", json={"view_id": "feed", "words": "cards"}).json()["kind"] == "cards"
    assert client.post("/form/ask", json={"view_id": "feed", "words": "a two minute video"}).json() == {"kind": "made", "words": "a two minute video", "language": "", "made_for": "", "stale": False}
    asked = client.post("/form/ask", json={"view_id": "feed", "words": "a newspaper"}).json()
    assert (asked["kind"], asked["words"], asked["stale"]) == ("open", "a newspaper", True)
    assert len(asked["made_for"]) == 16
    assert client.post("/form/ask", json={"view_id": "feed", "words": " "}).status_code == 400
    assert client.post("/form/ask", json={"view_id": "feed", "words": ""}).status_code == 422
    assert client.post("/form/ask", json={"view_id": "no such view!", "words": "a newspaper"}).status_code == 400


def test_an_open_form_is_written_once_kept_for_the_view_and_served_without_a_model(client, services):
    cards = client.get("/lens/feed").text
    made = client.post("/lens/generate", json={"view_id": "feed", "form": "a newspaper"}).json()
    asked = client.post("/form/ask", json={"view_id": "feed", "words": "a newspaper"}).json()
    assert made["layout_hash"] == asked["made_for"]
    assert "Form: a newspaper" in made["html"]
    # The form is written whole: nobody patches the cards into a newspaper.
    assert services.model_calls("lens_patch") == [] and services.model_calls("lens") == []
    [call] = services.model_calls("form_lens")
    request = json.loads(call["payload"]["messages"][1]["content"])
    assert request["form"] == "a newspaper"
    assert request["layout"].startswith("Draw this view as: a newspaper.")
    assert "Show every item you are given" in request["layout"]
    assert client.get("/debug").json()["llm_calls"][-1]["contained_user_content"] is False
    # Until it is accepted the view is drawn as before, whoever asks.
    assert client.get("/lens/feed", params={"form": "a newspaper"}).text == cards
    assert client.post("/lens/accept", json={"view_id": "feed", "html": made["html"], "layout_hash": made["layout_hash"], "form": "a newspaper"}).json() == {"version": 1}
    assert client.post("/form/ask", json={"view_id": "feed", "words": "Newspaper"}).json()["stale"] is False
    assert client.get("/lens/feed", params={"form": "newspaper"}).text == made["html"]
    # The view itself is untouched: its cards, its Layout and its other kinds of page.
    assert client.get("/lens/feed").text == cards
    assert client.get("/lens/feed", params={"form": "cards"}).text == cards
    assert client.get("/lens/feed", params={"form": "a comic"}).text == cards
    assert "Form:" not in client.get("/lens/feed", params={"kind": "listing", "form": "a newspaper"}).text
    assert client.post("/view/feed", json={}).json()["lens_stale"] is False
    assert len(services.model_calls("form_lens")) == 1


def test_a_form_that_fails_its_tests_is_written_again_with_what_failed(client, services):
    broken = client.post("/lens/generate", json={"view_id": "feed", "form": "a FIXABLE comic"}).json()["html"]
    assert "Form:" not in broken
    fixed = client.post("/lens/generate", json={"view_id": "feed", "form": "a FIXABLE comic", "last_error": "0 of 30 items rendered"}).json()["html"]
    assert "Form: a FIXABLE comic" in fixed
    assert json.loads(services.model_calls("form_lens")[-1]["payload"]["messages"][1]["content"])["last_error"] == "0 of 30 items rendered"


def test_a_declared_form_is_never_written_as_a_lens(client, services):
    assert client.post("/lens/generate", json={"view_id": "feed", "form": "a two minute video"}).status_code == 400
    # A view id that is no view id is refused before any folder is looked at or any model asked.
    assert client.post("/lens/generate", json={"view_id": "../feed", "form": "a newspaper"}).status_code == 400
    assert client.get("/lens/a b", params={"form": "a newspaper"}).status_code == 400
    assert client.post("/lens/accept", json={"view_id": "feed", "html": "<p>x</p>", "form": "cards"}).status_code == 400
    assert services.model_calls("form_lens") == []


def test_a_view_whose_form_section_names_an_open_form_is_drawn_that_way_once_its_lens_is_written(client, paths):
    cards = client.get("/lens/feed").text
    page = client.post("/view/feed", json={}).json()
    assert (page["open_form"], page["open_form_stale"]) == ("", False)
    set_form(paths, "A newspaper")
    page = client.post("/view/feed", json={}).json()
    assert (page["open_form"], page["open_form_stale"], page["form"], page["warnings"]) == ("A newspaper", True, "", [])
    assert client.get("/lens/feed").text == cards
    made = client.post("/lens/generate", json={"view_id": "feed", "form": page["open_form"]}).json()
    assert made["layout_hash"] == page["open_form_hash"]
    client.post("/lens/accept", json={"view_id": "feed", "html": made["html"], "form": page["open_form"]})
    assert client.post("/view/feed", json={}).json()["open_form_stale"] is False
    assert client.get("/lens/feed").text == made["html"]
    # Asking for cards wins over the file for as long as you ask.
    assert client.get("/lens/feed", params={"form": "cards"}).text == cards


def test_a_form_is_kept_per_page_kind_of_a_site(client):
    made = client.post("/lens/generate", json={"view_id": "site_shop.example", "kind": "listing", "form": "one honest table"}).json()
    assert 'data-kind="listing"' in made["html"]
    client.post("/lens/accept", json={"view_id": "site_shop.example", "kind": "listing", "html": made["html"], "form": "one honest table"})
    assert client.get("/lens/site_shop.example", params={"kind": "listing", "form": "one honest table"}).text == made["html"]
    assert "Form:" not in client.get("/lens/site_shop.example", params={"kind": "article", "form": "one honest table"}).text
    assert "Form:" not in client.get("/lens/site_shop.example", params={"kind": "listing"}).text


def sheet_calls(services) -> list[dict]:
    return [json.loads(call["payload"]["messages"][1]["content"]) for call in services.model_calls("script") if "needs" in json.loads(call["payload"]["messages"][1]["content"])]


def keep_form(client, view_id: str, form: str, kind: str = "feed") -> str:
    made = client.post("/lens/generate", json={"view_id": view_id, "kind": kind, "form": form}).json()
    client.post("/lens/accept", json={"view_id": view_id, "kind": kind, "html": made["html"], "form": form})
    return made["html"]


def test_a_form_that_asks_for_a_script_gets_one_written_once_for_the_items_it_draws(client, services):
    client.post("/refresh", json={"view_id": "feed"})
    wait_until_refreshed(client)
    # Nothing kept for the form yet, or a form that draws from the items alone: nothing is written.
    assert client.post("/form/sheet", json={"view_id": "feed", "form": "flashcards"}).json() == {"script": None}
    keep_form(client, "feed", "a newspaper")
    assert client.post("/form/sheet", json={"view_id": "feed", "form": "a newspaper"}).json() == {"script": None}
    assert sheet_calls(services) == []
    assert 'id="moi-script"' in keep_form(client, "feed", "flashcards")
    sheet = client.post("/form/sheet", json={"view_id": "feed", "form": "flashcards"}).json()["script"]
    assert sheet["title"] == "Feed as flashcards" and len(sheet["scenes"]) == 4
    assert sheet["scenes"][0]["heading"].startswith("What about ") and sheet["scenes"][0]["narration"].startswith("From ")
    # Each part points at the item it is from, by id, and no number is left over.
    page_ids = [entry["item"]["item_id"] for entry in client.post("/view/feed", json={}).json()["items"]]
    assert all(len(scene["item_ids"]) == 1 and scene["item_ids"][0] in page_ids and scene["items"] == [] for scene in sheet["scenes"])
    [asked] = sheet_calls(services)
    assert (asked["needs"], asked["parts"], asked["asked_for"], asked["view"]) == ("A question each item answers, and its answer.", 4, "flashcards", "Feed")
    assert "http" not in json.dumps(asked["items"]) and {"n", "from", "author", "title", "text"} == set(asked["items"][0])
    # The same items again: what was written is given back.
    assert client.post("/form/sheet", json={"view_id": "feed", "form": "Flashcards"}).json()["script"] == sheet
    assert len(sheet_calls(services)) == 1
    assert client.post("/form/sheet", json={"view_id": "feed", "form": "a two minute video"}).status_code == 400


def test_one_item_alone_is_given_whole_and_gives_many_parts(client, services, brain):
    lecture = "Light is a wave. It is also a particle. Nobody finds this easy. It is still true."
    [item] = client.post("/ingest", json={"source_id": "site:school.example", "records": [{"native_id": "l1", "url": "https://school.example/l1", "title": "Lecture one"}]}).json()["items"]
    brain.store.update_extra(item["item_id"], {"blocks": json.dumps([{"type": "p", "text": sentence} for sentence in lecture.split(". ")])})
    keep_form(client, "site_school.example", "flashcards", "article")
    body = {"view_id": "site_school.example", "kind": "article", "form": "flashcards", "item_ids": [item["item_id"]]}
    sheet = client.post("/form/sheet", json=body).json()["script"]
    # A page turned into your own is in no view's sources: its item is taken as named, and read whole.
    assert [scene["heading"] for scene in sheet["scenes"]] == [f"Part {number} of Lecture one?" for number in range(1, 5)]
    assert sheet["scenes"][1]["narration"] == "It is also a particle" and sheet["scenes"][3]["item_ids"] == [item["item_id"]]
    assert "Nobody finds this easy" in sheet_calls(services)[-1]["items"][0]["text"]
    assert client.post("/form/sheet", json=body).json()["script"] == sheet
    assert len(sheet_calls(services)) == 1
    # A made form of the same page finds its item too.
    state = client.post("/rendition", json={"view_id": "site_school.example", "words": "a digest", "item_ids": [item["item_id"]]}).json()
    assert state["status"] == "working" and state["step"] == "script"
    assert client.post(f"/rendition/{state['rendition_id']}/step", json={}).json()["script"]["scenes"]


def test_a_view_that_keeps_getting_items_has_its_script_written_again_only_after_a_rest(paths, settings, services):
    clock = FixedClock(datetime.now(UTC))
    brain = Brain(paths, settings, youtube_base=services.base_url, clock=clock)
    client = TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN})
    try:
        client.post("/refresh", json={"view_id": "feed"})
        wait_until_refreshed(client)
        keep_form(client, "feed", "flashcards")
        first = client.post("/form/sheet", json={"view_id": "feed", "form": "flashcards"}).json()["script"]
        client.post("/ingest", json={"source_id": "rss:tech", "records": [{"native_id": "new1", "url": "https://example.com/new1", "title": "Something new"}]})
        wait_until_refreshed(client)
        assert client.post("/form/sheet", json={"view_id": "feed", "form": "flashcards"}).json()["script"] == first
        assert len(sheet_calls(services)) == 1
        clock.moment += timedelta(minutes=31)
        client.post("/form/sheet", json={"view_id": "feed", "form": "flashcards"})
        assert len(sheet_calls(services)) == 2
    finally:
        brain.http.close()
