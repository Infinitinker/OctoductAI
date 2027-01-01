"""What a provider declares about itself: all that the core knows of it.

A provider's module ends with one `Provider`, and the list in `providers` names it. The core asks this
contract and never the name of a provider, so a new one changes nothing else.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from threading import Event
from typing import NoReturn

from octoductai.contract.answers import Cards, End, Model, Price, State
from octoductai.contract.decisions import Question, Verdict
from octoductai.contract.endpoint import Endpoint

# The services, by the names that `models` shows.
TEXT = "text"
DECISIONS = "decisions"
IMAGES = "makes-images"
# What a model that answers with text can do besides.
READS_PICTURES = "images"
# What a model that makes images needs besides the prompt.
FROM_PICTURE = "from-a-picture"

type Messages = Sequence[dict[str, object]]
# What a request carries besides the model and the messages.
type Options = dict[str, object]


def same_model(asked: str, told: str) -> bool:
    """Whether two names mean one model. Either may leave out what follows its last colon."""
    return asked == told or asked.startswith(f"{told}:") or told.startswith(f"{asked}:")


def nothing(_: Endpoint) -> None:
    """For a step that an engine does not need."""


def not_offered(*_: object) -> NoReturn:
    """For a service that no model of the provider has, so that no job gets here."""
    raise NotImplementedError


@dataclass(frozen=True)
class Load:
    """How a model is brought into the memory of its engine, for `gpu` to order."""

    memory: int = 0
    """The bytes it takes of the computer's own memory, as far as the engine can tell."""
    start: Callable[[Endpoint], None] = nothing
    """Ends when the model is loaded."""
    cancel: Callable[[Endpoint], None] = nothing
    """Stops this load alone."""


@dataclass(frozen=True)
class ImagePrompt:
    """What an image is made from; None is what the user left to the model."""

    text: str
    size: tuple[int, int] | None = None
    """The width and the height."""
    seed: int | None = None
    picture: bytes | None = None
    """The picture to change, as the whole of its file."""


@dataclass(frozen=True)
class Work:
    """A job that an engine does by itself once it has it, for `jobs` to order, wait for and stop."""

    seed: int | None
    """What the chance in it begins from: the same seed gives the same result. None when it has none."""
    start: Callable[[Endpoint], None]
    made: Callable[[Endpoint], list[bytes] | None]
    """The files that it gave, or None while it goes on."""
    cancel: Callable[[Endpoint], None]
    """Stops this job alone, whether it waits, runs, or is on its way to the engine."""


@dataclass(frozen=True)
class OnCards:
    """What an engine that uses the graphics cards does with them."""

    look: Callable[[Endpoint], Cards]
    unload: Callable[[Endpoint], None]
    """Unloads every model, but never one at work."""
    load: Callable[[Endpoint, str, str], Load] | None = None
    """How it loads a model for a service, into cards with no other model; None when it swaps them itself."""


@dataclass(frozen=True)
class Helper:
    """A separate program that a provider needs for some of its jobs, for `setup` to install."""

    name: str
    about: str
    """What it is for, where it comes from and how big it is: what the user agrees to."""
    installed: Callable[[], bool]
    """Whether it is there, as far as a quick look tells."""
    sound: Callable[[], bool]
    """Whether it is there, whole, and starts; one that hangs is a `JobError`."""
    install: Callable[[], None]
    """Installs or repairs it, unless it is sound by then."""


@dataclass(frozen=True)
class Provider:
    """A service that the app can ask. What is left out here, the provider does not have or need."""

    name: str
    status: Callable[[Endpoint], State]
    models: Callable[[Endpoint], list[Model]] | None = None
    """The models that can run now, without a download."""
    find: Callable[[Endpoint, str, str], Model | None] | None = None
    """The model that a name means for a service; without it, the one of just that name in `models`."""
    chat: Callable[[Endpoint, str, Messages, Options, Event], Iterator[str | End]] = not_offered
    """The answer in pieces and then its end; it refuses to pass on the answer of another model.

    This and the two below get the caller's sign to stop, and end their work in the engine on it.
    """
    decide: Callable[[Endpoint, str, str, Sequence[Question], Event], list[Verdict]] = not_offered
    """The answers to the questions about a text, from this model and no other."""
    image: Callable[[Endpoint, str, ImagePrompt, Event], Work] = not_offered
    """The job that makes an image, checked as far as it can be before it begins."""
    limits: Callable[[Price], Options] = lambda _: {}
    """What keeps a chat to the price that the user was told."""
    cards: OnCards | None = None
    """None when its work is done on no card of this computer."""
    check_loaded: Callable[[Endpoint, str, str], None] | None = None
    """Refuses a job whose model is not the loaded one, for an engine that would answer with another."""
    same_model: Callable[[str, str], bool] = same_model
    helper: Helper | None = None
