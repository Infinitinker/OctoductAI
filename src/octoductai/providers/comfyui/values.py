"""The settings of a template: what its page shows, each with what every node that gets the value takes.

What a group shows is what its author chose, under the names they gave; outside the groups, every value of a
node is shown. A value whose limits ComfyUI does not tell is no setting, and neither is the name of a file:
which files a model is made of is the template's own, and the lists of input files are the user's.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from math import lcm
from typing import Any

from octoductai.contract.model_settings import SEED, SIZE, Form, Setting
from octoductai.providers.comfyui.fields import CHOOSES_SIZE, Fields
from octoductai.providers.comfyui.graph import (
    VALUES,
    Branch,
    Field,
    Graph,
    before,
    is_link,
    source_of,
    value_at,
)
from octoductai.providers.comfyui.page import Exposed, Page, is_model_file, lay_open, named, word
from octoductai.providers.comfyui.results import HANDS_ON

# What a seed can be for a node that does not say.
MOST_SEED = 2**64 - 1
SIDES = ("width", "height")
FORMS = {
    "COMBO": Form.OPTION,
    "BOOLEAN": Form.YES_NO,
    "INT": Form.WHOLE,
    "FLOAT": Form.NUMBER,
    "STRING": Form.TEXT,
}
# What marks an input whose choices are files, or come from elsewhere.
FILES = {"audio_upload", "file_upload", "image_folder", "image_upload", "remote", "video_upload"}


# The results, and the node that `size` takes the place of.
LEFT_OUT = {*HANDS_ON, CHOOSES_SIZE}
# A limit beyond this is only what a number can be.
NO_LIMIT = 2**53


@dataclass(frozen=True)
class Value:
    """A setting, and the inputs that it goes to."""

    setting: Setting
    fields: tuple[Field, ...]


def spec_of(infos: dict[str, Any], graph: Graph, field: Field) -> tuple[Any, dict[str, Any]]:
    """What ComfyUI says of an input: its type and its limits."""
    number, name = field
    for given in infos[graph[number]["class_type"]]["input"].values():
        if isinstance(given, dict) and (spec := given.get(name)):
            kind, about = spec[0], dict(spec[1]) if len(spec) > 1 else {}
            return ("COMBO", about | {"options": kind}) if isinstance(kind, list) else (kind, about)
    return None, {}


def size_of(infos: dict[str, Any], graph: Graph, numbers: tuple[str, ...]) -> Setting:
    sides = [spec_of(infos, graph, (number, name))[1] for number in numbers for name in SIDES]
    own = "x".join(str(value_at(graph, source_of(graph, (numbers[0], name)))) for name in SIDES)
    return Setting(
        SIZE,
        Form.SIZE,
        own if own.replace("x", "").isdecimal() else None,
        max(side.get("min", 1) for side in sides),
        min((side["max"] for side in sides if "max" in side), default=None),
        lcm(*(side.get("step", 1) for side in sides)),
    )


def shown(page: Page, graph: Graph) -> Iterator[Exposed]:
    """What the page shows of its groups and of the nodes outside them."""
    opened = lay_open(page)
    exposed = [*opened.exposed()]
    yield from exposed
    known = {field for one in exposed for field in one.fields}
    titles = {str(number): node.get("title") for number, node in opened.nodes.items()}
    for number, node in graph.items():
        for name, value in node["inputs"].items() if ":" not in number else ():
            if not is_link(value) and (number, name) not in known:
                # A node that only holds a value tells by its title what that is.
                title = titles.get(number) if node["class_type"] in VALUES else None
                yield Exposed(word(title or name), number, name, ((number, name),))


def setting_of(name: str, own: object, specs: list[tuple[Any, dict[str, Any]]]) -> Setting | None:
    """The setting that fits every input it goes to; None for one that is not certain."""
    forms = {FORMS[kind] for kind, _ in specs if kind in FORMS}
    abouts = [about for kind, about in specs if kind in FORMS]
    form = next((one for one in FORMS.values() if one in forms), None)
    if form is None or any(FILES & about.keys() or about.get("multiselect") for about in abouts):
        return None
    if form is not Form.OPTION:
        least, most = (
            [about[end] for about in abouts if abs(about.get(end, NO_LIMIT)) < NO_LIMIT]
            for end in ("min", "max")
        )
        return Setting(name, form, own, max(least, default=None), min(most, default=None))
    first, *others = [about["options"] for about in abouts if about.get("options")] or [()]
    options = tuple(one for one in first if all(one in other for other in others))
    plain = all(isinstance(one, str) and not is_model_file(one) for one in options)
    return Setting(name, form, own, options=options) if options and plain else None


def values_of(infos: dict[str, Any], page: Page, graph: Graph, branch: Branch, fields: Fields) -> list[Value]:
    """Everything that can be set, in the parts behind the switches too, since these can be set as well."""
    found = []
    if fields.size:
        sides = tuple((number, name) for number in fields.size for name in SIDES)
        found.append(Value(size_of(infos, graph, fields.size), sides))
    if fields.seeds:
        most = min(spec_of(infos, graph, seed)[1].get("max", MOST_SEED) for seed in fields.seeds)
        found.append(Value(Setting(SEED, Form.WHOLE, None, 0, most), fields.seeds))
    used = before(graph, branch.ends())
    going: dict[Field, list[Field]] = {}
    for number, node in used.items():
        for name in node["inputs"]:
            going.setdefault(source_of(graph, (number, name)), []).append((number, name))
    apart = {
        source_of(graph, field)
        for field in (*fields.prompt, *(one for value in found for one in value.fields))
    }
    choices = lay_open(page).choices()
    rest = []
    for one in shown(page, graph):
        sources = {source_of(graph, field) for field in one.fields if field[0] in used}
        types = {used[number]["class_type"] for number, _ in sources}
        apart_too = any(name in LEFT_OUT or name.startswith("Load") for name in types)
        if sources and not sources & apart and not apart_too:
            rest.append(Exposed(one.name, one.number, one.input, tuple(sorted(sources))))
    for name, one in named(rest, {SIZE, SEED}).items():
        own = value_at(graph, one.fields[0])
        reached = [goes for source in one.fields for goes in (source, *going.get(source, ()))]
        specs = [spec_of(infos, graph, goes) for goes in reached]
        specs += [("COMBO", {"options": choices[number]}) for number, _ in one.fields if number in choices]
        if not (is_link(own) or is_model_file(own)) and (setting := setting_of(name, own, specs)):
            found.append(Value(setting, one.fields))
    return found
