"""What the commands print: lines for the user, or JSON for programs."""

import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from textwrap import shorten

from octoductai.contract.answers import End, Made, Model, State
from octoductai.contract.decisions import Decisions, Verdict
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError, Part, ToldError
from octoductai.contract.model_settings import Form, Setting
from octoductai.contract.model_settings import described as takes
from octoductai.jobs import Place
from octoductai.texts import text

# How much of a text is shown where it is only named.
WIDEST = 60
# What the command line calls each part of a job.
OPTIONS = {
    Part.MODEL: "`--model`",
    Part.MODELS: text("command.models"),
    Part.PROVIDER: "`--provider`",
    Part.SIZE: "`--size`",
    Part.SEED: "`--seed`",
    Part.INPUT: "`--input`",
    Part.PROMPT: text("command.prompt"),
    Part.SETTING: "`--set`",
    Part.DOLLARS: "`--max-cost`",
    Part.ANY_PRICE: "`--no-cap`",
    Part.TOKENS: "`--max-tokens`",
}


def provider_name(endpoint: Endpoint, among: Sequence[Endpoint]) -> str:
    """The provider, with the endpoint's number where the provider has more than one."""
    several = sum(other.provider == endpoint.provider for other in among) > 1
    return f"{endpoint.provider} {endpoint.number}" if several else endpoint.provider


def problem(error: ToldError) -> str:
    """What is wrong, with the options that its advice is about."""
    options = ", ".join(OPTIONS[part] for part in error.parts)
    return text("command.with_options", problem=error, options=options) if options else str(error)


def in_json(content: object) -> str:
    return json.dumps(content, ensure_ascii=False, indent=2)


def described(state: State) -> str:
    """What the engine told: its version, the models in its memory, its queue."""
    parts = [text("status.version", version=state.version) if state.version else text("status.answers")]
    if state.loaded is not None:
        parts.append(text("status.loaded", models=", ".join(state.loaded) or text("status.nothing")))
    if state.queue:
        parts.append(text("status.queue", running=state.queue.running, waiting=state.queue.waiting))
    return ", ".join(parts)


def status_lines(answers: Sequence[tuple[Endpoint, State | EngineError | None]]) -> str:
    """A line for each endpoint; None stands for one that was not asked."""
    endpoints = [endpoint for endpoint, _ in answers]
    lines = []
    for endpoint, state in answers:
        if state is None:
            told = text("status.not_asked", provider=endpoint.provider)
        else:
            told = str(state) if isinstance(state, EngineError) else described(state)
        name = provider_name(endpoint, endpoints)
        lines.append(text("status.line", name=name, address=endpoint.shown, told=told))
    return "\n".join(lines)


def status_json(answers: Sequence[tuple[Endpoint, State | EngineError | None]]) -> str:
    """The same for programs: `answers` is null, and so is everything after it, for one that was not asked."""
    return in_json(
        [
            {
                "provider": endpoint.provider,
                "endpoint": endpoint.number,
                "address": endpoint.shown,
                "answers": None if state is None else isinstance(state, State),
                **asdict(state if isinstance(state, State) else State()),
                "problem": str(state) if isinstance(state, EngineError) else None,
            }
            for endpoint, state in answers
        ]
    )


def model_lines(found: Sequence[tuple[Endpoint, Model]], endpoints: Sequence[Endpoint]) -> str:
    """A line for each model: the name a command takes, what it can do, and where, if that is not plain."""
    names = [f"{endpoint.provider}:{model.name}" for endpoint, model in found]
    width = max(map(len, names), default=0)
    lines = []
    for name, (endpoint, model) in zip(names, found, strict=True):
        line = f"{name:<{width}}  {', '.join(model.can)}"
        if provider_name(endpoint, endpoints) != endpoint.provider:
            line += "  " + text("models.endpoint", number=endpoint.number)
        if model.elsewhere:
            line += "  " + text("models.elsewhere", host=model.elsewhere)
        lines.append(line)
    return "\n".join(lines)


def model_json(found: Sequence[tuple[Endpoint, Model]]) -> str:
    return in_json(
        [
            {
                "name": f"{endpoint.provider}:{model.name}",
                "can": model.can,
                "provider": endpoint.provider,
                "endpoint": endpoint.number,
                # Where its work goes, null for a model that runs on this computer.
                "elsewhere": model.elsewhere or (None if endpoint.local else endpoint.host),
            }
            for endpoint, model in found
        ]
    )


def in_one_line(written: str) -> str:
    """A text where it is only named: a long one is cut off."""
    plain = "".join(one if one.isprintable() else " " for one in written)
    return shorten(plain, WIDEST, placeholder=" …")


def yes_or_no(*, yes: bool) -> str:
    return text("answer.yes") if yes else text("answer.no")


