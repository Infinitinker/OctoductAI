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
    # One for embeddings reads no picture here, and nobody tells what one in the cloud costs.
    assert ask_each(asked, models, None, 10) == [
        [
            Model("small:latest", ("text", "reads-pictures")),
            Model("judge:latest", ("decision",)),
            Model("vectors:latest", ("embedding",)),
            Model("large:cloud", ("text",), None, "ollama.com"),
        ]
    ]
    assert {authorization for _, authorization in ollama.asked} == {None}


@pytest.mark.parametrize(
    ("said", "elsewhere"),
    [
        ({"name": "plain:8b"}, ""),
        ({"name": "my-cloud:8b"}, ""),
        ({"name": "cloud:latest"}, ""),
        # By these names Ollama passes the work on, whatever else it says of the model.
        ({"name": "plain:cloud"}, "ollama.com"),
        ({"name": "plain:120b-Cloud"}, "ollama.com"),
        ({"name": "mine:latest", "remote_model": "plain:120b"}, "ollama.com"),
        ({"name": "mine:latest", "remote_host": "https://ollama.example:443"}, "ollama.example"),
        ({"name": "mine:latest", "remote_host": "ollama.example"}, "ollama.example"),
    ],
)
def test_where_the_work_of_a_model_goes(ollama: Engine, said: dict[str, str], elsewhere: str) -> None:
    ollama.answers["/api/tags"] = {"models": [{**said, "capabilities": ["completion"]}]}
    [found] = models(endpoint("ollama", ollama))
    assert found.elsewhere == elsewhere
    assert (found.price is None) == bool(elsewhere)


def test_the_cloud_itself_lists_its_models_as_its_own(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("http_proxy", ollama.address)
    ollama.answers["/api/tags"] = {"models": [{"name": "large:120b", "capabilities": ["completion"]}]}
    assert models(Endpoint("ollama", 2, "http://ollama.com", CLOUD_KEY)) == [
        Model("large:120b", ("text",), None)
    ]


def test_the_cloud_of_ollama_has_no_memory_to_tell_of(
    ollama: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("http_proxy", ollama.address)
    cloud = Endpoint("ollama", 2, "http://ollama.com", CLOUD_KEY)
    assert ask_each([cloud], status, None, 10) == [State()]
    assert ollama.asked == [("http://ollama.com/api/version", f"Bearer {CLOUD_KEY}")]
