"""llama.cpp: what each file on the disk says that its model can do."""

import os
import shutil
from pathlib import Path

import pytest
from stand_in_llama import (
    DECIDES,
    HEARS,
    LAYERS,
    MEASURES,
    RANKS,
    SEES,
    SPEAKS,
    TENSORS,
    VOICES,
    WRITES,
    gguf,
)

from octoductai.contract.endpoint import HERE, Endpoint, Program
from octoductai.contract.prompts import PICTURE
from octoductai.providers import llamacpp
from octoductai.providers.llamacpp.files import VIDEO_READERS, OnDisk, models_on_disk, usual_folder

OTHER = {"general.architecture": "tiny", "tiny.context_length": 2048}
WRITER = gguf(WRITES, LAYERS)
SEER = gguf(SEES, ("v.weight",))
SPEAKER = gguf(SPEAKS, VOICES)


def found_in(folder: Path, name: str | None = None) -> dict[str, OnDisk]:
    return models_on_disk(Endpoint("llamacpp", 1, HERE, program=Program("any", models=str(folder))), name)


def can(folder: Path, name: str | None = None) -> dict[str, tuple[str, ...]]:
    return {one: model.can for one, model in found_in(folder, name).items()}


def put(folder: Path, **files: bytes) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / f"{name}.gguf").write_bytes(content)
    return folder


@pytest.fixture(autouse=True)
def no_video_readers(monkeypatch: pytest.MonkeyPatch) -> None:
    which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name: None if name in VIDEO_READERS else which(name))


@pytest.mark.parametrize(
    ("content", "kind"),
    [
        (gguf(RANKS, TENSORS), "ranking"),
        # A ranker that could answer a chat too, by its template, has no words to give.
        (gguf(WRITES | {"tiny.pooling_type": 4}, (*TENSORS, *LAYERS[1:])), "ranking"),
        # One class and no word of how it makes a result: an older kind of ranker.
        (gguf(OTHER | {"tiny.classifier.output_labels": ["LABEL_0"]}, TENSORS), "ranking"),
        (WRITER, "text"),
        (gguf(WRITES | {"tiny.pooling_type": 0}, LAYERS), "text"),
        (gguf(MEASURES, LAYERS), "embedding"),
        (gguf(OTHER | {"tiny.pooling_type": 3}, LAYERS), "embedding"),
        (gguf(DECIDES, LAYERS), "decision"),
        (gguf(OTHER | {"tiny.decision.type": "clef"}, LAYERS), "decision"),
        # It asks its own question, and one that nobody here has heard of.
        (gguf(OTHER | {"tiny.decision.type": "openbmb-minicpm-ocr-jev"}, LAYERS), None),
        (gguf(WRITES | {"tiny.decision.type": "newer"}, LAYERS), None),
        # A model that tells classes apart, and one that only looks like a ranker by its tensor.
        (gguf(OTHER | {"tiny.classifier.output_labels": ["good", "bad"]}, TENSORS), None),
        (gguf(RANKS | {"tiny.pooling_type": 3}, TENSORS), None),
        # A conversion that left the scores out.
        (gguf(RANKS, TENSORS[:1]), None),
        # No template of a chat, no words of its own, no layer, and one that fills gaps in a text.
        (gguf(OTHER, LAYERS), None),
        (gguf(WRITES, LAYERS[1:]), None),
        (gguf(WRITES, LAYERS[:1]), None),
        (gguf(WRITES | {"tiny.attention.causal": False}, LAYERS), None),
        # A projector is no model.
        (SEER, None),
        # Cut off, in its last tensor or before, and no GGUF at all.
        (gguf(RANKS, TENSORS, rest=0), None),
        (gguf(RANKS, TENSORS)[:150], None),
        (b"GGUF", None),
        (b"", None),
        (b"a text that somebody named so", None),
        (b"GGUF" + b"\xff" * 200, None),
    ],
)
def test_a_model_is_known_by_what_its_file_says(tmp_path: Path, content: bytes, kind: str | None) -> None:
    put(tmp_path, model=content)
    assert can(tmp_path) == ({"model": (kind,)} if kind else {})


