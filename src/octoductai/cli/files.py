"""The files that a job makes: where they go, that there is room, and that none is ever written over."""

from collections.abc import Sequence
from contextlib import suppress
from datetime import datetime
from itertools import count
from pathlib import Path
from tempfile import TemporaryFile

from octoductai.contract.errors import JobError, WrongInputError
from octoductai.contract.prompts import MATERIAL, form_of
from octoductai.texts import text

# More than an image, a long piece of music or half a minute of a large video takes.
ROOM_BYTES = 128 * 1024**2
# The endings that are not the names of their forms.
ENDINGS = {"jpeg": ".jpg"}


def file_path(given: Path | None, suffix: str) -> Path:
    """Where the file goes: to the path given, if that can be, else to a new file in the current folder."""
    if given is None:
        return Path(f"octoductai-{datetime.now().astimezone():%Y%m%d-%H%M%S}{suffix}")
    if given.suffix.lower() != suffix:
        raise WrongInputError(text("command.other_suffix", path=given, suffix=suffix))
    if given.exists():
        raise WrongInputError(text("command.file_exists", path=given))
    if not given.absolute().parent.is_dir():
        raise WrongInputError(text("command.no_folder", path=given.absolute().parent))
    return given


def check_room(path: Path) -> None:
    """Try, before the job, to write into the folder: what it makes would be lost if that did not work."""
    folder = path.absolute().parent
    try:
        with TemporaryFile(dir=folder) as file:
            file.write(bytes(ROOM_BYTES))
    except OSError as error:
        raise JobError(text("files.no_room", path=folder, reason=error.strerror)) from None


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
            raise JobError(text("files.not_written", path=free, reason=error.strerror)) from None
        try:
            with file:
                file.write(content)
        except BaseException as error:
            with suppress(OSError):
                free.unlink()
            if not isinstance(error, OSError):
                raise
            raise JobError(text("files.not_written", path=free, reason=error.strerror)) from None
        return free.absolute()
    raise AssertionError


def in_its_form(path: Path, content: bytes) -> Path:
    """The path with the ending of the form that the file has: not every model gives the usual one."""
    form = next(filter(None, (form_of(content, kind) for kind in MATERIAL)), None)
    return path.with_suffix(ENDINGS.get(form, f".{form}")) if form else path


def write_files(path: Path, contents: Sequence[bytes]) -> list[Path]:
    return [write_new(in_its_form(path, content), content) for content in contents]
