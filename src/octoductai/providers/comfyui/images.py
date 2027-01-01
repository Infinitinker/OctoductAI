"""An image from ComfyUI: its template filled in with the prompt, the size, the seed and the picture."""

import json
import secrets
from pathlib import Path
from threading import Event
from typing import Any

from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part
from octoductai.contract.prompts import ImagePrompt
from octoductai.contract.provider import Work
from octoductai.providers.comfyui.comfy_cli import convert
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.gallery import Gallery, is_paid
from octoductai.providers.comfyui.graph import Graph, before, cut_down, links
from octoductai.providers.comfyui.painting import Painting
from octoductai.texts import text

# The prompt's field in the templates where the rule in `fields` cannot tell it.
PROMPTS = Path(__file__).with_name("prompts.json")
# Every node that takes a seed takes one of this size.
MOST_SEED = 2**31


def limits(infos: dict[str, Any], graph: Graph, number: str, name: str) -> dict[str, Any]:
    """What ComfyUI says of the values that this input takes."""
    for given in infos[graph[number]["class_type"]]["input"].values():
        if isinstance(given, dict) and len(spec := given.get(name, ())) > 1:
            return dict(spec[1])
    return {}


def put_size(infos: dict[str, Any], graph: Graph, nodes: tuple[str, ...], size: tuple[int, int]) -> None:
    if not nodes:
        raise EngineError(text("image.no_size"), Part.SIZE)
    for number in nodes:
        for name, value in zip(("width", "height"), size, strict=True):
            can = limits(infos, graph, number, name)
            least, most, step = can.get("min", 1), can.get("max", value), can.get("step", 1)
            if not least <= value <= most or value % step:
                raise EngineError(text("image.bad_size", least=least, most=most, step=step), Part.SIZE)
            graph[number]["inputs"][name] = value


def put_seed(infos: dict[str, Any], graph: Graph, fields: Fields, seed: int | None) -> int | None:
    """Set every seed to the one given, or to one by chance; None when the template has none."""
    if not fields.seeds:
        if seed is not None:
            raise EngineError(text("image.no_seed"), Part.SEED)
        return None
    chosen = secrets.randbelow(MOST_SEED) if seed is None else seed
    for number, name in fields.seeds:
        most = limits(infos, graph, number, name).get("max", chosen)
        if not 0 <= chosen <= most:
            raise EngineError(text("image.bad_seed", most=most), Part.SEED)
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


def image(endpoint: Endpoint, model: str, prompt: ImagePrompt, stop: Event) -> Work:
    """The template of this name, filled in and ready to order. Nothing has reached a card yet."""
    gallery = Gallery(endpoint)
    infos = gallery.infos
    graph, ends = cut_down(convert(endpoint, model, gallery.template(model), stop))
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
