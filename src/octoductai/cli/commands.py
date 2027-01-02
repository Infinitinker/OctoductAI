"""The commands: what each does with its arguments, and the questions of `setup`.

`setup` makes the settings file and installs what a provider needs. `status` tells what each engine is doing,
and `models` which models can run now. The others, such as `text`, run a job.
"""

import argparse
import re
import sys
from collections.abc import Container
from pathlib import Path
from threading import Event

from octoductai import engines, jobs
from octoductai.cli import reports
from octoductai.cli.files import check_room, file_path, write_files
from octoductai.cli.inputs import (
    limit_of,
    prompt_of,
    questions_of,
    recording_of,
    text_of,
    work_prompt_of,
)
from octoductai.cli.printing import show
from octoductai.contract.caller import Caller
from octoductai.contract.errors import EngineError, JobError, StoppedError, WrongInputError
from octoductai.contract.provider import DECISION, EMBEDDING, FILES, RANKING, TEXT, TRANSCRIPT, Helper
from octoductai.logs import log
from octoductai.settings import Settings, load_settings, make_env
from octoductai.texts import text

CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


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
    for helper in engines.with_helpers():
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


def show_status(settings: Settings, args: argparse.Namespace) -> int:
    told = engines.status(settings, args.provider, args.endpoint, Caller(log.info))
    show(reports.status_json(told) if args.json else reports.status_lines(told))
    return 0


def show_settings(settings: Settings, args: argparse.Namespace) -> int:
    """Print what can be set for one model."""
    if args.provider:
        raise WrongInputError(text("command.provider_twice"))
    where = jobs.place(settings, args.model, args.endpoint, TEXT)
    found = jobs.settings_of(where, Caller(log.info))
    if args.json:
        show(reports.settings_json(where, found))
    elif found:
        show(reports.setting_lines(found))
    else:
        log.info(text("models.no_settings"))
    return 0


def show_models(settings: Settings, args: argparse.Namespace) -> int:
    """Print what can run now; the code is 1 when no engine answered."""
    if args.model is not None:
        return show_settings(settings, args)
    told = engines.models(settings, args.provider, args.endpoint, Caller(log.info))
    asked = [endpoint for endpoint, _ in told]
    if not asked:
        log.warning(text("models.none_asked"))
    found = []
    answered = False
    for endpoint, answer in told:
        if isinstance(answer, EngineError):
            name = reports.provider_name(endpoint, asked)
            log.warning(text("status.line", name=name, address=endpoint.shown, told=answer))
        else:
            answered = True
            found += [(endpoint, model) for model in answer]
    if args.json:
        show(reports.model_json(found))
    elif found:
        show(reports.model_lines(found, asked))
    elif answered:
        log.info(text("models.none"))
    return 0 if answered else 1


def readable(written: str) -> str:
    """What a model wrote, as it may be printed: it must not steer the terminal."""
    return CONTROL.sub("", written) if sys.stdout and sys.stdout.isatty() else written


def show_answer(settings: Settings, args: argparse.Namespace) -> int:
    """Print the answer as it arrives, or whole as JSON; the code is 1 when the limit cut it off.

    Once nobody reads it any more, the job is stopped: the rest would only hold the cards, or cost money.
    """
    where = jobs.place(settings, args.model, args.endpoint, TEXT)
    prompt = prompt_of(args)
    pieces: list[str] = []
    nobody_reads = Event()

    def show_piece(piece: str) -> None:
        pieces.append(piece)
        if args.json:
            return
        if not show(readable(piece), end=""):
            nobody_reads.set()

    try:
        end = jobs.answer(where, prompt, limit_of(args), show_piece, Caller(log.info, nobody_reads))
    except StoppedError:
        return 0
    finally:
        if pieces and not args.json and not pieces[-1].endswith("\n"):
            show("")
    if args.json:
        show(reports.answer_json(where, "".join(pieces), end))
    if end.limited:
        log.warning(text("job.limited"))
    return 1 if end.limited else 0


def show_decisions(settings: Settings, args: argparse.Namespace) -> int:
    where = jobs.place(settings, args.model, args.endpoint, DECISION)
    questions = questions_of(args)
    told = jobs.decide(where, text_of(args.about), questions, limit_of(args), Caller(log.info))
    show(reports.decisions_json(where, told) if args.json else reports.verdict_lines(told.verdicts))
    return 0


def show_files(settings: Settings, args: argparse.Namespace) -> int:
    """Print the path of each file that the model made, and then the text that came beside them."""
    where = jobs.place(settings, args.model, args.endpoint, args.command)
    path, prompt = file_path(args.output, FILES[args.command]), work_prompt_of(args)
    check_room(path)
    made = jobs.make(where, prompt, limit_of(args), Caller(log.info))
    try:
        files = write_files(path, made.files)
        for file in files:
            if file.suffix != path.suffix.lower():
                log.info(text("files.other_form", usual=path.suffix.lower(), suffix=file.suffix))
        show(
            reports.files_json(where, files, made) if args.json else readable(reports.file_lines(files, made))
        )
    finally:
        # Also when a file could not be written: with its seed it can be made again.
        if made.seed is not None:
            log.info(text("files.seed", seed=made.seed))
    return 0


def show_transcript(settings: Settings, args: argparse.Namespace) -> int:
    """Print what is said in the recording; where nothing is, say so beside the empty result."""
    where = jobs.place(settings, args.model, args.endpoint, TRANSCRIPT)
    made = jobs.make(where, recording_of(args), limit_of(args), Caller(log.info))
    [said] = made.texts
    show(reports.transcript_json(where, said, made) if args.json else readable(said))
    if not said.strip():
        log.info(text("job.nothing_said"))
    return 0


def show_embeddings(settings: Settings, args: argparse.Namespace) -> int:
    where = jobs.place(settings, args.model, args.endpoint, EMBEDDING)
    made = jobs.make(where, work_prompt_of(args), limit_of(args), Caller(log.info))
    show(reports.embeddings_json(where, made) if args.json else reports.embedding_lines(made))
    return 0


def show_ranking(settings: Settings, args: argparse.Namespace) -> int:
    where = jobs.place(settings, args.model, args.endpoint, RANKING)
    prompt = work_prompt_of(args)
    made = jobs.make(where, prompt, limit_of(args), Caller(log.info))
    texts = prompt.more
    show(reports.ranking_json(where, texts, made) if args.json else reports.ranking_lines(texts, made))
    return 0


def run_command(args: argparse.Namespace) -> int:
    if args.command == "setup":
        return set_the_app_up(args.env, args.install)
    commands = {
        "status": show_status,
        "models": show_models,
        "text": show_answer,
        "decision": show_decisions,
        "transcript": show_transcript,
        "embedding": show_embeddings,
        "ranking": show_ranking,
        **dict.fromkeys(FILES, show_files),
    }
    return commands[args.command](load_settings(args.env), args)