def test_one_that_decides_may_answer_too(tmp_path: Path) -> None:
    put(tmp_path, model=gguf(WRITES | {"tiny.decision.type": "granite-switch"}, LAYERS))
    assert can(tmp_path) == {"model": ("text", "decision")}


def test_a_model_in_several_files_has_to_be_whole(tmp_path: Path) -> None:
    # The first has what the model says of itself, and may have no tensors.
    first = gguf(WRITES | {"split.no": 0, "split.count": 3}, ())
    others = [gguf({"split.no": place + 1}, (name,)) for place, name in enumerate(LAYERS)]
    names = [f"big-{number}-of-00003" for number in ("00001", "00002", "00003")]
    put(tmp_path, **dict(zip(names, [first, *others], strict=True)), mmproj=SEER)
    model = found_in(tmp_path)["big"]
    assert model.can == ("text", "reads-pictures")
    assert model.path.name == "big-00001-of-00003.gguf"
    assert model.size == sum(len(one) for one in (first, *others, SEER))
    assert [*can(tmp_path, "big")] == ["big"]
    (tmp_path / "big-00002-of-00003.gguf").unlink()
    assert can(tmp_path) == {}


@pytest.mark.parametrize("name", ["odd-00001-of-00000", "odd-00000-of-00000", "odd-00002-of-00001"])
def test_a_file_numbered_beyond_its_count_leaves_the_others_listed(tmp_path: Path, name: str) -> None:
    put(tmp_path, **{name: WRITER, "writer": WRITER})
    assert can(tmp_path) == {"writer": ("text",)}


@pytest.mark.parametrize(
    ("projector", "others"),
    [
        (SEER, ("reads-pictures",)),
        (gguf(HEARS, ("a.weight",)), ("transcript", "reads-sounds")),
        (gguf(SEES | HEARS, ("a.weight",)), ("transcript", "reads-pictures", "reads-sounds")),
    ],
)
def test_a_projector_says_what_the_model_reads(
    tmp_path: Path, projector: bytes, others: tuple[str, ...]
) -> None:
    put(tmp_path, model=WRITER, mmproj=projector)
    assert can(tmp_path) == {"model": ("text", *others)}


def test_videos_and_webp_need_the_programs_that_read_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(tmp_path, model=WRITER, mmproj=SEER)
    assert "webp" not in llamacpp.forms(PICTURE)
    monkeypatch.setattr(shutil, "which", lambda name: name)
    assert can(tmp_path) == {"model": ("text", "reads-pictures", "reads-videos")}
    assert "webp" in llamacpp.forms(PICTURE)


def test_a_projector_beside_two_models_belongs_to_neither(tmp_path: Path) -> None:
    put(tmp_path, model=WRITER, smaller=WRITER, mmproj=SEER)
    assert can(tmp_path) == dict.fromkeys(("model", "smaller"), ("text", "reads-pictures"))
    put(tmp_path, another=gguf(WRITES | {"tiny.embedding_length": 128}, LAYERS))
    assert can(tmp_path) == dict.fromkeys(("another", "model", "smaller"), ("text",))
    # Who might only speak or sing is not taken for one that answers.
    put(tmp_path, mmproj=SPEAKER)
    assert can(tmp_path) == {}


def test_the_nearest_and_the_largest_projector_is_taken(tmp_path: Path) -> None:
    version = tmp_path / "models--maker--one" / "snapshots" / "abc"
    put(version, far=gguf(SEES, ("v.weight",), rest=999))
    put(version / "Q4", model=WRITER, small=SEER, large=gguf(SEES, ("v.weight",), rest=99))
    put(version / "other", beside=gguf(SEES, ("v.weight",), rest=9999))
    taken = found_in(tmp_path)["model"].projector
    assert taken == version / "Q4" / "large.gguf"
    for name in ("small", "large"):
        (version / "Q4" / f"{name}.gguf").unlink()
    assert found_in(tmp_path)["model"].projector == version / "far.gguf"


