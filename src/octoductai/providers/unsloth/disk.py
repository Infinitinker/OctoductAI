"""The models that Unsloth Desktop has on the disk, whole, so that none has to be downloaded."""

from typing import Any
from urllib.parse import urlencode

from octoductai.asking.http import ask
from octoductai.contract.answers import Model
from octoductai.contract.endpoint import Endpoint
from octoductai.contract.errors import EngineError
from octoductai.contract.prompts import PICTURE, SOUND, VIDEO
from octoductai.contract.provider import (
    DECISION,
    EMBEDDING,
    FROM,
    READS,
    SPEECH,
    TEXT,
    TRANSCRIPT,
    WITHOUT_PROMPT,
)
from octoductai.texts import text


def full_name(listed: dict[str, Any]) -> str:
    """The name of a model in a list of the app, with its quantization where the list tells that."""
    name: str = listed["id"]
    quant = f":{listed['quant']}" if listed.get("quant") else ""
    return name.removesuffix(quant) + quant


def readable(endpoint: Endpoint, models: list[dict[str, Any]]) -> dict[str, tuple[str, ...]]:
    """What each text model reads besides a prompt, by its name in the list.

    The app tells that it reads sounds and videos only of the model that it has loaded.
    """
    told = ask(endpoint, "/api/inference/status") if any(one["loaded"] for one in models) else {}
    of_loaded = {SOUND: told.get("has_audio_input"), VIDEO: told.get("has_video_input")}
    found = {}
    for model in models:
        reads = {PICTURE: model["capabilities"].get("vision"), **(of_loaded if model["loaded"] else {})}
        found[model["id"]] = tuple(READS[kind] for kind, does in reads.items() if does)
    return found


def text_models(endpoint: Endpoint) -> list[tuple[str, Model]]:
    """The text models that are whole on the disk, each with its full name.

    One with several quantizations is listed by its plain name and once more for each of them, so two may
    share a full name. The app's list also names models it has only a part of, whose load would download the
    rest; connected models of other services, which have no `loaded`; and models for sound, which have no
    `capabilities` and are in `sound_models`.
    """
    listed = ask(endpoint, "/v1/models")["data"]
    on_disk = ask(endpoint, "/api/models/local")["models"]
    in_part = {model["id"] for model in on_disk if model["partial"]}
    kept = [
        model
        for model in listed
        if "loaded" in model and "capabilities" in model and model["id"] not in in_part
    ]
    reads = readable(endpoint, kept)
    return [(full_name(model), Model(model["id"], (TEXT, *reads[model["id"]]))) for model in kept]


TRANSCRIBERS = "/api/inference/audio/stt/status"


def transcribers(told: dict[str, Any]) -> list[dict[str, Any]]:
    """The parts of the app that write down what is said, each with what it has on the disk and loaded."""
    return [part for part in told.values() if isinstance(part, dict) and "loaded_model" in part]


def sound_models(endpoint: Endpoint) -> list[Model]:
    """The models that read a text aloud in a voice of their own, or write down what is said.

    One that reads aloud only in a voice that it copies is none of these. The app lists the loaded one once
    more, by the part of its name that others have too. A request for a transcript loads its model by
    itself, so that one has to be on the disk.
    """
    listed = ask(endpoint, "/v1/models")["data"]
    on_disk = {
        name for part in transcribers(ask(endpoint, TRANSCRIBERS)) for name in part["downloaded_models"]
    }
    found = []
    for model in listed:
        name, does = model["id"], model.get("audio_workflows", ())
        if "loaded" not in model or any(other["id"].startswith(f"{name}/") for other in listed):
            continue
        if "speak" in does:
            found.append(Model(name, (SPEECH,)))
        elif "transcribe" in does and name in on_disk:
            found.append(Model(name, (TRANSCRIPT, FROM[SOUND], WITHOUT_PROMPT)))
    return found


def embedder(endpoint: Endpoint) -> Model | None:
    """The app's one model for embeddings, if it is whole on the disk; a request would load or fetch it."""
    name = ask(endpoint, "/api/settings/embedding-model")["embedding_model"]
    found = ask(endpoint, f"/api/settings/embedding-model/resolve?{urlencode({'model': name})}")
    here = found["cached"] and found["backend"] != "connection"
    return Model(name, (EMBEDDING,)) if here else None


def decision_model(endpoint: Endpoint, name: str) -> Model | None:
    """The decision model of this name, if it is whole on the disk: a request for another would download it.

    One of the app's connections to other services is none of these: it would take the work elsewhere.
    """
    settings = ask(endpoint, "/api/settings/systemone")
    if name not in {model["name"] for model in settings["models"]}:
        return None
    if not settings["enabled"]:
        raise EngineError(text("engine.decisions_off"))
    plan = ask(endpoint, f"/api/settings/systemone/resolve?{urlencode({'model': name})}")
    return Model(name, (DECISION,)) if plan["cached"] is True else None


def file_of(endpoint: Endpoint, name: str) -> str:
    """The path of the model's file, the only form of a model that is sure to load without a download."""
    listed, *_ = (one for one in ask(endpoint, "/v1/models")["data"] if name in {one["id"], full_name(one)})
    quant = listed.get("quant") or ""
    asked = urlencode({"repo_id": name.removesuffix(f":{quant}"), "variant": quant})
    path: str = ask(endpoint, f"/api/models/cached-model-path?{asked}")["path"]
    if not path.lower().endswith(".gguf"):
        raise EngineError(text("engine.no_file"))
    return path


def speech_folder(endpoint: Endpoint, name: str) -> str:
    """Where the files of a model for speech are."""
    path: str = ask(endpoint, f"/api/models/cached-model-path?{urlencode({'repo_id': name})}")["path"]
    return path


def speech_file(endpoint: Endpoint, folder: str) -> str:
    """The file in the folder that the app would load."""
    path: str = ask(endpoint, "/v1/validate", {"model_path": folder})["identifier"]
    return path
