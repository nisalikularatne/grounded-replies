"""Dates however people write them: "2026-12-11", "Dec 11", "11 December 2026", ranges."""

from __future__ import annotations

import re
from collections.abc import Iterator
from datetime import date

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}  # fmt: skip
_MONTH = (
    r"(?P<month>Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
    r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
)
_DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
_YEAR = r"(?:,?\s+(?P<year>\d{4}))?"

DATE_PATTERNS = [
    re.compile(rf"\b{_MONTH}\s+{_DAY}\b{_YEAR}"),  # December 11, 2026
    re.compile(rf"(?<![\d#$.,]){_DAY}\s+{_MONTH}(?![a-z]){_YEAR}"),  # 11 December
    re.compile(r"\b(?P<iso>\d{4}-\d{2}-\d{2})\b"),  # 2026-12-11
]
# "December 10 to 24": the end shares the start's month
RANGE = re.compile(
    rf"\b{_MONTH}\s+{_DAY}\s*(?:to|through|until|-|–|—)\s*(?P<end>\d{{1,2}})(?:st|nd|rd|th)?\b"
)
WEEKDAY_BEFORE = re.compile(
    r"(?P<weekday>Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),?\s*$"
)


def to_date(match: re.Match[str], today: date) -> date | None:
    groups = match.groupdict()
    try:
        if groups.get("iso"):
            return date.fromisoformat(groups["iso"])
        month = _MONTHS[groups["month"][:3].lower()]
        day = int(groups["day"])
        if groups.get("year"):
            return date(int(groups["year"]), month, day)
        # No year: the nearest such date to today ("January 2" in December = next month).
        candidates = []
        for year in (today.year - 1, today.year, today.year + 1):
            try:
                candidates.append(date(year, month, day))
            except ValueError:
                continue
        return min(candidates, key=lambda d: abs((d - today).days)) if candidates else None
    except (ValueError, KeyError):
        return None


def range_end(match: re.Match[str], today: date) -> date | None:
    start = to_date(match, today)
    if start is None:
        return None
    try:
        return start.replace(day=int(match.group("end")))
    except ValueError:
        return None  # "December 10 to 45 days later" isn't a range


def worded_dates(text: str, today: date) -> Iterator[date]:
    """Dates written in words ("December 24", "24 Dec") and range ends ("December 10 to 24")."""
    for pattern in DATE_PATTERNS[:2]:
        for match in pattern.finditer(text):
            when = to_date(match, today)
            if when is not None:
                yield when
    for match in RANGE.finditer(text):
        end = range_end(match, today)
        if end is not None:
            yield end
