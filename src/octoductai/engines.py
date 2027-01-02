"""Which engines there are to ask, what each is doing, and which models it can run: the same for every way in.

None of these questions changes anything in an engine.
"""

from collections.abc import Callable, Container

from octoductai.asking.waiting import ask_each
from octoductai.contract.answers import Model, State
from octoductai.contract.caller import Caller
from octoductai.contract.endpoint import Endpoint, addresses_name, program_name
from octoductai.contract.errors import EngineError, Part, WrongInputError
from octoductai.contract.provider import Helper
from octoductai.providers import PROVIDERS, provider_of
from octoductai.settings import Settings, SettingsError
from octoductai.texts import text

STATUS_SECONDS = 10
# Unsloth Desktop looks through the disk for its first list of models, which took it more than 10 s.
MODELS_SECONDS = 30


def with_models() -> dict[str, Callable[[Endpoint], list[Model]]]:
    """The providers that have models for the jobs, and how each lists them."""
    return {name: provider.models for name, provider in PROVIDERS.items() if provider.models}


def with_helpers() -> list[Helper]:
    """The separate programs that the providers need."""
    return [provider.helper for provider in PROVIDERS.values() if provider.helper]


def one_endpoint(settings: Settings, provider: str, number: int) -> Endpoint:
    """The provider's endpoint of this number."""
    if provider not in PROVIDERS:
        raise WrongInputError(text("given.no_provider", provider=provider, providers=", ".join(PROVIDERS)))
    endpoints = settings.of(provider)
    if not endpoints:
        name = program_name if PROVIDERS[provider].started else addresses_name
        raise SettingsError(text("settings.no_address", name=name(provider)))
    count = len(endpoints)
    if not 1 <= number <= count:
        raise WrongInputError(text("given.no_endpoint", number=number, provider=provider, count=count))
    return endpoints[number - 1]


def chosen(settings: Settings, provider: str | None, number: int | None) -> tuple[Endpoint, ...]:
    """The endpoints of the provider, or the one of this number; without a provider, every one."""
    if provider:
        one = one_endpoint(settings, provider, 1 if number is None else number)
        return settings.of(provider) if number is None else (one,)
    if number is not None:
        raise WrongInputError(text("given.endpoint_alone"), Part.PROVIDER)
    if not settings.endpoints:
        raise SettingsError(text("settings.no_addresses"))
    return settings.endpoints


def to_ask(
    endpoints: tuple[Endpoint, ...], among: Container[str], caller: Caller, *, named: bool
) -> tuple[Endpoint, ...]:
    """The endpoints of these providers that may be asked: one elsewhere only when its provider is named."""
    asked = tuple(end for end in endpoints if end.provider in among and (named or end.local))
    for host in dict.fromkeys(endpoint.host for endpoint in asked if not endpoint.local):
        caller.tell(text("engine.leaves", host=host))
    return asked


def status(
    settings: Settings, provider: str | None, number: int | None, caller: Caller
) -> list[tuple[Endpoint, State | EngineError | None]]:
    """What each engine is doing, or why it does not tell; None for one that was not asked."""
    endpoints = chosen(settings, provider, number)
    asked = to_ask(endpoints, PROVIDERS, caller, named=bool(provider))
    told = ask_each(asked, lambda one: provider_of(one).status(one), caller.stop, STATUS_SECONDS)
    answers = dict(zip(asked, told, strict=True))
    return [(endpoint, answers.get(endpoint)) for endpoint in endpoints]


def models(
    settings: Settings, provider: str | None, number: int | None, caller: Caller
) -> list[tuple[Endpoint, list[Model] | EngineError]]:
    """The models that each engine can run now, or why it does not tell; only of those that were asked."""
    lists = with_models()
    asked = to_ask(chosen(settings, provider, number), lists, caller, named=bool(provider))
    told = ask_each(asked, lambda one: lists[one.provider](one), caller.stop, MODELS_SECONDS)
    return list(zip(asked, told, strict=True))
