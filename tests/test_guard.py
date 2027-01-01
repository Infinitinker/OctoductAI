"""guard: no test reaches a real engine, not even through a program that it starts."""

import socket
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from octoductai.settings import EXAMPLE, values

CODE = "import socket, sys; socket.create_connection((sys.argv[1], 8188))"


def test_an_address_of_no_stand_in_is_refused_and_written_down(only_stand_ins: Path) -> None:
    usual = urlsplit(values(EXAMPLE.read_text(encoding="utf-8"))["COMFYUI_BASE_URLS"])
    with pytest.raises(ConnectionRefusedError):
        socket.create_connection((usual.hostname, usual.port))
    done = subprocess.run([sys.executable, "-c", CODE, "127.0.0.1"], capture_output=True, check=False)
    assert done.returncode == 1
    # It would fail this test, as it does any other.
    assert only_stand_ins.read_text(encoding="utf-8") == "127.0.0.1:8188\n" * 2
    only_stand_ins.unlink()
