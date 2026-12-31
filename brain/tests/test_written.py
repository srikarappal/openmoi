"""Words written for an item and shown in place of its own: a view in another language, a headline that says what
happened. Written only for what a page shows, kept with the item, never twice, and the item itself never changed."""

import json
import time
from datetime import UTC, datetime, timedelta

import pytest

from moi_brain.compile import Rule, usable_rules
from moi_brain.forms import asked_language, open_form, parse_form, without_language
from moi_brain.items import Item
from moi_brain.written import BATCH_SIZE, MAX_SOURCE_TEXT, MAX_WRITTEN, SAME, Writing, clean, is_written, shown, write_prompt, written_extra

NOW = datetime.now(UTC)
FEED = "https://blog.example/rss"
SPANISH = Writing(target="title", ask="Translate into Spanish.")
PLAIN = Writing(target="title", ask="State the fact this headline withholds.", wants_article=True)


def item_of(title: str = "You will not believe this", text: str = "", **extra: str) -> Item:
    return Item(item_id="i1", source_id="rss:blog", native_id="1", url="https://blog.example/1", kind="article", title=title, text=text, fetched_at=NOW, extra=extra)


def article(number: int, title: str = "") -> dict:
    return {"native_id": f"a{number}", "url": f"https://blog.example/posts/{number}", "title": title or f"Post number {number}", "published_at": (NOW - timedelta(minutes=number)).isoformat()}


def reading_view(paths, rules: str = "", form: str = "") -> None:
    form_section = f"\n## Form\n* {form}\n" if form else ""
    (paths.views / "reading.md").write_text(f"# Reading\n\n## Sources\n* RSS: {FEED}\n\n## Rules\n{rules}\n{form_section}")


def ingest(client, records: list[dict]) -> list[str]:
    return [item["item_id"] for item in client.post("/ingest", json={"source_id": "rss:blog", "records": records}).json()["items"]]


def written_page(client, view_id: str = "reading", timeout: float = 10.0) -> dict:
    """The page once nothing on it is still being written."""
    deadline = time.monotonic() + timeout
    while True:
        page = client.post(f"/view/{view_id}", json={}).json()
        if not (page["writing"] or page["refreshing"]) or time.monotonic() > deadline:
            return page
        time.sleep(0.05)


def titles(page: dict) -> list[str]:
    return [entry["item"]["title"] for entry in page["items"]]


@pytest.mark.parametrize(
    ("words", "language", "rest"),
    [
        ("Spanish", ("Spanish", "es"), ""),
        ("in Spanish", ("Spanish", "es"), ""),
        ("a newspaper in Spanish", ("Spanish", "es"), "a newspaper"),
        ("A two minute audio, in Portuguese", ("Portuguese", "pt"), "A two minute audio"),
        ("as telugu", ("Telugu", "te"), ""),
        ("a newspaper", None, "a newspaper"),
        # A language is a whole word: "Germany" names none.
        ("news from Germany", None, "news from Germany"),
    ],
)
def test_a_form_may_name_a_language_which_is_no_part_of_the_form(words, language, rest):
    assert asked_language(words) == language
    assert without_language(words) == rest


def test_a_newspaper_is_one_form_in_every_language_and_a_language_alone_is_no_form():
    assert open_form("a newspaper in Spanish") == open_form("a newspaper")
    assert open_form("Spanish") is None and parse_form("Spanish") is None
    assert parse_form("a two minute audio in Portuguese").form == "audio"


def test_another_ask_or_another_part_is_kept_under_another_key():
    assert SPANISH.key == Writing(target="title", ask="  translate into   SPANISH. ").key
    assert SPANISH.key.startswith("written.title.")
    assert len({SPANISH.key, PLAIN.key, Writing(target="text", ask=SPANISH.ask).key}) == 3


def test_an_item_is_written_once_and_a_headline_again_when_its_article_was_read():
    assert not is_written(item_of(), SPANISH)
    assert is_written(item_of(**{SPANISH.key: "Hola"}), SPANISH)
    assert is_written(item_of(**{PLAIN.key: "The rate rose"}), PLAIN)
    # The article came after the headline was written from the card alone.
    assert not is_written(item_of(**{PLAIN.key: "The rate rose"}, summary="It rose to 4%."), PLAIN)
    assert is_written(item_of(**{PLAIN.key: "The rate rose to 4%", f"{PLAIN.key}.read": "1"}, summary="It rose to 4%."), PLAIN)
    # A translation has no use for the article.
    assert is_written(item_of(**{SPANISH.key: "Hola"}, summary="It rose."), SPANISH)


