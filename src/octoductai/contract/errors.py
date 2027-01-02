"""What can go wrong with an engine and with a job, as errors whose message is for the user.

A message says what is wrong and what to do in words that hold for every way in. Each way in has its own name
for the part of the job to change, such as an option of the command line, and adds it from `parts`.
"""

from decimal import Decimal
from enum import Enum, auto

from octoductai.contract.endpoint import Endpoint
from octoductai.texts import text


class Part(Enum):
    """What the user can change about a job, or look at, when a message says so."""

    MODEL = auto()
    MODELS = auto()
    """The list of the models that can run now."""
    PROVIDER = auto()
    SIZE = auto()
    SEED = auto()
    INPUT = auto()
    """A file that the model works from."""
    PROMPT = auto()
    SETTING = auto()
    """Any other setting of the model."""
    DOLLARS = auto()
    """The most that a job may cost."""
    ANY_PRICE = auto()
    """That a job has no such limit."""
    TOKENS = auto()
    """The longest answer."""


class ToldError(Exception):
    """An error with a message for the user, and the parts of the job that its advice is about."""

    def __init__(self, message: str, *parts: Part) -> None:
        super().__init__(message)
        self.parts = parts


class EngineError(ToldError):
    """The engine gave no answer to use; the message says why, and what to do."""

    def __init__(self, message: str, *parts: Part, code: int | None = None) -> None:
        super().__init__(message, *parts)
        self.code = code
        """The HTTP code it came with, for a provider that knows more of what that means."""


class NotRunningError(EngineError):
    """Nothing answers at the address."""


class CutError(EngineError):
    """The answer broke off or has nothing in it, so it may have cost money all the same."""

    def __init__(self, message: str, *parts: Part, cost: Decimal | None = None) -> None:
        super().__init__(message, *parts)
        self.cost = cost
        """In dollars, if that was told."""


class JobError(ToldError):
    """The job was not done; the message names the engine, says why, and what to do."""


class WrongInputError(ToldError):
    """What the caller gave cannot be used, so nothing was asked; the message says what is wrong with it."""


class StoppedError(Exception):
    """The caller stopped the job, so there is nothing to tell."""


def told_by(endpoint: Endpoint, error: EngineError) -> JobError:
    """The error with the name of its engine, which ends the job."""
    return JobError(
        text("status.line", name=endpoint.provider, address=endpoint.shown, told=error), *error.parts
    )
