"""ollama: what its answers become."""

import pytest
from asked import endpoint, models, status
from stand_in_engine import CLOUD_KEY, Engine

from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import Model, State
from octoductai.contract.endpoint import Endpoint


def test_ollama(ollama: Engine) -> None:
    asked = [endpoint("ollama", ollama)]
    assert ask_each(asked, status, None, 10) == [State("0.40.1", ("small:latest",))]
    # Not the one that Ollama would pass on to its cloud. One for embeddings reads no picture here.
    assert ask_each(asked, models, None, 10) == [
        [
            Model("small:latest", ("text", "reads-pictures")),
            Model("judge:latest", ("decision",)),
            Model("vectors:latest", ("embedding",)),
        ]
    ]
    assert {authorization for _, authorization in ollama.asked} == {None}


def test_the_cloud_of_ollama_has_no_memory_to_tell_of(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("http_proxy", ollama.address)
    cloud = Endpoint("ollama", 2, "http://ollama.com", CLOUD_KEY)
    assert ask_each([cloud], status, None, 10) == [State()]
    assert ollama.asked == [("http://ollama.com/api/version", f"Bearer {CLOUD_KEY}")]
