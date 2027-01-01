"""The one who has a job done: how it hears of the job, and how it stops it.

It may be a person at a terminal or a program with several jobs at once, so each job is given its own.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event


@dataclass(frozen=True)
class Caller:
    """Where the notices of one job go, and its sign to stop."""

    tell: Callable[[str], None]
    """Takes each notice in the thread of the job: what it may cost and did, what it waits for and loads."""
    stop: Event = field(default_factory=Event)
    """Once set, from any thread, the job stops its work in the engine and ends with `StoppedError`."""
