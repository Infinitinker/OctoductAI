"""Standard output: a result goes there at once, and whoever reads it may close it before the end."""

import errno
import os
import sys
from typing import TextIO

# How a write fails once the reader has gone; Windows gives either.
READER_GONE = {errno.EPIPE, errno.EINVAL} if sys.platform == "win32" else {errno.EPIPE}


def written(stream: TextIO | None, result: str) -> bool:
    """Write it out, with what was printed before; False when nobody reads the stream any more.

    What is left then goes nowhere, or Python would try once more as it ends, and end with an error.
    """
    if stream is None:
        # The app was started with this output closed.
        return False
    try:
        stream.write(result)
        stream.flush()
    except OSError as error:
        if error.errno not in READER_GONE:
            raise
        nowhere = os.open(os.devnull, os.O_WRONLY)
        os.dup2(nowhere, stream.fileno())
        os.close(nowhere)
        return False
    return True


def show(result: str, end: str = "\n") -> bool:
    """Print a result, or a piece of one; False when its reader has gone, which is no error."""
    return written(sys.stdout, result + end)


def finish() -> None:
    """Write out what others printed, such as the help, before Python does it without this care."""
    for stream in (sys.stdout, sys.stderr):
        written(stream, "")
