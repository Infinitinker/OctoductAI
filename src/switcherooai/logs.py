"""The app's logger: short lines on standard error, which never hold a key, a prompt or an answer."""

import logging
import sys

log = logging.getLogger("switcherooai")


def set_up() -> None:
    if log.handlers:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("switcherooai: %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
