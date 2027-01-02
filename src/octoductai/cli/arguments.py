"""The arguments of the command line: what may be typed, and what is said about what may not."""

import argparse
import sys
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any, NoReturn

from octoductai.contract.answers import dollars
from octoductai.costs import Limit
from octoductai.engines import with_helpers, with_models
from octoductai.providers import PROVIDERS
from octoductai.texts import text

PROGRAM = "octoductai"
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


def size(given: str) -> str:
    """A width and a height, as in `1024x768`."""
    parts = given.lower().split("x")
    if len(parts) != PAIR or not all(
        part.isascii() and part.isdecimal() and len(part) < DIGITS for part in parts
    ):
        raise argparse.ArgumentTypeError(text("command.not_size"))
    return given


def seed(given: str) -> str:
    if not (
        given.isascii()
        and given.isdecimal()
        and int(given[:20]) <= MOST_SEED
        and len(given) <= len(str(MOST_SEED))
    ):
        raise argparse.ArgumentTypeError(text("command.not_seed", most=MOST_SEED))
    return given


def setting(given: str) -> tuple[str, str]:
    """A setting of the model with its value, as in `steps=8`."""
    name, sign, value = given.partition("=")
    if not (name and sign):
        raise argparse.ArgumentTypeError(text("command.not_setting"))
    return name.strip(), value


def add_settings(command: argparse.ArgumentParser) -> None:
    form = text("help.setting_form")
    command.add_argument(
        "--set", type=setting, action="append", default=[], metavar=form, help=text("help.set")
    )


def add_job(command: argparse.ArgumentParser) -> None:
    """The options of every job."""
    command.add_argument("--model", help=text("help.model"))
    command.add_argument("--endpoint", type=int, metavar=text("help.number"), help=text("help.job_endpoint"))
    command.add_argument("--no-cap", action="store_true", help=text("help.no_cap"))
    command.add_argument("--json", action="store_true", help=text("help.json"))


def add_cost(command: argparse.ArgumentParser) -> None:
    most = text("help.max_cost", limit=Limit.dollars)
    command.add_argument("--max-cost", type=amount, default=Limit.dollars, help=most)


def add_text(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", help=text("help.prompt"))
    command.add_argument("--system", default="", help=text("help.system"))
    add_input(command, text("help.input"))
    command.add_argument("--max-tokens", type=tokens, help=text("help.max_tokens"))
    add_settings(command)
    add_cost(command)
    add_job(command)


def add_files(command: argparse.ArgumentParser) -> None:
    """The options of the jobs that make files."""
    file, number = text("help.file"), text("help.number")
    command.add_argument("--seed", type=seed, metavar=number, help=text("help.seed"))
    command.add_argument("--output", type=given_path, metavar=file, help=text("help.output"))
    add_settings(command)
    add_cost(command)
    add_job(command)


def add_input(command: argparse.ArgumentParser, about: str) -> None:
    file = text("help.file")
    command.add_argument("--input", type=given_path, action="append", default=[], metavar=file, help=about)


def add_image(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", nargs="?", help=text("help.image_prompt"))
    add_input(command, text("help.image_input"))
    command.add_argument("--size", type=size, metavar=text("help.size_form"), help=text("help.size"))
    add_files(command)


def add_video(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", nargs="?", help=text("help.video_prompt"))
    add_input(command, text("help.video_input"))
    command.add_argument("--size", type=size, metavar=text("help.size_form"), help=text("help.size"))
    add_files(command)


def add_audio(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", nargs="?", help=text("help.audio_prompt"))
    add_input(command, text("help.audio_input"))
    add_files(command)


def add_speech(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", help=text("help.speech_prompt"))
    add_files(command)


def add_shape(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", nargs="?", help=text("help.3d_prompt"))
    add_input(command, text("help.3d_input"))
    add_files(command)


def add_transcript(command: argparse.ArgumentParser) -> None:
    command.add_argument("recording", type=given_path, help=text("help.recording"))
    add_settings(command)
    add_cost(command)
    add_job(command)


def add_embedding(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "prompt", nargs="+", metavar=text("help.text_form"), help=text("help.embedding_texts")
    )
    add_cost(command)
    add_job(command)


def add_ranking(command: argparse.ArgumentParser) -> None:
    command.add_argument("prompt", metavar=text("help.question_form"), help=text("help.ranking_question"))
    command.add_argument("texts", nargs="+", metavar=text("help.text_form"), help=text("help.ranking_texts"))
    add_cost(command)
    add_job(command)


def add_decision(command: argparse.ArgumentParser) -> None:
    command.add_argument("about", help=text("help.about"))
    question = command.add_mutually_exclusive_group(required=True)
    asked = text("help.question")
    question.add_argument("--yes-no", metavar=asked, help=text("help.yes_no"))
    question.add_argument("--choice", metavar=asked, help=text("help.choice"))
    question.add_argument("--score", metavar=asked, help=text("help.score"))
    question.add_argument(
        "--questions", type=given_path, metavar=text("help.file"), help=text("help.questions")
    )
    command.add_argument("--option", action="append", default=[], help=text("help.option"))
    command.add_argument("--level", action="append", default=[], help=text("help.level"))
    add_cost(command)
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
        if name == "models":
            command.add_argument("model", nargs="?", help=text("help.one_model"))
    for name, about, add in (
        ("text", text("help.text_command"), add_text),
        ("decision", text("help.decision_command"), add_decision),
        ("image", text("help.image_command"), add_image),
        ("audio", text("help.audio_command"), add_audio),
        ("speech", text("help.speech_command"), add_speech),
        ("video", text("help.video_command"), add_video),
        ("3d", text("help.3d_command"), add_shape),
        ("transcript", text("help.transcript_command"), add_transcript),
        ("embedding", text("help.embedding_command"), add_embedding),
        ("ranking", text("help.ranking_command"), add_ranking),
    ):
        add(commands.add_parser(name, help=about, description=about))
    return main
