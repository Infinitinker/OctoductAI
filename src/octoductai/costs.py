"""What a paid job may cost, told before it runs, and what it did cost, told after.

The highest cost counts a token for each byte of the prompt, since a token is never less, and the whole of the
answer's limit, which holds the model's thinking too, at the highest prices the provider lists.
"""

from dataclasses import dataclass
from decimal import ROUND_UP, Decimal

from octoductai.contract.answers import Price
from octoductai.contract.caller import Caller
from octoductai.contract.errors import JobError, Part, WrongInputError
from octoductai.texts import text

DEFAULT_LIMIT = Decimal("0.10")
# The limit of a paid answer when the user gives none.
DEFAULT_TOKENS = 4096


@dataclass(frozen=True)
class Limit:
    """The most a job may cost, None for any price, and the length of its answer, None for the default."""

    dollars: Decimal | None = DEFAULT_LIMIT
    tokens: int | None = None

    def __post_init__(self) -> None:
        """Refuse a limit that holds nothing: with fewer tokens than none, a job would seem to cost less."""
        if (self.tokens is not None and self.tokens < 1) or not (self.dollars is None or self.dollars >= 0):
            raise WrongInputError(text("given.bad_limit"))


def money(dollars: Decimal) -> str:
    """The amount, rounded up, with as many places as a small one needs."""
    places = Decimal("0.01") if dollars >= 1 else Decimal("0.000001")
    return f"${dollars.quantize(places, ROUND_UP).normalize():f}"


def check(highest: Decimal, limit: Limit, *, longer: bool = False) -> None:
    """Refuse a job over the limit; `longer` is whether a shorter answer would cost less."""
    if limit.dollars is None or highest <= limit.dollars:
        return
    at_most, allowed = money(highest), money(limit.dollars)
    if longer:
        said = text("costs.too_much", highest=at_most, limit=allowed)
        raise JobError(said, Part.DOLLARS, Part.TOKENS)
    raise JobError(text("costs.too_much_read", highest=at_most, limit=allowed), Part.DOLLARS)


def allow_whole(highest: Decimal, limit: Limit, caller: Caller) -> None:
    """Say what a job with a price of its own may cost, or refuse it. A free one has nothing to say."""
    if highest:
        caller.tell(text("costs.before_whole", highest=money(highest)))
        check(highest, limit)


def allow(price: Price | None, prompt: bytes, limit: Limit, caller: Caller, *, bounded: bool) -> int | None:
    """Say what the job may cost, or refuse it; gives the answer's limit in tokens, None for no limit.

    `bounded` is whether the prompt's bytes tell of all its tokens: those of a file they do not.
    """
    if price and price.free:
        return limit.tokens
    if not price or not bounded:
        if limit.dollars is not None:
            raise JobError(text("costs.no_price"), Part.ANY_PRICE)
        caller.tell(text("costs.unknown_price"))
        return limit.tokens
    tokens = limit.tokens or DEFAULT_TOKENS
    highest = price.prompt * len(prompt) + price.completion * tokens + price.request
    prompt_price, answer_price = money(price.prompt * 10**6), money(price.completion * 10**6)
    if price.completion:
        said = text(
            "costs.before",
            prompt=prompt_price,
            completion=answer_price,
            highest=money(highest),
            tokens=tokens,
        )
    elif price.prompt:
        said = text("costs.before_read", prompt=prompt_price, highest=money(highest))
    else:
        said = text("costs.before_whole", highest=money(highest))
    caller.tell(said)
    check(highest, limit, longer=bool(price.completion))
    return tokens


def report(price: Price | None, cost: Decimal | None, caller: Caller) -> None:
    """Say what the job cost; of a free one only when it was billed after all."""
    if cost is not None and (cost or not (price and price.free)):
        caller.tell(text("costs.after", cost=money(cost)))
    elif cost is None and not (price and price.free):
        caller.tell(text("costs.not_told"))