@pytest.mark.parametrize(
    ("named", "tensors", "model", "kinds"),
    [
        ({}, VOICES, WRITER, ("speech",)),
        ({"clip.gen.audio.projector_type": "lfm3a_gen"}, (), WRITER, ("text", "speech")),
        ({"clip.projector_type": "soprano"}, (), WRITER, ("speech",)),
        # A voice is all that this kind knows of how to speak.
        ({}, ("a.gen.code.weight",), WRITER, None),
        # Songs, a live connection, and a kind that nobody here has heard of.
        ({"clip.gen.audio.projector_type": "yue2_gen"}, VOICES, WRITER, None),
        ({"clip.gen.audio.projector_type": "moshi_gen"}, VOICES, WRITER, None),
        ({"clip.gen.audio.projector_type": "newer"}, VOICES, WRITER, None),
        # It runs twice at once, which the program does not serve, and reads only what is turned into sounds.
        (
            {"clip.gen.audio.projector_type": "chatterbox"},
            VOICES,
            gguf(WRITES | {"tiny.classifier_free_guidance": True}, LAYERS),
            None,
        ),
        ({"clip.gen.audio.projector_type": "tiny_voca"}, (), WRITER, None),
    ],
)
def test_who_speaks_is_known_by_the_projector(
    tmp_path: Path,
    named: dict[str, object],
    tensors: tuple[str, ...],
    model: bytes,
    kinds: tuple[str, ...] | None,
) -> None:
    put(tmp_path, model=model, mmproj=gguf(SPEAKS | named, tensors or ("a.gen.weight",)))
    assert can(tmp_path) == ({"model": kinds} if kinds else {})


def test_one_that_reads_only_sounds_speaks_with_what_turns_words_into_them(tmp_path: Path) -> None:
    # As Kokoro has it: its own model fills gaps, and only the English voices get a text turned into sounds.
    told = OTHER | {"tiny.pooling_type": 0, "tiny.attention.causal": False}
    kokoro = SPEAKS | {"clip.gen.audio.projector_type": "kokoro", "clip.gen.audio.default_voice": "af_heart"}
    voices = ("voice.af_heart", "voice.bm_lewis", "voice.zm_yunxi")
    put(tmp_path, model=gguf(told, LAYERS), mmproj=gguf(kokoro, voices))
    assert can(tmp_path) == {}
    put(tmp_path, model=gguf(told | {"tokenizer.chat_template.tts": "{{ text }}"}, LAYERS))
    assert can(tmp_path) == {"model": ("speech",)}
    settings = {one.name: one for one in found_in(tmp_path)["model"].speaks}
    assert (settings["voice"].options, settings["voice"].own) == (("af_heart", "bm_lewis"), "af_heart")


def test_the_voices_are_those_in_the_file(tmp_path: Path) -> None:
    put(tmp_path, model=WRITER, mmproj=SPEAKER)
    settings = {one.name: one for one in found_in(tmp_path)["model"].speaks}
    assert (settings["voice"].options, settings["voice"].own) == (("anna", "ben"), "ben")
    assert "pl" in (settings["lang"].options)


def test_the_folders_below_count_and_the_newer_of_two(tmp_path: Path) -> None:
    for number, folder in enumerate(("new", "old")):
        place = put(tmp_path / folder, one=gguf(RANKS | {"tiny.context_length": 100 + number}, TENSORS))
        os.utime(place / "one.gguf", (1000 - number, 1000 - number))
    put(tmp_path, another=gguf(RANKS, TENSORS))
    (tmp_path / "half.gguf.incomplete").write_bytes(gguf(RANKS, TENSORS))
    assert [*found_in(tmp_path)] == ["another", "one"]
    assert [*found_in(tmp_path, "one")] == ["one"]
    assert found_in(tmp_path, "half") == {}
    assert found_in(tmp_path)["one"].length == 100


def test_the_usual_folder_is_the_one_of_hugging_face(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("HF_HUB_CACHE", "HF_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    assert usual_folder() == Path.home() / ".cache" / "huggingface" / "hub"
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    assert usual_folder() == tmp_path / "hub"
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "other"))
    assert usual_folder() == tmp_path / "other"