def own_value(setting: Setting) -> str:
    """The model's own value as a command takes it, a long text cut off; nothing when it tells none."""
    if setting.own is None:
        return ""
    if isinstance(setting.own, bool):
        return yes_or_no(yes=setting.own)
    return in_one_line(str(setting.own)) or text("setting.empty")


def setting_lines(found: Sequence[Setting]) -> str:
    """A line for each setting: its name, what it takes, and the model's own value."""
    width = max(len(setting.name) for setting in found)
    lines = []
    for setting in found:
        line = f"{setting.name:<{width}}  {takes(setting)}"
        if own := own_value(setting):
            line += "  " + text("setting.own", value=own)
        lines.append(line)
    return "\n".join(lines)


def settings_json(where: Place, found: Sequence[Setting]) -> str:
    """The same for programs; null is what the model does not tell."""
    told = [
        {
            "name": setting.name,
            "form": setting.form.name.lower().replace("_", "-"),
            "own": setting.own,
            "least": setting.least,
            "most": setting.most,
            "step": setting.step if setting.form is Form.SIZE else None,
            "options": setting.options or None,
        }
        for setting in found
    ]
    return in_json({**ran_on(where), "settings": told})


def ran_on(where: Place) -> dict[str, object]:
    return {"model": f"{where.endpoint.provider}:{where.model}", "endpoint": where.endpoint.number}


def cost_of(job: Decisions | End | Made) -> float | None:
    """In dollars, and None, which is null in JSON, when the service told none."""
    return None if job.cost is None else float(job.cost)


def answer_json(where: Place, answer: str, end: End) -> str:
    """The whole answer."""
    return in_json({**ran_on(where), "answer": answer, "limited": end.limited, "cost": cost_of(end)})


def file_lines(files: Sequence[Path], made: Made) -> str:
    return "\n".join([*map(str, files), *made.texts])


def files_json(where: Place, files: Sequence[Path], made: Made) -> str:
    """The paths of the files, the texts beside them, and what else is known; null is what is not."""
    told = {"files": [str(file) for file in files], "texts": made.texts, "seed": made.seed}
    return in_json({**ran_on(where), **told, "cost": cost_of(made)})


def transcript_json(where: Place, said: str, made: Made) -> str:
    return in_json({**ran_on(where), "transcript": said, "cost": cost_of(made)})


def verdict_lines(verdicts: Sequence[Verdict]) -> str:
    """A line for each question, with its name where there are several."""
    lines = []
    for verdict in verdicts:
        chances = verdict.probabilities
        if isinstance(verdict.answer, bool):
            answer = yes_or_no(yes=verdict.answer)
            chances = {yes_or_no(yes=name == "yes"): share for name, share in chances.items()}
        else:
            answer = verdict.answer if isinstance(verdict.answer, str) else f"{verdict.answer:.2f}"
        shares = ", ".join(f"{name}: {share:.1%}" for name, share in chances.items())
        line = f"{answer} ({shares})"
        lines.append(f"{verdict.question}: {line}" if len(verdicts) > 1 else line)
    return "\n".join(lines)


def decisions_json(where: Place, told: Decisions) -> str:
    answers = [asdict(verdict) for verdict in told.verdicts]
    return in_json({**ran_on(where), "answers": answers, "cost": cost_of(told)})


def embedding_lines(made: Made) -> str:
    """A line for each text, in the order they were given, with its numbers between spaces."""
    return "\n".join(" ".join(map(str, numbers)) for numbers in made.numbers)


def embeddings_json(where: Place, made: Made) -> str:
    """On one line, since each text has hundreds of numbers."""
    return json.dumps(
        {**ran_on(where), "embeddings": made.numbers, "cost": cost_of(made)}, ensure_ascii=False
    )


def ranked(made: Made) -> list[tuple[int, float]]:
    """The place of each text in what was given, from 1, and its score: the best first."""
    return sorted(enumerate((score for [score] in made.numbers), start=1), key=lambda one: -one[1])


def ranking_lines(texts: Sequence[str], made: Made) -> str:
    """A line for each text: its score, its place in what was given, and how it begins."""
    lines = [(f"{score:.4f}", str(place), in_one_line(texts[place - 1])) for place, score in ranked(made)]
    score_width, place_width = (max(len(line[at]) for line in lines) for at in (0, 1))
    return "\n".join(
        f"{score:>{score_width}}  {place:>{place_width}}  {said}" for score, place, said in lines
    )


def ranking_json(where: Place, texts: Sequence[str], made: Made) -> str:
    found = [{"place": place, "score": score, "text": texts[place - 1]} for place, score in ranked(made)]
    return in_json({**ran_on(where), "ranking": found, "cost": cost_of(made)})
