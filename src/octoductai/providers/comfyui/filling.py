"""A job for ComfyUI: a template filled in with the prompt, the settings and the files."""

import json
import secrets
from collections.abc import Iterable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from itertools import cycle
from pathlib import Path
from threading import Event
from typing import Any, cast

from octoductai.asking.http import ask
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part
from octoductai.contract.model_settings import SEED, SIZE, Setting, taken
from octoductai.contract.prompts import MATERIAL, WorkPrompt, by_kind
from octoductai.contract.provider import Work
from octoductai.providers.comfyui.comfy_cli import convert
from octoductai.providers.comfyui.fields import Fields, find_fields
from octoductai.providers.comfyui.gallery import Gallery, is_paid
from octoductai.providers.comfyui.graph import (
    Branch,
    Field,
    Graph,
    before,
    cut_down,
    links,
    source_of,
    value_at,
)
from octoductai.providers.comfyui.page import Page, lay_open
from octoductai.providers.comfyui.running import Running
from octoductai.providers.comfyui.values import Value, values_of
from octoductai.texts import text

# The prompt's field in the templates where the rule in `fields` cannot tell it.
PROMPTS = Path(__file__).with_name("prompts.json")
# A seed by chance is below this, which every node that has one takes.
SEEDS = 2**31
# What the form around a file takes, and more.
FORM_BYTES = 1024


@dataclass
class Filled:
    """A template that is being filled in."""

    infos: dict[str, Any]
    page: Page
    graph: Graph
    kind: str
    known: list[str]
    """The prompt's fields, where the rule in `fields` is no help."""
    branch: Branch = field(init=False)
    fields: Fields = field(init=False)
    values: dict[str, Value] = field(init=False)
    together: list[tuple[Field, ...]] = field(init=False)
    """The inputs that have one value on the page."""

    def __post_init__(self) -> None:
        """Find what can be filled in."""
        self.together = [one.fields for one in lay_open(self.page).exposed()]
        self.look()

    def look(self) -> None:
        """Find what runs now and what can be set: a switch may have been set since."""
        self.branch = cut_down(self.graph, self.infos, self.kind)
        self.fields = find_fields(self.branch.graph, self.known)
        found = values_of(self.infos, self.page, self.graph, self.branch, self.fields)
        self.values = {value.setting.name: value for value in found}

    def settings(self) -> list[Setting]:
        return [value.setting for value in self.values.values()]

    def write(self, fields: Iterable[Field], value: object) -> None:
        """Put the value where it stands, and wherever else the page has the same one.

        That may be a node which hands it to several, so that each gets it.
        """
        for one in fields:
            source = source_of(self.graph, one)
            same = next((fields for fields in self.together if source in fields), (source,))
            for number, name in same:
                if number in self.graph:
                    self.graph[number]["inputs"][name] = value

    def put(self, prompt: str, given: Mapping[str, str]) -> int | None:
        """Write the prompt and the settings in; gives the seed, one by chance when none was given."""
        for name, value in taken(self.settings(), given).items():
            if name not in {SIZE, SEED}:
                self.write(self.values[name].fields, value)
        self.look()
        values = taken(self.settings(), given)
        if prompt:
            self.write(self.fields.prompt, prompt)
        if SIZE in values:
            # The fields are the width and the height of each node in turn.
            size = cast("tuple[int, int]", values[SIZE])
            for one, length in zip(self.values[SIZE].fields, cycle(size), strict=False):
                self.write([one], length)
            written = [value_at(self.graph, source_of(self.graph, one)) for one in self.values[SIZE].fields]
            if written != [length for length, _ in zip(cycle(size), written, strict=False)]:
                raise EngineError(text("comfyui.square"), Part.SIZE)
        seed = None
        if SEED in self.values:
            seed = cast("int", values.get(SEED, secrets.randbelow(SEEDS)))
        self.write(self.fields.seeds, seed)
        self.branch = cut_down(self.graph, self.infos, self.kind)
        return seed


def opened(gallery: Gallery, model: str, kind: str, stop: Event) -> Filled:
    page = gallery.template(model)
    graph = convert(gallery.endpoint, model, page, stop)
    if any(node["class_type"] not in gallery.infos for node in graph.values()):
        raise EngineError(text("comfyui.not_converted", model=model))
    known = json.loads(PROMPTS.read_text(encoding="utf-8")).get(model, [])
    return Filled(gallery.infos, page, graph, kind, known)


def settings(endpoint: Endpoint, model: str, kind: str, stop: Event) -> list[Setting]:
    """What the template lets the user set."""
    return opened(Gallery(endpoint), model, kind, stop).settings()


def leave_out(infos: dict[str, Any], graph: Graph, number: str, kind: str) -> None:
    """Take a file that was not given out, where the template can do without it."""
    for node in graph.values():
        for name, source, _ in [*links(node)]:
            if source != number:
                continue
            needed = infos[node["class_type"]]["input"].get("required", {})
            if name in needed:
                raise EngineError(text("comfyui.more_files", kind=kind), Part.INPUT)
            del node["inputs"][name]


def check_size(endpoint: Endpoint, files: Iterable[bytes]) -> None:
    """Refuse a file that ComfyUI would not take, before the cards are made ready for the job."""
    largest = max(map(len, files), default=0)
    most = None
    if largest:
        # An old ComfyUI does not tell it.
        with suppress(EngineError):
            most = ask(endpoint, "/features").get("max_upload_size")
    if most and largest + FORM_BYTES > most:
        raise EngineError(text("comfyui.too_large", most=most // 1024**2), Part.INPUT)


def make(endpoint: Endpoint, model: str, prompt: WorkPrompt, stop: Event) -> Work:
    """The template of this name, filled in and ready to order. Nothing has reached a card yet."""
    check_size(endpoint, prompt.files)
    gallery = Gallery(endpoint)
    infos = gallery.infos
    filled = opened(gallery, model, prompt.kind, stop)
    seed = filled.put(prompt.text, prompt.settings)
    branch, fields = filled.branch, filled.fields
    if not branch.files or (prompt.text and not fields.prompt):
        raise EngineError(text("comfyui.no_prompt", model=model))
    files: dict[str, bytes] = {}
    sorted_files = by_kind(prompt.files)
    for kind in MATERIAL:
        given, places = sorted_files[kind], fields.files[kind]
        if len(given) > len(places):
            raise EngineError(text("comfyui.fewer_files", kind=kind, most=len(places)), Part.INPUT)
        files |= zip(places, given, strict=False)
        # The files of a template are examples, which are not on the disk.
        for number in () if model in gallery.own else places[len(given) :]:
            leave_out(infos, branch.graph, number, kind)
    ready = before(branch.graph, branch.ends())
    # The last look is at just what will run, whatever comfy-cli said.
    if any(is_paid(infos[node["class_type"]]) for node in ready.values()):
        raise EngineError(text("comfyui.paid", model=model))
    # A switch that was set may bring in a node that saves, and files that the template did without.
    if gallery.saves(ready):
        raise EngineError(text("comfyui.saves", model=model), Part.SETTING)
    if lacking := gallery.lacking(ready):
        raise EngineError(text("comfyui.lacking", files=", ".join(lacking)), Part.SETTING)
    job = Running(ready, branch, files, seed)
    return Work(job.start, job.made, job.cancel)
