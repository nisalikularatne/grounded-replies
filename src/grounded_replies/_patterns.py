"""The patterns that find facts in text, and helpers that put values into one form."""

from __future__ import annotations

import re
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from typing import Any

CENT = Decimal("0.01")

# "#4417": a reference number (order, booking, invoice, ticket...)
REFERENCE = re.compile(r"#\s?(\d{3,10})\b")
# Upper-case letters and digits mixed, 6+ long: "SAVE20X", "UPS123456789"
IDENTIFIER = re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{6,}\b")
# Of those, the ones shaped like a tracking number: letters, then a long run of digits
TRACKING = re.compile(r"^[A-Z]{2,4}\d{6,}[A-Z]{0,3}$")
MONEY = [
    re.compile(
        r"(?P<text>(?:CA|C|US|A|AU|NZ)?[$€£]\s?"
        r"(?P<amount>\d{1,3}(?:,\d{3})+|\d+)(?P<cents>\.\d{2})?)"
    ),
    re.compile(
        r"(?P<text>\b(?P<amount>\d{1,3}(?:,\d{3})+|\d+)(?P<cents>\.\d{2})?\s?"
        r"(?:USD|CAD|AUD|NZD|EUR|GBP)\b)"
    ),
]
PERCENT = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s?%")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
ISO_DATE_INSIDE = re.compile(r"\b(\d{4}-\d{2}-\d{2})")
NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
TOKEN = re.compile(r"[A-Za-z0-9]+")
ID_VALUE = re.compile(r"^#?\s?(\d{3,10})$")


def money_in(text: str) -> Iterator[tuple[re.Match[str], Decimal]]:
    """Every amount of money written in text, each once, with where it was written."""
    seen: list[tuple[int, int]] = []
    for pattern in MONEY:
        for match in pattern.finditer(text):
            if any(match.start() < end and start < match.end() for start, end in seen):
                continue
            seen.append((match.start(), match.end()))
            raw = match.group("amount").replace(",", "") + (match.group("cents") or "")
            try:
                yield match, Decimal(raw).quantize(CENT)
            except InvalidOperation:  # pragma: no cover - the pattern only allows digits
                continue


def plain_amount(value: Any) -> Decimal | None:
    """A value that is a plain amount (200, 200.0, "200.00"), else None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Decimal(str(value)).quantize(CENT)
    if isinstance(value, str) and NUMBER.match(value.strip()):
        return Decimal(value.strip()).quantize(CENT)
    return None
