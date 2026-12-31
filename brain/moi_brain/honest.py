"""What a page does to push you, taken out and counted when you turn the page into your own: results that are paid
for, lines that hurry you, and the total a price leaves out.

Nothing here asks a model and nothing is guessed: a result is paid for when the page says so, a line hurries you
when it is one of the phrases stores use for that, and a total is the price plus the fees the page itself states.
"""

import re
from typing import Any

from moi_brain.items import Detail, Item

# How a page marks a result somebody paid for: the word alone, at the start or as a label.
PAID = re.compile(r"^\s*(?:sponsored|promoted|advertisement|paid partnership|ad)\b\s*[:·|-]?\s*", re.IGNORECASE)
PAID_LABELS = ("sponsored", "badge", "label")
# Lines that hurry you rather than tell you something about the thing.
PUSHES = (
    re.compile(r"\bonly \d+ left(?: in stock)?(?:\s*[-,]?\s*order soon)?\b[.!]*", re.IGNORECASE),
    re.compile(r"\b\d[\d,]* (?:people|others|shoppers) (?:are |have )?(?:viewing|looking at|watching|bought|added)[^.!]*[.!]*", re.IGNORECASE),
    re.compile(r"\b(?:deal |offer |sale )?ends in (?:\d+\s*(?:days?|hours?|hrs?|minutes?|mins?|seconds?|secs?|d|h|m|s)\b\s*)+[.!]*", re.IGNORECASE),
    re.compile(r"\b(?:deal |offer |sale )?ends in \d{1,2}(?::\d{2}){1,2}[.!]*", re.IGNORECASE),
    re.compile(r"\b(?:hurry|selling fast|almost gone|going fast|last chance|don't miss out|limited time(?: offer| deal| only)?|in high demand|popular right now)\b[.!]*", re.IGNORECASE),
)
# An amount as stores write it: 1,449.20 or 85. A comma that only ends a phrase is not part of it.
AMOUNT = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?"
# A fee the page states beside a price: what it is called, then the amount.
FEE = re.compile(r"(?P<label>shipping|delivery|service fee|booking fee|handling|resort fee|cleaning fee|processing fee|convenience fee|taxes and fees|tax|fees)\s*(?:of|:|is|-)?\s*(?P<sign>[$€£])\s?(?P<amount>" + AMOUNT + r")", re.IGNORECASE)
PRICE = re.compile(r"(?P<sign>[$€£])\s?(?P<amount>" + AMOUNT + r")")
MAX_SAID = 3


def is_paid(record: dict[str, Any]) -> bool:
    """A result the page itself marks as paid for: a field that says so, or the word in front of its title."""
    said = [str(record.get(f"extra.{label}", "")) for label in PAID_LABELS]
    return any(PAID.match(text) for text in said) or bool(PAID.match(str(record.get("title") or "")))


def without_pushes(text: str) -> tuple[str, list[str]]:
    """The text without the lines that hurry you, and those lines."""
    found: list[str] = []
    kept = text
    for push in PUSHES:
        found += [match.group().strip() for match in push.finditer(kept)]
        kept = push.sub(" ", kept)
    return (re.sub(r"\s+([.,!?])", r"\1", " ".join(kept.split())).strip(" ,") if found else text), found


def amount(sign: str, digits: str) -> tuple[str, float]:
    return sign, float(digits.replace(",", ""))


def real_total(item: Item) -> Detail | None:
    """The price with the fees the page states beside it, when it states any in the same money: "total $31.48, with
    shipping $4.99 and service fee $1.50"."""
    price = PRICE.search(item.extra.get("price_text", ""))
    words = " ".join(part for part in (item.text, item.extra.get("fees_text")) if part)
    if price is None or not words:
        return None
    sign, total = amount(price.group("sign"), price.group("amount"))
    fees: list[str] = []
    for fee in FEE.finditer(words):
        fee_sign, fee_amount = amount(fee.group("sign"), fee.group("amount"))
        if fee_sign == sign and fee_amount > 0:
            total += fee_amount
            fees.append(f"{fee.group('label').lower()} {fee_sign}{fee.group('amount')}")
    if not fees:
        return None
    listed = fees[0] if len(fees) == 1 else f"{', '.join(fees[:-1])} and {fees[-1]}"
    return Detail(label="total", value=f"{sign}{total:,.2f}, with {listed}")


def plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def left_out(paid: int, pushes: list[str]) -> str:
    """One line for the foot of the page: what was left out, in numbers and, for the pushes, in a few of their own
    words. Empty when the page pushed nothing."""
    parts = []
    if paid:
        parts.append(f"{plural(paid, 'sponsored result', 'sponsored results')} never drew")
    if pushes:
        said = ", ".join(f'"{push}"' for push in dict.fromkeys(pushes)) if len(set(pushes)) <= MAX_SAID else ", ".join(f'"{push}"' for push in list(dict.fromkeys(pushes))[:MAX_SAID]) + " and more"
        parts.append(f"{plural(len(pushes), 'line that hurries you was', 'lines that hurry you were')} left out ({said})")
    return ". ".join(parts) + "." if parts else ""
