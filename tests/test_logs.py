"""logs: one handler for standard error with the app's prefix, however often it is set up."""

import logging
import sys
from collections.abc import Iterator

import pytest

from switcherooai.logs import log, set_up


@pytest.fixture(autouse=True)
def bare_logger() -> Iterator[None]:
    """Start without handlers, and give the logger back as it was."""
    handlers, level = log.handlers[:], log.level
    log.handlers.clear()
    yield
    log.handlers[:] = handlers
    log.setLevel(level)


def test_set_up_adds_one_handler_with_the_prefix() -> None:
    set_up()
    set_up()
    [handler] = log.handlers
    assert isinstance(handler, logging.StreamHandler)
    assert handler.stream is sys.stderr
    record = logging.LogRecord("switcherooai", logging.INFO, __file__, 1, "hello", None, None)
    assert handler.format(record) == "switcherooai: hello"
