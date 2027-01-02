"""A template as the graph that ComfyUI runs, and the part of it that makes one kind of file.

Each node has its type and its inputs, and an input is a value or a link: the number of another node and of
its output. A template has parts for other ways to use it, behind switches. Here every switch that is set is
passed over, with the nodes that only hand a value on, and what no result comes from is left out.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any, TypeGuard

from octoductai.providers.comfyui.results import HANDS_ON, RESULTS, SHOWS_TEXT, TEXTS, Result, file_ends

type Node = dict[str, Any]
type Graph = dict[str, Node]
type Link = list[Any]
type Field = tuple[str, str]
"""The number of a node, and the name of its input."""

SWITCH = "ComfySwitchNode"
# The nodes that hold a value for others, with the input that it stands in.
VALUES = {
    **dict.fromkeys(("PrimitiveInt", "PrimitiveFloat", "PrimitiveBoolean"), "value"),
    **dict.fromkeys(("PrimitiveString", "PrimitiveStringMultiline"), "value"),
    "SeedNode": "seed",
}


def is_link(value: object) -> TypeGuard[Link]:
    return isinstance(value, list) and len(value) == 2 and isinstance(value[0], str)  # noqa: PLR2004 - a node and its output


def value_at(graph: Graph, field: Field) -> Any:  # noqa: ANN401 - whatever an input holds
    number, name = field
    return graph[number]["inputs"].get(name)


def source_of(graph: Graph, field: Field) -> Field:
    """Where the value of an input stands in the end: as itself, or as a link to a node that works it out."""
    while is_link(value := value_at(graph, field)) and value[0] in graph:
        number, output = value
        kind, inputs = graph[number]["class_type"], graph[number]["inputs"]
        if kind in VALUES:
            name = VALUES[kind]
        elif kind in HANDS_ON and output == 0:
            name = HANDS_ON[kind]
        elif kind == SWITCH:
            state = value_at(graph, source_of(graph, (number, "switch")))
            if not isinstance(state, bool):
                break
            name = "on_true" if state else "on_false"
        elif kind == SHOWS_TEXT and isinstance(
            value_at(graph, shown := source_of(graph, (number, TEXTS[kind]))), str
        ):
            field = shown
            break
        else:
            break
        if inputs.get(name) is None:
            break
        field = (number, name)
    return field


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


def type_of(graph: Graph, infos: dict[str, Any], link: Link) -> str:
    """What comes along a link, by what ComfyUI says of the node it comes from; empty when it says nothing."""
    number, output = link
    outputs = infos.get(graph[number]["class_type"], {}).get("output", ()) if number in graph else ()
    return str(outputs[output]) if output < len(outputs) else ""


def text_ends(graph: Graph, infos: dict[str, Any]) -> list[str]:
    """The nodes that show a text which a model wrote, and on which nothing else waits."""
    used = {source for node in graph.values() for _, source, _ in links(node)}
    ends = []
    for number, node in graph.items():
        source = node["inputs"].get(TEXTS.get(node["class_type"], ""))
        if number not in used and is_link(source) and type_of(graph, infos, source) == "STRING":
            ends.append(number)
    return ends


@dataclass(frozen=True)
class Branch:
    """The part of a graph that makes one kind of file, with the text beside it; it keeps nothing."""

    graph: Graph
    files: list[str]
    """The nodes that give the files."""
    texts: list[str]
    result: Result
    """How ComfyUI gives the kind."""

    def ends(self) -> list[str]:
        return [*self.files, *self.texts]


def cut_down(graph: Graph, infos: dict[str, Any], kind: str) -> Branch:
    """The part that makes this kind; one without files when nothing in the graph does."""
    direct = {
        number: {
            "class_type": node["class_type"],
            "inputs": {name: value_at(graph, source_of(graph, (number, name))) for name in node["inputs"]},
        }
        for number, node in graph.items()
    }
    result = RESULTS[kind]
    given = {number: node["class_type"] for number, node in direct.items() if is_taking(node)}
    files = file_ends(given)[kind]
    texts = text_ends(direct, infos) if files else []
    for number in (*files, *texts):
        source = direct[number]["inputs"][input_of(direct[number])]
        if number in files:
            if makes := result.makes_file.get(type_of(direct, infos, source)):
                direct[f"{number}-file"] = {"class_type": makes[0], "inputs": {makes[1]: source}}
                source = [f"{number}-file", 0]
            direct[number] = {"class_type": result.shows, "inputs": {result.takes: source, **result.others}}
        else:
            direct[number] = {"class_type": SHOWS_TEXT, "inputs": {TEXTS[SHOWS_TEXT]: source}}
    return Branch(before(direct, [*files, *texts]), files, texts, result)


def input_of(node: Node) -> str:
    """The input of a node that takes what it saves or shows."""
    return {**HANDS_ON, **TEXTS}.get(node["class_type"], "")


def is_taking(node: Node) -> bool:
    """Whether a result comes to this node; one with no name for that input saves what has no command."""
    name = input_of(node)
    return not name or is_link(node["inputs"].get(name))