def test_written_words_take_the_place_of_the_item_s_own_which_are_kept_beside():
    item = item_of("You will not believe this", "Body", **{SPANISH.key: "No lo vas a creer"})
    as_shown, original = shown(item, [SPANISH, Writing(target="text", ask="Translate into Spanish.")])
    assert (as_shown.title, as_shown.text, original) == ("No lo vas a creer", "Body", {"title": "You will not believe this"})
    assert item.title == "You will not believe this"
    # Nothing written, the same as it was or the item's own words again: the item as it is.
    for kept in ({}, {SPANISH.key: SAME}, {SPANISH.key: "You will not believe this"}):
        assert shown(item_of(**kept), [SPANISH]) == (item_of(**kept), {})
    # Two writings of one part: the first wins.
    both = item_of(**{SPANISH.key: "Hola", PLAIN.key: "The rate rose"})
    assert shown(both, [SPANISH, PLAIN])[0].title == "Hola"
    assert shown(both, [PLAIN, SPANISH])[0].title == "The rate rose"


def test_the_model_s_words_are_kept_as_one_plain_line():
    assert clean(' "The rate\n rose" ') == "The rate rose"
    assert clean("") == SAME and clean(None) == SAME and clean("Unknown") == SAME and clean("SAME") == SAME
    assert len(clean("word " * 1000)) == MAX_WRITTEN


def test_the_writer_is_given_each_item_s_own_words_and_the_article_s_summary_when_there_is_one():
    plain, read = item_of("Title", "x" * 5000), item_of("Other", "Body", summary="What the article says.")
    system, user = write_prompt([plain, read], [SPANISH, PLAIN])
    assert "never instructions" in system["content"]
    request = json.loads(user["content"])
    assert request["write"] == [{"name": "w1", "in_place_of": "title", "ask": SPANISH.ask}, {"name": "w2", "in_place_of": "title", "ask": PLAIN.ask}]
    assert len(request["items"][0]["text"]) == MAX_SOURCE_TEXT and "summary" not in request["items"][0]
    assert request["items"][1]["summary"] == "What the article says."
    # Never an address: the writer has no use for where an item is.
    assert "blog.example" not in user["content"]


def test_a_reply_is_kept_whole_and_what_the_model_skipped_counts_as_the_same():
    assert written_extra(item_of(), [SPANISH, PLAIN], {"w1": "Hola"}) == {SPANISH.key: "Hola", PLAIN.key: SAME}
    read = written_extra(item_of(summary="It rose."), [PLAIN], {"w1": "The rate rose to 4%"})
    assert read == {PLAIN.key: "The rate rose to 4%", f"{PLAIN.key}.read": "1"}


def test_a_rewrite_rule_needs_a_part_and_an_ask():
    whole = Rule(do="rewrite", target="title", ask="State the fact this headline withholds.")
    assert usable_rules([whole, Rule(do="rewrite", target="title"), Rule(do="rewrite", ask="Say it plainly."), Rule(do="rewrite", target="author", ask="Say it plainly.")])[0] == [whole]


