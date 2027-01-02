"""A stand-in for an engine: an HTTP server on this computer that gives the answers a test sets.

It also serves as a proxy, which is how a test reaches an address that is not on this computer. An answer
that is a function gets the body of the request, so that one can load a model or free the memory.
"""

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from email import message_from_bytes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from typing import Any
from urllib.parse import urlsplit

import address_guard

# A port that no engine has, and no program without the rights of the system.
NOTHING_RUNS = 1
LOCAL_KEY = "made-up-local-key"
CLOUD_KEY = "made-up-cloud-key"

OLLAMA: dict[str, object] = {
    "/api/version": {"version": "0.40.1"},
    "/api/ps": {"models": [{"name": "small:latest"}]},
    "/api/tags": {
        "models": [
            {"name": "small:latest", "capabilities": ["completion", "vision", "tools"]},
            {"name": "judge:latest", "capabilities": ["decision"]},
            {"name": "vectors:latest", "capabilities": ["embedding", "vision"]},
            {"name": "large:cloud", "capabilities": ["completion"], "remote_host": "https://ollama.com:443"},
        ]
    },
}
UNSLOTH: dict[str, object] = {
    "/api/health": {"version": "2026.12.1"},
    "/api/inference/loaded-models": {"data": [{"id": "maker/whole-GGUF"}]},
    "/api/settings/systemone": {
        "enabled": True,
        "loaded_model": "judge-1b",
        "loading_model": None,
        "models": [{"name": "judge-1b"}, {"name": "judge-9b"}, {"name": "judge-in-part"}],
    },
    "/api/inference/images/status": {"loaded": True, "repo_id": "maker/painter"},
    "/api/inference/video/status": {"loaded": False, "repo_id": None},
    "/api/inference/status": {"has_audio_input": False, "has_video_input": False},
    "/v1/models": {
        "data": [
            {"id": "maker/whole-GGUF", "loaded": True, "capabilities": {"vision": True}},
            {"id": "maker/plain-GGUF", "loaded": False, "capabilities": {"vision": False}, "quant": "Q4"},
            {"id": "maker/in-part-GGUF", "loaded": False, "capabilities": {"vision": True}},
            {"id": "maker/sounds", "loaded": True, "audio_workflows": ["speak"]},
            {"id": "maker/sounds/reader-GGUF", "loaded": False, "audio_workflows": ["speak", "clone"]},
            {"id": "maker/sounds/copier-GGUF", "loaded": False, "audio_workflows": ["clone"]},
            {"id": "maker/sounds/writer-GGUF", "loaded": False, "audio_workflows": ["transcribe"]},
            {"id": "maker/sounds/absent-GGUF", "loaded": False, "audio_workflows": ["transcribe"]},
            {"id": "maker/sounds/noise-GGUF", "loaded": False, "task": "text-to-audio"},
            {"id": "connected/cloud-model", "capabilities": {"vision": True}},
        ]
    },
    "/api/inference/audio/stt/status": {
        "default_model": "small",
        "audiocpp": {
            "loaded_model": None,
            "loading": False,
            "downloaded_models": ["maker/sounds/writer-GGUF"],
        },
    },
    "/api/settings/embedding-model": {"embedding_model": "maker/vectors", "loaded": False},
    "/api/settings/embedding-model/resolve": {"backend": "own", "cached": True},
    "/api/models/local": {
        "models": [
            {"id": "maker/whole-GGUF", "partial": False},
            {"id": "maker/in-part-GGUF", "partial": True},
        ]
    },
    "/api/inference/active-generations": {"count": 0},
    "/api/inference/load-progress": {"phase": "ready"},
    "/api/train/status": {"is_training_running": False},
    "/api/inference/images/generate-progress": {"active": False},
    "/api/inference/video/generate-progress": {"active": False},
    "/api/inference/images/load-progress": {"phase": "ready"},
    "/api/inference/video/load-progress": {"phase": None},
    "/api/models/cached-model-path": {"path": "/models/plain-Q4.gguf"},
    "/v1/estimate-memory": {"available": True, "total_bytes": 10, "gpu_bytes": 10, "gpu_floor_bytes": 5},
    "/api/system": {"gpu": {"devices": [{"vram_free_bytes": 10}]}},
}
COMFYUI: dict[str, object] = {
    "/system_stats": {"system": {"comfyui_version": "0.47.0"}, "devices": []},
    "/queue": {"queue_running": [["job"]], "queue_pending": [["job"], ["job"]]},
}
OPENROUTER: dict[str, object] = {
    "/api/v1/key": {"data": {"label": "made-up", "usage": 0}},
    "/api/v1/models": {
        "data": [
            {
                "id": "maker/reader:free",
                "architecture": {
                    "input_modalities": ["text", "image", "audio", "video", "file"],
                    "output_modalities": ["text"],
                },
                "pricing": {"prompt": "0", "completion": "0"},
            },
            {
                "id": "maker/writer",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
                "pricing": {"prompt": "0.000001", "completion": "0.00001"},
            },
            {
                "id": "maker/painter",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["image"]},
            },
        ]
    },
    "/api/v1/embeddings/models": {
        "data": [{"id": "maker/vectors", "pricing": {"prompt": "0.00001", "completion": "0"}}]
    },
    "/api/v1/rerank/models": {"data": []},
    "/api/v1/images/models": {"data": []},
    "/api/v1/videos/models": {"data": []},
}


@dataclass(frozen=True)
class Stream:
    """An answer sent in parts; `held` keeps the engine at work after the last one."""

    parts: tuple[bytes, ...]
    held: bool = False
    """Without parts, it does not even begin."""
    broken: bool = False
    """Whether the connection ends before any answer."""


