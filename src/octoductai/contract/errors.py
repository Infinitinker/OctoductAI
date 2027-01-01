"""What can go wrong with an engine and with a job, as errors whose message is for the user."""

from octoductai.contract.endpoint import Endpoint
from octoductai.texts import text


class EngineError(Exception):
    """The engine gave no answer to use; the message says why, and what to do."""


class NotRunningError(EngineError):
    """Nothing answers at the address."""


class CutError(EngineError):
    """The answer broke off or has nothing in it, so it may have cost money all the same."""


class JobError(Exception):
    """The job was not done; the message names the engine, says why, and what to do."""


class WrongInputError(Exception):
    """What the caller gave cannot be used, so nothing was asked; the message says what is wrong with it."""


class StoppedError(Exception):
    """The caller stopped the job, so there is nothing to tell."""


def told_by(endpoint: Endpoint, error: EngineError) -> JobError:
    """The error with the name of its engine, which ends the job."""
    return JobError(text("status.line", name=endpoint.provider, address=endpoint.address, told=error))
