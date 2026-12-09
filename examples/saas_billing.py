"""A billing assistant, with your own pricing page as trusted reference text.

Shows assert_grounded, which raises instead of returning: handy in tests and CI.
Run: python examples/saas_billing.py   (all data here is made up)
"""

import json
from datetime import date

from grounded_replies import UngroundedReplyError, assert_grounded

PRICING = "Annual plans get 15% off with code ANNUAL15. Seats cost $12 a month each."

lookups = [
    {
        "tool": "get_invoice",
        # Tool results are often JSON strings; they're parsed for you.
        "result": json.dumps({"invoice_number": "#5120", "amount_due": 129.5, "due": "2027-01-08"}),
    }
]

good = "Invoice #5120 for $129.50 is due January 8. Switch to annual with ANNUAL15 for 15% off."
bad = "Invoice #5120 for $129.50 is due January 8. As a loyal customer you get 25% off."

for draft in (good, bad):
    try:
        assert_grounded(
            draft, lookups, user_text="when is my bill due?", today=date(2026, 12, 9),
            reference_text=PRICING,
        )  # fmt: skip
        print("OK:", draft)
    except UngroundedReplyError as error:
        print("BLOCKED:", error)
