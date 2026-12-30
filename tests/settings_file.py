"""The settings file of a test, in the folder of `SwitcherooAI E2E`."""

from switcherooai.contract.endpoint import addresses_name
from switcherooai.folders import env_file
from switcherooai.providers import PROVIDERS


def write_settings(**values: str) -> None:
    """The settings file of the test: the addresses and keys given, and no others."""
    names = [addresses_name(provider) for provider in PROVIDERS]
    path = env_file()
    path.parent.mkdir(exist_ok=True)
    path.touch(mode=0o600)
    lines = [f"{name}={value}\n" for name, value in (dict.fromkeys(names, "") | values).items()]
    path.write_text("".join(lines), encoding="utf-8")
