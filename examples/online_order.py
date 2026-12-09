"""An online shop's agent drafts a reply. One amount in it was never looked up.

Run: python examples/online_order.py   (all data here is made up)
"""

from datetime import date

from grounded_replies import Lookup, check_grounding

user_text = "Hi, where's my order #4417? I paid $120 and want a refund if it's late."

lookups = [
    Lookup(
        tool="get_order",
        input={"order_number": 4417},
        result={
            "order_number": 4417,
            "status": "shipped",
            "total": "59.00",
            "tracking_number": "ZX482103579",
            "estimated_delivery": "2026-12-11",
        },
    )
]

draft = (
    "Order #4417 shipped with tracking ZX482103579 and should arrive Friday, December 11. "
    "If it's late, we'll refund your $120.00."
)

result = check_grounding(draft, lookups, user_text=user_text, today=date(2026, 12, 9))

for claim in result.claims:
    mark = "ok  " if claim.supported else "FAIL"
    print(f"{mark} {claim.kind:<16} {claim.text!r:<26} {claim.why}")

print("\nSend it?", "yes" if result.passed else "no: retry, or pass it to a person")
