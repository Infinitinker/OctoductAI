"""The app's settings, read with python-dotenv from `.env` in the folder `folders` names; never printed.

`.env.example`, beside this module, is what a new file is made from, and it gives the value of a setting that
the user's file does not name.

The file holds keys, so outside Windows, where a new file is often readable by every user of the computer, one
that others can read is refused.
"""

import io
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from switcherooai.folders import env_file, others_can_read
from switcherooai.texts import text

# The setting that holds the default model of each service.
DEFAULTS = {"text": "DEFAULT_TEXT_MODEL", "decisions": "DEFAULT_DECISION_MODEL"}
EXAMPLE = Path(__file__).with_name(".env.example")
# The providers in the order they are shown; each has `<NAME>_BASE_URLS` and `<NAME>_API_KEYS`.
PROVIDERS = ("ollama", "unsloth", "comfyui", "openrouter")


class SettingsError(ValueError):
    """A setting in .env has a value the app cannot use; the message names only the setting."""


@dataclass(frozen=True)
class Endpoint:
    """One address of a provider, with its key; `number` is its place in the settings, from 1."""

    provider: str
    number: int
    address: str
    key: str = field(default="", repr=False)

    @property
    def host(self) -> str:
        return urlsplit(self.address).hostname or ""

    @property
    def local(self) -> bool:
        """Whether the address is on this computer."""
        try:
            return ip_address(self.host).is_loopback
        except ValueError:
            return self.host == "localhost"


@dataclass(frozen=True)
class Settings:
    endpoints: tuple[Endpoint, ...]
    models: dict[str, str]
    """The default model of each service, as `<provider>:<model>`; "" when the user chose none."""

    def of(self, provider: str) -> tuple[Endpoint, ...]:
        """The provider's endpoints."""
        return tuple(endpoint for endpoint in self.endpoints if endpoint.provider == provider)


def addresses_name(provider: str) -> str:
    return f"{provider.upper()}_BASE_URLS"


def keys_name(provider: str) -> str:
    return f"{provider.upper()}_API_KEYS"


def is_address(value: str) -> bool:
    """Whether the value is a plain web address, with no user, no query and no `/v1` of its own."""
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return False
    return (
        parts.scheme in {"http", "https"}
        and bool(parts.hostname)
        and port != 0
        and "@" not in parts.netloc
        and not {"?", "#"} & set(value)
        and not parts.path.endswith("/v1")
        and value.isascii()
        and value.isprintable()
        and " " not in value
    )


def endpoints_of(provider: str, env: dict[str, str]) -> tuple[Endpoint, ...]:
    """The provider's addresses, each with the key at its place."""
    addresses = [value.strip().rstrip("/") for value in env[addresses_name(provider)].rstrip("; ").split(";")]
    keys = [value.strip() for value in env[keys_name(provider)].rstrip("; ").split(";")]
    if addresses == [""]:
        return ()
    if not all(map(is_address, addresses)):
        raise SettingsError(text("settings.bad_address", name=addresses_name(provider)))
    if len(keys) > len(addresses):
        raise SettingsError(
            text("settings.more_keys", name=keys_name(provider), addresses=addresses_name(provider))
        )
    if not all(key.isascii() and key.isprintable() and " " not in key for key in keys):
        raise SettingsError(text("settings.bad_key", name=keys_name(provider)))
    keys += [""] * (len(addresses) - len(keys))
    return tuple(
        Endpoint(provider, number, address, key)
        for number, (address, key) in enumerate(zip(addresses, keys, strict=True), start=1)
    )


def values(content: str) -> dict[str, str]:
    """The names and values in the text of a settings file."""
    found = dotenv_values(stream=io.StringIO(content), interpolate=False)
    return {name: value or "" for name, value in found.items()}


def read_env(path: Path) -> dict[str, str]:
    """The names and values in the user's file."""
    if path.is_dir():
        raise SettingsError(text("settings.folder", path=path))
    try:
        if others_can_read(path):
            raise SettingsError(text("settings.open_to_others", path=path))
        return values(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise SettingsError(text("settings.not_utf8", path=path)) from None
    except FileNotFoundError:
        raise
    except OSError as error:
        raise SettingsError(text("settings.unreadable", path=path, reason=error.strerror)) from None


def make_env(chosen: Path | None = None) -> tuple[Path, bool]:
    """The settings file, and whether it is new: made from the example, or already there and left as it is.

    Outside Windows only the user may read a new one, from the moment it exists.
    """
    path = chosen or env_file()
    if path.is_dir():
        raise SettingsError(text("settings.folder", path=path))
    if path.exists():
        return path, False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=False)
        path.write_text(EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
    except OSError as error:
        raise SettingsError(text("settings.not_made", path=path, reason=error.strerror)) from None
    return path, True


def load_settings(chosen: Path | None = None) -> Settings:
    """The settings of the file the user chose, which must exist, else of the default one, which may not."""
    env = values(EXAMPLE.read_text(encoding="utf-8"))
    try:
        env |= read_env(chosen or env_file())
    except FileNotFoundError:
        if chosen:
            raise SettingsError(text("settings.missing", path=chosen)) from None
    endpoints = tuple(endpoint for name in PROVIDERS for endpoint in endpoints_of(name, env))
    return Settings(endpoints, {service: env[name].strip() for service, name in DEFAULTS.items()})
