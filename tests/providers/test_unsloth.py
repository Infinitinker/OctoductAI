"""unsloth: what its answers become, and which decision models it has."""

import pytest
from asked import endpoint, models, status
from stand_in_engine import LOCAL_KEY, Engine

from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import Model, State
from octoductai.contract.errors import EngineError
from octoductai.contract.provider import DECISION, TEXT
from octoductai.providers.unsloth import find
from octoductai.providers.unsloth.disk import decision_model, file_of
from octoductai.providers.unsloth.memory import check_loaded


def test_unsloth(unsloth: Engine) -> None:
    asked = [endpoint("unsloth", unsloth, LOCAL_KEY)]
    assert ask_each(asked, status, None, 10) == [
        State("2026.12.1", ("maker/whole-GGUF", "judge-1b", "maker/painter"))
    ]
    # Not the one that is on the disk in part, the connected one, the sound models that
    # neither read aloud in a voice of their own nor write down what is said, nor `judge-9b`.
    assert ask_each(asked, models, None, 10) == [
        [
            Model("maker/whole-GGUF", ("text", "reads-pictures")),
            Model("maker/plain-GGUF", ("text",)),
            Model("maker/sounds/reader-GGUF", ("speech",)),
            Model("maker/sounds/writer-GGUF", ("transcript", "from-a-sound", "without-a-prompt")),
            Model("judge-1b", ("decision",)),
            Model("maker/vectors", ("embedding",)),
        ]
    ]
    assert {authorization for _, authorization in unsloth.asked} == {f"Bearer {LOCAL_KEY}"}


def test_what_else_a_model_reads_is_told_of_the_loaded_one(unsloth: Engine) -> None:
    unsloth.answers["/api/inference/status"] = {"has_audio_input": True, "has_video_input": True}
    own = endpoint("unsloth", unsloth)
    texts = [model for model in models(own) if TEXT in model.can]
    assert texts == [
        Model("maker/whole-GGUF", ("text", "reads-pictures", "reads-sounds", "reads-videos")),
        Model("maker/plain-GGUF", ("text",)),
    ]


def test_a_text_model_has_the_name_that_status_shows_too(unsloth: Engine) -> None:
    own = endpoint("unsloth", unsloth)
    for name in ("maker/plain-GGUF", "maker/plain-GGUF:Q4"):
        assert find(own, name, TEXT) == Model(name, (TEXT,))
        # The path that a load takes is asked for with the two apart.
        assert file_of(own, name) == "/models/plain-Q4.gguf"
        assert unsloth.asked[-1][0].endswith("?repo_id=maker%2Fplain-GGUF&variant=Q4")
    for name in ("maker/plain-GGUF:Q8", "maker/whole-GGUF:Q4", "maker/in-part-GGUF", "maker/plain-GGUF:"):
        assert find(own, name, TEXT) is None


def test_a_model_with_several_quantizations_keeps_its_plain_name(unsloth: Engine) -> None:
    """The app lists it by its plain name, with the quantization it would take, and once more for each."""
    rows = [("maker/x-GGUF", "Q4"), ("maker/x-GGUF:Q4", "Q4"), ("maker/x-GGUF:Q8", "Q8")]
    unsloth.answers["/v1/models"] = {
        "data": [{"id": name, "loaded": False, "capabilities": {}, "quant": quant} for name, quant in rows]
    }
    own = endpoint("unsloth", unsloth)
    assert [model.name for model in models(own) if TEXT in model.can] == [name for name, _ in rows]
    for name, quant in rows:
        assert find(own, name, TEXT) == Model(name, (TEXT,))
        assert file_of(own, name) == "/models/plain-Q4.gguf"
        assert unsloth.asked[-1][0].endswith(f"?repo_id=maker%2Fx-GGUF&variant={quant}")


def test_only_a_chat_asks_which_text_model_is_loaded(unsloth: Engine) -> None:
    check_loaded(endpoint("unsloth", unsloth), "judge-9b", DECISION)
    assert unsloth.asked == []


def test_decision_models_of_unsloth(unsloth: Engine) -> None:
    unsloth.answers["/api/settings/systemone/resolve"] = {"cached": True}
    own = endpoint("unsloth", unsloth)
    found = decision_model(own, "judge-9b")
    assert found
    assert found.can == ("decision",)
    unsloth.answers["/api/settings/systemone/resolve"] = {"cached": False}
    assert decision_model(own, "judge-9b") is None
    assert decision_model(own, "connection:elsewhere") is None
    off = {"enabled": False, "models": [{"name": "judge-9b"}], "loaded_model": None}
    unsloth.answers["/api/settings/systemone"] = off
    with pytest.raises(EngineError, match="Turn its Decision API on"):
        decision_model(own, "judge-9b")
    # A model for something else is asked for as well, when what it can do is not known.
    assert decision_model(own, "maker/sounds/reader-GGUF") is None
