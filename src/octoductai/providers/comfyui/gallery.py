"""The image models of ComfyUI: the templates of its gallery that can run now.

ComfyUI has the gallery itself, so nothing is asked elsewhere. A template counts when every file it names is
on the disk, ComfyUI knows all its nodes, none of them is paid, and it takes a prompt.
"""

import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote

from octoductai.asking.http import ask
from octoductai.contract.answers import Model
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import FROM_PICTURE, IMAGES
from octoductai.providers.comfyui.comfy_cli import check_installed
from octoductai.providers.comfyui.fields import LOADS_IMAGE, text_encoders
from octoductai.texts import text

MODEL_FILE = re.compile(r"\.(safetensors|sft|ckpt|pt|pth|gguf|bin|onnx)$", re.IGNORECASE)
# The nodes that only the page of ComfyUI knows: notes, and what joins lines. A group of nodes has a UUID.
ONLY_SHOWN = {"Note", "MarkdownNote", "Reroute", "PrimitiveNode"}
GROUP = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# The state of a node that is turned off, or passed over.
OFF = {2, 4}
# Where ComfyUI files the nodes of paid services, and of its own cloud.
PAID = re.compile(r"partner|comfy\W*cloud|api\W*node", re.IGNORECASE)


def is_paid(info: dict[str, Any]) -> bool:
    """Whether a node uses a paid service, by what ComfyUI says of it."""
    return bool(info.get("api_node")) or PAID.match(str(info.get("category", ""))) is not None


def nodes_of(template: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Every node, those inside groups too."""
    yield from template["nodes"]
    for group in (template.get("definitions") or {}).get("subgraphs") or ():
        yield from group["nodes"]


def files_of(nodes: list[dict[str, Any]]) -> set[str]:
    """The names of the model files: the ones a template lists, and those chosen in its nodes."""
    found = set()
    for node in nodes:
        found |= {model["name"] for model in (node.get("properties") or {}).get("models") or ()}
        values = node.get("widgets_values") or ()
        chosen = values.values() if isinstance(values, dict) else values
        found |= {value for value in chosen if isinstance(value, str) and MODEL_FILE.search(value)}
    return {name.replace("\\", "/") for name in found}


class Gallery:
    """What ComfyUI has: its templates, its nodes and the files of its models."""

    def __init__(self, endpoint: Endpoint) -> None:
        self.endpoint = endpoint
        if not endpoint.local:
            raise EngineError(text("image.elsewhere"))
        groups = ask(endpoint, "/templates/index.json")
        check_installed()
        self.names = [
            one["name"]
            for group in groups
            if group.get("type") == "image"
            for one in group["templates"]
            # A template that is not open needs a paid service.
            if one.get("openSource") is not False
        ]
        self.infos: dict[str, Any] = ask(endpoint, "/object_info")
        folders = ask(endpoint, "/models")
        files = [name for folder in folders for name in ask(endpoint, f"/models/{quote(folder, safe='')}")]
        self.files = {name.replace("\\", "/") for name in files}
        self.files |= {name.rpartition("/")[2] for name in self.files}
        self.encoders = text_encoders(self.infos)

    def template(self, name: str) -> dict[str, Any]:
        found: dict[str, Any] = ask(self.endpoint, f"/templates/{quote(name, safe='')}.json")
        return found

    def model(self, name: str) -> Model | None:
        """The template as a model, if it can run now."""
        nodes = list(nodes_of(self.template(name)))
        types = {node["type"] for node in nodes} - ONLY_SHOWN
        types = {one for one in types if not GROUP.fullmatch(one)}
        files = files_of(nodes)
        if (
            not files
            or not files <= self.files
            or not types <= set(self.infos)
            or any(is_paid(self.infos[one]) for one in types)
            or not types & self.encoders
        ):
            return None
        loading = any(node["type"] == LOADS_IMAGE and node.get("mode") not in OFF for node in nodes)
        return Model(name, (IMAGES, FROM_PICTURE) if loading else (IMAGES,))


def models(endpoint: Endpoint) -> list[Model]:
    gallery = Gallery(endpoint)
    return [model for name in gallery.names if (model := gallery.model(name))]


def find(endpoint: Endpoint, name: str, service: str) -> Model | None:
    gallery = Gallery(endpoint)
    return gallery.model(name) if service == IMAGES and name in gallery.names else None
