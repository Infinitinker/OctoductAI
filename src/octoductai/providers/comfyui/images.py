"""An image made by ComfyUI: the template filled in, ordered, waited for and fetched, or stopped.

The app gives the job its number before it sends it, so that it can stop this job, and no other, at any
moment. The prompt goes to ComfyUI alone, and out of its list of past jobs once the image is there.
"""

import json
import secrets
import time
from hashlib import sha256
from pathlib import Path
from threading import Event, Lock
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

from octoductai.asking.http import ask, download, order, send
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import ImagePrompt, Work
from octoductai.providers.comfyui.comfy_cli import convert
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.gallery import Gallery, is_paid
from octoductai.providers.comfyui.graph import Graph, before, cut_down, links
from octoductai.texts import text

# The prompt's field in the templates where the rule in `fields` cannot tell it.
PROMPTS = Path(__file__).with_name("prompts.json")
# Every node that takes a seed takes one of this size.
MOST_SEED = 2**31
STEP_SECONDS = 0.3
CANCEL_SECONDS = 20
# The folder that ComfyUI clears when it starts and when it ends.
TEMPORARY = "temp"
PNG = b"\x89PNG\r\n\x1a\n"
# The parts of a PNG that hold words: ComfyUI writes the whole job into them, with the prompt.
WORDS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf"}


def limits(infos: dict[str, Any], graph: Graph, number: str, name: str) -> dict[str, Any]:
    """What ComfyUI says of the values that this input takes."""
    for given in infos[graph[number]["class_type"]]["input"].values():
        if isinstance(given, dict) and len(spec := given.get(name, ())) > 1:
            return dict(spec[1])
    return {}


def put_size(infos: dict[str, Any], graph: Graph, nodes: tuple[str, ...], size: tuple[int, int]) -> None:
    if not nodes:
        raise EngineError(text("image.no_size"))
    for number in nodes:
        for name, value in zip(("width", "height"), size, strict=True):
            can = limits(infos, graph, number, name)
            least, most, step = can.get("min", 1), can.get("max", value), can.get("step", 1)
            if not least <= value <= most or value % step:
                raise EngineError(text("image.bad_size", least=least, most=most, step=step))
            graph[number]["inputs"][name] = value


def put_seed(infos: dict[str, Any], graph: Graph, fields: Fields, seed: int | None) -> int | None:
    """Set every seed to the one given, or to one by chance; None when the template has none."""
    if not fields.seeds:
        if seed is not None:
            raise EngineError(text("image.no_seed"))
        return None
    chosen = secrets.randbelow(MOST_SEED) if seed is None else seed
    for number, name in fields.seeds:
        most = limits(infos, graph, number, name).get("max", chosen)
        if chosen > most:
            raise EngineError(text("image.bad_seed", most=most))
        graph[number]["inputs"][name] = chosen
    return chosen


def leave_out(infos: dict[str, Any], graph: Graph, number: str) -> None:
    """Take a second picture out, where the template can do without it."""
    for node in graph.values():
        for name, source, _ in [*links(node)]:
            if source != number:
                continue
            needed = infos[node["class_type"]]["input"].get("required", {})
            if name in needed:
                raise EngineError(text("image.more_pictures"))
            del node["inputs"][name]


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


class Painting:
    """One job in ComfyUI, under a number of its own."""

    def __init__(self, graph: Graph, ends: list[str], picture: tuple[str, bytes] | None) -> None:
        self.graph = graph
        self.ends = ends
        self.picture = picture
        """The node that loads the picture, and the picture."""
        self.number = str(uuid4())
        self.turn = Lock()
        self.sent = self.canceled = False
        self.answered = Event()

    def start(self, endpoint: Endpoint) -> None:
        if self.picture:
            node, content = self.picture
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

    def made(self, endpoint: Endpoint) -> list[bytes] | None:
        past = self.past(endpoint)
        if not past:
            if self.place(endpoint):
                return None
            # It may have ended between the two looks.
            past = self.past(endpoint)
        if not past:
            raise EngineError(text("image.gone"))
        if past["status"]["status_str"] != "success":
            self.forget(endpoint)
            raise EngineError(text("image.not_made"))
        images = self.take_all(endpoint, past)
        self.forget(endpoint)
        if not images:
            raise EngineError(text("image.not_made"))
        return images

    def take_all(self, endpoint: Endpoint, past: dict[str, Any]) -> list[bytes]:
        outputs = past.get("outputs", {})
        files = [file for end in self.ends for file in outputs.get(end, {}).get("images", ())]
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


def image(endpoint: Endpoint, model: str, prompt: ImagePrompt) -> Work:
    """The template of this name, filled in and ready to order. Nothing has reached a card yet."""
    gallery = Gallery(endpoint)
    infos = gallery.infos
    graph, ends = cut_down(convert(endpoint, model, gallery.template(model)))
    if any(node["class_type"] not in infos for node in graph.values()):
        raise EngineError(text("image.not_converted", model=model))
    fields = find_fields(graph, json.loads(PROMPTS.read_text(encoding="utf-8")).get(model, ()))
    if not fields.prompt or not ends:
        raise EngineError(text("image.no_prompt", model=model))
    for number, name in fields.prompt:
        graph[number]["inputs"][name] = prompt.text
    if prompt.size:
        put_size(infos, graph, fields.size, prompt.size)
    for number in fields.pictures[1:]:
        leave_out(infos, graph, number)
    seed = put_seed(infos, graph, fields, prompt.seed)
    graph = before(graph, ends)
    # The last look is at just what will run, whatever comfy-cli said.
    if any(is_paid(infos[node["class_type"]]) for node in graph.values()):
        raise EngineError(text("image.paid", model=model))
    picture = (fields.pictures[0], prompt.picture) if fields.pictures and prompt.picture else None
    job = Painting(graph, ends, picture)
    return Work(seed, job.start, job.made, job.cancel)
