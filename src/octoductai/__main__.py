"""The `octoductai` command, also as `python -m octoductai`: runs what was typed, and words how it ended.

Results go to standard output and everything else to standard error.
"""

import io
import sys

from octoductai.cli.arguments import PROGRAM, help_hint, parser
from octoductai.cli.commands import run_command
from octoductai.cli.printing import finish
from octoductai.cli.reports import problem
from octoductai.cli.signals import EndedBySignal, signals_end_the_app
from octoductai.contract.errors import JobError, WrongInputError
from octoductai.logs import log, set_up
from octoductai.settings import SettingsError
from octoductai.texts import text

# What a shell gives a program that Ctrl+C ended.
INTERRUPT_CODE = 130


def use_utf8() -> None:
    """UTF-8 even through a pipe, where Windows would use the ANSI code page and fail on some characters."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    """Run the command, and give its exit code, whether or not somebody still reads what it prints."""
    use_utf8()
    set_up()
    try:
        return run(argv)
    finally:
        try:
            finish()
        except JobError as error:
            log.error(problem(error))
            raise SystemExit(1) from None


def run(argv: list[str] | None) -> int:
    given = sys.argv[1:] if argv is None else argv
    if not given:
        # Nobody asked for the help and nothing was done, so it is an error and no result.
        parser().print_help(sys.stderr)
        return 2
    args = parser().parse_args(given)
    try:
        with signals_end_the_app():
            return run_command(args)
    except KeyboardInterrupt:
        log.error(text("command.interrupted"))
        return INTERRUPT_CODE
    except EndedBySignal as ended:
        log.error(text("command.signaled", signal=ended.name))
        raise
    except WrongInputError as error:
        hint = help_hint(f"{PROGRAM} {args.command}")
        log.error(text("command.with_hint", problem=problem(error), hint=hint))
        return 2
    except (JobError, SettingsError) as error:
        log.error(problem(error))
        return 1 if isinstance(error, JobError) else 2


if __name__ == "__main__":
    raise SystemExit(main())
