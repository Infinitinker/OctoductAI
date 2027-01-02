"""The models with which llama.cpp reads a text aloud, and what each takes beside the text.

Each is known by the kind that its projector names. What is listed here is what the documentation of llama.cpp
says of that kind (`docs/multimodal/tts.md`): the program itself refuses what a model does not take, or takes
no notice of it. A kind that makes songs, or that only answers in a live connection, is not here.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from octoductai.contract.model_settings import SEED, Form, Setting
from octoductai.providers.llamacpp.gguf import Described

SPEED = Setting("speed", Form.NUMBER, least=0.25, most=4)
WARMTH = Setting("temperature", Form.NUMBER, least=0, most=2)
STEPS = Setting("flow_steps", Form.WHOLE, least=2, most=32)
CHANCE = Setting(SEED, Form.WHOLE, least=0, most=2**31 - 1)
# The template that turns a text into the sounds of a model, for one that reads only those.
SOUNDS = "tokenizer.chat_template.tts"


@dataclass(frozen=True)
class Kind:
    """What the documentation says of one kind of model."""

    languages: tuple[str, ...] = ()
    """Those that `lang` takes, for a kind that has to be told."""
    takes: tuple[Setting, ...] = ()
    needs_voice: bool = True
    """Whether it says hardly anything without a voice, so that one with none in its file is left out."""
    voices: tuple[str, ...] = ()
    """Those that every model of the kind has, which its file does not name."""
    first_letters: str = ""
    """How the voices begin that read a text; the others read only sounds that are written out."""
    needs_sounds: bool = False
    writes: bool = False
    """Whether it answers with text too."""


KINDS = {
    "qwen3tts_gen": Kind(("de", "en", "es", "fr", "it", "ja", "ko", "pt", "ru", "zh"), (WARMTH,)),
    "pockettts_gen": Kind(takes=(WARMTH,)),
    "soprano": Kind(takes=(WARMTH,), needs_voice=False),
    "lfm3a_gen": Kind(
        (
            *("ar", "da", "de", "el", "en", "en-gb", "es", "fi", "fr", "he", "it", "ja", "ko", "nl", "pl"),
            *("pt", "sv", "tr", "zh"),
        ),
        (WARMTH,),
        voices=("female", "male"),
        writes=True,
    ),
    "chatterbox": Kind(takes=(WARMTH,)),
    "drama3_gen": Kind(takes=(WARMTH,), needs_voice=False),
    "zonos3_gen": Kind(
        ("de", "en", "es", "fr", "it", "ja", "pt", "zh"),
        (WARMTH, SPEED, Setting("loudness", Form.NUMBER, least=-70, most=0)),
    ),
    "fish_s2_gen": Kind(needs_voice=False),
    "kokoro": Kind(("en-gb", "en-us"), (SPEED,), first_letters="ab", needs_sounds=True),
    "tiny_voca": Kind(takes=(SPEED,), voices=("F2", "M2"), needs_sounds=True),
    "voxcpm2_gen": Kind(
        takes=(WARMTH, STEPS, Setting("cfg_scale", Form.NUMBER, least=0, most=10)), needs_voice=False
    ),
    "reverb_gen": Kind(("de", "en", "es", "fr", "it", "pl", "pt"), (SPEED, STEPS)),
}


@dataclass(frozen=True)
class Speech:
    """How one model reads aloud: its settings, and whether it answers with text too."""

    settings: tuple[Setting, ...]
    writes: bool


def voices_of(projector: Described) -> list[str]:
    """The voices in the file. One may have more than one tensor, whose names then begin with the voice's."""
    prefix = "voice."
    names = sorted(name.removeprefix(prefix) for name in projector.tensors if name.startswith(prefix))
    return [name for name in names if not any(name.startswith(f"{other}.") for other in names)]


def kind_of(fields: Mapping[str, object]) -> Kind | None:
    named = fields.get("clip.projector_type") or fields.get("clip.gen.audio.projector_type")
    return KINDS.get(str(named))


def speech_of(projector: Described, model: Described) -> Speech | None:
    """How the model reads aloud with its projector; None when it does not, or not here."""
    kind = kind_of(projector.fields)
    family = model.fields.get("general.architecture")
    # `llama-server` does not serve one that runs twice at once, as Chatterbox for many languages does.
    if not kind or model.fields.get(f"{family}.classifier_free_guidance"):
        return None
    if kind.needs_sounds and SOUNDS not in model.fields:
        return None
    found = [*kind.voices, *voices_of(projector)]
    voices = [one for one in found if one[0] in (kind.first_letters or one)]
    if kind.needs_voice and not voices:
        return None
    usual = projector.fields.get("clip.gen.audio.default_voice")
    settings = [*kind.takes, CHANCE]
    if kind.languages:
        settings.insert(0, Setting("lang", Form.OPTION, options=kind.languages))
    if voices:
        own = usual if usual in voices else None
        settings.insert(0, Setting("voice", Form.OPTION, own, options=tuple(voices)))
    return Speech(tuple(settings), kind.writes)
