"""Rules and time: a rule that ends by itself ("tonight", "until Friday") and a hold, which keeps a story back
until it is old enough to come once, with what changed since its first report."""

import time
from datetime import UTC, datetime, timedelta

import pytest
from conftest import TOKEN
from fastapi.testclient import TestClient
from helpers import FixedClock

import json

from moi_brain.api import create_app
from moi_brain.brain import Brain, form_due, held_words
from moi_brain.forms import FORMS, Ready, asked_ready, chapter_count, items_wanted, latest_ready, parse_form
from moi_brain.compile import HOLD_HOURS, MAX_HOLD_HOURS, Condition, Rule, usable_rules
from moi_brain.items import Item
from moi_brain.rank import applies, live, rank
from moi_brain.timed import timed, with_end

# A Thursday evening.
EVENING = datetime(2026, 12, 31, 20, 15, tzinfo=UTC)


def item_of(number: int, title: str, topics: list[str] | None = None, hours_old: float = 1.0) -> Item:
    return Item(item_id=f"i{number}", source_id="rss:a", native_id=str(number), url=f"https://a.example/{number}", kind="article", title=title, topics=topics or [], tagged=True, fetched_at=EVENING - timedelta(hours=hours_old), published_at=EVENING - timedelta(hours=hours_old))


def record(native: str, title: str, at: datetime) -> dict:
    return {"native_id": native, "url": f"https://x.example/{native}", "title": title, "published_at": at.isoformat()}


def settled(client, view_id: str = "news") -> dict:
    deadline = time.monotonic() + 10
    while True:
        page = client.post(f"/view/{view_id}", json={}).json()
        if not page["refreshing"] or time.monotonic() > deadline:
            return page
        time.sleep(0.05)


def titles(page: dict) -> list[str]:
    return [entry["item"]["title"] for entry in page["items"]]


@pytest.fixture
def timed_brain(paths, settings, services):
    clock = FixedClock(EVENING)
    brain = Brain(paths, settings, youtube_base=services.base_url, clock=clock)
    yield brain, TestClient(create_app(brain, TOKEN), headers={"x-moi-token": TOKEN}), clock
    brain.http.close()


@pytest.mark.parametrize(
    ("line", "words", "end", "written"),
    [
        ("Nothing bleak tonight.", "Nothing bleak.", datetime(2027, 1, 1, 6, 0), "Nothing bleak (until 2027-01-01 06:00)."),
        ("No politics until Friday", "No politics", datetime(2027, 1, 1, 0, 0), "No politics (until 2027-01-01 00:00)."),
        ("No sports for the next two hours.", "No sports.", datetime(2026, 12, 31, 22, 15), "No sports (until 2026-12-31 22:15)."),
        ("Only people I know, for a day.", "Only people I know.", datetime(2027, 1, 1, 20, 15), "Only people I know (until 2027-01-01 20:15)."),
        ("Hide crypto this week.", "Hide crypto.", datetime(2027, 1, 4, 0, 0), "Hide crypto (until 2027-01-04 00:00)."),
        ("Pin science this month.", "Pin science.", datetime(2027, 1, 1, 0, 0), "Pin science (until 2027-01-01 00:00)."),
        ("No news until 7am.", "No news.", datetime(2027, 1, 1, 7, 0), "No news (until 2027-01-01 07:00)."),
        ("No news until 9:30 pm", "No news", datetime(2026, 12, 31, 21, 30), "No news (until 2026-12-31 21:30)."),
        ("No shorts today!", "No shorts!", datetime(2027, 1, 1, 0, 0), "No shorts (until 2027-01-01 00:00)!"),
        ("Quiet until Thursday.", "Quiet.", datetime(2027, 1, 7, 0, 0), "Quiet (until 2027-01-07 00:00)."),
    ],
)
def test_a_rule_line_names_its_end_in_passing_and_gets_it_written_out(line, words, end, written):
    assert timed(line, EVENING) == (words, end.replace(tzinfo=UTC), written)


