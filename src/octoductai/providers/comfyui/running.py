"""A job in ComfyUI: ordered, looked at, its files fetched, or stopped.

The app gives the job its number before it sends it, so that it can stop this job, and no other, at any
moment. The prompt goes to ComfyUI alone, and out of its list of past jobs once the files are there.
"""

import time
from hashlib import sha256
from threading import Event, Lock
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from octoductai.asking.http import ask, download, order, send
from octoductai.contract.answers import Made
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.providers.comfyui.graph import Branch, Graph
from octoductai.texts import text

STEP_SECONDS = 0.3
CANCEL_SECONDS = 20
# The folder that ComfyUI clears when it starts and when it ends.
TEMPORARY = "temp"
PNG = b"\x89PNG\r\n\x1a\n"
# The parts of a PNG that hold words: ComfyUI writes the whole job into them, with the prompt.
WORDS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}


def without_words(image: bytes) -> bytes:
    """The PNG without the parts that hold words; anything else as it is."""
    if not image.startswith(PNG):
        return image
    kept, at = [PNG], len(PNG)
    while at < len(image):
        end = at + 12 + int.from_bytes(image[at : at + 4])
        if image[at + 4 : at + 8] not in WORDS:
            kept.append(image[at:end])
        at = end
    return b"".join(kept)


def upload(endpoint: Endpoint, name: str, image: bytes, fields: dict[str, str]) -> Any:  # noqa: ANN401 - as in `ask`
    """Put a picture into one of ComfyUI's folders; gives what it was named there.

    The form is written by the package that `openai` brings: it takes what a name has in it that would break
    a form, which ComfyUI chooses for its own images.
    """
    from httpx2 import Request  # noqa: PLC0415 - takes half a second to load, which only this needs

    form = Request("POST", endpoint.address, data=fields, files={"image": (name, image)})
    return send(endpoint, "/upload/image", form.read(), form.headers["Content-Type"])


class Running:
    """One job in ComfyUI, under a number of its own."""

    def __init__(self, graph: Graph, branch: Branch, pictures: dict[str, bytes], seed: int | None) -> None:
        self.graph = graph
        self.branch = branch
        self.pictures = pictures
        """Each picture, by the node that loads it."""
        self.seed = seed
        self.number = str(uuid4())
        self.turn = Lock()
        self.sent = self.canceled = False
        self.answered = Event()

    def start(self, endpoint: Endpoint) -> None:
        for node, content in self.pictures.items():
            # Among the files that ComfyUI clears when it starts and ends, under a name that tells nothing.
            name = f"octoductai-{sha256(content).hexdigest()[:32]}"
            kept = upload(endpoint, name, content, {"type": TEMPORARY})
            self.graph[node]["inputs"]["image"] = f"{kept['name']} [{TEMPORARY}]"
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
            self.forget(endpoint)
            raise EngineError(text("comfyui.not_made"))
        files = self.take_all(endpoint, past)
        self.forget(endpoint)
        if not files:
            raise EngineError(text("comfyui.not_made"))
        outputs = past.get("outputs", {})
        texts = [said for end in self.branch.texts for said in outputs.get(end, {}).get("text", ())]
        return Made(files, texts, self.seed)

    def take_all(self, endpoint: Endpoint, past: dict[str, Any]) -> list[bytes]:
        outputs = past.get("outputs", {})
        files = [file for end in self.branch.files for file in outputs.get(end, {}).get("images", ())]
        return [self.take(endpoint, file) for file in files]

    @staticmethod
    def take(endpoint: Endpoint, file: dict[str, str]) -> bytes:
        """The image, without its words, which ComfyUI's own file does not keep either."""
        place = {key: file[key] for key in ("filename", "subfolder", "type")}
        image = without_words(download(endpoint, f"/view?{urlencode(place)}"))
        if file["type"] == TEMPORARY:
            fields = {"type": TEMPORARY, "subfolder": file["subfolder"], "overwrite": "true"}
            upload(endpoint, file["filename"], image, fields)
        return image

    def forget(self, endpoint: Endpoint) -> None:
        """Take this job, with its prompt, out of the list of past ones."""
        order(endpoint, "/history", {"delete": [self.number]})

    def cancel(self, endpoint: Endpoint) -> None:
        with self.turn:
            self.canceled = True
            if not self.sent:
                return
        # One that is on its way would begin after a cancel that came too early.
        self.answered.wait(CANCEL_SECONDS)
        end = time.monotonic() + CANCEL_SECONDS
        while (part := self.place(endpoint)) and time.monotonic() < end:
            if part == "queue_pending":
                order(endpoint, "/queue", {"delete": [self.number]})
            else:
                order(endpoint, "/interrupt", {"prompt_id": self.number})
            time.sleep(STEP_SECONDS)
        # One that was over by then has left its image, with the prompt in it.
        if past := self.past(endpoint):
            self.take_all(endpoint, past)
        self.forget(endpoint)
