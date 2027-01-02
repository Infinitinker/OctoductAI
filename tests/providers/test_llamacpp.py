"""llama.cpp: which files on the disk are models for ranking."""

import os
from pathlib import Path

import pytest
from stand_in_llama import RANKS, TENSORS, gguf

from octoductai.contract.endpoint import HERE, Endpoint, Program
from octoductai.providers.llamacpp.rankers import rankers, usual_folder

OTHER = {"general.architecture": "tiny", "tiny.context_length": 2048}


def found_in(folder: Path, name: str | None = None) -> list[str]:
    return [*rankers(Endpoint("llamacpp", 1, HERE, program=Program("any", models=str(folder))), name)]


@pytest.mark.parametrize(
    ("content", "ranks"),
    [
        (gguf(RANKS, TENSORS), True),
        # One class and no word of how it makes a result: an older kind of ranker.
        (gguf(OTHER | {"tiny.classifier.output_labels": ["LABEL_0"]}, TENSORS), True),
        # A model that tells classes apart, and one that only looks like a ranker by its tensor.
        (gguf(OTHER | {"tiny.classifier.output_labels": ["good", "bad"]}, TENSORS), False),
        (gguf(RANKS | {"tiny.pooling_type": 3}, TENSORS), False),
        # A conversion that left the scores out, and a model for text.
        (gguf(RANKS, TENSORS[:1]), False),
        (gguf(OTHER, TENSORS[:1]), False),
        # Cut off, in its last tensor or before, and no GGUF at all.
        (gguf(RANKS, TENSORS, rest=0), False),
        (gguf(RANKS, TENSORS)[:150], False),
        (b"GGUF", False),
        (b"", False),
        (b"a text that somebody named so", False),
        (b"GGUF" + b"\xff" * 200, False),
    ],
)
def test_a_ranker_is_known_by_what_its_file_says(tmp_path: Path, content: bytes, ranks: bool) -> None:  # noqa: FBT001 - a case of the table
    (tmp_path / "model.gguf").write_bytes(content)
    assert found_in(tmp_path) == (["model"] if ranks else [])


def test_the_folders_below_count_and_the_newer_of_two(tmp_path: Path) -> None:
    for number, folder in enumerate(("new", "old")):
        place = tmp_path / folder / "snapshots"
        place.mkdir(parents=True)
        (place / "one.gguf").write_bytes(gguf(RANKS | {"tiny.context_length": 100 + number}, TENSORS))
        os.utime(place / "one.gguf", (1000 - number, 1000 - number))
    (tmp_path / "another.gguf").write_bytes(gguf(RANKS, TENSORS))
    (tmp_path / "half.gguf.incomplete").write_bytes(gguf(RANKS, TENSORS))
    assert found_in(tmp_path) == ["another", "one"]
    assert found_in(tmp_path, "one") == ["one"]
    assert found_in(tmp_path, "half") == []
    endpoint = Endpoint("llamacpp", 1, HERE, program=Program("any", models=str(tmp_path)))
    assert rankers(endpoint)["one"].length == 100


def test_the_usual_folder_is_the_one_of_hugging_face(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in ("HF_HUB_CACHE", "HF_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    assert usual_folder() == Path.home() / ".cache" / "huggingface" / "hub"
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    assert usual_folder() == tmp_path / "hub"
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "other"))
    assert usual_folder() == tmp_path / "other"
