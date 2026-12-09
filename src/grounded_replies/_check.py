"""The check: find the claims in a reply and match each one against the evidence."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping
from datetime import date
from decimal import Decimal
from typing import Any

from ._dates import DATE_PATTERNS, RANGE, WEEKDAY_BEFORE, range_end, to_date
from ._evidence import Evidence
from ._patterns import CENT, EMAIL, IDENTIFIER, PERCENT, REFERENCE, TRACKING, money_in
from ._types import KINDS, Claim, GroundingResult, Kind, Lookup, UngroundedReplyError

DEFAULT_ID_KEYS: tuple[str, ...] = (
    "order_number",
    "order_id",
    "booking_id",
    "booking_number",
    "invoice_number",
    "invoice_id",
    "reference",
    "ticket_number",
)

_NOT_FOUND_ANYWHERE = "not in any lookup or the user's message"
_NOT_IN_LOOKUP = "not in any lookup"


def check_grounding(
    reply: str,
    lookups: Iterable[Lookup | Mapping[str, Any]],
    *,
    user_text: str = "",
    today: date | None = None,
    reference_text: str = "",
    allow: Iterable[Kind] = (),
    id_keys: Collection[str] = DEFAULT_ID_KEYS,
) -> GroundingResult:
    """Check that every fact in `reply` comes from the data the agent looked up.

    reply: the AI's draft.
    lookups: the tool calls it made (`Lookup` objects, or dicts with the same keys).
    user_text: what the user wrote. Backs up references and codes only, never money,
        percentages or dates.
    today: the date "today" (allowed in replies; also used to place dates without a year).
    reference_text: trusted text of your own (a policy, an FAQ) that counts as proof.
    allow: kinds of claim not to check, e.g. {"email"}. They are still listed, as supported.
    id_keys: result keys whose numeric values are reference numbers ("order_number": 4417
        backs up "#4417").
    """
    allowed = set(allow)
    unknown = allowed - set(KINDS)
    if unknown:
        raise ValueError(f"unknown kinds in allow: {sorted(unknown)}; expected some of {KINDS}")
    today = today or date.today()
    evidence = Evidence(
        [_as_lookup(item) for item in lookups], user_text=user_text, today=today, id_keys=id_keys
    )
    if reference_text:
        evidence.add_reference_text(reference_text)

    claims = [
        *_reference_claims(reply, evidence),
        *_identifier_claims(reply, evidence),
        *_money_claims(reply, evidence),
        *_percent_claims(reply, evidence),
        *_date_claims(reply, evidence, today),
        *_email_claims(reply),
    ]
    return GroundingResult(
        tuple(
            Claim(c.kind, c.text, True, "not checked (allowed)", c.value)
            if c.kind in allowed
            else c
            for c in claims
        )
    )


def assert_grounded(
    reply: str,
    lookups: Iterable[Lookup | Mapping[str, Any]],
    **options: Any,
) -> GroundingResult:
    """Like `check_grounding`, but raises `UngroundedReplyError` if anything is unsupported."""
    result = check_grounding(reply, lookups, **options)
    if not result.passed:
        raise UngroundedReplyError(result)
    return result


def _as_lookup(item: Lookup | Mapping[str, Any]) -> Lookup:
    if isinstance(item, Lookup):
        return item
    if isinstance(item, Mapping):
        if "tool" not in item:
            raise ValueError(f"a lookup dict needs a 'tool' key: {item!r}")
        return Lookup(
            tool=str(item["tool"]),
            result=item.get("result"),
            input=item.get("input"),
            failed=bool(item.get("failed", False)),
        )
    raise TypeError(f"expected a Lookup or a dict, got {type(item).__name__}")


def _found(sources: set[str] | None, kind: Kind, text: str, *, missing: str, value: str) -> Claim:
    if sources:
        return Claim(kind, text, True, "found in " + ", ".join(sorted(sources)), value)
    return Claim(kind, text, False, missing, value)


def _reference_claims(reply: str, evidence: Evidence) -> Iterator[Claim]:
    for match in REFERENCE.finditer(reply):
        text = f"#{match.group(1)}"
        yield _found(
            evidence.references.get(match.group(1)),
            "reference",
            text,
            missing=_NOT_FOUND_ANYWHERE,
            value=text,
        )


def _identifier_claims(reply: str, evidence: Evidence) -> Iterator[Claim]:
    for match in IDENTIFIER.finditer(reply):
        text = match.group(0)
        kind: Kind = "tracking_number" if TRACKING.match(text) else "code"
        yield _found(evidence.tokens.get(text), kind, text, missing=_NOT_FOUND_ANYWHERE, value=text)


def _money_claims(reply: str, evidence: Evidence) -> Iterator[Claim]:
    for match, amount in money_in(reply):
        text = match.group("text").strip()
        checked_by = evidence.checked_user_amounts.get(amount)
        if not evidence.amounts.get(amount) and checked_by:
            why = "the user's amount, checked by " + ", ".join(sorted(checked_by))
            yield Claim("money", text, True, why, str(amount))
            continue
        yield _found(
            evidence.amounts.get(amount), "money", text, missing=_NOT_IN_LOOKUP, value=str(amount)
        )


def _percent_claims(reply: str, evidence: Evidence) -> Iterator[Claim]:
    for match in PERCENT.finditer(reply):
        value = Decimal(match.group(1)).quantize(CENT)
        yield _found(
            evidence.amounts.get(value),
            "percent",
            match.group(0),
            missing=_NOT_IN_LOOKUP,
            value=str(value),
        )


def _date_claims(reply: str, evidence: Evidence, today: date) -> Iterator[Claim]:
    taken: list[tuple[int, int]] = []
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(reply):
            if any(match.start() < end and start < match.end() for start, end in taken):
                continue
            taken.append((match.start(), match.end()))
            when = to_date(match, today)
            if when is None:
                continue
            text = match.group(0).rstrip(".,")
            weekday = WEEKDAY_BEFORE.search(reply[: match.start()])
            if weekday:
                text = reply[weekday.start() : match.start()] + text
            claim = _found(
                evidence.dates.get(when),
                "date",
                text,
                missing=_NOT_IN_LOOKUP,
                value=when.isoformat(),
            )
            if claim.supported and weekday and weekday.group("weekday") != when.strftime("%A"):
                claim = Claim(
                    "date",
                    text,
                    False,
                    f"{when:%B} {when.day}, {when.year} is a {when:%A}, "
                    f"not a {weekday.group('weekday')}",
                    when.isoformat(),
                )
            yield claim
    for match in RANGE.finditer(reply):
        end = range_end(match, today)
        if end is not None:
            yield _found(
                evidence.dates.get(end),
                "date",
                match.group(0),
                missing=_NOT_IN_LOOKUP,
                value=end.isoformat(),
            )


def _email_claims(reply: str) -> Iterator[Claim]:
    for match in EMAIL.finditer(reply):
        text = match.group(0)
        yield Claim("email", text, False, "replies should not include email addresses", text)
