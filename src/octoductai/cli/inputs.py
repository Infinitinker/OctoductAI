"""What a command names, read in: texts, files and questions, from arguments, files or standard input."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from octoductai.contract.decisions import Question
from octoductai.contract.errors import WrongInputError
from octoductai.contract.model_settings import SEED, SIZE
from octoductai.contract.prompts import MATERIAL, SOUND, Prompt, WorkPrompt, check_text, kind_of
from octoductai.costs import Limit
from octoductai.texts import text

# In place of a text or a file: standard input.
STDIN = "-"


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
        raise WrongInputError(text("command.unreadable", path=path, reason=error.strerror)) from None


def text_of(given: str) -> str:
    """The text of an argument, or of standard input; it must have some, in UTF-8."""
    try:
        said = read(Path(STDIN)).decode("utf-8-sig") if given == STDIN else given
    except UnicodeDecodeError:
        raise WrongInputError(text("given.not_utf8")) from None
    check_text(said)
    return said


def file_to_read(path: Path) -> bytes:
    """The whole of a file of any kind that text models read."""
    content = read(path)
    if not kind_of(content):
        raise WrongInputError(text("command.no_readable_file", path=path))
    return content


def recording_of(args: argparse.Namespace) -> WorkPrompt:
    """What a transcript is made from: one sound, and the settings."""
    once(args.recording, *(value for _, value in args.set))
    content = read(args.recording)
    if kind_of(content) != SOUND:
        raise WrongInputError(text("command.no_sound", path=args.recording))
    return WorkPrompt(args.command, files=[content], settings=settings_of(args.set))


def file_to_work_from(path: Path) -> bytes:
    """The whole of a file of any kind that other models work from."""
    content = read(path)
    if kind_of(content) not in MATERIAL:
        raise WrongInputError(text("command.no_known_file", path=path))
    return content


def once(*given: object) -> None:
    """Standard input can be read for one thing."""
    if [str(one) for one in given].count(STDIN) > 1:
        raise WrongInputError(text("command.stdin_twice"))


def settings_of(given: Sequence[tuple[str, str]]) -> dict[str, str]:
    """The settings of the model by their names, each given once."""
    settings = {name: text_of(value).rstrip("\r\n") if value == STDIN else value for name, value in given}
    if len(settings) < len(given):
        raise WrongInputError(text("command.set_twice"))
    return settings


def prompt_of(args: argparse.Namespace) -> Prompt:
    once(args.prompt, args.system, *args.input, *(value for _, value in args.set))
    system = text_of(args.system) if args.system else ""
    files = [file_to_read(path) for path in args.input]
    return Prompt(text_of(args.prompt), system, files, settings_of(args.set))


def work_prompt_of(args: argparse.Namespace) -> WorkPrompt:
    """What the command has of it: not every kind has a prompt, settings or a file to work from."""
    given: list[Path] = getattr(args, "input", [])
    chosen: list[tuple[str, str]] = getattr(args, "set", [])
    prompt: str | list[str] | None = getattr(args, "prompt", None)
    prompts = prompt if isinstance(prompt, list) else [] if prompt is None else [prompt]
    prompts = [*prompts, *getattr(args, "texts", [])]
    once(*prompts, *given, *(value for _, value in chosen))
    # A file ends with a line break, which would make another result from the same words and seed.
    said, *more = [text_of(one).rstrip("\r\n") for one in prompts] or [""]
    options = ((SIZE, getattr(args, "size", None)), (SEED, getattr(args, "seed", None)))
    settings = settings_of([*chosen, *((name, value) for name, value in options if value is not None)])
    return WorkPrompt(args.command, said, [file_to_work_from(path) for path in given], settings, more)


def question(name: str, question: str, options: Any = None, levels: Any = None) -> Question:  # noqa: ANN401 - as in a file
    """The question, whose options may be a list of names."""
    if isinstance(options, list):
        # Two that are the same leave none, which is refused.
        options = dict.fromkeys(options) if len(set(options)) == len(options) else {}
    return Question(name, question, options, levels)


def questions_of(args: argparse.Namespace) -> list[Question]:
    """The one question of the options, or those of the file."""
    if (args.option and args.choice is None) or (args.level and args.score is None):
        raise WrongInputError(text("command.stray_options"))
    if args.yes_no is not None:
        return [question("yes-no", args.yes_no)]
    if args.choice is not None:
        options = {name: meaning or None for name, _, meaning in (one.partition("=") for one in args.option)}
        return [question("choice", args.choice, options if len(options) == len(args.option) else {})]
    if args.score is not None:
        return [question("score", args.score, levels=args.level)]
    once(args.about, args.questions)
    try:
        found = [question(name, **one) for name, one in json.loads(read(args.questions)).items()]
    except (AttributeError, RecursionError, TypeError, ValueError):
        found = []
    if not found:
        raise WrongInputError(text("command.bad_questions", path=args.questions))
    return found
