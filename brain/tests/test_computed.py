"""What is worked out for an item beyond what it states: a day, a few words, the minutes from where it is to a place
of yours. Rules show it on the card, sort the view by it and test it."""

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from conftest import TOKEN
from fastapi.testclient import TestClient
from test_apps import FAKE_HELPER, calls, world

from moi_brain.api import create_app
from moi_brain.apps import MacHelper
from moi_brain.brain import Brain
from moi_brain.compile import Condition, Judgment, Rule, usable_rules
from moi_brain.items import Detail, Item
from moi_brain.rank import applies, day_words, details_of, field_number, judged_value, rank, shown_value
from moi_brain.tag import normalize_answer
from moi_brain.travel import Travel, destination, places, with_place

NOW = datetime.now(UTC)
TODAY = NOW.astimezone().date()
FEED = "https://blog.example/rss"
DESK = "525 Market St, San Francisco"
COMMUTE = Judgment(name="commute_minutes", question="Where is this?", answer="travel_minutes", to="my desk")


def item_of(number: int = 1, title: str = "A flat", **extra: str) -> Item:
    return Item(item_id=f"i{number}", source_id="rss:blog", native_id=str(number), url=f"https://blog.example/{number}", kind="article", title=title, fetched_at=NOW - timedelta(minutes=number), extra=extra)


def day(away: int) -> str:
    return (TODAY + timedelta(days=away)).isoformat()


def article(number: int, title: str) -> dict:
    return {"native_id": f"a{number}", "url": f"https://blog.example/posts/{number}", "title": title, "published_at": (NOW - timedelta(minutes=number)).isoformat()}


def flats_view(paths, rules: str) -> None:
    (paths.views / "flats.md").write_text(f"# Flats\n\n## Sources\n* RSS: {FEED}\n\n## Rules\n{rules}\n")


def ingest(client, records: list[dict]) -> None:
    client.post("/ingest", json={"source_id": "rss:blog", "records": records})


def settled_page(client, view_id: str = "flats", timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        page = client.post(f"/view/{view_id}", json={}).json()
        if not page["refreshing"] or time.monotonic() > deadline:
            return page
        time.sleep(0.05)


def cards(page: dict) -> list[tuple[str, list[str]]]:
    return [(entry["item"]["title"], [f"{detail['label']} {detail['value']}" for detail in entry["details"]]) for entry in page["items"]]


@pytest.fixture
def mapped(paths, settings, services, tmp_path, monkeypatch):
    """A brain whose Mac helper is the stand in, which knows a travel time for any two places but Nowhere."""
    world_path = world(tmp_path)
    monkeypatch.setenv("MOI_FAKE_APPS", str(world_path))
    brain = Brain(paths, settings, youtube_base=services.base_url, mac_helper=FAKE_HELPER)
    yield brain, TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN}), world_path
    brain.http.close()


def test_a_text_answer_is_a_few_words_and_a_date_answer_one_day():
    words, due = Judgment(name="battery", question="What battery life?", answer="text"), Judgment(name="due", question="When is it due?", answer="date")
    assert normalize_answer(words, "  14 hours\n in the test ") == "14 hours in the test"
    assert normalize_answer(words, "") == "unknown" and normalize_answer(words, None) == "unknown" and normalize_answer(words, "Unknown") == "unknown"
    assert len(normalize_answer(words, "x" * 900)) == 200
    assert normalize_answer(due, "Due on 2027-01-15 at noon") == "2027-01-15"
    assert normalize_answer(due, "January 15") == "unknown" and normalize_answer(due, "2027-13-45") == "unknown" and normalize_answer(due, None) == "unknown"
    # A travel judgment asks the model only where the item is.
    assert normalize_answer(COMMUTE, " Noe Valley, San Francisco ") == "Noe Valley, San Francisco"


def test_a_day_counts_as_the_days_from_today_and_words_as_no_number():
    assert judged_value(item_of(**{"judged:due": day(3)}), "judged:due", NOW) == 3
    assert judged_value(item_of(**{"judged:due": day(-2)}), "judged:due", NOW) == -2
    assert judged_value(item_of(**{"judged:rent": "2800"}), "judged:rent", NOW) == 2800
    for kept in ({}, {"judged:due": "unknown"}, {"judged:due": "soon"}, {"judged:due": "2027-02-31"}):
        assert judged_value(item_of(**kept), "judged:due", NOW) is None


