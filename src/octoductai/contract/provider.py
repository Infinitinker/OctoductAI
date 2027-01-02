"""What a provider declares about itself: all that the core knows of it.

A provider's module ends with one `Provider`, and the list in `providers` names it. The core asks this
contract and never the name of a provider, so a new one changes nothing else.
"""

from collections.abc import Callable, Collection, Generator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from operator import eq
from threading import Event
from typing import NoReturn

from octoductai.contract.answers import Cards, End, Made, Model, Price, State
from octoductai.contract.decisions import Decisions, Question
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.model_settings import Setting
from octoductai.contract.prompts import FORMS, PDF, PICTURE, SOUND, VIDEO, WorkPrompt

# The kinds of result, each by the name of its command.
TEXT = "text"
DECISION = "decision"
IMAGE = "image"
AUDIO = "audio"
"""Music, or any other sound."""
SPEECH = "speech"
"""A text read aloud."""
SHAPE = "3d"
"""A 3D object."""
TRANSCRIPT = "transcript"
"""What is said in a recording."""
EMBEDDING = "embedding"
"""The numbers that stand for the meaning of a text."""
RANKING = "ranking"
"""Texts by how well each fits a question."""
# The kinds that are files, and the form that every provider gives each in. A video may also be what one is
# made from, so its name is in `prompts`.
FILES = {IMAGE: ".png", AUDIO: ".flac", SPEECH: ".wav", VIDEO: ".mp4", SHAPE: ".glb"}
KINDS = (TEXT, DECISION, *FILES, TRANSCRIPT, EMBEDDING, RANKING)
# What a model that answers with text reads besides the prompt: files of this kind.
READS = {PICTURE: "reads-pictures", VIDEO: "reads-videos", SOUND: "reads-sounds", PDF: "reads-pdfs"}
# What a model works from besides the prompt, or in its place: a file of this kind.
FROM = {PICTURE: "from-a-picture", VIDEO: "from-a-video", SOUND: "from-a-sound"}
WITHOUT_PROMPT = "without-a-prompt"
# A kind that every model makes from one file of this kind alone, so that none has to say it.
MADE_FROM = {TRANSCRIPT: SOUND}
# It may be given one beside the prompt, and makes its result without one too.
ALSO_FROM = {PICTURE: "also-from-a-picture", VIDEO: "also-from-a-video", SOUND: "also-from-a-sound"}
# It is given one of this kind or a prompt, and never both.
OR_FROM = {PICTURE: "or-from-a-picture"}
# It has one of its own, so that none has to be given.
OWN = {PICTURE: "own-picture", VIDEO: "own-video", SOUND: "own-sound"}
OWN_PROMPT = "own-prompt"

type Messages = Sequence[dict[str, object]]
# What a request carries besides the model and the messages.
type Options = dict[str, object]


def same_model(asked: str, told: str) -> bool:
    """Whether two names mean one model. Either may leave out what follows its last colon."""
    return asked == told or asked.startswith(f"{told}:") or told.startswith(f"{asked}:")


def nothing(_: Endpoint) -> None:
    """For a step that an engine does not need."""


def not_offered(*_: object) -> NoReturn:
    """For a kind that no model of the provider has, so that no job gets here."""
    raise NotImplementedError


@dataclass(frozen=True)
class Load:
    """How a model is brought into the memory of its engine, for `gpu` to order."""

    memory: int = 0
    """The bytes it takes of the computer's own memory, as far as the engine can tell."""
    start: Callable[[Endpoint], None] = nothing
    """Ends when the model is loaded."""
    cancel: Callable[[Endpoint], None] = nothing
    """Stops this load alone, or raises when it may go on."""


@dataclass(frozen=True)
class Work:
    """A job that an engine does by itself once it has it, for `jobs` to order, wait for and stop."""

    start: Callable[[Endpoint], None]
    made: Callable[[Endpoint], Made | None]
    """What it made, or None while it goes on."""
    cancel: Callable[[Endpoint], None]
    """Stops this job alone, whether it waits, runs, or is on its way to the engine.

    It raises when the job may go on.
    """
    most: Decimal | None = None
    """The most that it may cost in dollars, where the model's price alone does not tell that."""
    left: Callable[[], str] | None = None
    """For one that nothing can stop: what the caller has to know of it when nobody waits for it any more,
    such as how to fetch what it makes. Empty when it is over, or never began."""


@dataclass(frozen=True)
class OnCards:
    """What an engine that uses the graphics cards does with them."""

    look: Callable[[Endpoint], Cards]
    unload: Callable[[Endpoint], None]
    """Unloads every model, but never one at work."""
    load: Callable[[Endpoint, str, str], Load] | None = None
    """How it loads a model for a kind, into cards with no other model; None when it swaps them itself."""


@dataclass(frozen=True)
class Helper:
    """A separate program that a provider needs for some of its jobs, for `setup` to install."""

    name: str
    about: str
    """What it is for, where it comes from and how big it is: what the user agrees to."""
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
    """The model that a name means for a kind; without it, the one of just that name in `models`."""
    answer: Callable[[Endpoint, str, Messages, Options, Event], Generator[str | End]] = not_offered
    """The answer in pieces and then its end; it refuses to pass on the answer of another model.

    This and the two below get the caller's sign to stop, and end their work in the engine on it.
    """
    decide: Callable[[Endpoint, str, str, Sequence[Question], Event], Decisions] = not_offered
    """The answers to the questions about a text, from this model and no other."""
    make: Callable[[Endpoint, str, WorkPrompt, Event], Work] = not_offered
    """The job that makes a result of any other kind, checked as far as it can be before it begins."""
    settings: Callable[[Endpoint, str, str, Event], list[Setting]] = lambda *_: []
    """What a model lets the user set for a kind, each with what it takes."""
    forms: Callable[[str], Collection[str]] = FORMS.__getitem__
    """The forms in which it takes a file of a kind, by their names in `prompts`, for any model."""
    limits: Callable[[Price], Options] = lambda _: {}
    """What keeps an answer to the price that the user was told."""
    cards: OnCards | None = None
    """None when it holds no card of this computer between two jobs."""
    check_loaded: Callable[[Endpoint, str, str], None] | None = None
    """Refuses a job whose model is not the loaded one, for an engine that would answer with another."""
    holds: Callable[[str, str], bool] = eq
    """Whether the model asked for is surely the one that the engine holds under the second name."""
    helper: Helper | None = None
    started: bool = False
    """Whether the app starts the engine itself, so that the settings name its program and no address."""
