"""The signals that ask the app to end: it then stops what it runs and cleans up, as after Ctrl+C."""

import signal
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from types import FrameType


class EndedBySignal(SystemExit):
    """The end that a signal asked for, with the code that a shell gives a program so ended."""

    def __init__(self, number: int) -> None:
        super().__init__(128 + number)
        self.name = signal.Signals(number).name


@contextmanager
def signals_end_the_app() -> Iterator[None]:
    """Make SIGTERM and SIGHUP an exit, so that every `finally` runs; Windows has neither.

    One that the app was started to ignore, as `nohup` does with SIGHUP, stays ignored. A terminal that closes
    may send two, and the second must not break off the cleaning up, so after the first both are ignored.
    """
    taken: list[signal.Signals] = []

    def end_app(number: int, _: FrameType | None) -> None:
        for one in taken:
            signal.signal(one, signal.SIG_IGN)
        raise EndedBySignal(number)

    if sys.platform != "win32":
        ending = (signal.SIGTERM, signal.SIGHUP)
        taken += [number for number in ending if signal.getsignal(number) is signal.SIG_DFL]
    for number in taken:
        signal.signal(number, end_app)
    try:
        yield
    finally:
        for number in taken:
            if signal.getsignal(number) is end_app:
                signal.signal(number, signal.SIG_DFL)
