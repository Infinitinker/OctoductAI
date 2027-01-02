"""What a model lets the user set, such as its size or its seed: in one form, whoever provides the model.

A provider lists the settings of a model with what each takes, and `taken` reads what the user gave by that
list. Nothing is guessed: a name or a value that is not on the list is refused, with what the list has.
"""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto

from octoductai.contract.errors import EngineError, Part
from octoductai.texts import text

# The settings that have an option of their own, as every provider names them.
SIZE = "size"
SEED = "seed"
PARTS = {SIZE: Part.SIZE, SEED: Part.SEED}

YES = {"yes", "true"}
NO = {"no", "false"}
# A size has two numbers.
PAIR = 2


class Form(Enum):
    """What kind of value a setting takes."""

    WHOLE = auto()
    NUMBER = auto()
    YES_NO = auto()
    OPTION = auto()
    TEXT = auto()
    SIZE = auto()
    """A width and a height in pixels, as in `1024x768`; its value is the pair of them."""


@dataclass(frozen=True)
class Setting:
    """One thing that can be set; None is what the provider cannot tell."""

    name: str
    form: Form
    own: object = None
    """The value that the model has of its own."""
    least: float | None = None
    most: float | None = None
    step: int = 1
    """What each side of a size has to be a multiple of."""
    options: tuple[str, ...] = ()


def within(words: str, least: float | None, most: float | None) -> str:
    """The form with its limits, those that are known."""
    first, last = (f"{end:g}" if isinstance(end, float) else end for end in (least, most))
    if first is None:
        return words if last is None else text("setting.at_most", form=words, most=last)
    if last is None:
        return text("setting.at_least", form=words, least=first)
    return text("setting.between", form=words, least=first, most=last)


def described(setting: Setting) -> str:
    """What the setting takes, in words."""
    match setting.form:
        case Form.WHOLE:
            words = text("setting.whole")
        case Form.NUMBER:
            words = text("setting.number")
        case Form.YES_NO:
            return text("setting.yes_no")
        case Form.OPTION:
            return text("setting.option", options=", ".join(f"`{option}`" for option in setting.options))
        case Form.TEXT:
            return text("setting.text")
        case Form.SIZE:
            words = text("setting.size", step=setting.step)
    return within(words, setting.least, setting.most)


def read(setting: Setting, given: str) -> object:
    """The value that the user gave; one that the setting does not take raises `ValueError`."""
    plain = given.strip().lower()
    numbers: list[float] = []
    value: object = given
    match setting.form:
        case Form.WHOLE:
            value = int(plain)
            numbers = [value]
        case Form.NUMBER:
            value = float(plain)
            numbers = [value]
        case Form.SIZE:
            pair = [int(side) for side in plain.split("x")]
            value, numbers = tuple(pair), [*pair]
            if len(pair) != PAIR or any(side % setting.step for side in pair):
                raise ValueError
        case Form.YES_NO:
            if plain not in YES | NO:
                raise ValueError
            value = plain in YES
        case Form.OPTION:
            if given not in setting.options:
                raise ValueError
    least = -math.inf if setting.least is None else setting.least
    most = math.inf if setting.most is None else setting.most
    if not all(math.isfinite(number) and least <= number <= most for number in numbers):
        raise ValueError
    return value


def taken(settings: Sequence[Setting], given: Mapping[str, str]) -> dict[str, object]:
    """The values that the user gave, each as its setting takes it."""
    known = {setting.name: setting for setting in settings}
    found = {}
    for name, value in given.items():
        part = PARTS.get(name, Part.SETTING)
        if name not in known:
            names = ", ".join(f"`{one}`" for one in known) or text("setting.none")
            raise EngineError(text("setting.unknown", name=name, names=names), part)
        try:
            found[name] = read(known[name], value)
        except ValueError:
            said = text("setting.wrong", name=name, form=described(known[name]))
            raise EngineError(said, part) from None
    return found
