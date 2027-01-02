"""A template as ComfyUI's page has it, laid open: its groups, and what the page lets the user set.

ComfyUI runs another form, the graph, and only comfy-cli makes that, a few seconds for each template. What is
here is enough to tell, for all of them at once, what would run: which nodes, by the numbers they have in the
graph, and the values of the switches.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any, TypeGuard

from octoductai.providers.comfyui.graph import SWITCH, VALUES, Field

type Page = dict[str, Any]

# The nodes that only the page knows: notes, and what joins lines or hands a value on.
NOTES = {"Note", "MarkdownNote"}
JOINS = "Reroute"
CHOICE = "CustomCombo"
"""Has a list of choices that its user wrote, after the one chosen and its place."""
HOLDS_VALUE = "PrimitiveNode"
ONLY_SHOWN = {*NOTES, JOINS, HOLDS_VALUE}
# The states of a node that is turned off, or passed over.
NEVER = 2
PASSED = 4
LINK = ("id", "origin_id", "origin_slot", "target_id", "target_slot")
# What stands for the inputs of a group in the links inside it.
OUTSIDE = -10


@dataclass(frozen=True)
class Exposed:
    """Something that the page lets the user set: its name there, and the inputs of the graph that get it."""

    name: str
    number: str
    """The node that it belongs to on the page; with the name of the input, it tells two apart."""
    input: str
    fields: tuple[Field, ...]


MODEL_FILE = re.compile(r"\.(safetensors|sft|gguf|ckpt|pth|pt|bin|onnx)$", re.IGNORECASE)


def is_model_file(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and MODEL_FILE.search(value) is not None


def word(label: str) -> str:
    """A name on the page as one that can be typed in a command."""
    return re.sub(r"[^\w.]+", "_", label).strip("_").lower()


def first(node: dict[str, Any]) -> Any:  # noqa: ANN401 - whatever value it holds
    """The value of a node that has one."""
    return (node.get("widgets_values") or [None])[0]


class Scope:
    """The nodes of the page, or those of a group where it is used, and what comes to them from outside."""

    def __init__(self, page: Page, groups: dict[str, Page], prefix: str = "", around: Any = None) -> None:  # noqa: ANN401 - the scope that the group is used in, and its node there
        self.inputs: list[dict[str, Any]] = page.get("inputs") or []
        self.outputs: list[dict[str, Any]] = page.get("outputs") or []
        self.prefix = prefix
        self.around: tuple[Scope, dict[str, Any]] | None = around
        # Each by its number: the node and the output it comes from, the node and the input it goes to. The
        # page writes them as lists, and those of a group by names.
        listed = [link if isinstance(link, list) else [link[key] for key in LINK] for link in page["links"]]
        self.links = {
            number: (source, output, target, place) for number, source, output, target, place, *_ in listed
        }
        self.nodes = {node["id"]: node for node in page["nodes"] if node["type"] not in NOTES}
        self.groups = {
            number: Scope(groups[node["type"]], groups, f"{prefix}{number}:", (self, node))
            for number, node in self.nodes.items()
            if node["type"] in groups
        }

    def source(self, link: int | None) -> Any:  # noqa: ANN401 - a value, or a link of the graph
        """What comes through a link: a value or a link of the graph, None for nothing that is known."""
        if link not in self.links:
            return None
        number, output, _, _ = self.links[link]
        if number == OUTSIDE:
            return self.given(output)
        node = self.nodes[number]
        found: Any = [f"{self.prefix}{number}", output]
        if node.get("mode") == NEVER:
            found = None
        elif node["type"] == JOINS or node.get("mode") == PASSED:
            found = self.passed(node, output)
        elif node["type"] == HOLDS_VALUE:
            found = first(node)
        elif number in self.groups:
            inside = self.groups[number]
            found = next((inside.source(one) for one in inside.outputs[output].get("linkIds") or ()), None)
        return found

    def passed(self, node: dict[str, Any], output: int) -> Any:  # noqa: ANN401 - as in `source`
        """What comes out of a node that hands its inputs on."""
        inputs = node.get("inputs") or []
        kind = node["outputs"][output]["type"]
        # The input at the same place comes first, and then the first one that takes the same.
        alike = [
            one
            for one in (*inputs[output : output + 1], *inputs)
            if node["type"] == JOINS or one["type"] == kind
        ]
        return next((self.source(one["link"]) for one in alike if one.get("link") is not None), None)

    def given(self, place: int) -> Any:  # noqa: ANN401 - as in `source`
        """What the group gets for one of its inputs, from a link or from its own node."""
        if not self.around:
            return None
        scope, node = self.around
        name = self.inputs[place]["name"]
        for one in node.get("inputs") or ():
            if one["name"] == name and one.get("link") is not None:
                return scope.source(one["link"])
        values = node.get("widgets_values") or []
        names = [one["name"] for one in self.inputs if self.has_value(one)]
        return values[names.index(name)] if name in names and len(values) == len(names) else None

    def has_value(self, one: dict[str, Any]) -> bool:
        """Whether the page shows a value for this input of the group, which a picture has not."""
        return any(widget for _, widget in self.targets(one.get("linkIds") or ()))

    def targets(self, going: Any) -> Iterator[tuple[Field, bool]]:  # noqa: ANN401 - the numbers of the links
        """The inputs that these links go to, in groups further in too, and whether each can have a value."""
        for link in going:
            _, _, number, place = self.links.get(link, (None, 0, None, 0))
            if number in self.groups:
                yield from self.groups[number].targets(self.groups[number].inputs[place].get("linkIds") or ())
            elif number in self.nodes:
                one = self.nodes[number]["inputs"][place]
                yield (f"{self.prefix}{number}", one["name"]), bool(one.get("widget"))

    def open(self, *, running: bool = True) -> Iterator[tuple[str, dict[str, Any], dict[str, Any]]]:
        """Every node that runs, in the groups too: its number, what the page has of it, and its inputs."""
        for number, node in self.nodes.items():
            runs = running and node.get("mode") not in {NEVER, PASSED}
            if number in self.groups:
                yield from self.groups[number].open(running=runs)
            elif runs and node["type"] not in ONLY_SHOWN:
                inputs = {one["name"]: self.source(one.get("link")) for one in node.get("inputs") or ()}
                own = VALUES.get(node["type"], "switch" if node["type"] == SWITCH else None)
                if own and inputs.get(own) is None:
                    inputs[own] = first(node)
                yield f"{self.prefix}{number}", node, inputs

    def types(self) -> Iterator[str]:
        """The type of every node, in the groups too, and of those that are switched off."""
        for number, node in self.nodes.items():
            if number in self.groups:
                yield from self.groups[number].types()
            else:
                yield node["type"]

    def choices(self) -> dict[str, list[str]]:
        """The choices that only the page knows, by the numbers of their nodes in the graph."""
        nodes = (
            (number, node.get("widgets_values")) for number, node, _ in self.open() if node["type"] == CHOICE
        )
        return {number: [one for one in values[2:] if one] for number, values in nodes if values}

    def exposed(self) -> Iterator[Exposed]:
        """What the page shows outside its groups. A group shows what its author chose of what is in it."""
        for number, node in self.nodes.items():
            linked = {one["name"] for one in node.get("inputs") or () if one.get("link") is not None}
            if number in self.groups:
                inside = self.groups[number]
                for one in inside.inputs:
                    fields = tuple(field for field, _ in inside.targets(one.get("linkIds") or ()))
                    if inside.has_value(one) and one["name"] not in linked:
                        yield Exposed(word(one.get("label") or one["name"]), str(number), one["name"], fields)
            elif node["type"] == HOLDS_VALUE:
                going = [link for one in node["outputs"] for link in one.get("links") or ()]
                if fields := tuple(field for field, _ in self.targets(going)):
                    yield Exposed(word(node.get("title") or fields[0][1]), str(number), "value", fields)


def lay_open(page: Page) -> Scope:
    groups = {group["id"]: group for group in (page.get("definitions") or {}).get("subgraphs") or ()}
    return Scope(page, groups)


def named(exposed: list[Exposed], taken: Iterable[str]) -> dict[str, Exposed]:
    """Each by its name, or by its node and input where the name is taken or two have it."""
    count = Counter([*taken, *(one.name for one in exposed)])
    return {one.name if count[one.name] == 1 else f"{one.number}.{one.input}": one for one in exposed}
