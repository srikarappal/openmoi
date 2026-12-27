"""The numbers an item states about itself (a price, a weight, a score), each declared once, in FIELDS.

An entry says where an item keeps the words, how a number is read out of them and what a rule calls it. From that one
entry the ranker compares it, the compiler accepts it in rules and tells the model about it, the setup window offers a
filter for it that needs no model ("Hide USD prices above $1500") and a stock layout can show it on each card.
Adding a number (a rating, a distance, a length) is one more entry; no other module names a field of its own.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field

Side = Literal["above", "below"]
Op = Literal["gt", "lt"]
SIDE_OPS: dict[Side, Op] = {"above": "gt", "below": "lt"}
# An amount as sites write it ("1,299.00", "24,99", "512") and as a filter sentence writes it ("1500", "2.5").
AMOUNT = r"\d[\d.,]*\d|\d"
PLAIN_NUMBER = r"[0-9]+(?:\.[0-9]+)?"
# One entry of a stock layout's list of details: where the words are, then what a bare number counts.
DETAIL_ENTRY = re.compile(r"[a-z0-9_]+(?:=[a-z0-9_]+)?")


class ItemField(BaseModel):
    """One number of an item that rules compare and layouts show."""

    # What a rule calls it and what it means, for the model that writes rules from plain words.
    name: str
    meaning: str
    # One of it and many, as people say them: "price", "USD prices".
    label: str
    plural: str
    # Where an item keeps the words: extra[...].
    extra: str
    # How a rule's number is written ("$1500", "4 lb", "100"). Then every spelling read from an item, in lower case,
    # with what one of it is worth in that unit. No spellings: the words are a bare number.
    unit: str = ""
    unit_first: bool = False
    units: dict[str, float] = Field(default_factory=dict)
    # A number followed by this is something else ("$0.54/count" is not the product's price).
    not_before: str = ""
    # Read from the title and text when the site gave no such field, only on items that state this other field.
    from_text: bool = False
    beside: str = ""
    # The filters the setup window offers, the unit in words it asks with and an example of an answer.
    filters: tuple[Side, ...] = ()
    unit_words: str = ""
    example: str = ""
    # A stock layout can show it on each card; a bare number is followed by what it counts.
    detail: bool = False
    counted_as: str = ""


DECLARED = (
    ItemField(
        name="price_usd",
        meaning="the price in US dollars of an item that states one",
        label="price",
        plural="USD prices",
        extra="price_text",
        unit="$",
        unit_first=True,
        units={"$": 1.0, "usd": 1.0},
        not_before=r"\s*(?:/|per\b)",
        filters=("above",),
        unit_words="dollars",
        example="1500",
    ),
    ItemField(
        name="weight_lb",
        meaning="the weight in pounds of an item that states one",
        label="weight",
        plural="weights",
        extra="weight_text",
        unit="lb",
        units={"lb": 1.0, "lbs": 1.0, "pound": 1.0, "pounds": 1.0, "kg": 2.20462, "kilogram": 2.20462, "kilograms": 2.20462},
        from_text=True,
        beside="price_usd",
        filters=("above",),
        unit_words="pounds",
        example="4",
        detail=True,
    ),
    ItemField(
        name="score",
        meaning="the votes or points a post has on its site",
        label="score",
        plural="scores",
        extra="score",
        filters=("below",),
        example="100",
        detail=True,
        counted_as="points",
    ),
    ItemField(
        name="comments",
        meaning="how many comments a post has",
        label="comment count",
        plural="comment counts",
        extra="comments",
        filters=("below",),
        example="20",
        detail=True,
        counted_as="comments",
    ),
)
FIELDS: dict[str, ItemField] = {field.name: field for field in DECLARED}


class FilterOption(BaseModel):
    """A filter the setup window offers; the sentence it writes into a view's rules runs without a model."""

    key: str
    label: str
    ask: str
    example: str
    # The rule as written, with {value} where your answer goes.
    sentence: str
    number: bool


class DetailOption(BaseModel):
    """A field a stock layout can show on each card and how the layout is told to."""

    name: str
    label: str
    shown: str


WORD_FILTER = FilterOption(key="text", label="Hide items containing", ask="Word or phrase", example="e.g. sponsored", sentence='Hide items containing "{value}"', number=False)
WORD_SENTENCE = re.compile(r'Hide items containing "(.+)"')


def plain_amount(written: str) -> float | None:
    """A written amount as a number, in either convention: "1,299.00" and "1.299,00" are both 1299, "24,99" is 24.99
    and "1.299" is 1299 (three digits after one kind of separator group thousands; one or two are cents)."""
    separators = [position for position, character in enumerate(written) if character in ".,"]
    if not separators:
        return float(written)
    last = separators[-1]
    decimals = len(written) - last - 1
    if decimals == 3 and len({written[position] for position in separators}) == 1:
        return float(written.replace(".", "").replace(",", ""))
    if decimals in (1, 2):
        return float(f"{written[:last].replace('.', '').replace(',', '')}.{written[last + 1 :]}")
    return None


