"""The declared item fields: one entry gives a number to compare, a filter that needs no model and a detail to show."""

from datetime import UTC, datetime

import pytest

from moi_brain.compile import FIXED_FIELDS, RULES_PROMPT, Condition, Rule, quick_filter
from moi_brain.fields import DECLARED, FIELDS, detail_options, filter_of, filter_options, filter_sentence, from_words, number_of, stated
from moi_brain.items import normalize
from moi_brain.rank import applies

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
PRICE, WEIGHT, SCORE = FIELDS["price_usd"], FIELDS["weight_lb"], FIELDS["score"]


@pytest.mark.parametrize(
    ("field", "text", "expected"),
    [
        (PRICE, "$1,299.00", ("$1,299.00", 1299.0)),
        (PRICE, "USD 1899", ("USD 1899", 1899.0)),
        (PRICE, "1899 USD", ("1899 USD", 1899.0)),
        (PRICE, "$0.54/count $12.99", ("$12.99", 12.99)),
        (PRICE, "€24,99", None),
        (PRICE, "", None),
        (WEIGHT, "Light at 2.6 lb", ("2.6 lb", 2.6)),
        (WEIGHT, "3 Pounds of flour", ("3 Pounds", 3.0)),
        (WEIGHT, "a 5 lbx thing", None),
        (SCORE, "512", ("512", 512.0)),
        (SCORE, "many", None),
    ],
)
def test_a_field_reads_its_number_as_written_and_in_its_own_unit(field, text, expected):
    assert stated(field, text) == expected


def test_other_units_are_counted_in_the_field_s_own():
    assert number_of(WEIGHT, {"weight_text": "1.2kg"}) == pytest.approx(2.645, abs=0.001)
    assert number_of(WEIGHT, {}) is None


def test_words_fill_a_field_the_site_did_not_give_only_beside_the_field_it_goes_with():
    assert from_words({"price_text": "$999"}, "Aero, light at 2.6 lb") == {"weight_text": "2.6 lb"}
    assert from_words({"price_text": "$999", "weight_text": "1 kg"}, "Aero, light at 2.6 lb") == {}
    # A post that mentions a weight is not a product that has one.
    assert from_words({}, "I lost 5 lbs this month") == {}
    priced = normalize("page:store.example", {"title": "Aero", "url": "https://store.example/aero", "text": "Light at 2.6 lb", "extra.price_text": "$999"}, NOW)
    assert priced.extra["weight_text"] == "2.6 lb"


@pytest.mark.parametrize("field", DECLARED, ids=[field.name for field in DECLARED])
def test_every_filter_a_field_offers_is_read_back_as_its_own_condition(field):
    """The sentence the setup window writes is the one the compiler reads, for every field declared."""
    for side, op in (("above", "gt"), ("below", "lt")):
        sentence = filter_sentence(field, side, "12.5")
        assert filter_of(sentence) == (field.name, op, "12.5")
        assert quick_filter(sentence) == Rule(do="hide", when=Condition(field=field.name, op=op, value="12.5"))


def test_a_sentence_no_field_offers_is_left_for_the_model():
    assert filter_of("Hide weights above 4") is None
    assert filter_of("Hide USD prices above $") is None
    assert quick_filter("Hide the expensive ones") is None
    assert quick_filter('Hide items containing "sponsored"') == Rule(do="hide", when=Condition(field="text", op="contains", value="sponsored"))


def test_options_cover_only_what_the_items_state():
    posts = [{"score": "512", "comments": "88"}, {"score": "3"}]
    assert [option.key for option in filter_options(posts)] == ["text", "score:below", "comments:below"]
    assert [option.shown for option in detail_options(posts)] == ["score=points", "comments=comments"]
    listing = [{"price_text": "$999", "weight_text": "2.6 lb"}, {"price_text": "€20"}]
    options = {option.key: option for option in filter_options(listing)}
    assert list(options) == ["text", "price_usd:above", "weight_lb:above"]
    assert options["price_usd:above"].sentence == "Hide USD prices above ${value}"
    assert options["price_usd:above"].ask == "Maximum price in dollars"
    assert options["weight_lb:above"].sentence == "Hide weights above {value} lb"
    # A price is always on the card; a weight is there when asked for.
    assert [option.name for option in detail_options(listing)] == ["weight_lb"]
    assert [option.key for option in filter_options([{"price_text": "€20"}])] == ["text"]


def test_rules_compare_every_declared_field_and_the_model_is_told_of_each():
    post = normalize("page:forum.example", {"title": "First loaf", "url": "https://forum.example/loaf", "extra.score": "512", "extra.comments": "2"}, NOW)
    assert applies(Rule(do="hide", when=Condition(field="score", op="gt", value=100)), post, NOW)
    assert not applies(Rule(do="hide", when=Condition(field="score", op="lt", value=100)), post, NOW)
    assert applies(Rule(do="hide", when=Condition(field="comments", op="lt", value=20)), post, NOW)
    # An item that states no number for a field matches neither way.
    assert not applies(Rule(do="hide", when=Condition(field="price_usd", op="gt", value=1)), post, NOW)
    assert not applies(Rule(do="hide", when=Condition(field="price_usd", op="lt", value=1)), post, NOW)
    for field in DECLARED:
        assert field.name in FIXED_FIELDS
        assert f"* {field.name}: {field.meaning}; use gt or lt." in RULES_PROMPT
    assert "<declared fields>" not in RULES_PROMPT