def test_a_rule_tests_a_day_against_days_from_today():
    far = Rule(do="hide", when=Condition(field="judged:due", op="gt", value=30))
    assert applies(far, item_of(**{"judged:due": day(45)}), NOW)
    assert not applies(far, item_of(**{"judged:due": day(7)}), NOW)
    # Nobody knows when: the rule leaves it alone either way.
    assert not applies(far, item_of(**{"judged:due": "unknown"}), NOW)
    overdue = Rule(do="pin", when=Condition(field="judged:due", op="lt", value=0))
    assert applies(overdue, item_of(**{"judged:due": day(-1)}), NOW) and not applies(overdue, item_of(**{"judged:due": day(0)}), NOW)


@pytest.mark.parametrize(("away", "words"), [(0, "today"), (1, "tomorrow"), (3, "in 3 days"), (-1, "yesterday"), (-4, "4 days ago")])
def test_a_day_is_said_with_how_far_off_it_is(away, words):
    found = TODAY + timedelta(days=away)
    assert day_words(found.isoformat(), NOW) == f"{found.strftime('%b')} {found.day}, {words}"


def test_show_rules_put_what_an_item_states_on_its_card_and_leave_out_what_it_does_not():
    commute = Rule(do="show", field="judged:commute_minutes", label="commute", unit="min")
    due = Rule(do="show", field="judged:due", label="due")
    battery = Rule(do="show", field="judged:battery", label="battery", when=Condition(field="text", op="contains", value="laptop"))
    item = item_of(title="A laptop", **{"judged:commute_minutes": "34", "judged:due": day(2), "judged:battery": "14 hours"})
    assert shown_value(item, commute, NOW) == "34 min"
    assert [f"{detail.label} {detail.value}" for detail in details_of(item, [commute, due, battery], NOW, None)][0] == "commute 34 min"
    assert details_of(item, [commute, due, battery], NOW, None)[2] == Detail(label="battery", value="14 hours")
    # A rule's when holds for some items only; an unknown answer shows nothing.
    assert details_of(item_of(title="A flat", **{"judged:commute_minutes": "unknown", "judged:battery": "9 hours"}), [commute, due, battery], NOW, None) == []
    assert field_number(item_of(price_text="$24.99"), "price_usd", NOW) == 24.99


def test_a_sort_rule_orders_the_whole_view_and_what_states_nothing_comes_last():
    items = [item_of(1, "far", **{"judged:commute_minutes": "50"}), item_of(2, "no place"), item_of(3, "near", **{"judged:commute_minutes": "12"}), item_of(4, "middle", **{"judged:commute_minutes": "30"})]
    shortest = Rule(do="sort", field="judged:commute_minutes")
    page, _ = rank(items, [shortest], NOW)
    assert [entry.item.title for entry in page] == ["near", "middle", "far", "no place"]
    page, _ = rank(items, [shortest.model_copy(update={"ascending": False})], NOW)
    assert [entry.item.title for entry in page] == ["far", "middle", "near", "no place"]
    # Page after page keeps the order: the second page starts where the first ended.
    first, more = rank(items, [shortest], NOW, limit=2)
    second, _ = rank(items, [shortest], NOW, exclude_ids={entry.item.item_id for entry in first}, limit=2)
    assert more and [entry.item.title for entry in [*first, *second]] == ["near", "middle", "far", "no place"]


def test_show_and_sort_rules_need_a_field_and_keep_the_judgment_they_name():
    shown = Rule(do="show", field="judged:commute_minutes", label="  the   commute  ", unit="min")
    usable, judgments = usable_rules([shown, Rule(do="sort", field="price_usd"), Rule(do="show"), Rule(do="sort", field="author_handle"), Rule(do="show", field="judged:nobody_asked")], [COMMUTE])
    assert [(rule.do, rule.field, rule.label) for rule in usable] == [("show", "judged:commute_minutes", "the commute"), ("sort", "price_usd", None)]
    assert judgments == [COMMUTE]


