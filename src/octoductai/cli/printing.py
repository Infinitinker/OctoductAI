"""Standard output: a result goes there at once, and whoever reads it may close it before the end.

A result that cannot be written out for another reason, such as a full disk, ends the command with an error.
"""

import errno
import os
import sys
from contextlib import suppress
from typing import TextIO

from octoductai.contract.errors import JobError
from octoductai.texts import text

# How a write fails once the reader has gone; Windows gives either.
READER_GONE = {errno.EPIPE, errno.EINVAL} if sys.platform == "win32" else {errno.EPIPE}


def written(stream: TextIO | None, result: str) -> bool:
    """Write it out, with what was printed before; False when nobody reads the stream any more.

    What is left after an error goes nowhere, or Python would try once more as it ends, and end with its own.
    """
    if stream is None:
        # The app was started with this output closed.
        return False
    try:
        stream.write(result)
        stream.flush()
    except OSError as error:
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, stream.fileno())
        os.close(nowhere)
        if error.errno not in READER_GONE:
            raise JobError(text("command.not_printed", reason=error.strerror)) from None
        return False
    return True


def show(result: str, end: str = "\n") -> bool:
    """Print a result, or a piece of one; False when its reader has gone, which is no error."""
    return written(sys.stdout, result + end)


def finish() -> None:
    """Write out what others printed, such as the help, before Python does it without this care."""
    # A message that cannot be written has nowhere to be told.
    with suppress(JobError):
        written(sys.stderr, "")
    written(sys.stdout, "")
