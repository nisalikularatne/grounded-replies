"""A clinic's booking assistant gets the weekday wrong. Plain dicts work as lookups too.

Run: python examples/clinic_booking.py   (all data here is made up)
"""

from datetime import date
from typing import Any

from grounded_replies import check_grounding

lookups: list[dict[str, Any]] = [
    {
        "tool": "get_booking",
        "result": {
            "booking_number": "2093",
            "service": "Physio follow-up",
            "starts_at": "2026-12-15T09:30:00-05:00",
            "deposit": 25,
        },
    },
    # This call failed, so nothing in it counts as proof.
    {"tool": "get_waitlist", "result": "timeout fetching slots for 2026-12-14", "failed": True},
]

draft = (
    "Booking #2093 is confirmed for Monday, December 15 at 9:30. "
    "Your $25 deposit is held. An earlier slot on December 14 may open up."
)

result = check_grounding(
    draft, lookups, user_text="can I come in earlier?", today=date(2026, 12, 9)
)

for claim in result.unsupported:
    print(f"{claim.text!r}: {claim.why}")
# 'Monday, December 15': December 15, 2026 is a Tuesday, not a Monday
# 'December 14': not in any lookup
