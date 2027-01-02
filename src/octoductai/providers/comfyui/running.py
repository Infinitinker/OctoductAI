"""A job in ComfyUI: ordered, looked at, its files fetched, or stopped.

The app gives the job its number before it sends it, so that it can stop this job, and no other, at any
moment. The prompt goes to ComfyUI alone, and out of its list of past jobs once the files are there.
"""

import time
from contextlib import suppress
from hashlib import sha256
from threading import Event, Lock
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from octoductai.asking.http import ask, download, order, send
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.folders import app_name
from octoductai.providers.comfyui.clean import without_words
from octoductai.providers.comfyui.fields import LOADS
from octoductai.providers.comfyui.graph import Branch, Graph
from octoductai.texts import text

STEP_SECONDS = 0.3
ANSWER_SECONDS = 20
# ComfyUI stops between two steps, and one of a video can take a minute.
STOP_SECONDS = 120
# The folder that ComfyUI clears when it starts and when it ends.
TEMPORARY = "temp"


def upload(endpoint: Endpoint, name: str, content: bytes, fields: dict[str, str]) -> Any:  # noqa: ANN401 - as in `ask`
    """Put a file into one of ComfyUI's folders; gives what it was named there.

    The form is written by `httpx2`, which takes what a name has in it that would break a form: ComfyUI
    chooses those of its own files.
    """
    from httpx2 import Request  # noqa: PLC0415 - takes half a second to load, which only this needs

    form = Request("POST", endpoint.address, data=fields, files={"image": (name, content)})
    return send(endpoint, "/upload/image", form.read(), form.headers["Content-Type"])


class Running:
    """One job in ComfyUI, under a number of its own."""

    def __init__(self, graph: Graph, branch: Branch, files: dict[str, bytes], seed: int | None) -> None:
        self.graph = graph
        self.branch = branch
        self.files = files
        """Each file to work from, by the node that loads it."""
        self.seed = seed
        self.number = str(uuid4())
        self.turn = Lock()
        self.sent = self.canceled = False
        self.answered = Event()

    def start(self, endpoint: Endpoint) -> None:
        names = dict(LOADS.values())
        for node, content in self.files.items():
            # Among the files that ComfyUI clears when it starts and ends, under a name that tells nothing, in
            # a folder of this instance of the app.
            name = f"octoductai-{sha256(content).hexdigest()[:32]}"
            kept = upload(endpoint, name, content, {"type": TEMPORARY, "subfolder": app_name()})
            loads = self.graph[node]
            loads["inputs"][names[loads["class_type"]]] = f"{kept['subfolder']}/{kept['name']} [{TEMPORARY}]"
        with self.turn:
            if self.canceled:
                return
            self.sent = True
        try:
            told = ask(endpoint, "/prompt", {"prompt": self.graph, "prompt_id": self.number})
            # A ComfyUI from before July 2025 gives the job a number of its own.
            self.number = str(told["prompt_id"])
        finally:
            self.answered.set()

    def place(self, endpoint: Endpoint) -> str | None:
        """The part of the queue that the job is in, None when it is in none."""
        queue = ask(endpoint, "/queue")
        parts = ("queue_running", "queue_pending")
        return next((part for part in parts if any(job[1] == self.number for job in queue[part])), None)

    def past(self, endpoint: Endpoint) -> dict[str, Any] | None:
        """What ComfyUI tells of the job once it is over."""
        found: dict[str, Any] | None = ask(endpoint, f"/history/{self.number}").get(self.number)
        return found

    def made(self, endpoint: Endpoint) -> Made | None:
        past = self.past(endpoint)
        if not past:
            if self.place(endpoint):
                return None
            # It may have ended between the two looks.
            past = self.past(endpoint)
        if not past:
            raise EngineError(text("comfyui.gone"))
        if past["status"]["status_str"] != "success":
            # Its cancel, which follows, cleans what it left.
            raise EngineError(text("comfyui.not_made"))
        files = self.take_all(endpoint, past)
        self.forget(endpoint)
        if not files:
            raise EngineError(text("comfyui.not_made"))
        outputs = past.get("outputs", {})
        texts = [said for end in self.branch.texts for said in outputs.get(end, {}).get("text", ())]
        return Made(files, texts, self.seed)

    def take_all(self, endpoint: Endpoint, past: dict[str, Any]) -> list[bytes]:
        outputs, name = past.get("outputs", {}), self.branch.result.told
        files = [file for end in self.branch.files for file in outputs.get(end, {}).get(name, ())]
        taken, failed = [], None
        for file in files:
            # One that cannot be cleaned does not leave the others with their words.
            try:
                taken.append(self.take(endpoint, file))
            except EngineError as error:
                failed = error
        if failed:
            raise failed
        return taken

    def take(self, endpoint: Endpoint, file: dict[str, str]) -> bytes:
        """The file, without its words, which ComfyUI's own copy does not keep either."""
        place = {key: file[key] for key in ("filename", "subfolder", "type")}
        content = without_words(download(endpoint, f"/view?{urlencode(place)}"))
        if self.branch.result.with_words and file["type"] == TEMPORARY:
            fields = {"type": TEMPORARY, "subfolder": file["subfolder"], "overwrite": "true"}
            upload(endpoint, file["filename"], content, fields)
        return content

    def forget(self, endpoint: Endpoint) -> None:
        """Take this job, with its prompt, out of the list of past ones."""
        order(endpoint, "/history", {"delete": [self.number]})

    def cancel(self, endpoint: Endpoint) -> None:
        with self.turn:
            self.canceled = True
            if not self.sent:
                return
        # One that is on its way would begin after a cancel that came too early.
        self.answered.wait(ANSWER_SECONDS)
        end = time.monotonic() + STOP_SECONDS
        while (part := self.place(endpoint)) and time.monotonic() < end:
            if part == "queue_pending":
                order(endpoint, "/queue", {"delete": [self.number]})
            else:
                order(endpoint, "/interrupt", {"prompt_id": self.number})
            time.sleep(STEP_SECONDS)
        if part or not self.answered.is_set():
            raise EngineError(text("engine.timed_out", seconds=STOP_SECONDS))
        # One that was over by then has left its files, with the prompt in them. What goes wrong here is no
        # sign that the job goes on.
        with suppress(EngineError):
            if past := self.past(endpoint):
                self.take_all(endpoint, past)
        with suppress(EngineError):
            self.forget(endpoint)