def spelling(unit: str) -> str:
    """A unit as a pattern: one made of letters stands alone as a word ("lb", never the start of "lbx")."""
    return rf"(?<![A-Za-z]){re.escape(unit)}(?![A-Za-z])" if unit.isalpha() else re.escape(unit)


def reader(field: ItemField) -> re.Pattern[str]:
    """Finds the field's number in a text: a bare amount, or an amount with one of its units after it (before it too,
    where the unit is written first)."""
    if not field.units:
        return re.compile(rf"(?P<amount>{AMOUNT})")
    units = "|".join(spelling(unit) for unit in sorted(field.units, key=len, reverse=True))
    after = rf"(?P<amount>{AMOUNT})\s?(?P<unit>{units})"
    if not field.unit_first:
        return re.compile(after, re.IGNORECASE)
    return re.compile(rf"(?P<unit_before>{units})\s?(?P<amount_after>{AMOUNT})|{after}", re.IGNORECASE)


READERS = {field.name: reader(field) for field in DECLARED}


def stated(field: ItemField, text: str) -> tuple[str, float] | None:
    """The field's first number in a text: as written there and as a number in the field's own unit."""
    for match in READERS[field.name].finditer(text or ""):
        if field.not_before and re.match(field.not_before, text[match.end() :], re.IGNORECASE):
            continue
        found = match.groupdict()
        amount = plain_amount(found.get("amount") or found.get("amount_after") or "")
        unit = (found.get("unit") or found.get("unit_before") or "").lower()
        if amount is not None:
            return match.group(), amount * field.units.get(unit, 1.0)
    return None


def number_of(field: ItemField, extra: dict[str, str]) -> float | None:
    """What an item states for a field, in the field's own unit; None when it states none that can be read."""
    found = stated(field, extra.get(field.extra, ""))
    return found[1] if found else None


def from_words(extra: dict[str, str], words: str) -> dict[str, str]:
    """Fields the site did not give but the title and text state, as written there."""
    found = {}
    for field in DECLARED:
        if not field.from_text or field.extra in extra or (field.beside and not extra.get(FIELDS[field.beside].extra)):
            continue
        if words_found := stated(field, words):
            found[field.extra] = words_found[0]
    return found


def amount_words(field: ItemField, value: str) -> str:
    return f"{field.unit}{value}" if field.unit_first else f"{value} {field.unit}".strip()


def filter_sentence(field: ItemField, side: Side, value: str = "{value}") -> str:
    """The plain word rule a filter writes: "Hide USD prices above $1500", "Hide scores below 100"."""
    return f"Hide {field.plural} {side} {amount_words(field, value)}"


def filter_of(text: str) -> tuple[str, Op, str] | None:
    """A filter sentence as the condition it stands for: the field, gt or lt and the number."""
    for field in DECLARED:
        for side, op in SIDE_OPS.items():
            amount = f"{re.escape(field.unit)}({PLAIN_NUMBER})" if field.unit_first else f"({PLAIN_NUMBER}) {re.escape(field.unit)}".strip()
            if found := re.fullmatch(rf"Hide {re.escape(field.plural)} {side} {amount}", text):
                return field.name, op, found.group(1)
    return None


def filter_options(extras: list[dict[str, str]]) -> list[FilterOption]:
    """The word filter, then one for each field some item states a number for."""
    options = [WORD_FILTER]
    for field in DECLARED:
        if not any(number_of(field, extra) is not None for extra in extras):
            continue
        for side in field.filters:
            bound = "Maximum" if side == "above" else "Minimum"
            ask = f"{bound} {field.label} in {field.unit_words}" if field.unit_words else f"{bound} {field.label}"
            options.append(FilterOption(key=f"{field.name}:{side}", label=f"Hide {field.plural} {side}", ask=ask, example=field.example, sentence=filter_sentence(field, side), number=True))
    return options


def detail_options(extras: list[dict[str, str]]) -> list[DetailOption]:
    """The fields a stock layout can show for these items: those some item states."""
    stating = [field for field in DECLARED if field.detail and any(extra.get(field.extra) for extra in extras)]
    return [DetailOption(name=field.name, label=field.label, shown=f"{field.extra}={field.counted_as}" if field.counted_as else field.extra) for field in stating]


def rule_fields() -> str:
    """The declared fields as lines of the prompt that turns plain word rules into conditions."""
    return "\n".join(f"* {field.name}: {field.meaning}; use gt or lt." for field in DECLARED)
