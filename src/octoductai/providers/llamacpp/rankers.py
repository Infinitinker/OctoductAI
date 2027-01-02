"""The models on the disk that rank texts, each known by what its file says of itself."""

import os
from dataclasses import dataclass
from pathlib import Path

from octoductai.contract.endpoint import Endpoint, models_name
from octoductai.contract.errors import EngineError
from octoductai.providers.llamacpp import gguf
from octoductai.texts import text

# What the file of a model for ranking says of how it makes one result of a text.
RANKS = 4
# The tensor that gives the score. A conversion without it scores everything near zero.
SCORES = "cls.output.weight"
# What a model with no length of its own in its file is taken to read.
USUAL_LENGTH = 512


@dataclass(frozen=True)
class Ranker:
    """A model for ranking, and how many tokens it reads at once."""

    path: Path
    length: int


def usual_folder() -> Path:
    """Where the programs of Hugging Face keep what they download, by the same variables as theirs."""
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    home = Path(os.environ.get("HF_HOME") or cache / "huggingface")
    return Path(os.environ.get("HF_HUB_CACHE") or home / "hub")


def ranker(path: Path) -> Ranker | None:
    """The model of a file, if it ranks.

    One that tells two or more classes apart has the same tensor, and says nothing of ranking.
    """
    told = gguf.read(path)
    if not told or SCORES not in told.tensors:
        return None
    family = told.fields.get("general.architecture")
    kind = told.fields.get(f"{family}.pooling_type")
    classes = told.fields.get(f"{family}.classifier.output_labels")
    if kind != RANKS and (kind is not None or classes != 1):
        return None
    length = told.fields.get(f"{family}.context_length")
    return Ranker(path, length if isinstance(length, int) else USUAL_LENGTH)


def rankers(endpoint: Endpoint, name: str | None = None) -> dict[str, Ranker]:
    """The models for ranking by the names of their files, or just the one of this name.

    Of two with the same name it is the newer.
    """
    named = endpoint.program.models if endpoint.program else ""
    folder = Path(named).expanduser() if named else usual_folder()
    if named and not folder.is_dir():
        raise EngineError(text("llamacpp.no_folder", path=folder, setting=models_name(endpoint.provider)))
    files = [path for path in folder.rglob("*.gguf") if path.is_file() and path.stem.isprintable()]
    chosen = [path for path in files if name in {None, path.stem}]
    found = {path.stem: ranker(path) for path in sorted(chosen, key=lambda path: path.stat().st_mtime)}
    return {stem: one for stem, one in sorted(found.items()) if one}
