"""unsloth: what its answers become, and which decision models it has."""

import pytest
from asked import endpoint, models, status
from stand_in_engine import LOCAL_KEY, Engine

from switcherooai.asking.waiting import ask_each
from switcherooai.contract.answers import Model, State
from switcherooai.contract.errors import EngineError
from switcherooai.providers.unsloth import decision_model


def test_unsloth(unsloth: Engine) -> None:
    asked = [endpoint("unsloth", unsloth, LOCAL_KEY)]
    assert ask_each(asked, status, 10) == [
        State("2026.12.1", ("maker/whole-GGUF", "judge-1b", "maker/painter"))
    ]
    # Not the one that is on the disk in part, the one for sound, the connected one, nor `judge-9b`.
    assert ask_each(asked, models, 10) == [
        [
            Model("maker/whole-GGUF", ("text", "images")),
            Model("maker/plain-GGUF", ("text",)),
            Model("judge-1b", ("decisions",)),
        ]
    ]
    assert {authorization for _, authorization in unsloth.asked} == {f"Bearer {LOCAL_KEY}"}


def test_decision_models_of_unsloth(unsloth: Engine) -> None:
    unsloth.answers["/api/settings/systemone/resolve"] = {"cached": True}
    own = endpoint("unsloth", unsloth)
    found = decision_model(own, "judge-9b")
    assert found
    assert found.can == ("decisions",)
    unsloth.answers["/api/settings/systemone/resolve"] = {"cached": False}
    assert decision_model(own, "judge-9b") is None
    assert decision_model(own, "connection:elsewhere") is None
    unsloth.answers["/api/settings/systemone"] = {"enabled": False, "models": [], "loaded_model": None}
    with pytest.raises(EngineError, match="Turn its Decision API on"):
        decision_model(own, "judge-9b")
