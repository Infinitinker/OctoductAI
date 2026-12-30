"""What a paid job may cost, told before it runs, and what it did cost, told after.

The highest cost counts a token for each byte of the prompt, since a token is never less, and the whole of the
answer's limit, which holds the model's thinking too, at the highest prices the provider lists.
"""

from dataclasses import dataclass
from decimal import ROUND_UP, Decimal

from switcherooai.logs import log
from switcherooai.providers.engine import JobError, Price
from switcherooai.texts import text

DEFAULT_LIMIT = Decimal("0.10")
# The limit of a paid answer when the user gives none.
DEFAULT_TOKENS = 4096


@dataclass(frozen=True)
class Limit:
    """The most a job may take."""

    dollars: Decimal | None = DEFAULT_LIMIT
    """None lets it run at any price."""
    tokens: int | None = None
    """The length of the answer, with the model's thinking; None when the user gives none."""


def money(dollars: Decimal) -> str:
    """The amount, rounded up, with as many places as a small one needs."""
    places = Decimal("0.01") if dollars >= 1 else Decimal("0.000001")
    return f"${dollars.quantize(places, ROUND_UP).normalize():f}"


def allow(price: Price | None, prompt: bytes, limit: Limit, *, bounded: bool) -> int | None:
    """Say what the job may cost, or refuse it; gives the answer's limit in tokens, None for no limit.

    `bounded` is whether the prompt's bytes tell of all its tokens: those of a picture they do not.
    """
    if price and price.free:
        return limit.tokens
    if not price or not bounded:
        if limit.dollars is not None:
            raise JobError(text("costs.no_price"))
        log.info(text("costs.unknown_price"))
        return limit.tokens
    tokens = limit.tokens or DEFAULT_TOKENS
    highest = price.prompt * len(prompt) + price.completion * tokens + price.request
    prompt_price, answer_price = money(price.prompt * 10**6), money(price.completion * 10**6)
    said = text(
        "costs.before", prompt=prompt_price, completion=answer_price, highest=money(highest), tokens=tokens
    )
    log.info(said)
    if limit.dollars is not None and highest > limit.dollars:
        raise JobError(text("costs.too_much", highest=money(highest), limit=money(limit.dollars)))
    return tokens


def tell(price: Price | None, cost: Decimal | None) -> None:
    """Say what the job cost; of a free one only when it was billed after all."""
    if cost is not None and (cost or not (price and price.free)):
        log.info(text("costs.after", cost=money(cost)))
    elif cost is None and not (price and price.free):
        log.warning(text("costs.not_told"))
