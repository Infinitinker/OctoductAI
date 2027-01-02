"""Gives the tests, and every program they start, a memory of their own.

A job looks at how much of the computer's memory is free. What runs beside the tests, such as a large model in
an engine, would otherwise decide how they end.
"""

from contextlib import suppress
from types import SimpleNamespace

FREE_BYTES = 16 * 1024**3

# A program that a test starts may have none, as comfy-cli's stand-in.
with suppress(ImportError):
    import psutil

    psutil.virtual_memory = lambda: SimpleNamespace(available=FREE_BYTES)
