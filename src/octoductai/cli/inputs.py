"""What a command names, read in: texts, pictures and questions, from arguments, files or standard input."""

import argparse
import json
import re
import sys
from base64 import b64encode
from pathlib import Path
from typing import Any

from octoductai.contract.decisions import Question
from octoductai.contract.provider import ImagePrompt
from octoductai.costs import Limit
from octoductai.jobs import Prompt, WrongCommandError
from octoductai.texts import text

# In place of a text or a file: standard input.
STDIN = "-"
# How the files of the pictures that models read begin.
PICTURES = {"png": rb"\x89PNG", "jpeg": rb"\xff\xd8\xff", "webp": rb"RIFF....WEBP"}
FEWEST = 2
MOST_LEVELS = 10


def limit_of(args: argparse.Namespace) -> Limit:
    dollars = None if args.no_cap else getattr(args, "max_cost", Limit.dollars)
    return Limit(dollars, getattr(args, "max_tokens", None))


def read(path: Path) -> bytes:
    """What the file holds, or what comes through standard input."""
    if str(path) == STDIN:
        return sys.stdin.buffer.read()
    try:
        return path.read_bytes()
    except OSError as error:
        raise WrongCommandError(text("command.unreadable", path=path, reason=error.strerror)) from None


def text_of(given: str) -> str:
    """The text of an argument, or of standard input; it must have some, in UTF-8."""
    try:
        said = read(Path(STDIN)).decode("utf-8-sig") if given == STDIN else given.encode().decode()
    except UnicodeError:
        raise WrongCommandError(text("command.not_utf8")) from None
    if not said.strip():
        raise WrongCommandError(text("command.empty_text"))
    return said


def picture(path: Path) -> tuple[str, bytes]:
    """The picture's kind, and the whole of its file."""
    content = read(path)
    for kind, beginning in PICTURES.items():
        if re.match(beginning, content, re.DOTALL):
            return kind, content
    raise WrongCommandError(text("command.no_picture", path=path))


def as_address(path: Path) -> str:
    """The picture as an address that holds the whole of it."""
    kind, content = picture(path)
    return f"data:image/{kind};base64,{b64encode(content).decode()}"


def once(*given: object) -> None:
    """Standard input can be read for one thing."""
    if [str(one) for one in given].count(STDIN) > 1:
        raise WrongCommandError(text("command.stdin_twice"))


def prompt_of(args: argparse.Namespace) -> Prompt:
    once(args.prompt, args.system, *args.image)
    system = text_of(args.system) if args.system else ""
    return Prompt(text_of(args.prompt), system, [as_address(path) for path in args.image])


def image_prompt_of(args: argparse.Namespace) -> ImagePrompt:
    once(args.prompt, args.input)
    given = picture(args.input)[1] if args.input else None
    # A file ends with a line break, which would make another picture from the same words and seed.
    return ImagePrompt(text_of(args.prompt).rstrip("\r\n"), args.size, args.seed, given)


def checked(name: str, question: str, options: Any = None, levels: Any = None) -> Question:  # noqa: ANN401 - as in a file
    """The question, if it has a text and what every engine takes for its kind."""
    if isinstance(options, list):
        options = dict.fromkeys(options) if len(set(options)) == len(options) else {}
    shown = [name, *(options or ()), *(levels or ())]
    if (
        not all(isinstance(one, str) and one.strip() for one in (question, *shown))
        or not all(meaning is None or isinstance(meaning, str) for meaning in (options or {}).values())
        or not all(one.isprintable() for one in shown)
        or (options is not None and (levels is not None or len(options) < FEWEST))
        or not (levels is None or (isinstance(levels, list) and FEWEST <= len(levels) <= MOST_LEVELS))
        or len(set(levels or ())) < len(levels or ())
    ):
        raise WrongCommandError(text("command.bad_question", name=name, most=MOST_LEVELS))
    return Question(name, question, options, levels)


def questions_of(args: argparse.Namespace) -> list[Question]:
    """The one question of the options, or those of the file."""
    if (args.option and args.choice is None) or (args.level and args.score is None):
        raise WrongCommandError(text("command.stray_options"))
    if args.yes_no is not None:
        return [checked("yes-no", args.yes_no)]
    if args.choice is not None:
        options = {name: meaning or None for name, _, meaning in (one.partition("=") for one in args.option)}
        return [checked("choice", args.choice, options if len(options) == len(args.option) else {})]
    if args.score is not None:
        return [checked("score", args.score, levels=args.level)]
    once(args.about, args.questions)
    try:
        found = [checked(name, **one) for name, one in json.loads(read(args.questions)).items()]
    except (AttributeError, RecursionError, TypeError, ValueError):
        found = []
    if not found:
        raise WrongCommandError(text("command.bad_questions", path=args.questions))
    return found
