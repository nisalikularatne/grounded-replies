"""Evidence: every value in the successful lookups, and where each one came from."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Collection, Iterator, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from ._dates import worded_dates
from ._patterns import (
    CENT,
    ID_VALUE,
    ISO_DATE_INSIDE,
    NUMBER,
    PERCENT,
    REFERENCE,
    TOKEN,
    money_in,
    plain_amount,
)
from ._types import Lookup

USER = "the user's message"
REFERENCE_TEXT = "the reference text"
TODAY = "today's date"


class Evidence:
    def __init__(
        self,
        lookups: Sequence[Lookup],
        *,
        user_text: str,
        today: date,
        id_keys: Collection[str],
    ) -> None:
        self.references: dict[str, set[str]] = defaultdict(set)
        self.tokens: dict[str, set[str]] = defaultdict(set)
        self.amounts: dict[Decimal, set[str]] = defaultdict(set)
        self.dates: dict[date, set[str]] = defaultdict(set)
        # Amounts the user wrote that a successful lookup was then run on.
        self.checked_user_amounts: dict[Decimal, set[str]] = defaultdict(set)
        self._today = today
        self._id_keys = {k.lower() for k in id_keys}

        user_amounts = {amount for _, amount in money_in(user_text)}
        for lookup in lookups:
            if lookup.failed:
                continue  # a failed lookup proves nothing
            for _, value in _walk(lookup.input):
                amount = plain_amount(value)
                if amount is not None and amount in user_amounts:
                    self.checked_user_amounts[amount].add(lookup.tool)
            for key, value in _walk(_parse(lookup.result)):
                self._add(key, value, lookup.tool)

        # The user's own words may back up references and codes (quoting them back
        # invents nothing), but never money, percentages or dates.
        for match in REFERENCE.finditer(user_text):
            self.references[match.group(1)].add(USER)
        for token in TOKEN.findall(user_text):
            self.tokens[token.upper()].add(USER)
        self.dates[today].add(TODAY)

    def add_reference_text(self, text: str) -> None:
        """Trusted text you supply (a policy, an FAQ). Never the user's words."""
        self._add("", text, REFERENCE_TEXT)

    def _add(self, key: str, value: Any, source: str) -> None:
        if key.lower() in self._id_keys and not isinstance(value, bool):
            if isinstance(value, int) or (isinstance(value, str) and ID_VALUE.match(value)):
                match = ID_VALUE.match(str(value))
                if match:
                    self.references[match.group(1)].add(source)
                return
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, (int, float)):
            self.amounts[Decimal(str(value)).quantize(CENT)].add(source)
            return
        if not isinstance(value, str):
            return
        for match in REFERENCE.finditer(value):
            self.references[match.group(1)].add(source)
        for token in TOKEN.findall(value):
            self.tokens[token.upper()].add(source)
        if NUMBER.match(value.strip()):
            self.amounts[Decimal(value.strip()).quantize(CENT)].add(source)
        for _, amount in money_in(value):  # "deposit $25 kept"
            self.amounts[amount].add(source)
        for match in PERCENT.finditer(value):  # "20% off orders over $150"
            self.amounts[Decimal(match.group(1)).quantize(CENT)].add(source)
        for iso in ISO_DATE_INSIDE.findall(value):
            try:
                self.dates[date.fromisoformat(iso)].add(source)
            except ValueError:
                continue
        for when in worded_dates(value, self._today):
            self.dates[when].add(source)


def _parse(result: Any) -> Any:
    if isinstance(result, (str, bytes)):
        try:
            return json.loads(result)
        except ValueError:
            return result.decode() if isinstance(result, bytes) else result
    return result


def _walk(value: Any, key: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, str(k))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item, key)
    else:
        yield key, value
