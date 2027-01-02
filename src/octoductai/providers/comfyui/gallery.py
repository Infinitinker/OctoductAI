"""The models of ComfyUI: the templates of its gallery that can run now, and the workflows of the user.

ComfyUI has both itself, so nothing is asked elsewhere. One counts when it makes a file of a kind that has a
command, every model file of what would run is on the disk, ComfyUI knows all its nodes, and none is paid or
saves a file.
"""

import re
from collections.abc import Iterable
from http import HTTPStatus
from typing import Any
from urllib.parse import quote, urlencode

from octoductai.asking.http import ask
from octoductai.contract.answers import Model
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import FROM, OWN, OWN_PROMPT, WITHOUT_PROMPT
from octoductai.providers.comfyui.comfy_cli import check_installed
from octoductai.providers.comfyui.fields import LOADS, LOADS_OTHERS, text_encoders
from octoductai.providers.comfyui.graph import Graph, cut_down
from octoductai.providers.comfyui.page import Page, is_model_file, lay_open
from octoductai.providers.comfyui.results import RESULTS
from octoductai.providers.comfyui.values import spec_of
from octoductai.texts import text

# The folder of the user's workflows in ComfyUI, and how their files end.
WORKFLOWS = "workflows"
SUFFIX = ".json"
# Where ComfyUI files the nodes of paid services, and of its own cloud.
PAID = re.compile(r"partner|comfy\W*cloud|api\W*node", re.IGNORECASE)


def is_paid(info: dict[str, Any]) -> bool:
    """Whether a node uses a paid service, by what ComfyUI says of it."""
    return bool(info.get("api_node")) or PAID.match(str(info.get("category", ""))) is not None


def is_saving(info: dict[str, Any]) -> bool:
    """Whether a node writes a file into ComfyUI's output folder, by what ComfyUI says of it."""
    inputs = info.get("input", {})
    return bool(info.get("output_node")) and any("filename_prefix" in part for part in inputs.values())


def files_of(node: dict[str, Any], given: Iterable[object]) -> set[str]:
    """The names of the model files that a node loads: those chosen in it, or else those it lists.

    What its group gives it comes in the place of what the node itself has.
    """
    values = node.get("widgets_values") or ()
    own = [one for one in (values.values() if isinstance(values, dict) else values) if is_model_file(one)]
    outside = [one for one in given if is_model_file(one)]
    chosen = outside if len(outside) >= len(own) else [*own, *outside]
    listed = [model["name"] for model in (node.get("properties") or {}).get("models") or ()]
    return {name.replace("\\", "/") for name in chosen or listed}


class Gallery:
    """What ComfyUI has: its templates, the workflows of the user, its nodes and the files of its models."""

    def __init__(self, endpoint: Endpoint) -> None:
        self.endpoint = endpoint
        if not endpoint.local:
            raise EngineError(text("comfyui.elsewhere"))
        groups = ask(endpoint, "/templates/index.json")
        check_installed()
        self.names = [
            one["name"]
            for group in groups
            if group.get("type") in RESULTS
            for one in group["templates"]
            # A template that is not open needs a paid service.
            if one.get("openSource") is not False
        ]
        self.own = self.workflows()
        self.infos: dict[str, Any] = ask(endpoint, "/object_info")
        folders = ask(endpoint, "/models")
        files = [name for folder in folders for name in ask(endpoint, f"/models/{quote(folder, safe='')}")]
        self.files = {name.replace("\\", "/") for name in files}
        self.encoders = text_encoders(self.infos)

    def workflows(self) -> list[str]:
        """The names of the workflows that the user saved, each with its folder in front."""
        try:
            found = ask(self.endpoint, f"/userdata?{urlencode({'dir': WORKFLOWS, 'recurse': 'true'})}")
        except EngineError as error:
            # Without a saved workflow there may be no folder for them, which ComfyUI calls an error.
            if error.code != HTTPStatus.NOT_FOUND:
                raise
            return []
        names = [name.replace("\\", "/") for name in found if name.endswith(SUFFIX) and name.isprintable()]
        return sorted(f"{WORKFLOWS}/{name.removesuffix(SUFFIX)}" for name in names)

    def template(self, name: str) -> Page:
        path = f"/userdata/{quote(name + SUFFIX, safe='')}" if name in self.own else ""
        found: Page = ask(self.endpoint, path or f"/templates/{quote(name, safe='')}{SUFFIX}")
        return found

    def model(self, name: str) -> Model | None:
        """The template as a model, if it can run now."""
        try:
            return self.found(name, self.template(name))
        except EngineError:
            if name in self.own:
                return None
            raise
        except (AttributeError, LookupError, RecursionError, TypeError, ValueError):
            # One that is not as the page writes it leaves the others on the list.
            return None

    def found(self, name: str, page: Page) -> Model | None:
        graph: Graph = {}
        files: dict[str, set[str]] = {}
        opened = lay_open(page)
        for number, node, inputs in opened.open():
            graph[number] = {"class_type": node["type"], "inputs": inputs}
            files[number] = files_of(node, inputs.values())
        types = {node["class_type"] for node in graph.values()}
        # A paid node counts even where the page has it switched off.
        if not types <= set(self.infos) or any(is_paid(self.infos.get(one, {})) for one in opened.types()):
            return None
        parts = {kind: cut_down(graph, self.infos, kind) for kind in RESULTS}
        made = [
            kind
            for kind, part in parts.items()
            if part.files
            and all(files.get(number, set()) <= self.files for number in part.graph)
            and not self.saves(part.graph)
            and (name in self.own or self.can_be_given(kind, part.graph))
        ]
        return Model(name, (*made, *self.needs(name, parts[made[0]].graph))) if made else None

    @staticmethod
    def can_be_given(kind: str, graph: Graph) -> bool:
        """Whether the command of the kind takes every file that a template loads."""
        types = {node["class_type"] for node in graph.values()}
        return not types & LOADS_OTHERS and (
            RESULTS[kind].from_files or not types & dict(LOADS.values()).keys()
        )

    def saves(self, graph: Graph) -> bool:
        """Whether a node of a graph keeps something on its way to the result, such as a latent image."""
        return any(is_saving(self.infos[node["class_type"]]) for node in graph.values())

    def lacking(self, graph: Graph) -> list[str]:
        """The model files of a graph that are not on the disk. What is written as a text names none."""
        named = {
            value
            for number, node in graph.items()
            for name, value in node["inputs"].items()
            if is_model_file(value) and spec_of(self.infos, graph, (number, name))[0] != "STRING"
        }
        return sorted(one for one in named if one.replace("\\", "/") not in self.files)

    def needs(self, name: str, graph: Graph) -> list[str]:
        """What the user has to give, or may. A workflow of the user's has both of its own."""
        types = {node["class_type"] for node in graph.values()}
        files = OWN if name in self.own else FROM
        found = [files[kind] for kind, (loads, _) in LOADS.items() if loads in types]
        if not types & self.encoders:
            found.append(WITHOUT_PROMPT)
        elif name in self.own:
            found.append(OWN_PROMPT)
        return found


def models(endpoint: Endpoint) -> list[Model]:
    gallery = Gallery(endpoint)
    return [model for name in (*gallery.names, *gallery.own) if (model := gallery.model(name))]


def find(endpoint: Endpoint, name: str, kind: str) -> Model | None:
    gallery = Gallery(endpoint)
    model = gallery.model(name) if name in {*gallery.names, *gallery.own} else None
    return model if model and kind in model.can else None
