"""The settings file of a test, in the folder of `OctoductAI E2E`."""

from octoductai.contract.endpoint import addresses_name, program_name
from octoductai.folders import env_file
from octoductai.providers import PROVIDERS


def write_settings(**values: str) -> None:
    """The settings file of the test: the addresses, programs and keys given, and no others."""
    names = [(program_name if one.started else addresses_name)(name) for name, one in PROVIDERS.items()]
    path = env_file()
    path.parent.mkdir(exist_ok=True)
    path.touch(mode=0o600)
    lines = [f"{name}={value}\n" for name, value in (dict.fromkeys(names, "") | values).items()]
    path.write_text("".join(lines), encoding="utf-8")