def test_an_end_written_out_stays_where_it_is_whenever_the_line_is_read():
    line = "Hide politics (until 2027-01-02 06:00)."
    for now in (EVENING, EVENING + timedelta(days=9)):
        assert timed(line, now) == ("Hide politics.", datetime(2027, 1, 2, 6, 0, tzinfo=UTC), line)
    # A day alone ends as that day begins; a date that is none is not an end.
    assert timed("Hide politics (until 2027-01-05).", EVENING)[1] == datetime(2027, 1, 5, tzinfo=UTC)
    assert timed("Hide politics (until 2027-02-31 06:00).", EVENING)[1] is None


@pytest.mark.parametrize("line", ["No politics.", "tonight", "Hide posts about the fortnight", "No tomorrowland posts", "Until further notice, no sports", "Hide forty year old news", "Hold politics for 6 hours.", "Delay the news for a day"])
def test_a_line_that_names_no_time_has_no_end_and_stays_as_written(line):
    assert timed(line, EVENING) == (line, None, line)


def test_a_hold_may_end_by_itself_too_when_it_says_so_in_other_words():
    assert timed("Hold politics for 6 hours, this week.", EVENING)[:2] == ("Hold politics for 6 hours.", datetime(2027, 1, 4, tzinfo=UTC))


def test_before_six_in_the_morning_tonight_is_this_night():
    assert timed("No news tonight", EVENING.replace(day=30, hour=2))[1] == datetime(2026, 12, 30, 6, 0, tzinfo=UTC)
    assert with_end("No news", datetime(2027, 1, 1, 6, 0)) == "No news (until 2027-01-01 06:00)."


def test_a_rule_whose_end_has_passed_applies_to_nothing_and_orders_nothing():
    ends = Rule(do="hide", when=Condition(field="topic", op="eq", value="politics"), until=EVENING + timedelta(hours=10))
    politics = item_of(1, "Senate votes", ["politics"])
    assert applies(ends, politics, EVENING) and not applies(ends, politics, EVENING + timedelta(hours=10))
    assert live([ends, Rule(do="note")], EVENING + timedelta(hours=11)) == [Rule(do="note")]
    items = [politics, item_of(2, "A bakery wins")]
    assert [entry.item.title for entry in rank(items, [ends], EVENING)[0]] == ["A bakery wins"]
    assert {entry.item.title for entry in rank(items, [ends], EVENING + timedelta(hours=11))[0]} == {"Senate votes", "A bakery wins"}
    # A sort that ended sorts nothing either.
    cheap_first = Rule(do="sort", field="age_hours", ascending=False, until=EVENING + timedelta(hours=1))
    assert [entry.item.item_id for entry in rank(items, [cheap_first], EVENING + timedelta(hours=2))[0]] == [entry.item.item_id for entry in rank(items, [], EVENING + timedelta(hours=2))[0]]


def test_a_hold_rule_gets_a_length_of_its_own():
    usable, _ = usable_rules([Rule(do="hold"), Rule(do="hold", hours=6), Rule(do="hold", hours=-3), Rule(do="hold", hours=99999)])
    assert [rule.hours for rule in usable] == [HOLD_HOURS, 6, HOLD_HOURS, MAX_HOLD_HOURS]
    assert (held_words(24), held_words(6), held_words(72), held_words(1), held_words(1.5)) == ("a day", "6 hours", "3 days", "an hour", "1.5 hours")


