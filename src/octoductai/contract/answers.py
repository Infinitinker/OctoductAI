"""What the answers of the engines are made into, the same for every provider."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

MOST_DOLLARS = 10**6


def dollars(told: object) -> Decimal:
    """An amount from an answer; one that no service would take raises, as any other form does."""
    amount = Decimal(str(told))
    if not (amount.is_finite() and 0 <= amount < MOST_DOLLARS):
        raise ValueError
    return amount


def check_names(*names: object) -> None:
    """Refuse what is no text for one line: it would break the result, or put lines of its own into it."""
    if not all(isinstance(name, str) and name.isprintable() for name in names):
        raise TypeError


@dataclass(frozen=True)
class Queue:
    """The jobs an engine has: the ones it runs, and the ones that wait."""

    running: int
    waiting: int


@dataclass(frozen=True)
class State:
    """What an engine that answers is doing; None is what it does not tell."""

    version: str | None = None
    loaded: tuple[str, ...] | None = None
    queue: Queue | None = None

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(self.version or "", *(self.loaded or ()))


@dataclass(frozen=True)
class Cards:
    """What an engine does with the graphics cards: whether it works now, and what it holds there."""

    working: bool
    held: tuple[str, ...]
    unsure: bool = False
    """Whether it may hold more than it tells."""

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(*self.held)


@dataclass(frozen=True)
class Price:
    """The most a model takes, in dollars: for a token read, for a token written, and for each request."""

    prompt: Decimal
    completion: Decimal
    request: Decimal
    free: bool
    """Whether everything the provider lists for the model costs nothing."""


FREE = Price(Decimal(0), Decimal(0), Decimal(0), free=True)


@dataclass(frozen=True)
class Model:
    """A model that can run now, and what it can do: by the names in `provider`."""

    name: str
    can: tuple[str, ...]
    price: Price | None = FREE
    """None when it costs money and nobody can tell how much beforehand."""
    elsewhere: str = ""
    """The host to which its engine passes the work on; empty for one that the engine runs itself."""

    def __post_init__(self) -> None:
        """Hold what will be shown to one line of text."""
        check_names(self.name, self.elsewhere)


@dataclass(frozen=True)
class Made:
    """What a model made: the whole of each file, a text beside them or in their place, or numbers."""

    files: Sequence[bytes] = ()
    texts: Sequence[str] = ()
    seed: int | None = None
    """What the chance in it began from: the same seed gives the same result. None when it has none."""
    cost: Decimal | None = None
    """In dollars, if that was told."""
    numbers: Sequence[Sequence[float]] = ()
    """For each text that the model was given, in the same order: its embedding, or its one score."""


@dataclass(frozen=True)
class End:
    """How an answer ended: whether the limit cut it off, and what it cost in dollars, if that was told."""

    limited: bool
    cost: Decimal | None
