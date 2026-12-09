# grounded-replies

**No proof, no send.** Block AI replies that state facts your agent never looked up.

Your agent calls tools, gets real data, and drafts a reply. Most of the time the reply is right. Now and then it says *"your refund of $89.00"* when the order was $59, or *"Friday, December 24"* when the 24th is a Thursday.

`grounded-replies` checks every reply before it's sent. Each order number, code, amount, percentage and date in it must match data the agent actually fetched. If anything doesn't match, the reply is blocked, and you're told exactly which claim failed and why.

- **Plain code, no AI.** Same input, same answer, every time. It can't be talked out of its answer.
- **No dependencies.** Standard library only, Python 3.10+.
- **Fast and free.** Pattern matching, milliseconds per reply, no API calls.
- **Works with any agent** that calls tools: support, bookings, billing, internal tools.

## Install

Not on PyPI yet. Install from GitHub:

```bash
pip install git+https://github.com/nisalikularatne/grounded-replies
```

## Use

```python
from grounded_replies import Lookup, check_grounding

lookups = [
    Lookup(tool="get_order", result={"order_number": 4417, "total": "59.00",
                                     "estimated_delivery": "2026-12-11"}),
]

result = check_grounding(
    "Order #4417 arrives Friday, December 11. We'll refund your $120.00.",
    lookups,
    user_text="Where's #4417? I paid $120.",
)

if not result.passed:
    for claim in result.unsupported:
        print(claim.text, "→", claim.why)
# $120.00 → not in any lookup
```

What you do with a blocked reply is up to you: ask the model again with the reason attached, send the draft to a person, or reply with a safe *"let me check and get back to you"*.

## How it works

```
AI reply ──► 1. find claims ───┐
                               ├──► 3. match each claim ──► all supported → send
lookups  ──► 2. collect     ───┘                       └──► any unsupported → block, with reasons
user text    evidence
```

1. **Find the claims.** Pattern-match the reply and put each fact into one form: `$1,089` → `1089.00`, `Dec 11` → `2026-12-11`.
2. **Collect the evidence.** Walk every value in every successful lookup (nested dicts, lists, JSON strings, plain text) and remember which tool it came from.
3. **Match.** Each claim needs a source. Anything without one is unsupported.

## What it checks, and what counts as proof

| Kind | Example in a reply | Proof can come from |
|---|---|---|
| `reference` | `#4417` | lookups, the user's message, reference text |
| `code` / `tracking_number` | `SAVE20X`, `ZX482103579` | lookups, the user's message, reference text |
| `money` | `$89`, `$1,089.00`, `€40`, `129.50 USD` | lookups, reference text |
| `percent` | `15%` | lookups, reference text |
| `date` | `2026-12-11`, `Dec 11`, `11 December`, `Dec 10 to 24` | lookups, reference text, today |
| weekday | `Friday, Dec 11` | blocked if it's the wrong day for that date |
| `email` | `help@example.com` | never (unless you allow it) |

The rules behind that table:

- **The user's words are weak proof.** Quoting an order number or code back invents nothing ("we couldn't find #3980"). But an amount or date the user typed never counts, so *"you promised me $500"* can't become a fact.
- **One exception for money.** If the user wrote an amount *and* a successful lookup was run with it (e.g. a discount check on their $200 order), the reply may repeat it.
- **A failed lookup proves nothing.** Mark it `failed=True` and nothing in it counts.
- **Reference text is trusted.** Pass your own policy or FAQ as `reference_text` and its amounts, dates and codes count. A user quoting "your policy says..." still proves nothing.

## API

```python
check_grounding(
    reply: str,
    lookups: Iterable[Lookup | dict],   # dicts need "tool"; may have "result", "input", "failed"
    *,
    user_text: str = "",
    today: date | None = None,          # defaults to date.today()
    reference_text: str = "",
    allow: Iterable[Kind] = (),         # kinds not to check, e.g. {"email"}
    id_keys: Collection[str] = DEFAULT_ID_KEYS,  # keys whose numbers are references
) -> GroundingResult
```

- `GroundingResult.passed`: `True` if nothing is unsupported.
- `GroundingResult.claims` / `.unsupported`: tuples of `Claim`.
- `Claim`: `kind`, `text` (as written), `value` (standard form, handy for evals), `supported`, `why`.
- `assert_grounded(...)`: same arguments; raises `UngroundedReplyError` listing every unsupported claim. Useful in tests and CI.
- `id_keys`: a number under one of these keys (`"order_number": 4417`) backs up `#4417`. Defaults cover order, booking, invoice, ticket and reference numbers; pass your own for anything else.

See [`examples/`](examples/) for an online order, a clinic booking and a SaaS invoice.

## What it doesn't catch (on purpose)

This is a small safety net for the facts that cost money when they're wrong, not a cure for hallucination.

- Counts and durations: "2 items", "30 days".
- Times of day: "9:30".
- Names of products, people or places.
- Loose wording: "next Thursday", "in a couple of days".
- Which currency: `$40` and `€40` both match an amount of 40.
- Whether a true fact is used correctly ("your order is late" when it isn't).

Use evals for those.

## Development

```bash
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy
```

## Licence

MIT