def test_a_rule_for_tonight_holds_until_morning_with_its_end_in_the_file_and_no_model_asked_again(timed_brain, paths, services):
    _, client, clock = timed_brain
    view = paths.views / "news.md"
    view.write_text("# News\n\n## Sources\n* RSS: https://x.example/rss\n\n## Rules\n* No politics tonight.\n* No sports (until 2020-01-01 06:00).\n")
    client.post("/ingest", json={"source_id": "rss:x", "records": [record("p1", "Senate debates the election budget", EVENING - timedelta(hours=1)), record("b1", "Local bakery wins national prize", EVENING - timedelta(hours=2)), record("s1", "The football match went to penalties", EVENING - timedelta(hours=3))]})
    page = settled(client)
    assert titles(page) == ["Local bakery wins national prize", "The football match went to penalties"]
    # The end is written into the file, once; the line whose end passed long ago is left as it is and does nothing.
    assert view.read_text().endswith("## Rules\n* No politics (until 2027-01-01 06:00).\n* No sports (until 2020-01-01 06:00).\n")
    assert "until Jan 1, 06:00" in page["summary"] and "sports" not in page["summary"].lower()
    asked = len(services.model_calls("compile_rules"))
    clock.moment = datetime(2027, 1, 1, 5, 59, tzinfo=UTC)
    assert "Senate debates the election budget" not in titles(settled(client))
    clock.moment = datetime(2027, 1, 1, 6, 0, tzinfo=UTC)
    assert "Senate debates the election budget" in titles(settled(client))
    # Morning came with no file touched and no model asked.
    assert view.read_text().count("(until 2027-01-01 06:00)") == 1
    assert len(services.model_calls("compile_rules")) == asked


def test_rules_written_as_plain_lines_get_their_end_written_out_too(timed_brain, paths):
    _, client, _ = timed_brain
    view = paths.views / "news.md"
    view.write_text("# News\n\n## Sources\n* RSS: https://x.example/rss\n\n## Rules\n<!-- what I want -->\nNo politics tonight.\n\n## Layout\nA quiet page tonight.\n")
    settled(client)
    assert view.read_text() == "# News\n\n## Sources\n* RSS: https://x.example/rss\n\n## Rules\n<!-- what I want -->\nNo politics (until 2027-01-01 06:00).\n\n## Layout\nA quiet page tonight.\n"


def test_a_held_story_comes_once_a_day_later_as_its_newest_report_with_what_changed(timed_brain, paths):
    _, client, clock = timed_brain
    (paths.views / "news.md").write_text("# News\n\n## Sources\n* RSS: https://a.example/rss\n* RSS: https://b.example/rss\n\n## Rules\n* Hold the news a day.\n")
    client.post("/ingest", json={"source_id": "rss:a", "records": [{**record("a1", "Bridge closed after storm damage downtown", EVENING - timedelta(hours=3)), "url": "https://a.example/a1"}, {**record("a2", "Local bakery wins national prize", EVENING - timedelta(hours=30)), "url": "https://a.example/a2"}]})
    client.post("/ingest", json={"source_id": "rss:b", "records": [{**record("b1", "Update: bridge closed after storm damage downtown reopens now", EVENING - timedelta(hours=1)), "url": "https://b.example/b1"}]})
    page = settled(client)
    # What is a day old already shows, saying it was held; the young story does not show at all, in any report.
    assert titles(page) == ["Local bakery wins national prize"]
    assert page["items"][0]["reasons"][-1] == "held a day" and page["items"][0]["details"] == []
    clock.moment = EVENING + timedelta(hours=20)
    assert titles(settled(client)) == ["Local bakery wins national prize"]
    clock.moment = EVENING + timedelta(hours=22)
    deadline = time.monotonic() + 10
    page = settled(client)
    while time.monotonic() < deadline and not any(entry["details"] for entry in page["items"]):
        time.sleep(0.05)
        page = settled(client)
    story = next(entry for entry in page["items"] if "ridge" in entry["item"]["title"])
    # One card for the story: its newest report, with what the update pass found changed since the first.
    assert [title for title in titles(page) if "ridge" in title] == ["Update: bridge closed after storm damage downtown reopens now"]
    assert story["reasons"][-1] == "held a day"
    assert story["details"] == [{"label": "since the first report", "value": "Update: bridge closed after storm damage downtown reopens now"}]


