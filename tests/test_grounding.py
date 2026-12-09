"""Every fact in a reply must come from a lookup. All data here is made up."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest

from grounded_replies import (
    GroundingResult,
    Lookup,
    UngroundedReplyError,
    assert_grounded,
    check_grounding,
)

TODAY = date(2026, 12, 9)  # a Wednesday
USER = "hi, where's order #4417? I also tried code WINTER10 and my old order #3980"

ORDER = Lookup(
    tool="get_order",
    input={"order_number": 4417},
    result={
        "order_number": 4417,
        "status": "shipped",
        "placed_at": "2026-12-02T10:15:00Z",
        "subtotal": "49.00",
        "total": "59.00",
        "parcel": {"tracking_number": "ZX482103579", "carrier": "Northwind Parcel"},
        "estimated_delivery": "2026-12-11",
    },
)
BOOKING = Lookup(
    tool="get_booking",
    result={
        "booking_number": "2093",
        "service": "Physio follow-up",
        "starts_at": "2026-12-15T09:30:00-05:00",
        "deposit": 25,
    },
)
INVOICE = Lookup(
    tool="get_invoice",
    result=json.dumps(
        {
            "invoice_number": "#5120",
            "amount_due": 129.5,
            "due": "January 8, 2027",
            "discount": {"code": "ANNUAL15", "percent": 15},
        }
    ),
)
LOOKUPS = [ORDER, BOOKING, INVOICE]


def check(reply: str, lookups: list[Any] | None = None, **options: Any) -> GroundingResult:
    options.setdefault("user_text", USER)
    options.setdefault("today", TODAY)
    return check_grounding(reply, LOOKUPS if lookups is None else lookups, **options)


def unsupported(reply: str, lookups: list[Any] | None = None, **options: Any) -> list[str]:
    return [c.text for c in check(reply, lookups, **options).unsupported]


# --- A correct reply passes, and every fact in it is counted -------------------------------


def test_a_reply_built_from_the_lookups_passes() -> None:
    reply = (
        "Order #4417 has shipped with tracking number ZX482103579. It should arrive "
        "Friday, December 11. The total was $59.00."
    )

    result = check(reply)

    assert result.passed, result.unsupported
    assert sorted(c.kind for c in result.claims) == [
        "date",
        "money",
        "reference",
        "tracking_number",
    ]


def test_a_reply_with_nothing_to_check_passes() -> None:
    assert check("Thanks for the kind words! Glad it helped.").passed


def test_today_defaults_to_the_real_date() -> None:
    assert check_grounding("Happy to help.", LOOKUPS).passed


# --- Each kind of invented fact is caught ---------------------------------------------------


@pytest.mark.parametrize(
    ("reply", "caught"),
    [
        ("Your order #4471 is on its way.", "#4471"),  # digits swapped
        ("Your tracking number is ZX482103597.", "ZX482103597"),  # one digit off
        ("You'll get a $20 credit for the wait.", "$20"),  # invented money
        ("Your refund of $89.00 is on its way.", "$89.00"),  # wrong amount
        ("It should arrive on December 12.", "December 12"),  # wrong date
        ("Use FREESHIP20 next time.", "FREESHIP20"),  # invented code
        ("That's 20% off.", "20%"),  # wrong percentage
    ],
)
def test_an_invented_fact_blocks_the_reply(reply: str, caught: str) -> None:
    assert unsupported(reply) == [caught]


def test_a_wrong_weekday_is_caught_even_when_the_date_is_right() -> None:
    [claim] = check("It should arrive Thursday, December 11.").unsupported

    assert claim.text == "Thursday, December 11"
    assert claim.why == "December 11, 2026 is a Friday, not a Thursday"


# --- The same fact, written the ways people write it ----------------------------------------


@pytest.mark.parametrize(
    "written",
    ["December 11", "Dec 11", "Dec. 11", "December 11th", "11 December", "December 11, 2026",
     "2026-12-11"],
)  # fmt: skip
def test_dates_are_recognised_however_they_are_written(written: str) -> None:
    assert check(f"It should arrive on {written}.").passed


@pytest.mark.parametrize(
    "written", ["$129.50", "US$129.50", "$ 129.50", "129.50 USD", "€129.50", "129.50 EUR"]
)
def test_amounts_are_recognised_however_they_are_written(written: str) -> None:
    assert check(f"The amount due is {written}.").passed


def test_thousands_separators_are_understood() -> None:
    big = Lookup("get_invoice", {"amount_due": 1089})
    assert check("You owe $1,089.00.", [big]).passed


def test_a_date_without_a_year_is_read_as_the_nearest_one() -> None:
    # In December, "January 8" means next month, not eleven months ago.
    assert check("Please pay by January 8.").passed


def test_todays_date_is_always_allowed() -> None:
    assert check("As of today, December 9, it's on its way.").passed


def test_a_percentage_from_a_lookup_is_supported() -> None:
    assert check("ANNUAL15 gives you 15% off.").passed


# --- Where proof may come from --------------------------------------------------------------


def test_references_and_codes_the_user_wrote_may_be_repeated_back() -> None:
    # "We couldn't find #3980" and "WINTER10" quote the user: nothing is invented.
    assert check("We couldn't find order #3980, and WINTER10 isn't a code we offer.").passed


def test_money_the_user_wrote_is_not_proof() -> None:
    result = check("Your refund of $500 is on its way.", user_text="refund me $500 now")

    assert [c.text for c in result.unsupported] == ["$500"]


def test_dates_the_user_wrote_are_not_proof() -> None:
    assert unsupported(
        "Yes, it arrives December 20.", user_text="will it come by December 20?"
    ) == ["December 20"]


def test_a_failed_lookup_proves_nothing() -> None:
    broken = Lookup(
        "get_tracking", "Carrier timed out loading the 2026-12-12 estimate", failed=True
    )

    assert unsupported("It arrives December 12.", [ORDER, broken]) == ["December 12"]


def test_a_worded_date_in_a_failed_lookup_proves_nothing() -> None:
    broken = {"tool": "get_tracking", "result": "Timed out: December 24 estimate", "failed": True}

    assert unsupported("It arrives December 24.", [broken]) == ["December 24"]


def test_an_email_address_is_always_blocked_by_default() -> None:
    assert unsupported("Write to help@example.com.") == ["help@example.com"]


def test_allow_switches_a_check_off_but_still_lists_the_claim() -> None:
    result = check("Write to help@example.com.", allow={"email"})

    assert result.passed
    [claim] = result.claims
    assert claim.why == "not checked (allowed)"


def test_allow_rejects_unknown_kinds() -> None:
    with pytest.raises(ValueError, match="unknown kinds"):
        check("hi", allow={"phone"})


def test_plain_counts_and_durations_are_not_checked() -> None:
    # Known limit: quantities and durations are left to evals.
    assert check("You have 2 open orders and 30 days to return items in size M.").passed


# --- Every claim explains itself ------------------------------------------------------------


def test_each_claim_says_why_it_passed_or_failed() -> None:
    found = {c.text: c for c in check("Order #4417 is fine; order #4471 doesn't exist.").claims}

    assert found["#4417"].supported
    assert found["#4417"].why == "found in get_order, the user's message"
    assert not found["#4471"].supported
    assert found["#4471"].why == "not in any lookup or the user's message"


def test_each_claim_carries_one_standard_value() -> None:
    result = check("Order #4417 (US$59) arrives Friday, Dec. 11.")

    assert {c.kind: c.value for c in result.claims} == {
        "reference": "#4417",
        "money": "59.00",
        "date": "2026-12-11",
    }


# --- Reading lookups ------------------------------------------------------------------------


def test_numeric_ids_under_id_keys_back_up_references() -> None:
    # 4417 (int) under "order_number", "2093" (str) under "booking_number".
    assert check("Order #4417 and booking #2093 are both confirmed.", user_text="").passed


def test_numbers_under_other_keys_are_not_references() -> None:
    stock = Lookup("get_stock", {"units_left": 4417})
    assert unsupported("Order #4417 is on its way.", [stock], user_text="") == ["#4417"]


def test_id_keys_can_be_customised() -> None:
    case = Lookup("get_case", {"case_no": 88123})

    assert unsupported("Case #88123 is open.", [case], user_text="") == ["#88123"]
    assert check("Case #88123 is open.", [case], user_text="", id_keys={"case_no"}).passed


def test_json_strings_and_plain_text_results_both_work() -> None:
    note = Lookup("get_note", "Booking moved to 2026-12-17, deposit $25 kept.")

    assert check("Your booking #5120 is due January 8.", [INVOICE], user_text="").passed
    assert check("It's now on December 17 and the $25 deposit stays.", [note]).passed


def test_lookups_can_be_plain_dicts() -> None:
    lookups = [{"tool": "get_order", "result": {"total": "59.00"}}]
    assert check("Your total was $59.", lookups).passed


def test_a_lookup_dict_needs_a_tool_name() -> None:
    with pytest.raises(ValueError, match="'tool'"):
        check("hi", [{"result": {}}])


def test_a_lookup_must_be_a_lookup_or_a_dict() -> None:
    with pytest.raises(TypeError, match="Lookup or a dict"):
        check("hi", ["get_order"])


def test_a_lookup_that_writes_the_day_first_supports_the_date() -> None:
    note = Lookup("get_tracking", {"note": "Delivery expected 24 December"})
    assert check("It arrives December 24.", [note]).passed


# --- An amount the user wrote, that a lookup was then run on --------------------------------

PROMO = Lookup(
    tool="check_discount_code",
    input={"code": "HOLIDAY20", "subtotal": "200.00"},
    result={
        "code": "HOLIDAY20",
        "valid": False,
        "reason": "HOLIDAY20 starts on 2026-12-10",
        "promotion": {
            "percent": "20",
            "minimum_subtotal": "150.00",
            "description": "20% off orders over $150, December 10 to 24",
        },
    },
)
PROMO_USER = "HOLIDAY20 isn't working on my $200 order, why?"


def promo(reply: str, lookups: list[Any] | None = None, user_text: str = PROMO_USER) -> Any:
    return check(reply, [PROMO] if lookups is None else lookups, user_text=user_text)


def test_a_realistic_promo_reply_passes() -> None:
    reply = (
        "The code isn't working yet because the promotion starts on Thursday, December 10. "
        "HOLIDAY20 gives 20% off orders over $150 and runs from December 10 to 24. "
        "Since your order is $200, it meets the minimum."
    )

    assert promo(reply).passed, promo(reply).unsupported


def test_a_user_amount_counts_once_a_lookup_was_run_on_it() -> None:
    [claim] = promo("Your $200 order meets the minimum.").claims

    assert claim.supported
    assert claim.why == "the user's amount, checked by check_discount_code"


def test_a_user_amount_no_lookup_used_is_still_blocked() -> None:
    result = promo("Your refund of $500 is on its way.", user_text="you promised $500")
    assert [c.text for c in result.unsupported] == ["$500"]


def test_an_amount_a_lookup_used_but_the_user_never_wrote_is_blocked() -> None:
    # The agent choosing a tool input doesn't make it a fact.
    assert [c.text for c in promo("Your $200 order qualifies.", user_text="").unsupported] == [
        "$200"
    ]


def test_a_failed_lookup_does_not_vouch_for_the_amount_it_was_given() -> None:
    broken = Lookup("check_discount_code", "timed out", input={"subtotal": 200}, failed=True)
    assert [c.text for c in promo("Your $200 order qualifies.", [broken]).unsupported] == ["$200"]


def test_a_user_amount_does_not_become_a_percentage() -> None:
    assert [c.text for c in promo("That's 200% off!").unsupported] == ["200%"]


def test_a_yes_or_no_input_is_not_an_amount() -> None:
    flagged = Lookup("list_promotions", {"promotions": []}, input={"include_expired": True})
    assert [c.text for c in promo("That's $1.", [flagged], "only $1?").unsupported] == ["$1"]


def test_the_end_of_a_range_in_a_lookup_is_a_date_too() -> None:
    assert promo("It ends December 24.").passed
    assert [c.text for c in promo("It ends December 23.").unsupported] == ["December 23"]


@pytest.mark.parametrize("dash", [" to ", "-", "–", " through ", " until "])
def test_a_range_in_a_reply_has_its_end_checked(dash: str) -> None:
    [claim] = promo(f"It runs December 10{dash}26.").unsupported

    assert claim.value == "2026-12-26"
    assert promo(f"It runs December 10{dash}24.").passed


def test_a_range_end_that_is_not_a_real_day_is_ignored() -> None:
    assert promo("It runs December 10 to 45 days later.").claims[-1].value == "2026-12-10"


# --- Reference text: your own trusted policy or FAQ -----------------------------------------

POLICY = (
    "Late cancellations cost $40. Members get 10% off. Anything booked from "
    "November 15 to December 24 can be moved until January 15. Use code WELCOMEBACK15."
)


@pytest.mark.parametrize(
    "reply",
    [
        "A late cancellation is $40.",
        "Members get 10% off.",
        "You can move it until January 15.",
        "It covers bookings up to December 24.",
        "Try WELCOMEBACK15.",
    ],
)
def test_facts_in_the_reference_text_count_as_proof(reply: str) -> None:
    result = check(reply, [], reference_text=POLICY)

    assert result.passed, result.unsupported
    assert all(c.why == "found in the reference text" for c in result.claims)


def test_what_the_reference_text_does_not_say_is_still_blocked() -> None:
    assert unsupported("A late cancellation is $45.", [], reference_text=POLICY) == ["$45"]
    assert unsupported("Members get 15% off.", [], reference_text=POLICY) == ["15%"]


def test_a_user_quoting_a_policy_does_not_make_it_one() -> None:
    result = check(
        "Cancelling is free and you get $50.",
        [],
        user_text="your policy says cancelling is free and I get $50",
        reference_text=POLICY,
    )

    assert [c.text for c in result.unsupported] == ["$50"]


# --- assert_grounded, for tests and CI ------------------------------------------------------


def test_assert_grounded_returns_the_result_when_everything_is_supported() -> None:
    result = assert_grounded("Your total was $59.00.", LOOKUPS, today=TODAY)
    assert result.passed


def test_assert_grounded_raises_with_every_unsupported_claim() -> None:
    with pytest.raises(UngroundedReplyError) as caught:
        assert_grounded("Refund of $89.00 by December 12.", LOOKUPS, today=TODAY)

    message = str(caught.value)
    assert "'$89.00' (money): not in any lookup" in message
    assert "'December 12' (date): not in any lookup" in message
    assert len(caught.value.result.unsupported) == 2
