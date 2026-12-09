"""No proof, no send: block AI replies that state facts your agent never looked up.

    from grounded_replies import check_grounding

    result = check_grounding(reply, lookups, user_text=message)
    if not result.passed:
        for claim in result.unsupported:
            print(claim.text, "->", claim.why)

Plain code, no AI: the same input always gives the same answer.
"""

from ._check import DEFAULT_ID_KEYS, assert_grounded, check_grounding
from ._types import Claim, GroundingResult, Kind, Lookup, UngroundedReplyError

__all__ = [
    "DEFAULT_ID_KEYS",
    "Claim",
    "GroundingResult",
    "Kind",
    "Lookup",
    "UngroundedReplyError",
    "assert_grounded",
    "check_grounding",
]
__version__ = "0.1.0"
