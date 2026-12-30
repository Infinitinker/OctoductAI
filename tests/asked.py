"""What the tests ask an engine: its place in the settings, what it does, and its models."""

from stand_in_engine import Engine

from switcherooai.contract.answers import Model, State
from switcherooai.contract.endpoint import Endpoint
from switcherooai.jobs import with_models
from switcherooai.providers import provider_of


def endpoint(provider: str, engine: Engine, key: str = "") -> Endpoint:
    return Endpoint(provider, 1, engine.address, key)


def status(asked: Endpoint) -> State:
    return provider_of(asked).status(asked)


def models(asked: Endpoint) -> list[Model]:
    return with_models()[asked.provider](asked)
