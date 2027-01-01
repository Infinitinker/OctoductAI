"""The files that a job makes: where they go, and that none is ever written over."""

from collections.abc import Sequence
from datetime import datetime
from itertools import count
from pathlib import Path

from octoductai.contract.errors import JobError
from octoductai.jobs import WrongCommandError
from octoductai.texts import text

SUFFIX = ".png"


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


def write_new(path: Path, content: bytes) -> Path:
    """Write the file, under the next free name when something has this one by now; gives its whole path."""
    for number in count(1):
        free = path if number == 1 else path.with_stem(f"{path.stem}-{number}")
        try:
            with free.open("xb") as file:
                file.write(content)
        except FileExistsError:
            continue
        except OSError as error:
            raise JobError(text("image.not_written", path=free, reason=error.strerror)) from None
        return free.absolute()
    raise AssertionError


def write_images(path: Path, images: Sequence[bytes]) -> list[Path]:
    return [write_new(path, image) for image in images]
