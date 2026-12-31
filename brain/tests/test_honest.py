"""An honest page: results that are paid for are left out and counted, lines that hurry you are taken out, and a
price comes with the fees the page states beside it."""

from datetime import UTC, datetime

import pytest

from moi_brain.honest import is_paid, left_out, real_total, without_pushes
from moi_brain.items import Detail, Item

NOW = datetime.now(UTC)


def item_of(text: str = "", **extra: str) -> Item:
    return Item(item_id="i1", source_id="site:shop.example", native_id="1", url="https://shop.example/1", kind="product", title="Desk lamp", text=text, fetched_at=NOW, extra=extra)


@pytest.mark.parametrize(
    "record",
    [
        {"title": "Sponsored: smart lamp bundle"},
        {"title": "Sponsored Smart lamp bundle"},
        {"title": "Ad · Smart lamp bundle"},
        {"title": "Smart lamp bundle", "extra.sponsored": "Sponsored"},
        {"title": "Smart lamp bundle", "extra.badge": "Promoted"},
    ],
)
def test_a_result_the_page_marks_as_paid_for_is_paid_for(record):
    assert is_paid(record)


@pytest.mark.parametrize("record", [{"title": "Adjustable desk lamp"}, {"title": "Additional shade"}, {"title": "A lamp our sponsors like"}, {"title": "Lamp", "extra.badge": "Best seller"}, {"title": None}])
def test_a_result_that_only_sounds_like_it_is_not(record):
    assert not is_paid(record)


def test_lines_that_hurry_you_are_taken_out_and_named():
    text = "A dimmable lamp with a USB port. Only 2 left in stock - order soon! 14 people are viewing this right now. Deal ends in 02:13:55. Ships in two days."
    kept, pushes = without_pushes(text)
    assert kept == "A dimmable lamp with a USB port. Ships in two days."
    assert pushes == ["Only 2 left in stock - order soon!", "14 people are viewing this right now.", "Deal ends in 02:13:55."]
    assert without_pushes("Selling fast! Brass, 40 cm.") == ("Brass, 40 cm.", ["Selling fast!"])
    assert without_pushes("Offer ends in 3 hours 20 minutes") == ("", ["Offer ends in 3 hours 20 minutes"])
    # Words about the thing itself stay as they are, to the letter.
    for plain in ("The only lamp left of its kind.", "It ends in a brass finial.", "A fast charger is in the box.", ""):
        assert without_pushes(plain) == (plain, [])


def test_the_real_total_is_the_price_with_the_fees_the_page_states():
    assert real_total(item_of("Shipping $4.99. Service fee: $1.50.", price_text="$24.99")) == Detail(label="total", value="$31.48, with shipping $4.99 and service fee $1.50")
    assert real_total(item_of("", price_text="$1,200", fees_text="cleaning fee $85, taxes and fees $164.20")) == Detail(label="total", value="$1,449.20, with cleaning fee $85 and taxes and fees $164.20")
    # No fee stated, free shipping, another money or no price at all: nothing is made up.
    for honest in (item_of("Ships free.", price_text="$24.99"), item_of("Shipping $0", price_text="$24.99"), item_of("Shipping €4", price_text="$24.99"), item_of("Shipping $4.99"), item_of(price_text="$24.99")):
        assert real_total(honest) is None


def test_one_line_says_what_was_left_out():
    assert left_out(0, []) == ""
    assert left_out(9, []) == "9 sponsored results never drew."
    assert left_out(1, ["Only 2 left!"]) == '1 sponsored result never drew. 1 line that hurries you was left out ("Only 2 left!").'
    many = left_out(0, ["Only 2 left!", "Hurry", "Selling fast!", "Last chance", "Only 2 left!"])
    assert many == '5 lines that hurry you were left out ("Only 2 left!", "Hurry", "Selling fast!" and more).'


def test_a_page_you_turn_into_your_own_comes_without_what_pushes(client, brain):
    records = [
        {"native_id": "B1", "url": "/dp/B1", "title": "Dimmable LED desk lamp", "text": "With a USB port. Only 2 left in stock - order soon! Shipping $4.99.", "extra.price_text": "$24.99"},
        {"native_id": "B2", "url": "/dp/B2", "title": "Sponsored: smart lamp bundle", "extra.price_text": "$89.99"},
        {"native_id": "B3", "url": "/dp/B3", "title": "Architect clamp lamp", "extra.price_text": "$39.00"},
        {"native_id": "B4", "url": "/dp/B4", "title": "Travel lamp", "extra.sponsored": "Sponsored", "extra.price_text": "$12.00"},
    ]
    answer = client.post("/ingest", json={"source_id": "site:shop.example", "records": records, "page_url": "https://shop.example/s?k=lamp", "view_id": "site_shop.example", "kind": "listing"}).json()
    shown = answer["view_items"]
    assert [entry["item"]["title"] for entry in shown] == ["Dimmable LED desk lamp", "Architect clamp lamp"]
    assert shown[0]["item"]["text"] == "With a USB port. Shipping $4.99."
    assert shown[0]["details"] == [{"label": "total", "value": "$29.98, with shipping $4.99"}] and shown[1]["details"] == []
    assert answer["note"] == '2 sponsored results never drew. 1 line that hurries you was left out ("Only 2 left in stock - order soon!").'
    # What was paid for is not kept at all; what is kept has the page's own words, for search and for the original.
    kept = {item.title: item.text for item in brain.store.recent_items(NOW.replace(year=NOW.year - 1), 50, seen_too=True)}
    assert set(kept) == {"Dimmable LED desk lamp", "Architect clamp lamp"}
    assert "Only 2 left in stock" in kept["Dimmable LED desk lamp"]
    # A page that pushes nothing says nothing.
    plain = client.post("/ingest", json={"source_id": "site:shop.example", "records": records[2:3], "view_id": "site_shop.example", "kind": "listing"}).json()
    assert plain["note"] == ""