def answer_of(
    model: str,
    *pieces: str,
    end: str | None = "stop",
    cost: float | None = None,
    held: bool = False,
    raw: bytes = b"",
) -> Stream:
    """A text model's answer, as the engines stream it; `raw` comes after the pieces, before the end."""

    def event(choices: list[dict[str, object]], **others: object) -> bytes:
        return (
            b"data: "
            + json.dumps({"id": "1", "model": model, "choices": choices, **others}).encode()
            + b"\n\n"
        )

    parts = [event([{"index": 0, "delta": {"content": piece}, "finish_reason": None}]) for piece in pieces]
    if raw:
        parts.append(raw)
    if end:
        parts.append(event([{"index": 0, "delta": {}, "finish_reason": end}]))
        usage: dict[str, object] = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
        parts.append(event([], usage=usage | ({} if cost is None else {"cost": cost})))
        parts.append(b"data: [DONE]\n\n")
    return Stream(tuple(parts), held)


@dataclass
class Engine:
    """The stand-in's address, its answers by path, and what it was asked."""

    address: str
    answers: dict[str, object]
    code: int = 200
    raw: bytes | None = None
    """A whole answer in place of the ones by path, from its status line on."""
    headers: dict[str, str] = field(default_factory=dict)
    silent: bool = False
    dripping: bool = False
    """Whether it sends a little all the time and never ends."""
    asked: list[tuple[str, str | None]] = field(default_factory=list)
    """Each request's address as the engine got it, and its Authorization header."""
    sent: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    """The path and the body of each request that has one."""
    got: dict[str, str] = field(default_factory=dict)
    """The headers of the last request."""
    stopped: Event = field(default_factory=Event)
    left: Event = field(default_factory=Event)
    """Set when the one who asked hangs up before the end of an answer that comes in parts."""


def form_of(kind: str, content: bytes) -> dict[str, Any]:
    """The fields of a form, and the name of its file as `filename`."""
    form: dict[str, Any] = {}
    message = message_from_bytes(b"Content-Type: " + kind.encode() + b"\r\n\r\n" + content)
    for part in message.walk():
        if part.is_multipart():
            continue
        value = part.get_payload(decode=True)
        assert isinstance(value, bytes)
        name = str(part.get_param("name", header="Content-Disposition"))
        form |= {name: value, "filename": file} if (file := part.get_filename()) else {name: value.decode()}
    return form


class Handler(BaseHTTPRequestHandler):
    """Answers for the engine of its server."""

    engine: Engine

    def do_GET(self) -> None:
        self.reply(None)

    def do_POST(self) -> None:
        content = self.rfile.read(int(self.headers["Content-Length"]))
        kind = self.headers["Content-Type"]
        self.reply(form_of(kind, content) if kind.startswith("multipart/") else json.loads(content))

    def reply(self, body: dict[str, Any] | None) -> None:
        engine = self.engine
        path = urlsplit(self.path).path
        engine.asked.append((self.path, self.headers.get("Authorization")))
        engine.got = dict(self.headers.items())
        if body is not None:
            engine.sent.append((path, body))
        if engine.silent:
            engine.stopped.wait()
        elif engine.dripping:
            self.send_response(200)
            self.end_headers()
            with suppress(OSError):
                while not engine.stopped.wait(0.1):
                    self.wfile.write(b" ")
        elif engine.raw is not None:
            self.wfile.write(engine.raw)
        else:
            content = engine.answers.get(path, 404)
            self.give(content(body) if callable(content) else content)

    def give(self, content: object) -> None:
        """Send the answer; a number is the code of an error."""
        if isinstance(content, Stream) and content.broken:
            return
        if isinstance(content, Stream) and content.held and not content.parts:
            self.hold()
            return
        self.send_response(content if isinstance(content, int) else self.engine.code)
        kind = "text/event-stream" if isinstance(content, Stream) else "application/json"
        for name, value in ({"Content-Type": kind} | self.engine.headers).items():
            self.send_header(name, value)
        self.end_headers()
        if not isinstance(content, Stream):
            self.wfile.write(content if isinstance(content, bytes) else json.dumps(content).encode())
            return
        try:
            for part in content.parts:
                self.wfile.write(part)
            if content.held:
                self.hold()
        except OSError:
            # The one who asked has hung up, as after Ctrl+C.
            self.engine.left.set()

    def hold(self) -> None:
        """Stay at work until the one who asked hangs up, as a real engine does, or the test ends."""
        self.connection.settimeout(0.05)
        while not self.engine.stopped.is_set():
            try:
                gone = not self.connection.recv(1)
            except TimeoutError:
                continue
            except OSError:
                gone = True
            if gone:
                self.engine.left.set()
                return

    def log_message(self, *_: object) -> None:
        """Keep the test's output to itself."""


def allow(port: int) -> None:
    """Let the test, and what it starts, ask this port of this computer (`guard/address_guard`)."""
    Path(os.environ[address_guard.FOLDER], str(port)).touch()


@contextmanager
def running_engine(answers: dict[str, object]) -> Iterator[Engine]:
    """An engine that runs while the block does."""

    class OwnHandler(Handler):
        """The engine of this server alone."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), OwnHandler)
    allow(server.server_port)
    engine = OwnHandler.engine = Engine(f"http://127.0.0.1:{server.server_port}", answers)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield engine
    finally:
        engine.stopped.set()
        server.shutdown()
        server.server_close()
        thread.join()
