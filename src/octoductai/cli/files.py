"""The files that a job makes: where they go, that there is room, and that none is ever written over."""

from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime
from itertools import count
from pathlib import Path
from tempfile import TemporaryFile

from octoductai.contract.errors import JobError
from octoductai.jobs import WrongCommandError
from octoductai.texts import text

SUFFIX = ".png"
# More than an image takes.
ROOM_BYTES = 32 * 1024**2


def image_path(given: Path | None) -> Path:
    """Where the image goes: to the path given, if that can be, else to a new file in the current folder."""
    if given is None:
        return Path(f"octoductai-{datetime.now().astimezone():%Y%m%d-%H%M%S}{SUFFIX}")
    if given.suffix.lower() != SUFFIX:
        raise WrongCommandError(text("command.not_png", path=given))
    if given.exists():
        raise WrongCommandError(text("command.file_exists", path=given))
    if not given.absolute().parent.is_dir():
        raise WrongCommandError(text("command.no_folder", path=given.absolute().parent))
    return given


def check_room(path: Path) -> None:
    """Try, before the job, to write into the folder: what it makes would be lost if that did not work."""
    folder = path.absolute().parent
    try:
        with TemporaryFile(dir=folder) as file:
            file.write(bytes(ROOM_BYTES))
    except OSError as error:
        raise JobError(text("image.no_room", path=folder, reason=error.strerror)) from None


def write_new(path: Path, content: bytes) -> Path:
    """Write the file, under the next free name when something has this one by now; gives its whole path.

    One that could not be written whole is taken away again.
    """
    for number in count(1):
        free = path if number == 1 else path.with_stem(f"{path.stem}-{number}")
        try:
            file = free.open("xb")
        except FileExistsError:
            continue
        except OSError as error:
            raise JobError(text("image.not_written", path=free, reason=error.strerror)) from None
        try:
            with file:
                file.write(content)
        except BaseException as error:
            with suppress(OSError):
                free.unlink()
            if not isinstance(error, OSError):
                raise
            raise JobError(text("image.not_written", path=free, reason=error.strerror)) from None
        return free.absolute()
    raise AssertionError


def write_images(path: Path, images: Sequence[bytes]) -> list[Path]:
    return [write_new(path, image) for image in images]
