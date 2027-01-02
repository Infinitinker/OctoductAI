"""The models on the disk, each known by what its file says of itself, and by the projector that goes with it.

A projector is a file beside a model, with which it reads pictures and sounds or makes speech. What cannot be
told for sure is left out of the list, never guessed.
"""

import os
import re
import shutil
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from octoductai.contract.endpoint import Endpoint, models_name
from octoductai.contract.errors import EngineError
from octoductai.contract.model_settings import Setting
from octoductai.contract.prompts import PICTURE, SOUND, VIDEO
from octoductai.contract.provider import DECISION, EMBEDDING, RANKING, READS, SPEECH, TEXT, TRANSCRIPT
from octoductai.providers.llamacpp import gguf
from octoductai.providers.llamacpp.gguf import Described
from octoductai.providers.llamacpp.speech import speech_of
from octoductai.texts import text

# How a model makes one result of a text, by the numbers in its file: for an embedding in one of three ways.
EMBEDS = {1, 2, 3}
RANKS = 4
# The tensor that gives the score of a ranking. A conversion without it scores everything near zero.
SCORES = "cls.output.weight"
# The tensors that every model for text has: one for its words, and its first layer.
WORDS, LAYER = "token_embd.weight", "blk.0."
# The decision models that `llama-server` knows. Left out is one that has a question of its own.
DECIDES = {
    *("openjev", "lev", "kev", "nimble", "laya", "clef", "pplx-decider", "vllm-decision2", "vllm-d3"),
    *("lfm2-d1", "lfm2-d1-omni", "h2o-lightning", "nvidia-nemotron-decision", "lfm3-d1", "lfm3-d1-omni"),
    *("cloudflare-clef-omni", "granite-switch"),
}
# The one of these that answers with text too.
WRITES_TOO = "granite-switch"
PROJECTOR = "clip"
# What a model with no length of its own in its file is taken to read.
USUAL_LENGTH = 512
# A model in several files: what follows its name in each of them.
PART = re.compile(r"-(\d{5})-of-(\d{5})$")
# The folder of one version of a model, in the cache of Hugging Face.
VERSIONS = "snapshots"
# The programs with which `llama-server` reads a video, and a picture in WebP.
VIDEO_READERS = ("ffmpeg", "ffprobe")

type Read = Callable[[Path], Described | None]


@dataclass(frozen=True)
class OnDisk:
    """A model that is whole on the disk, and what it can do."""

    path: Path
    """Its file, or the first of them."""
    can: tuple[str, ...]
    length: int
    """How many tokens it reads at once."""
    size: int
    """The bytes of all its files."""
    projector: Path | None = None
    speaks: tuple[Setting, ...] = ()
    """The settings of a model that reads aloud."""


def usual_folder() -> Path:
    """Where the programs of Hugging Face keep what they download, by the same variables as theirs."""
    cached = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    home = Path(os.environ.get("HF_HOME") or cached / "huggingface")
    return Path(os.environ.get("HF_HUB_CACHE") or home / "hub")


def reads_videos() -> bool:
    """Whether `llama-server` finds what it reads a video with."""
    return all(map(shutil.which, VIDEO_READERS))


def parts_of(path: Path) -> list[Path]:
    """The files of the model, in their order; none for a name that counts none."""
    if not (found := PART.search(path.stem)):
        return [path]
    name, count = path.stem[: found.start()], found[2]
    return [path.with_name(f"{name}-{number + 1:05}-of-{count}{path.suffix}") for number in range(int(count))]


def name_of(path: Path) -> str:
    return PART.sub("", path.stem)


def kinds_of(told: Described, tensors: Collection[str]) -> tuple[str, ...]:
    """The kinds of result that the model gives by itself, without a projector."""
    family = told.fields.get("general.architecture")
    pooling = told.fields.get(f"{family}.pooling_type")
    decides = told.fields.get(f"{family}.decision.type")
    classes = told.fields.get(f"{family}.classifier.output_labels")
    writes = (
        not pooling
        and classes is None
        and WORDS in tensors
        and isinstance(told.fields.get("tokenizer.chat_template"), str)
        and told.fields.get(f"{family}.attention.causal") is not False
        and any(name.startswith(LAYER) for name in tensors)
    )
    if decides is not None:
        both = writes and decides == WRITES_TOO
        return (TEXT, DECISION) if both else (DECISION,) if decides in DECIDES else ()
    if SCORES in tensors and (pooling == RANKS or (pooling is None and classes == 1)):
        return (RANKING,)
    # One that tells classes apart, which nothing here asks for.
    if classes is not None or any(name.startswith("cls.") for name in tensors):
        return ()
    if pooling in EMBEDS and WORDS in tensors:
        return (EMBEDDING,)
    return (TEXT,) if writes else ()


