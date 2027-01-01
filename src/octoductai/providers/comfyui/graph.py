"""A template as the graph that ComfyUI runs, cut down to what makes its images.

Each node has its type and its inputs, and an input is a value or a link: the number of another node and of
its output. A template has parts for other ways to use it, behind switches. Here every switch that is set is
passed over, with the nodes that only hand a value on, and what no image comes from is left out.
"""

from collections.abc import Iterator
from typing import Any, TypeGuard

type Node = dict[str, Any]
type Graph = dict[str, Node]
type Link = list[Any]

SWITCH = "ComfySwitchNode"
VALUES = {
    *("PrimitiveInt", "PrimitiveFloat", "PrimitiveBoolean", "PrimitiveString", "PrimitiveStringMultiline"),
}
SHOWS_TEXT = "PreviewAny"
# Shows an image without keeping it: ComfyUI has it in a folder that it clears when it starts and ends.
SHOWS_IMAGE = "PreviewImage"
SAVES_IMAGE = "Save"


def is_link(value: object) -> TypeGuard[Link]:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)  # noqa: PLR2004 - a node and its output


def source_of(graph: Graph, value: Any) -> Any:  # noqa: ANN401 - whatever an input holds
    """Where an input gets its value in the end: a value, or a link to a node that works it out."""
    while is_link(value) and (node := graph.get(value[0])):
        inputs = node["inputs"]
        if node["class_type"] in VALUES and "value" in inputs:
            value = inputs["value"]
        elif node["class_type"] == SWITCH:
            state = source_of(graph, inputs.get("switch"))
            branch = "on_true" if state is True else "on_false"
            if not isinstance(state, bool) or inputs.get(branch) is None:
                break
            value = inputs[branch]
        elif node["class_type"] == SHOWS_TEXT and isinstance(
            shown := source_of(graph, inputs.get("source")), str
        ):
            value = shown
        else:
            break
    return value


def links(node: Node) -> Iterator[tuple[str, str, int]]:
    """Each input that is a link: its name, and the node and the output it comes from."""
    for name, value in node["inputs"].items():
        if is_link(value):
            yield name, value[0], value[1]


def before(graph: Graph, ends: list[str]) -> Graph:
    """These nodes and all that they need, and nothing else."""
    needed: dict[str, None] = {}
    left = [*ends]
    while left:
        node = left.pop()
        if node in graph and node not in needed:
            needed[node] = None
            left += [source for _, source, _ in links(graph[node])]
    return {number: node for number, node in graph.items() if number in needed}


def image_ends(graph: Graph) -> list[str]:
    """The nodes that save an image, or else the ones that show one."""
    taking = [number for number, node in graph.items() if is_link(node["inputs"].get("images"))]
    saving = [number for number in taking if graph[number]["class_type"].startswith(SAVES_IMAGE)]
    return saving or [number for number in taking if graph[number]["class_type"] == SHOWS_IMAGE]


def cut_down(graph: Graph) -> tuple[Graph, list[str]]:
    """The part that makes the images, and the nodes that give them, none of which keeps a file."""
    direct = {
        number: {
            "class_type": node["class_type"],
            "inputs": {name: source_of(graph, value) for name, value in node["inputs"].items()},
        }
        for number, node in graph.items()
    }
    ends = image_ends(direct)
    for number in ends:
        direct[number] = {
            "class_type": SHOWS_IMAGE,
            "inputs": {"images": direct[number]["inputs"]["images"]},
        }
    return before(direct, ends), ends