def test_your_places_are_lines_of_one_file_and_a_rule_names_one_in_plain_words():
    text = "# Places\n\nPlaces of yours.\n\n* Desk: 525 Market St, San Francisco\n* home : 1 Elm St, Oakland\nnot a place\n"
    known = places(text)
    assert known == {"desk": "525 Market St, San Francisco", "home": "1 Elm St, Oakland"}
    assert destination("my desk", known) == "525 Market St, San Francisco" and destination("Home", known) == "1 Elm St, Oakland"
    # No place of yours, but an address all the same.
    assert destination("1 Ferry Building, San Francisco", known) == "1 Ferry Building, San Francisco"
    assert destination("the office", known) is None and destination("desktop", known) is None
    moved = with_place(text, "desk", "1 Market St, San Francisco")
    assert places(moved) == {"home": "1 Elm St, Oakland", "desk": "1 Market St, San Francisco"} and "not a place" in moved
    assert with_place("", "desk", "1 Market St").startswith("# Places\n") and with_place("", "desk", "1 Market St").endswith("* desk: 1 Market St\n")


def test_each_pair_of_places_is_asked_of_the_map_once_and_no_way_is_remembered_too(tmp_path, monkeypatch):
    world_path = world(tmp_path)
    monkeypatch.setenv("MOI_FAKE_APPS", str(world_path))
    kept = tmp_path / "travel_times.json"
    travel = Travel(MacHelper(FAKE_HELPER), lambda: f"* desk: {DESK}\n", kept)
    assert travel.minutes("Noe Valley", "my desk", "driving") == len("Noe Valley") + len(DESK)
    assert travel.minutes("noe valley ", "my desk", "driving") == len("Noe Valley") + len(DESK)
    assert travel.minutes("Noe Valley", "my desk", "transit") == (len("Noe Valley") + len(DESK)) * 2
    assert travel.minutes("1 Nowhere Lane", "my desk", "driving") is None
    assert travel.minutes("1 Nowhere Lane", "my desk", "driving") is None
    assert [(call["command"], call["args"]["from"], call["args"]["by"]) for call in calls(world_path)] == [("travel", "Noe Valley", "driving"), ("travel", "Noe Valley", "transit"), ("travel", "1 Nowhere Lane", "driving")]
    # Only the two places go to the map.
    assert set(calls(world_path)[0]["args"]) == {"from", "to", "by"} and calls(world_path)[0]["args"]["to"] == DESK
    # Kept across a restart; a place nobody told openMoi about asks nothing.
    again = Travel(MacHelper(FAKE_HELPER), lambda: f"* desk: {DESK}\n", kept)
    assert again.minutes("Noe Valley", "my desk", "driving") == len("Noe Valley") + len(DESK)
    assert again.minutes("Noe Valley", "the office", "driving") is None and again.minutes("", "my desk", "driving") is None
    assert len(calls(world_path)) == 3 and travel.problem == ""


def test_a_helper_that_cannot_tell_is_asked_again_later_and_says_why(tmp_path):
    travel = Travel(MacHelper(tmp_path / "no_helper"), lambda: f"* desk: {DESK}\n", tmp_path / "kept.json")
    assert travel.minutes("Noe Valley", "my desk", "driving") is None
    assert "not built" in travel.problem
    assert not (tmp_path / "kept.json").exists()


