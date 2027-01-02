"""Where a template takes its prompt, its size, its seed and the files that it works from.

Every template has its own nodes, so they are found by what the nodes do: the prompt is the text behind the
`positive` side of the sampler, the size is the one that the sampler begins from, every seed is a field of
that name, and the files are those that are loaded. What cannot be found for certain is not guessed.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from octoductai.contract.prompts import PICTURE, SOUND, VIDEO
from octoductai.providers.comfyui.graph import Field, Graph, Node, is_link, links

# The node that loads each kind of file, and its input for the name of the file.
LOADS = {PICTURE: ("LoadImage", "image"), VIDEO: ("LoadVideo", "file"), SOUND: ("LoadAudio", "audio")}
# What loads a file that no command takes yet.
LOADS_OTHERS = {"Load3D", "Load3DAdvanced"}
# Where the prompt's side of a sampler, or of what guides it, begins.
GUIDED = ("positive", "cond1")
# The same where there is no other side to tell it from.
ALONE = ("conditioning",)
ENCODERS = {"text_g", "text_l", "clip_l", "clip_g", "t5xxl", "llama"}
# A song has its style for a prompt, and its words in a field of their own.
TEXTS = {"text", "prompt", "tags", "style", *ENCODERS}
# Joins texts, so the prompt may be one of its parts.
JOINS = "StringConcatenate"
PARTS = {"string_a", "string_b"}
NOT_THE_PROMPT = ("negative", "system", "uncond")
SEEDS = {"seed", "noise_seed"}
CHOOSES_SIZE = "ResolutionSelector"
NOTHING: Node = {"inputs": {}}


@dataclass(frozen=True)
class Fields:
    """What of a template can be set."""

    prompt: tuple[Field, ...]
    """Empty when it is not certain which text is the prompt."""
    size: tuple[str, ...]
    """The nodes that have the size, as `width` and `height`."""
    seeds: tuple[Field, ...]
    inputs: Mapping[str, tuple[str, ...]]
    """The nodes that load each kind of file, the main one first."""


def behind(graph: Graph, number: str, seen: set[str]) -> Iterator[str]:
    """The node and those before it on the prompt's side, the nearest first."""
    if number in seen or number not in graph:
        return
    seen.add(number)
    yield number
    inputs = list(links(graph[number]))
    guided = [link for link in inputs if link[0] in GUIDED]
    for name, source, _ in guided or inputs:
        if not any(word in name for word in NOT_THE_PROMPT):
            yield from behind(graph, source, seen)


def prompt_fields(graph: Graph) -> tuple[Field, ...]:
    """The fields that hold the prompt: one, or several that hold the same text."""
    begun = [(name, source) for node in graph.values() for name, source, _ in links(node)]
    sides = [source for name, source in begun if name in GUIDED]
    sides = sides or [source for name, source in begun if name in ALONE]
    seen: set[str] = set()
    found: dict[Field, str] = {}
    for number in (one for side in sides for one in behind(graph, side, seen)):
        names = PARTS if graph[number]["class_type"] == JOINS else TEXTS
        for field, value in graph[number]["inputs"].items():
            if field in names and isinstance(value, str) and value.strip():
                found[number, field] = value
    # A node for several text encoders has the prompt once for each.
    parts = len({number for number, _ in found}) == 1 and all(field in ENCODERS for _, field in found)
    return tuple(found) if parts or len(set(found.values())) == 1 else ()


def size_nodes(graph: Graph) -> tuple[str, ...]:
    """The nodes with the size that the sampler begins from; none when a picture or a sum gives it."""

    def size(number: str) -> tuple[str, str] | None:
        inputs = graph[number]["inputs"]
        pair = inputs.get("width"), inputs.get("height")
        chosen = all(
            graph[value[0]]["class_type"] == CHOOSES_SIZE if is_link(value) else isinstance(value, int)
            for value in pair
        )
        return (str(pair[0]), str(pair[1])) if chosen else None

    begun = {
        size(source) for node in graph.values() for name, source, _ in links(node) if name == "latent_image"
    }
    # A second sampler goes on from the first one, which has no size of its own.
    begun = {one for one in begun if one} if any(begun) else set()
    return tuple(number for number in graph if size(number) in begun) if len(begun) == 1 else ()


def find_fields(graph: Graph, known: Sequence[str] = ()) -> Fields:
    """What can be set; `known` are the prompt's fields, as `<node>.<input>`, where the rule is no help."""
    seeds = tuple(
        (number, name)
        for number, node in graph.items()
        for name, value in node["inputs"].items()
        if name.rpartition(".")[2] in SEEDS and isinstance(value, int)
    )
    # By the names of the inputs they go to, such as `image_1` and `image_2`; one may go to several.
    goes_to: dict[str, list[str]] = {number: [] for number in graph}
    for name, source in sorted((name, source) for node in graph.values() for name, source, _ in links(node)):
        goes_to.setdefault(source, []).append(name)
    inputs = {
        kind: tuple(sorted((n for n in graph if graph[n]["class_type"] == loads), key=goes_to.__getitem__))
        for kind, (loads, _) in LOADS.items()
    }
    told = [(number, name) for number, _, name in (one.partition(".") for one in known)]
    sure = told and all(isinstance(graph.get(at, NOTHING)["inputs"].get(name), str) for at, name in told)
    return Fields(tuple(told) if sure else prompt_fields(graph), size_nodes(graph), seeds, inputs)


def text_encoders(infos: dict[str, Any]) -> set[str]:
    """The types of node that make a model's input out of a text: a template without one takes no prompt."""
    return {
        name
        for name, info in infos.items()
        if "CONDITIONING" in info["output"]
        for given in info["input"].values()
        if isinstance(given, dict)
        for spec in given.values()
        if spec[0] == "STRING"
    }
