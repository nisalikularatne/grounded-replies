from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Kind = Literal["reference", "tracking_number", "code", "money", "percent", "date", "email"]
KINDS: tuple[Kind, ...] = (
    "reference",
    "tracking_number",
    "code",
    "money",
    "percent",
    "date",
    "email",
)


@dataclass(frozen=True)
class Lookup:
    """One tool call the agent made, and what came back.

    `result` may be a dict, a list, a JSON string or plain text. `input` is what the tool
    was called with (optional). A lookup with `failed=True` proves nothing.
    """

    tool: str
    result: Any
    input: Any = None
    failed: bool = False


@dataclass(frozen=True)
class Claim:
    """One fact found in the reply, and whether anything backs it up."""

    kind: Kind
    text: str  # as written in the reply, e.g. "Friday, Dec 11"
    supported: bool
    why: str  # where it was found, or why it wasn't
    value: str  # one standard form: "#4417", "89.00", "2026-12-11"


@dataclass(frozen=True)
class GroundingResult:
    claims: tuple[Claim, ...]

    @property
    def unsupported(self) -> tuple[Claim, ...]:
        return tuple(c for c in self.claims if not c.supported)

    @property
    def passed(self) -> bool:
        return not self.unsupported


class UngroundedReplyError(AssertionError):
    """Raised by `assert_grounded` when a reply states something no lookup supports."""

    def __init__(self, result: GroundingResult) -> None:
        self.result = result
        lines = [f"  {c.text!r} ({c.kind}): {c.why}" for c in result.unsupported]
        super().__init__("reply has unsupported claims:\n" + "\n".join(lines))