def test_a_commute_to_a_place_of_yours_is_shown_on_each_card_and_orders_the_view(mapped, paths, services):
    brain, client, world_path = mapped
    flats_view(paths, "* Add the commute to my desk, shortest first.")
    ingest(client, [article(1, "Sunny flat in Mission District"), article(2, "Loft in Noe Valley"), article(3, "Studio at 1 Nowhere Lane"), article(4, "A flat, ask for the address")])
    page = settled_page(client)
    # Nobody said where the desk is: the cards come as they are and the view says what is missing.
    assert all(details == [] for _, details in cards(page))
    assert page["warnings"] == ['openMoi does not know where "my desk" is. Say it once: /place desk 525 Market St, San Francisco.']
    assert calls(world_path) == []
    assert client.post("/memory/place", json={"name": "Desk", "address": DESK}).json() == {"desk": DESK}
    assert (paths.memory / "places.md").read_text().endswith(f"* desk: {DESK}\n")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not any(details for _, details in cards(settled_page(client))):
        time.sleep(0.05)
    page = settled_page(client)
    near, far = len("Noe Valley") + len(DESK), len("Mission District") + len(DESK)
    assert cards(page) == [
        ("Loft in Noe Valley", [f"commute {near} min"]),
        ("Sunny flat in Mission District", [f"commute {far} min"]),
        ("Studio at 1 Nowhere Lane", []),
        ("A flat, ask for the address", []),
    ]
    assert page["warnings"] == []
    # The model was asked only where each item is; the map only for the pairs it has a place for.
    asked = json.loads(services.model_calls("tag")[-1]["payload"]["messages"][1]["content"])["questions"]
    assert asked == [{"name": "commute_minutes", "question": "Where is this? Reply with its address, or its neighbourhood and city.", "answer": "text"}]
    assert sorted(call["args"]["from"] for call in calls(world_path)) == ["1 Nowhere Lane", "Mission District", "Noe Valley"]
    # The place read from the item is kept beside the minutes.
    stored = brain.store.get_item(page["items"][0]["item"]["item_id"]).extra
    assert (stored["judged:commute_minutes"], stored["judged:commute_minutes.place"]) == (str(near), "Noe Valley")
    # A desk that moved: the minutes are worked out again.
    client.post("/memory/place", json={"name": "desk", "address": "1 Market St, Oakland"})
    deadline = time.monotonic() + 10
    moved = f"commute {len('Noe Valley') + len('1 Market St, Oakland')} min"
    while time.monotonic() < deadline and cards(settled_page(client))[0][1] != [moved]:
        time.sleep(0.05)
    assert cards(settled_page(client))[0] == ("Loft in Noe Valley", [moved])


def test_a_day_something_is_due_is_shown_tested_and_sorted_by(mapped, paths):
    _, client, _ = mapped
    flats_view(paths, "* Show when it is due, soonest first.\n* Hide what is due in more than 30 days.")
    ingest(client, [article(1, f"Water bill, pay by {day(12)}"), article(2, f"Tax form, file by {day(3)}"), article(3, f"Passport, renew by {day(200)}"), article(4, "A letter with no day in it")])
    page = settled_page(client)
    soon, later = TODAY + timedelta(days=3), TODAY + timedelta(days=12)
    assert cards(page) == [
        (f"Tax form, file by {day(3)}", [f"due {soon.strftime('%b')} {soon.day}, in 3 days"]),
        (f"Water bill, pay by {day(12)}", [f"due {later.strftime('%b')} {later.day}, in 12 days"]),
        ("A letter with no day in it", []),
    ]


def test_a_place_needs_a_name_and_an_address(mapped):
    _, client, _ = mapped
    assert client.post("/memory/place", json={"name": "my desk!", "address": DESK}).status_code == 400
    assert client.post("/memory/place", json={"name": "desk", "address": "x"}).status_code == 422
    assert client.post("/memory/place", json={"name": "desk", "address": "   "}).status_code == 400


def test_a_helper_built_before_travel_says_so_on_the_view(paths, settings, services, tmp_path):
    brain = Brain(paths, settings, youtube_base=services.base_url, mac_helper=Path(tmp_path / "no_helper"))
    client = TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN})
    try:
        (paths.memory / "places.md").parent.mkdir(parents=True, exist_ok=True)
        (paths.memory / "places.md").write_text(f"* desk: {DESK}\n")
        flats_view(paths, "* Add the commute to my desk.")
        ingest(client, [article(1, "Loft in Noe Valley")])
        page = settled_page(client)
        assert cards(page) == [("Loft in Noe Valley", [])]
        assert any(warning.startswith("Travel times are not worked out: the Mac helper is not built yet") for warning in page["warnings"])
    finally:
        brain.http.close()
