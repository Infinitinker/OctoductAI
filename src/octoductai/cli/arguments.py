"""The arguments of the command line: what each command takes, and what they name read in."""

import argparse
import json
import re
import sys
from base64 import b64encode
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any, NoReturn

from octoductai.contract.answers import dollars
from octoductai.contract.decisions import Question
from octoductai.contract.provider import ImagePrompt
from octoductai.costs import Limit
from octoductai.jobs import Prompt, WrongCommandError, with_helpers, with_models
from octoductai.providers import PROVIDERS
from octoductai.texts import text

PROGRAM = "octoductai"
# In place of a text or a file: standard input.
STDIN = "-"
# How the files of the pictures that models read begin.
PICTURES = {"png": rb"\x89PNG", "jpeg": rb"\xff\xd8\xff", "webp": rb"RIFF....WEBP"}
FEWEST = 2
MOST_LEVELS = 10
MOST_TOKENS = 10**9
# The greatest seed that an engine takes.
MOST_SEED = 2**64 - 1
# A size has two numbers, each of fewer digits than this.
PAIR = 2
DIGITS = 7


def help_hint(command: str) -> str:
    return text("command.hint", command=command)


class Parser(argparse.ArgumentParser):
    """A parser whose errors name the help that explains them: the program's, or the command's own."""

    def parse_known_args(self, args: Any = None, namespace: Any = None) -> tuple[Any, list[str]]:  # noqa: ANN401 - argparse's own signature
        """Refuse what is not known here: argparse would leave a command's to the program's parser."""
        known, unknown = super().parse_known_args(args, namespace)
        if unknown:
            self.error(text("command.unknown_arguments", arguments=" ".join(unknown)))
        return known, unknown

    def error(self, message: str) -> NoReturn:
        """Print the usage, what is wrong and how to open the help, and end with 2."""
        self.print_usage(sys.stderr)
        wrong = text("command.wrong", command=self.prog, problem=message, hint=help_hint(self.prog))
        self.exit(2, f"{wrong}\n")


def given_path(given: str) -> Path:
    """The path in an argument; an empty one, as of a variable not set, would be the current folder."""
    if not given.strip():
        raise argparse.ArgumentTypeError(text("command.empty_path"))
    return Path(given)


def tokens(given: str) -> int:
    if not (given.isascii() and given.isdecimal() and 1 <= int(given[:19]) <= MOST_TOKENS):
        raise argparse.ArgumentTypeError(text("command.not_tokens", most=MOST_TOKENS))
    return int(given)


def amount(given: str) -> Decimal:
    try:
        return dollars(given)
    except (ArithmeticError, ValueError):
        raise argparse.ArgumentTypeError(text("command.not_dollars")) from None


def size(given: str) -> tuple[int, int]:
    """A width and a height, as in `1024x768`."""
    parts = given.lower().split("x")
    if len(parts) != PAIR or not all(
        part.isascii() and part.isdecimal() and len(part) < DIGITS for part in parts
    ):
        raise argparse.ArgumentTypeError(text("command.not_size"))
    return int(parts[0]), int(parts[1])


def seed(given: str) -> int:
    if not (
        given.isascii()
        and given.isdecimal()
        and int(given[:20]) <= MOST_SEED
        and len(given) <= len(str(MOST_SEED))
    ):
        raise argparse.ArgumentTypeError(text("command.not_seed", most=MOST_SEED))
    return int(given)


def add_job(command: argparse.ArgumentParser) -> None:
    """The options of the jobs that answer with text."""
    command.add_argument("--model", help=text("help.model"))
    command.add_argument("--endpoint", type=int, metavar=text("help.number"), help=text("help.job_endpoint"))
    command.add_argument("--no-cap", action="store_true", help=text("help.no_cap"))
    command.add_argument("--json", action="store_true", help=text("help.json"))


def add_chat(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", help=text("help.prompt"))
    command.add_argument("--system", default="", help=text("help.system"))
    command.add_argument("--image", type=given_path, action="append", default=[], help=text("help.image"))
    command.add_argument("--max-tokens", type=tokens, help=text("help.max_tokens"))
    most = text("help.max_cost", limit=Limit.dollars)
    command.add_argument("--max-cost", type=amount, default=Limit.dollars, help=most)
    add_job(command)


def add_image(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", help=text("help.image_prompt"))
    command.add_argument("--model", help=text("help.model"))
    command.add_argument("--input", type=given_path, metavar=text("help.file"), help=text("help.input"))
    command.add_argument("--size", type=size, metavar=text("help.size_form"), help=text("help.size"))
    command.add_argument("--seed", type=seed, metavar=text("help.number"), help=text("help.seed"))
    command.add_argument("--output", type=given_path, metavar=text("help.file"), help=text("help.output"))
    command.add_argument("--json", action="store_true", help=text("help.json"))


def add_decide(command: argparse.ArgumentParser) -> None:
    command.add_argument("about", help=text("help.about"))
    question = command.add_mutually_exclusive_group(required=True)
    asked = text("help.question")
    question.add_argument("--yes-no", metavar=asked, help=text("help.yes_no"))
    question.add_argument("--choice", metavar=asked, help=text("help.choice"))
    question.add_argument("--score", metavar=asked, help=text("help.score"))
    question.add_argument("--questions", type=given_path, metavar="FILE", help=text("help.questions"))
    command.add_argument("--option", action="append", default=[], help=text("help.option"))
    command.add_argument("--level", action="append", default=[], help=text("help.level"))
    add_job(command)


def parser() -> Parser:
    main = Parser(prog=PROGRAM, description=text("help.program"))
    main.add_argument("--env", type=given_path, metavar=text("help.file"), help=text("help.env"))
    main.add_argument(
        "--version", action="version", version=f"{PROGRAM} {version(PROGRAM)}", help=text("help.version")
    )
    commands = main.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("setup", help=text("help.setup"), description=text("help.setup"))
    helpers = [helper.name for helper in with_helpers()]
    setup.add_argument("--install", choices=helpers, action="append", default=[], help=text("help.install"))
    for name, about, providers in (
        ("status", text("help.status"), PROVIDERS),
        ("models", text("help.models"), with_models()),
    ):
        command = commands.add_parser(name, help=about, description=about)
        command.add_argument("--provider", choices=tuple(providers), help=text("help.provider"))
        command.add_argument("--endpoint", type=int, metavar=text("help.number"), help=text("help.endpoint"))
        command.add_argument("--json", action="store_true", help=text("help.json"))
    add_chat(commands.add_parser("chat", help=text("help.chat"), description=text("help.chat")))
    add_decide(commands.add_parser("decide", help=text("help.decide"), description=text("help.decide")))
    add_image(
        commands.add_parser("image", help=text("help.image_command"), description=text("help.image_command"))
    )
    return main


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
