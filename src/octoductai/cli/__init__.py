"""The command line: `setup`, `status`, `models`, `chat`, `decide` and `image`.

`setup` makes the settings file and installs what a provider needs. `status` tells what each engine is doing,
and `models` which models can run now. `chat`, `decide` and `image` run a job. Results go to standard output
and everything else to standard error.
"""

import argparse
import io
import os
import re
import sys
from collections.abc import Container
from pathlib import Path

from octoductai import jobs
from octoductai.asking.waiting import ask_each
from octoductai.cli import reports
from octoductai.cli.arguments import (
    PROGRAM,
    help_hint,
    image_prompt_of,
    limit_of,
    parser,
    prompt_of,
    questions_of,
    text_of,
)
from octoductai.cli.files import check_room, image_path, write_images
from octoductai.cli.signals import EndedBySignal, signals_end_the_app
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, JobError
from octoductai.contract.provider import DECISIONS, IMAGES, TEXT, Helper
from octoductai.jobs import MODELS_SECONDS, WrongCommandError, with_models
from octoductai.logs import log, set_up
from octoductai.providers import PROVIDERS, provider_of
from octoductai.settings import Settings, SettingsError, load_settings, make_env
from octoductai.texts import text

# What a shell gives a program that Ctrl+C ended.
INTERRUPT_CODE = 130
STATUS_SECONDS = 10
CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def use_utf8() -> None:
    """UTF-8 even through a pipe, where Windows would use the ANSI code page and fail on some characters."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def agreed(helper: Helper) -> bool:
    """Ask whether to install it, where someone is there to answer; anything but a yes is a no."""
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        log.info(text("setup.nobody_to_ask", name=helper.name))
        return False
    print(text("setup.question", name=helper.name), end=" ", file=sys.stderr, flush=True)
    if sys.stdin.readline().strip().lower() in {"y", "yes"}:
        return True
    log.info(text("setup.left_out", name=helper.name))
    return False


def set_the_app_up(env: Path | None, install: Container[str]) -> int:
    """Make the settings file if there is none, and install the helpers that the user agrees to."""
    path, new = make_env(env)
    log.info(text("setup.made", path=path) if new else text("setup.kept", path=path))
    for helper in jobs.with_helpers():
        try:
            if helper.sound():
                log.info(text("setup.helper_there", name=helper.name))
                continue
        except JobError as hangs:
            # An install is the repair for that too.
            log.warning(str(hangs))
        log.info(helper.about)
        if helper.name in install or agreed(helper):
            log.info(text("setup.installing", name=helper.name))
            helper.install()
            log.info(text("setup.installed", name=helper.name))
    return 0


def chosen_endpoints(settings: Settings, args: argparse.Namespace) -> tuple[Endpoint, ...]:
    """The endpoints that `--provider` and `--endpoint` name; without them, every one."""
    if not args.provider:
        if args.endpoint is not None:
            raise WrongCommandError(text("command.endpoint_alone"))
        if not settings.endpoints:
            raise SettingsError(text("settings.no_addresses"))
        return settings.endpoints
    one = jobs.one_endpoint(settings, args.provider, 1 if args.endpoint is None else args.endpoint)
    return settings.of(args.provider) if args.endpoint is None else (one,)


def to_ask(endpoints: tuple[Endpoint, ...], among: Container[str], *, named: bool) -> tuple[Endpoint, ...]:
    """The endpoints of these providers that may be asked: one elsewhere only when its provider is named."""
    asked = tuple(end for end in endpoints if end.provider in among and (named or end.local))
    for host in dict.fromkeys(endpoint.host for endpoint in asked if not endpoint.local):
        log.info(text("command.leaves", host=host))
    return asked


def show_status(settings: Settings, args: argparse.Namespace) -> int:
    endpoints = chosen_endpoints(settings, args)
    asked = to_ask(endpoints, PROVIDERS, named=bool(args.provider))
    told = ask_each(asked, lambda one: provider_of(one).status(one), STATUS_SECONDS)
    answers = dict(zip(asked, told, strict=True))
    lines = [(endpoint, answers.get(endpoint)) for endpoint in endpoints]
    print(reports.status_json(lines) if args.json else reports.status_lines(lines))
    return 0


def show_models(settings: Settings, args: argparse.Namespace) -> int:
    """Print what can run now; the code is 1 when no engine answered."""
    endpoints = chosen_endpoints(settings, args)
    lists = with_models()
    asked = to_ask(endpoints, lists, named=bool(args.provider))
    if not asked:
        log.warning(text("models.none_asked"))
    found = []
    answered = False
    answers = ask_each(asked, lambda one: lists[one.provider](one), MODELS_SECONDS)
    for endpoint, answer in zip(asked, answers, strict=True):
        if isinstance(answer, EngineError):
            name = reports.provider_name(endpoint, asked)
            log.warning(text("status.line", name=name, address=endpoint.address, told=answer))
        else:
            answered = True
            found += [(endpoint, model) for model in answer]
    if args.json:
        print(reports.model_json(found))
    elif found:
        print(reports.model_lines(found, asked))
    elif answered:
        log.info(text("models.none"))
    return 0 if answered else 1


def show_chat(settings: Settings, args: argparse.Namespace) -> int:
    """Print the answer as it arrives, or whole as JSON; the code is 1 when the limit cut it off."""
    where = jobs.place(settings, args.model, args.endpoint, TEXT)
    prompt = prompt_of(args)
    pieces: list[str] = []

    def show(piece: str) -> None:
        pieces.append(piece)
        if not args.json:
            # What a model writes must not steer the terminal.
            print(CONTROL.sub("", piece) if sys.stdout.isatty() else piece, end="", flush=True)

    try:
        end = jobs.chat(settings, where, prompt, limit_of(args), show)
    finally:
        if pieces and not args.json and not pieces[-1].endswith("\n"):
            print(flush=True)
    if args.json:
        print(reports.chat_json(where, "".join(pieces), end))
    if end.limited:
        log.warning(text("job.limited"))
    return 1 if end.limited else 0


def show_decisions(settings: Settings, args: argparse.Namespace) -> int:
    where = jobs.place(settings, args.model, args.endpoint, DECISIONS)
    questions = questions_of(args)
    verdicts = jobs.decide(settings, where, text_of(args.about), questions, limit_of(args))
    print(reports.verdict_json(where, verdicts) if args.json else reports.verdict_lines(verdicts))
    return 0


def show_image(settings: Settings, args: argparse.Namespace) -> int:
    """Print the path of the image, or of each, when the model makes several."""
    where = jobs.place(settings, args.model, None, IMAGES)
    path, prompt = image_path(args.output), image_prompt_of(args)
    check_room(path)
    images, seed = jobs.image(settings, where, prompt)
    try:
        files = write_images(path, images)
        print(reports.image_json(where, files, seed) if args.json else "\n".join(map(str, files)))
    finally:
        # Also when the image could not be written: with its seed it can be made again.
        if seed is not None:
            log.info(text("image.seed", seed=seed))
    return 0


def run_command(args: argparse.Namespace) -> int:
    if args.command == "setup":
        return set_the_app_up(args.env, args.install)
    commands = {
        "status": show_status,
        "models": show_models,
        "chat": show_chat,
        "decide": show_decisions,
        "image": show_image,
    }
    return commands[args.command](load_settings(args.env), args)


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
        with signals_end_the_app():
            code = run_command(args)
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader, such as `head`, has all it wants. The rest goes nowhere, or Python would try once more.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except KeyboardInterrupt:
        log.error(text("command.interrupted"))
        return INTERRUPT_CODE
    except EndedBySignal as ended:
        log.error(text("command.signaled", signal=ended.name))
        raise
    except WrongCommandError as error:
        hint = help_hint(f"{PROGRAM} {args.command}")
        log.error(text("command.with_hint", problem=error, hint=hint))
        code = 2
    except (JobError, SettingsError) as error:
        log.error(str(error))
        code = 1 if isinstance(error, JobError) else 2
    return code
