"""An image from ComfyUI: its template filled in with the prompt, the size, the seed and the picture."""

import json
import secrets
from math import lcm
from pathlib import Path
from threading import Event
from typing import Any

from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part
from octoductai.contract.model_settings import SEED, SIZE, Form, Setting, taken
from octoductai.contract.prompts import FilePrompt
from octoductai.contract.provider import Work
from octoductai.providers.comfyui.comfy_cli import convert
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.gallery import Gallery, is_paid
from octoductai.providers.comfyui.graph import Graph, before, cut_down, links
from octoductai.providers.comfyui.painting import Painting
from octoductai.texts import text

# The prompt's field in the templates where the rule in `fields` cannot tell it.
PROMPTS = Path(__file__).with_name("prompts.json")
# A seed by chance is below this, which every node that has one takes.
SEEDS = 2**31
# What a seed can be for a node that does not say.
MOST_SEED = 2**64 - 1
SIDES = ("width", "height")


def limits(infos: dict[str, Any], graph: Graph, number: str, name: str) -> dict[str, Any]:
    """What ComfyUI says of the values that this input takes."""
    for given in infos[graph[number]["class_type"]]["input"].values():
        if isinstance(given, dict) and len(spec := given.get(name, ())) > 1:
            return dict(spec[1])
    return {}


def settings_of(infos: dict[str, Any], graph: Graph, fields: Fields) -> list[Setting]:
    """What can be set, with what every node that gets the value takes."""
    found = []
    if fields.size:
        sides = [limits(infos, graph, number, name) for number in fields.size for name in SIDES]
        least, step = max(side.get("min", 1) for side in sides), lcm(*(side.get("step", 1) for side in sides))
        most = min((side["max"] for side in sides if "max" in side), default=None)
        found.append(Setting(SIZE, Form.SIZE, None, least, most, step))
    if fields.seeds:
        most = min(limits(infos, graph, *seed).get("max", MOST_SEED) for seed in fields.seeds)
        found.append(Setting(SEED, Form.WHOLE, None, 0, most))
    return found


def put(graph: Graph, fields: Fields, prompt: str, values: dict[str, Any]) -> int | None:
    """Write the prompt and the values in; gives the seed, one by chance when none was given."""
    for number, name in fields.prompt:
        graph[number]["inputs"][name] = prompt
    if SIZE in values:
        for number in fields.size:
            graph[number]["inputs"] |= zip(SIDES, values[SIZE], strict=True)
    if not fields.seeds:
        return None
    seed: int = values.get(SEED, secrets.randbelow(SEEDS))
    for number, name in fields.seeds:
        graph[number]["inputs"][name] = seed
    return seed


def leave_out(infos: dict[str, Any], graph: Graph, number: str) -> None:
    """Take a picture that was not given out, where the template can do without it."""
    for node in graph.values():
        for name, source, _ in [*links(node)]:
            if source != number:
                continue
            needed = infos[node["class_type"]]["input"].get("required", {})
            if name in needed:
                raise EngineError(text("image.more_pictures"), Part.PICTURE)
            del node["inputs"][name]


def make(endpoint: Endpoint, model: str, prompt: FilePrompt, stop: Event) -> Work:
    """The template of this name, filled in and ready to order. Nothing has reached a card yet."""
    gallery = Gallery(endpoint)
    infos = gallery.infos
    graph, ends = cut_down(convert(endpoint, model, gallery.template(model), stop))
    if any(node["class_type"] not in infos for node in graph.values()):
        raise EngineError(text("image.not_converted", model=model))
    fields = find_fields(graph, json.loads(PROMPTS.read_text(encoding="utf-8")).get(model, ()))
    if not fields.prompt or not ends:
        raise EngineError(text("image.no_prompt", model=model))
    if len(prompt.files) > len(fields.pictures):
        raise EngineError(text("image.fewer_pictures", most=len(fields.pictures)), Part.PICTURE)
    values = taken(settings_of(infos, graph, fields), prompt.settings)
    for number in fields.pictures[len(prompt.files) :]:
        leave_out(infos, graph, number)
    seed = put(graph, fields, prompt.text, values)
    graph = before(graph, ends)
    # The last look is at just what will run, whatever comfy-cli said.
    if any(is_paid(infos[node["class_type"]]) for node in graph.values()):
        raise EngineError(text("image.paid", model=model))
    job = Painting(graph, ends, dict(zip(fields.pictures, prompt.files, strict=False)), seed)
    return Work(job.start, job.made, job.cancel)
