"""The command line: `setup`, `status` and `models`.

`setup` makes the settings file. `status` tells what each engine is doing, and `models` which models can run
now. Results go to standard output and everything else to standard error.
"""

import argparse
import io
import os
import sys
from collections.abc import Container
from importlib.metadata import version
from pathlib import Path
from typing import Any, NoReturn

from switcherooai.logs import log, set_up
from switcherooai.providers import MODELS, STATUS, ask_each
from switcherooai.providers.engine import EngineError
from switcherooai.reports import model_json, model_lines, provider_name, status_json, status_lines
from switcherooai.settings import (
    Endpoint,
    Settings,
    SettingsError,
    addresses_name,
    load_settings,
    make_env,
)
from switcherooai.texts import text

PROGRAM = "switcherooai"
# What a shell gives a program that Ctrl+C ended.
INTERRUPT_CODE = 130
# The longest wait for all engines. Unsloth Desktop looks through the disk for its first list of models, which
# took it more than 10 s.
STATUS_SECONDS = 10
MODELS_SECONDS = 30


class WrongCommandError(Exception):
    """The command cannot be run as it was given: the message says what is wrong, `main` adds the help."""


def use_utf8() -> None:
    """UTF-8 even through a pipe, where Windows would use the ANSI code page and fail on some characters."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def set_the_app_up(env: Path | None) -> int:
    """Make the settings file if there is none, and say where it is and what goes into it."""
    path, new = make_env(env)
    log.info(text("setup.made", path=path) if new else text("setup.kept", path=path))
    return 0


def chosen_endpoints(settings: Settings, args: argparse.Namespace) -> tuple[Endpoint, ...]:
    """The endpoints that `--provider` and `--endpoint` name; without them, every one."""
    if not args.provider:
        if args.endpoint is not None:
            raise WrongCommandError(text("command.endpoint_alone"))
        if not settings.endpoints:
            raise SettingsError(text("settings.no_addresses"))
        return settings.endpoints
    endpoints = settings.of(args.provider)
    if not endpoints:
        raise SettingsError(text("settings.no_address", name=addresses_name(args.provider)))
    if args.endpoint is None:
        return endpoints
    if not 1 <= args.endpoint <= len(endpoints):
        raise WrongCommandError(
            text("command.no_endpoint", number=args.endpoint, provider=args.provider, count=len(endpoints))
        )
    return (endpoints[args.endpoint - 1],)


def to_ask(
    endpoints: tuple[Endpoint, ...], providers: Container[str], *, named: bool
) -> tuple[Endpoint, ...]:
    """The endpoints of these providers that may be asked: one elsewhere only when its provider is named."""
    asked = tuple(end for end in endpoints if end.provider in providers and (named or end.local))
    for host in dict.fromkeys(endpoint.host for endpoint in asked if not endpoint.local):
        log.info(text("command.leaves", host=host))
    return asked


def show_status(settings: Settings, args: argparse.Namespace) -> int:
    endpoints = chosen_endpoints(settings, args)
    asked = to_ask(endpoints, STATUS, named=bool(args.provider))
    answers = dict(zip(asked, ask_each(asked, STATUS, STATUS_SECONDS), strict=True))
    lines = [(endpoint, answers.get(endpoint)) for endpoint in endpoints]
    print(status_json(lines) if args.json else status_lines(lines))
    return 0


def show_models(settings: Settings, args: argparse.Namespace) -> int:
    """Print what can run now; the code is 1 when no engine answered."""
    endpoints = chosen_endpoints(settings, args)
    asked = to_ask(endpoints, MODELS, named=bool(args.provider))
    if not asked:
        log.warning(text("models.none_asked"))
    found = []
    answered = False
    for endpoint, answer in zip(asked, ask_each(asked, MODELS, MODELS_SECONDS), strict=True):
        if isinstance(answer, EngineError):
            name = provider_name(endpoint, asked)
            log.warning(text("status.line", name=name, address=endpoint.address, told=answer))
        else:
            answered = True
            found += [(endpoint, model) for model in answer]
    if args.json:
        print(model_json(found))
    elif found:
        print(model_lines(found, asked))
    elif answered:
        log.info(text("models.none"))
    return 0 if answered else 1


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


def parser() -> Parser:
    main = Parser(prog=PROGRAM, description=text("help.program"))
    main.add_argument("--env", type=given_path, metavar=text("help.file"), help=text("help.env"))
    main.add_argument(
        "--version", action="version", version=f"{PROGRAM} {version(PROGRAM)}", help=text("help.version")
    )
    commands = main.add_subparsers(dest="command", required=True)
    commands.add_parser("setup", help=text("help.setup"), description=text("help.setup"))
    for name, about, providers in (
        ("status", text("help.status"), STATUS),
        ("models", text("help.models"), MODELS),
    ):
        command = commands.add_parser(name, help=about, description=about)
        command.add_argument("--provider", choices=tuple(providers), help=text("help.provider"))
        command.add_argument("--endpoint", type=int, metavar=text("help.number"), help=text("help.endpoint"))
        command.add_argument("--json", action="store_true", help=text("help.json"))
    return main


def run_command(args: argparse.Namespace) -> int:
    if args.command == "setup":
        return set_the_app_up(args.env)
    settings = load_settings(args.env)
    return show_status(settings, args) if args.command == "status" else show_models(settings, args)


def main(argv: list[str] | None = None) -> int:
    use_utf8()
    given = sys.argv[1:] if argv is None else argv
    if not given:
        # Nobody asked for the help and nothing was done, so it is an error and no result.
        parser().print_help(sys.stderr)
        return 2
    args = parser().parse_args(given)
    set_up()
    try:
        code = run_command(args)
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader, such as `head`, has all it wants. The rest goes nowhere, or Python would try once more.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except KeyboardInterrupt:
        log.error(text("command.interrupted"))
        return INTERRUPT_CODE
    except WrongCommandError as error:
        hint = help_hint(f"{PROGRAM} {args.command}")
        log.error(text("command.with_hint", problem=error, hint=hint))
        return 2
    except SettingsError as error:
        log.error(str(error))
        return 2
    return code
