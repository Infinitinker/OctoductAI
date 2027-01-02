"""A stand-in for `llama-server`: a program that answers as it does, and the file of a model for it."""

import base64
import json
import struct
import sys
from pathlib import Path
from typing import Any

import psutil
from stand_in_engine import Stream

from octoductai import programs

# Reads how to behave from `behavior.json` beside it, and notes there what it is given.
SERVER = """
import base64, json, os, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

home = Path(__file__).parent
behavior = json.loads((home / "behavior.json").read_text(encoding="utf-8"))
options = sys.argv[1:]

def note(name, content):
    (home / name).write_text(json.dumps(content), encoding="utf-8")

if options == ["--version"]:
    sys.exit("version: 1.2.3 (build 4, commit abc)")
if options == ["--list-devices"]:
    card = "CUDA0: A card (12288 MiB, 11000 MiB free)" if behavior["card"] else "(none)"
    sys.exit(print("Available devices:\\n  " + card))

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def give(self, code, told, *parts):
        self.send_response(code)
        self.send_header("Content-Type", "text/event-stream" if parts else "application/json")
        self.end_headers()
        for part in parts or [json.dumps(told).encode()]:
            self.wfile.write(part)
    def do_GET(self):
        self.give(200 if behavior["loads"] else 503, {})
    def do_POST(self):
        sent = self.rfile.read(int(self.headers["Content-Length"]))
        is_json = self.headers["Content-Type"] == "application/json"
        body = json.loads(sent) if is_json else sent.decode("latin-1")
        key = self.headers["Authorization"] == "Bearer " + os.environ["LLAMA_API_KEY"]
        note("asked.json", {"path": self.path, "body": body, "key": key})
        while behavior["holds"]:
            time.sleep(0.05)
        if behavior["ends"]:
            os._exit(1)
        self.give(behavior["code"], behavior["told"], *map(base64.b64decode, behavior["parts"]))
        while behavior["stays"]:
            time.sleep(0.05)

port = options[options.index("--port") + 1]
around = {"names": sorted(os.environ), "home": str(Path.home())}
note("started.json", {"options": options, "number": os.getpid(), **around})
if behavior["fails"]:
    sys.exit(1)
HTTPServer(("127.0.0.1", int(port)), Handler).serve_forever()
"""
USUAL: dict[str, object] = {
    "card": True,
    "loads": True,
    "fails": False,
    "holds": False,
    "ends": False,
    "code": 200,
    "told": {},
    "parts": [],
    "stays": False,
}


class LlamaServer:
    """The stand-in in a folder of its own."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.models = folder / "models"
        self.models.mkdir()
        self.behave()
        script = folder / "server.py"
        script.write_text(SERVER, encoding="utf-8")
        if sys.platform == "win32":
            self.program = folder / "llama-server.cmd"
            self.program.write_text(f'@"{sys.executable}" -I "{script}" %*\n', encoding="utf-8")
        else:
            self.program = folder / "llama-server"
            self.program.write_text(
                f'#!/bin/sh\nexec "{sys.executable}" -I "{script}" "$@"\n', encoding="utf-8"
            )
            self.program.chmod(0o700)
        self.settings = {"LLAMACPP_PROGRAM": str(self.program), "LLAMACPP_MODELS": str(self.models)}

    def behave(self, **others: object) -> None:
        """Let it do as usual, but for these."""
        (self.folder / "behavior.json").write_text(json.dumps(USUAL | others), encoding="utf-8")

    def score(self, *scores: object) -> None:
        """Let it give these scores to the texts, in another order than theirs."""
        found = [{"index": index, "relevance_score": score} for index, score in enumerate(scores)]
        self.behave(told={"object": "list", "results": found[::-1]})

    def send(self, *parts: bytes, **others: object) -> None:
        """Let it give an answer that is no JSON, as a whole or in parts."""
        self.behave(parts=[base64.b64encode(part).decode() for part in parts], **others)

    def stream(self, answer: Stream) -> None:
        """Let it give a text model's answer; one that is held stays at work after the last part."""
        self.send(*answer.parts, stays=answer.held)

    def nothing_is_left(self) -> bool:
        """Whether the program that it was has ended."""
        started = self.noted("started")
        assert started
        return not programs.running and not psutil.pid_exists(started["number"])

    def noted(self, name: str) -> dict[str, Any] | None:
        """What it wrote down when it was started, or asked."""
        path = self.folder / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def word(said: str) -> bytes:
    return struct.pack("<Q", len(said.encode())) + said.encode()


def gguf(fields: dict[str, object], tensors: tuple[str, ...], *, rest: int = 64) -> bytes:
    """A GGUF file with these fields and tensors, each of 32 bytes; `rest` is what there is of the last."""
    told = b""
    for name, value in fields.items():
        told += word(name)
        if isinstance(value, str):
            told += struct.pack("<I", 8) + word(value)
        elif isinstance(value, bool):
            told += struct.pack("<I?", 7, value)
        elif isinstance(value, int):
            told += struct.pack("<II", 4, value)
        elif isinstance(value, list):
            told += struct.pack("<IIQ", 9, 8, len(value)) + b"".join(map(word, value))
    for place, name in enumerate(tensors):
        told += word(name) + struct.pack("<IQIQ", 1, 8, 0, 32 * place)
    head = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(fields)) + told
    return head + bytes(-len(head) % 32 + 32 * (len(tensors) - 1) + rest) if tensors else head


RANKS: dict[str, object] = {
    "general.architecture": "tiny",
    "tiny.context_length": 2048,
    "tiny.pooling_type": 4,
    "tiny.classifier.output_labels": ["yes", "no"],
    "tokenizer.ggml.tokens": ["a", "boat"],
}
TENSORS = ("token_embd.weight", "cls.output.weight")
WRITES: dict[str, object] = {
    "general.architecture": "tiny",
    "tiny.context_length": 2048,
    "tiny.embedding_length": 64,
    "tokenizer.chat_template": "{{ messages }}",
}
LAYERS = ("token_embd.weight", "blk.0.attn_q.weight")
MEASURES = WRITES | {"tiny.pooling_type": 1}
DECIDES = WRITES | {"tiny.decision.type": "laya"}
SEES: dict[str, object] = {"general.architecture": "clip", "clip.has_vision_encoder": True}
HEARS: dict[str, object] = {"general.architecture": "clip", "clip.has_audio_encoder": True}
SPEAKS: dict[str, object] = {
    "general.architecture": "clip",
    "clip.has_gen_audio_encoder": True,
    "clip.gen.audio.projector_type": "reverb_gen",
    "clip.gen.audio.default_voice": "ben",
}
VOICES = ("a.gen.code.weight", "voice.anna", "voice.ben", "voice.ben.ref_tokens")
