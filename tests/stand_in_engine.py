"""A stand-in for an engine: an HTTP server on this computer that gives the answers a test sets.

It also serves as a proxy, which is how a test reaches an address that is not on this computer.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from urllib.parse import urlsplit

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
    "/api/settings/systemone": {"loaded_model": "judge-1b", "models": [{"name": "judge-9b"}]},
    "/api/inference/images/status": {"loaded": True, "repo_id": "maker/painter"},
    "/api/inference/video/status": {"loaded": False, "repo_id": None},
    "/v1/models": {
        "data": [
            {"id": "maker/whole-GGUF", "loaded": True, "capabilities": {"vision": True}},
            {"id": "maker/plain-GGUF", "loaded": False, "capabilities": {"vision": False}},
            {"id": "maker/in-part-GGUF", "loaded": False, "capabilities": {"vision": True}},
            {"id": "maker/voice-GGUF", "loaded": False, "task": "text-to-speech"},
            {"id": "connected/cloud-model", "capabilities": {"vision": True}},
        ]
    },
    "/api/models/local": {
        "models": [
            {"id": "maker/whole-GGUF", "partial": False},
            {"id": "maker/in-part-GGUF", "partial": True},
        ]
    },
}
COMFYUI: dict[str, object] = {
    "/system_stats": {"system": {"comfyui_version": "0.47.0"}},
    "/queue": {"queue_running": [["job"]], "queue_pending": [["job"], ["job"]]},
}
OPENROUTER: dict[str, object] = {
    "/api/v1/key": {"data": {"label": "made-up", "usage": 0}},
    "/api/v1/models": {
        "data": [
            {
                "id": "maker/reader:free",
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            },
            {
                "id": "maker/writer",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
            },
            {
                "id": "maker/painter",
                "architecture": {"input_modalities": ["text"], "output_modalities": ["image"]},
            },
        ]
    },
}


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
    stopped: Event = field(default_factory=Event)


@contextmanager
def running_engine(answers: dict[str, object]) -> Iterator[Engine]:
    """An engine that runs while the block does."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            engine.asked.append((self.path, self.headers.get("Authorization")))
            if engine.silent:
                engine.stopped.wait()
                return
            if engine.dripping:
                self.send_response(200)
                self.end_headers()
                with suppress(OSError):
                    while not engine.stopped.wait(0.1):
                        self.wfile.write(b" ")
                return
            if engine.raw is not None:
                self.wfile.write(engine.raw)
                return
            path = urlsplit(self.path).path
            self.send_response(engine.code if path in engine.answers else 404)
            for name, value in engine.headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(json.dumps(engine.answers.get(path)).encode())

        def log_message(self, *_: object) -> None:
            """Keep the test's output to itself."""

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    engine = Engine(f"http://127.0.0.1:{server.server_port}", answers)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
    thread.start()
    try:
        yield engine
    finally:
        engine.stopped.set()
        server.shutdown()
        server.server_close()
        thread.join()
