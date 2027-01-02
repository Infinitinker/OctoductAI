"""Questions for a decision model and its answers, in the form that Ollama and Unsloth Desktop share."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from octoductai.contract.errors import WrongInputError
from octoductai.texts import text

FEWEST = 2
MOST_LEVELS = 10


def is_list(given: object) -> bool:
    return isinstance(given, Sequence) and not isinstance(given, str)


@dataclass(frozen=True)
class Question:
    """A choice when it has options, a score when it has levels, else a yes or no."""

    name: str
    wording: str
    options: Mapping[str, str | None] | None = None
    """What can be chosen, each with its meaning if the name does not say it."""
    levels: Sequence[str] | None = None
    """The meaning of each score from 0 up."""

    def __post_init__(self) -> None:
        """Hold it to a text and to what every engine takes for its kind."""
        options, levels = self.options, self.levels
        shown = [self.name, *(options or ()), *(levels or ())]
        if (
            not all(isinstance(one, str) and one.strip() for one in (self.wording, *shown))
            or not all(meaning is None or isinstance(meaning, str) for meaning in (options or {}).values())
            or not all(one.isprintable() for one in shown)
            or (options is not None and (levels is not None or len(options) < FEWEST))
            or not (levels is None or (is_list(levels) and FEWEST <= len(levels) <= MOST_LEVELS))
            or len(set(levels or ())) < len(levels or ())
        ):
            raise WrongInputError(text("given.bad_question", name=self.name, most=MOST_LEVELS))


@dataclass(frozen=True)
class Verdict:
    """The answer to one question: true for yes, the option chosen, or the score."""

    question: str
    answer: bool | str | float
    probabilities: dict[str, float]


@dataclass(frozen=True)
class Decisions:
    """What a decision model answered, in the order of the questions."""

    verdicts: Sequence[Verdict]
    cost: Decimal | None = None
    """In dollars, if that was told."""


# From this probability on, the answer is yes.
YES = 0.5


def as_sent(question: Question) -> dict[str, object]:
    if question.options is not None:
        return {"type": "choice", "instructions": question.wording, "criteria": dict(question.options)}
    if question.levels is not None:
        return {"type": "score", "instructions": question.wording, "criteria": list(question.levels)}
    return {"type": "noul", "instructions": question.wording}


def asked(about: str, questions: Sequence[Question]) -> dict[str, object]:
    """The text and the questions about it, as every engine takes them."""
    return {"state": about, "questions": {question.name: as_sent(question) for question in questions}}


def number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value) or value < 0:
        raise TypeError
    return float(value)


def verdict(question: Question, told: dict[str, Any]) -> Verdict:
    """The engine's answer to the question; an answer of another form raises, as in every provider."""
    if question.options is not None:
        shares = {name: number(told["probabilities"][name]) for name in question.options}
        if told["choice"] not in shares:
            raise LookupError
        return Verdict(question.name, told["choice"], shares)
    if question.levels is not None:
        shares = {
            level: number(told["probabilities"][str(place)]) for place, level in enumerate(question.levels)
        }
        return Verdict(question.name, number(told["score"]), shares)
    yes = number(told["noul"])
    return Verdict(question.name, yes >= YES, {"yes": yes, "no": 1 - yes})