def test_a_hold_for_one_kind_of_story_leaves_the_rest_alone(timed_brain, paths):
    _, client, _ = timed_brain
    (paths.views / "news.md").write_text("# News\n\n## Sources\n* RSS: https://x.example/rss\n\n## Rules\n* Hold politics for 6 hours.\n")
    client.post("/ingest", json={"source_id": "rss:x", "records": [record("p1", "Senate debates the election budget", EVENING - timedelta(hours=1)), record("p2", "Election results are in", EVENING - timedelta(hours=7)), record("b1", "Local bakery wins national prize", EVENING - timedelta(hours=2))]})
    page = settled(client)
    assert set(titles(page)) == {"Election results are in", "Local bakery wins national prize"}
    reasons = {entry["item"]["title"]: entry["reasons"] for entry in page["items"]}
    assert reasons["Election results are in"][-1] == "held 6 hours" and "held 6 hours" not in reasons["Local bakery wins national prize"]


@pytest.mark.parametrize(
    ("words", "form", "days", "at"),
    [
        ("A ten minute podcast, ready Friday at 8", "audio", [4], "08:00"),
        ("audio, ready every morning at 7", "audio", [], "07:00"),
        ("a video ready at 6:30pm", "video", [], "18:30"),
        ("a digest ready every weekday at 7am", "digest", [0, 1, 2, 3, 4], "07:00"),
        ("a poster ready sundays at 9", "poster", [6], "09:00"),
        ("This week's battery papers, as a podcast for Friday's drive.", "audio", [4], "07:00"),
    ],
)
def test_a_form_says_when_it_is_to_be_ready(words, form, days, at):
    spec = parse_form(words)
    assert (spec.form, spec.ready) == (form, Ready(days=days, at=at))


def test_a_form_with_no_time_or_an_hour_that_is_none_is_made_only_when_asked():
    assert parse_form("a two minute video").ready is None
    assert parse_form("audio ready at 25").ready is None
    assert asked_ready("ready whenever") is None
    # Cards are never made, so they are never made ahead.
    assert parse_form("cards").ready is None


def test_the_last_ready_time_is_found_on_your_clock_and_your_days():
    friday_at_8 = Ready(days=[4], at="08:00")
    # Thursday evening: the Friday before; Friday at 8 sharp: that very moment.
    assert latest_ready(friday_at_8, EVENING) == datetime(2026, 12, 25, 8, 0, tzinfo=UTC)
    assert latest_ready(friday_at_8, datetime(2027, 1, 1, 8, 0, tzinfo=UTC)) == datetime(2027, 1, 1, 8, 0, tzinfo=UTC)
    assert latest_ready(Ready(at="07:00"), EVENING) == datetime(2026, 12, 31, 7, 0, tzinfo=UTC)
    assert latest_ready(Ready(at="21:00"), EVENING) == datetime(2026, 12, 30, 21, 0, tzinfo=UTC)


def test_a_form_is_due_from_ten_minutes_before_its_time_until_it_was_made_or_is_long_gone():
    daily = Ready(at="21:00")
    assert form_due(daily, EVENING, None) is None or form_due(daily, EVENING, None) == datetime(2026, 12, 30, 21, 0, tzinfo=UTC)
    # 20:15 is 45 minutes early: yesterday's is the last one, and it passed 23 hours ago, too long to matter.
    assert form_due(daily, EVENING, None) is None
    nearly = EVENING.replace(hour=20, minute=52)
    due = form_due(daily, nearly, None)
    assert due == datetime(2026, 12, 31, 21, 0, tzinfo=UTC)
    assert form_due(daily, nearly, due.isoformat()) is None and form_due(daily, nearly, "not a time") == due
    # openMoi was closed over the ready time and you are back three hours later: it is made now.
    assert form_due(daily, EVENING.replace(hour=23, minute=50), None) == due
    assert form_due(daily, EVENING.replace(hour=23, minute=50), "2026-12-30T21:00:00+00:00") == due


