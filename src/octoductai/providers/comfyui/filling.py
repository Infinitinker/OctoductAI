"""A job for ComfyUI: a template filled in with the prompt, the settings and the pictures."""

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
from octoductai.providers.comfyui.graph import Field, Graph, before, cut_down, links, source_of
from octoductai.providers.comfyui.running import Running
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
    """Write the prompt and the values in where they stand; gives the seed, one by chance when none was given.

    A value may stand in a node that hands it to several, and each of them gets it.
    """

    def write(field: Field, value: object) -> None:
        number, name = source_of(graph, field)
        graph[number]["inputs"][name] = value

    for field in fields.prompt if prompt else ():
        write(field, prompt)
    for number in fields.size if SIZE in values else ():
        for name, value in zip(SIDES, values[SIZE], strict=True):
            write((number, name), value)
    if not fields.seeds:
        return None
    seed: int = values.get(SEED, secrets.randbelow(SEEDS))
    for field in fields.seeds:
        write(field, seed)
    return seed


def leave_out(infos: dict[str, Any], graph: Graph, number: str) -> None:
    """Take a picture that was not given out, where the template can do without it."""
    for node in graph.values():
        for name, source, _ in [*links(node)]:
            if source != number:
                continue
            needed = infos[node["class_type"]]["input"].get("required", {})
            if name in needed:
                raise EngineError(text("comfyui.more_pictures"), Part.PICTURE)
            del node["inputs"][name]


def make(endpoint: Endpoint, model: str, prompt: FilePrompt, stop: Event) -> Work:
    """The template of this name, filled in and ready to order. Nothing has reached a card yet."""
    gallery = Gallery(endpoint)
    infos = gallery.infos
    graph = convert(endpoint, model, gallery.template(model), stop)
    if any(node["class_type"] not in infos for node in graph.values()):
        raise EngineError(text("comfyui.not_converted", model=model))
    branch = cut_down(graph, infos, prompt.kind)
    fields = find_fields(branch.graph, json.loads(PROMPTS.read_text(encoding="utf-8")).get(model, ()))
    if not branch.files or (prompt.text and not fields.prompt):
        raise EngineError(text("comfyui.no_prompt", model=model))
    if len(prompt.files) > len(fields.pictures):
        raise EngineError(text("comfyui.fewer_pictures", most=len(fields.pictures)), Part.PICTURE)
    values = taken(settings_of(infos, branch.graph, fields), prompt.settings)
    seed = put(graph, fields, prompt.text, values)
    branch = cut_down(graph, infos, prompt.kind)
    if model not in gallery.own:
        # The pictures of a template are examples, which are not on the disk.
        for number in fields.pictures[len(prompt.files) :]:
            leave_out(infos, branch.graph, number)
    ready = before(branch.graph, branch.ends())
    # The last look is at just what will run, whatever comfy-cli said.
    if any(is_paid(infos[node["class_type"]]) for node in ready.values()):
        raise EngineError(text("comfyui.paid", model=model))
    job = Running(ready, branch, dict(zip(fields.pictures, prompt.files, strict=False)), seed)
    return Work(job.start, job.made, job.cancel)