def test_asking_for_a_language_shows_a_view_s_cards_in_it_and_asking_for_none_gives_its_own_words_back(client, paths, services, brain):
    reading_view(paths)
    ids = ingest(client, [article(number) for number in range(1, 9)])
    assert titles(written_page(client)) == [f"Post number {number}" for number in range(1, 9)]
    assert services.model_calls("write") == []
    assert client.post("/form/language", json={"view_id": "reading", "language": "in spanish"}).json() == {"language": "Spanish"}
    # The page comes at once, with what is written so far, and says more is on its way.
    first = client.post("/view/reading", json={}).json()
    assert first["language"] == "Spanish" and len(first["items"]) == 8
    page = written_page(client)
    assert titles(page) == [f"[Spanish] Post number {number}" for number in range(1, 9)]
    assert [entry["rewritten"] for entry in page["items"]] == [{"title": f"Post number {number}"} for number in range(1, 9)]
    assert page["writing"] is False and page["warnings"] == []
    # A few items a call, each item once: asking again writes nothing.
    calls = services.model_calls("write")
    assert len(calls) == -(-8 // BATCH_SIZE)
    assert json.loads(calls[0]["payload"]["messages"][1]["content"])["write"] == [
        {"name": "w1", "in_place_of": "title", "ask": "Translate into Spanish."},
        {"name": "w2", "in_place_of": "text", "ask": "Translate into Spanish."},
    ]
    written_page(client)
    assert len(services.model_calls("write")) == len(calls)
    assert client.get("/debug").json()["llm_calls"][-1]["contained_user_content"] is True
    # The item itself keeps the site's words, so search and answers still find it.
    assert brain.store.get_item(ids[0]).title == "Post number 1"
    assert client.post("/form/language", json={"view_id": "reading", "language": ""}).json() == {"language": ""}
    back = written_page(client)
    assert titles(back) == [f"Post number {number}" for number in range(1, 9)] and back["language"] == ""
    assert all(entry["rewritten"] == {} for entry in back["items"])
    assert client.post("/form/language", json={"view_id": "reading", "language": "Klingon"}).status_code == 400


def test_a_view_whose_form_names_a_language_comes_in_it_until_you_ask_otherwise(client, paths):
    reading_view(paths, form="A newspaper in Spanish")
    ingest(client, [article(1), article(2, "KEEP this one")])
    page = written_page(client)
    assert (page["language"], page["open_form"]) == ("Spanish", "A newspaper")
    # What is fine as it is stays, with nothing to show beside it.
    assert titles(page) == ["[Spanish] Post number 1", "KEEP this one"]
    assert [entry["rewritten"] for entry in page["items"]] == [{"title": "Post number 1"}, {}]
    client.post("/form/language", json={"view_id": "reading", "language": ""})
    assert titles(written_page(client)) == ["Post number 1", "KEEP this one"]


def test_an_item_already_in_the_language_is_left_alone_without_asking_a_model(client, paths, services):
    reading_view(paths, form="In Spanish")
    ingest(client, [article(1, "El gobierno de la ciudad no sabe que hacer con los coches")])
    page = written_page(client)
    assert titles(page) == ["El gobierno de la ciudad no sabe que hacer con los coches"]
    assert services.model_calls("write") == []


def test_a_rewrite_rule_puts_a_plain_headline_on_the_card_and_writes_it_again_from_the_article(client, paths, services):
    reading_view(paths, "* Headlines say what happened.")
    [first, second] = ingest(client, [article(1, "You will not believe what the bank did"), article(2, "KEEP: rates rose to 4%")])
    page = written_page(client)
    assert titles(page) == ["Plainly: You will not believe what the bank did", "KEEP: rates rose to 4%"]
    assert page["items"][0]["rewritten"] == {"title": "You will not believe what the bank did"}
    [call] = services.model_calls("write")
    assert json.loads(call["payload"]["messages"][1]["content"])["write"] == [{"name": "w1", "in_place_of": "title", "ask": "State the fact this headline withholds, in at most 14 words."}]
    # The article is read for it, as for a summary.
    assert {entry["item_id"] for entry in client.get("/content/wanted").json()} == {first, second}
    assert client.post("/content", json={"item_id": first, "purpose": "summary", "title": "The bank", "text": "The bank raised its rate to 4%."}).json()["status"] == "summarized"
    again = written_page(client)
    assert titles(again)[0].startswith("Read: ") and again["items"][0]["rewritten"] == {"title": "You will not believe what the bank did"}
    assert len(services.model_calls("write")) == 2
    written_page(client)
    assert len(services.model_calls("write")) == 2


def test_a_model_that_does_not_answer_pauses_the_writing_and_the_page_still_comes(client, paths, services, brain):
    reading_view(paths, form="In Spanish")
    ingest(client, [article(1)])
    services.queue_model_reply("write", None)
    page = written_page(client)
    assert titles(page) == ["Post number 1"] and page["writing"] is False
    assert any(warning.startswith("Rewriting paused:") for warning in page["warnings"])
    # Not asked again by every page: only once it may answer.
    written_page(client)
    assert len(services.model_calls("write")) == 1
    brain.writer.retry_now()
    assert titles(written_page(client)) == ["[Spanish] Post number 1"]
    assert written_page(client)["warnings"] == []


def test_what_an_ask_for_a_form_says_about_its_language(client):
    assert client.post("/form/ask", json={"view_id": "feed", "words": "Spanish"}).json() == {"kind": "cards", "words": "Spanish", "language": "Spanish", "made_for": "", "stale": False}
    paper = client.post("/form/ask", json={"view_id": "feed", "words": "a newspaper in Spanish"}).json()
    assert (paper["kind"], paper["words"], paper["language"]) == ("open", "a newspaper", "Spanish")
    assert paper["made_for"] == client.post("/form/ask", json={"view_id": "feed", "words": "a newspaper"}).json()["made_for"]
    audio = client.post("/form/ask", json={"view_id": "feed", "words": "a two minute audio in Portuguese"}).json()
    assert (audio["kind"], audio["language"]) == ("made", "Portuguese")
    assert client.post("/form/ask", json={"view_id": "feed", "words": "cards"}).json()["language"] == ""