def is_projector(told: Described | None) -> bool:
    return told is not None and told.fields.get("general.architecture") == PROJECTOR


def is_model(told: Described) -> bool:
    """Whether the file begins a model. Of several files only the first says what model they are.

    A helper of a model, which guesses its next words, has none of its own.
    """
    named = told.fields.get("general.architecture") not in {None, PROJECTOR}
    return named and (WORDS in told.tensors or "split.count" in told.fields)


def make_of(told: Described) -> tuple[object, ...]:
    """What all the files of one model share, whatever their quantization."""
    family = told.fields.get("general.architecture")
    return family, *(told.fields.get(f"{family}.{name}") for name in ("embedding_length", "block_count"))


def together(path: Path, files: Sequence[Path]) -> list[Path]:
    """The files that belong together: those of one version in the cache, or those of one folder."""
    parts = path.parts
    if VERSIONS in parts[:-2]:
        version = Path(*parts[: parts.index(VERSIONS) + 2])
        return [one for one in files if one.is_relative_to(version)]
    return [one for one in files if one.parent == path.parent]


def projectors(path: Path, files: Sequence[Path], read: Read) -> tuple[list[tuple[Path, Described]], bool]:
    """The projectors that may be the model's, the best first, and whether they surely are.

    They are where all the models beside them are the same one, in whatever quantization. Of several the best
    is the one nearest to the model, and then the largest.
    """
    near = [(one, told) for one in together(path, files) if (told := read(one))]
    found = [(one, told) for one, told in near if is_projector(told) and path.is_relative_to(one.parent)]
    found.sort(key=lambda one: (len(one[0].parts), one[0].stat().st_size), reverse=True)
    return found, len({make_of(told) for _, told in near if is_model(told)}) == 1


def senses(projector: Described) -> list[str]:
    """What a model that answers does with the projector, by the names in `provider`."""
    sees, hears = (projector.fields.get(f"clip.has_{one}_encoder") is True for one in ("vision", "audio"))
    reads = {PICTURE: sees, VIDEO: sees and reads_videos(), SOUND: hears}
    # One that answers and hears writes down what it hears.
    return [*([TRANSCRIPT] if hears else []), *(READS[kind] for kind, does in reads.items() if does)]


def on_disk(path: Path, files: Sequence[Path], read: Read) -> OnDisk | None:
    """The model of a file, None for one that is not whole, or of which nobody can tell what it does."""
    parts = parts_of(path)
    told = [one for part in parts if (one := read(part))]
    if len(told) < len(parts) or is_projector(told[0]):
        return None
    first = told[0]
    can = [*kinds_of(first, {name for one in told for name in one.tensors})]
    found, sure = projectors(path, files, read)
    beside, seen = found[0] if found and sure else (None, None)
    speech = None
    if any(one.fields.get("clip.has_gen_audio_encoder") for _, one in found):
        # A model that only speaks, or sings, looks by itself like one that writes.
        speech = speech_of(seen, first) if seen else None
        can = [TEXT] if TEXT in can and speech and speech.writes else []
    projector = beside if speech else None
    if TEXT in can and seen and (does := senses(seen)):
        can, projector = [*can, *does], beside
    if speech:
        can.append(SPEECH)
    if not can:
        return None
    length = first.fields.get(f"{first.fields.get('general.architecture')}.context_length")
    return OnDisk(
        path,
        tuple(can),
        length if isinstance(length, int) else USUAL_LENGTH,
        sum(one.stat().st_size for one in (*parts, *([projector] if projector else []))),
        projector,
        speech.settings if speech else (),
    )


def models_on_disk(endpoint: Endpoint, name: str | None = None) -> dict[str, OnDisk]:
    """The models by the names of their files, or just the one of this name; of two it is the newer."""
    named = endpoint.program.models if endpoint.program else ""
    folder = Path(named).expanduser() if named else usual_folder()
    if named and not folder.is_dir():
        raise EngineError(text("llamacpp.no_folder", path=folder, setting=models_name(endpoint.provider)))
    files = [path for path in folder.rglob("*.gguf") if path.is_file() and path.stem.isprintable()]
    first = [path for path in files if name in {None, name_of(path)} and parts_of(path)[:1] == [path]]
    read = cache(gguf.read)
    found = {name_of(path): model for path in sorted(first, key=age) if (model := on_disk(path, files, read))}
    return dict(sorted(found.items()))


def age(path: Path) -> float:
    return path.stat().st_mtime