def test_a_view_that_makes_its_form_ahead_is_on_the_schedule_until_it_was_made(timed_brain, paths):
    _, client, clock = timed_brain
    (paths.views / "papers.md").write_text("# Papers\n\n## Sources\n* RSS: https://x.example/rss\n\n## Form\n* A ten minute podcast, ready at 9pm\n")
    assert client.get("/schedule").json() == [] or all(entry["form_due"] is None for entry in client.get("/schedule").json())
    clock.moment = EVENING.replace(hour=20, minute=51)
    [entry] = [found for found in client.get("/schedule").json() if found["view_id"] == "papers"]
    assert (entry["form"], entry["form_due"], entry["edition"]) == ("A ten minute podcast, ready at 9pm", "2026-12-31T21:00:00Z", None)
    # While it is open the view does not make that form by itself every half hour: the schedule does, once.
    assert client.post("/view/papers", json={}).json()["form"] == ""
    assert client.post("/schedule/form_made", json={"view_id": "papers", "ready": entry["form_due"]}).json() == {"status": "done"}
    assert [found["form_due"] for found in client.get("/schedule").json() if found["view_id"] == "papers"] == [None]
    clock.moment += timedelta(days=1)
    assert [found["form_due"] for found in client.get("/schedule").json() if found["view_id"] == "papers"] == ["2027-01-01T21:00:00Z"]


@pytest.mark.parametrize(("words", "form", "seconds"), [("a 38 minute podcast", "audio", 2280), ("a one hour podcast", "audio", 3600), ("a three hour podcast", "audio", 3600), ("a 38 minute video", "video", 600), ("a 38 minute digest", "digest", 600)])
def test_something_to_listen_to_may_run_an_hour_and_the_rest_ten_minutes(words, form, seconds):
    spec = parse_form(words)
    assert (spec.form, spec.seconds) == (form, seconds)


def test_a_long_form_is_written_in_chapters_each_from_items_of_its_own():
    assert [chapter_count(FORMS["audio"], seconds) for seconds in (120, 300, 301, 2280, 3600)] == [1, 1, 2, 8, 12]
    assert chapter_count(FORMS["poster"], 3600) == 1
    assert [items_wanted(parse_form(words)) for words in ("audio", "a ten minute podcast", "a 38 minute podcast", "a one hour podcast")] == [24, 24, 64, 96]


def test_a_38_minute_podcast_is_eight_chapters_that_open_once_carry_on_and_close(timed_brain, paths, services):
    brain, client, _ = timed_brain
    (paths.views / "news.md").write_text("# News\n\n## Sources\n* RSS: https://x.example/rss\n")
    long_text = " ".join(f"Sentence {number} of a long article." for number in range(400))
    client.post("/ingest", json={"source_id": "rss:x", "records": [{**record(f"n{number}", f"Story number {number}", EVENING - timedelta(minutes=number)), "text": long_text} for number in range(1, 41)]})
    settled(client)
    spec = parse_form("a 38 minute podcast")
    title, entries = brain.script_items("news", [], items_wanted(spec))
    assert len(entries) == 40
    script = brain.write_script(title, spec, entries)
    calls = [json.loads(call["payload"]["messages"][1]["content"]) for call in services.model_calls("script")]
    assert len(calls) == 8
    assert [len(call["items"]) for call in calls] == [5] * 8
    # Every item goes to one chapter, in the view's order, with enough of its words to talk about.
    assert [item["title"] for call in calls for item in call["items"]] == [entry.item.title for entry in entries]
    assert all(len(item["text"]) == 3000 for item in calls[0]["items"])
    assert "part 1 of 8, the opening" in calls[0]["asked_for"] and "part 4 of 8, a middle part" in calls[3]["asked_for"] and "part 8 of 8, the last part" in calls[7]["asked_for"]
    assert all(call["words"] == round(2280 / 8 * 150 / 60) for call in calls)
    # One script, with each scene pointing at the items of its own chapter.
    assert len(script.scenes) == sum(min(len(call["items"]), call["scenes"]) for call in calls)
    assert script.scenes[0].item_ids == [entries[0].item.item_id] and script.scenes[-1].item_ids[0] in {entry.item.item_id for entry in entries[35:]}
