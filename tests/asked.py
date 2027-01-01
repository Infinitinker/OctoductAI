"""What the tests ask an engine: its place in the settings, what it does, and its models."""

from stand_in_engine import Engine

from octoductai.contract.answers import Model, State
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint
from octoductai.engines import with_models
from octoductai.logs import log
from octoductai.providers import provider_of

# One that never stops its job, and logs what it hears, as the command line does.
CALLER = Caller(log.info)


def endpoint(provider: str, engine: Engine, key: str = "") -> Endpoint:
    return Endpoint(provider, 1, engine.address, key)


def status(asked: Endpoint) -> State:
    return provider_of(asked).status(asked)


def models(asked: Endpoint) -> list[Model]:
    return with_models()[asked.provider](asked)
