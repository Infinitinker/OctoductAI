"""Keeps a test, and every program it starts, from any address that is not a stand-in's.

The tests load it, and in the programs they start `sitecustomize` does, beside it. Another address counts
as one where nothing runs, and is written down, which fails the test.
"""

import os
import socket
from typing import Any

FOLDER = "OCTODUCTAI_TEST_ADDRESSES"
"""The variable with the folder that has an empty file for each port of a stand-in."""
REFUSED = "refused.txt"
HERE = {"127.0.0.1", "::1", "localhost"}

connect = socket.socket.connect


def connect_to_a_stand_in(one: socket.socket, address: Any) -> None:  # noqa: ANN401 - as the system takes it
    folder = os.environ.get(FOLDER)
    if folder and one.family in {socket.AF_INET, socket.AF_INET6}:
        host, port, *_ = address
        if host not in HERE or not os.path.exists(os.path.join(folder, str(port))):  # noqa: PTH110, PTH118 - every start of Python loads this
            with open(os.path.join(folder, REFUSED), "a", encoding="utf-8") as file:  # noqa: PTH118, PTH123 - as in the line above
                file.write(f"{host}:{port}\n")
            raise ConnectionRefusedError
    connect(one, address)


# The types allow no other method here, and the guard has to stand in the way of every connection.
socket.socket.connect = connect_to_a_stand_in  # type: ignore[assignment, method-assign]
