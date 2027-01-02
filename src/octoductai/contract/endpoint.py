"""Where a provider answers: an address with its key, or a program to start, and the settings for them."""

from dataclasses import dataclass, field
from ipaddress import ip_address
from urllib.parse import urlsplit

# This computer, without the port, which an engine that the app starts gets for each job.
HERE = "http://127.0.0.1"


@dataclass(frozen=True)
class Program:
    """An engine that the app starts itself for each job."""

    name: str
    """What the system finds it by, or its whole path."""
    models: str = ""
    """The folder of its models; the provider knows the usual one."""


@dataclass(frozen=True)
class Endpoint:
    """One address of a provider, with its key; `number` is its place in the settings, from 1.

    An engine that the app starts itself has a program in place of both.
    """

    provider: str
    number: int
    address: str
    key: str = field(default="", repr=False)
    program: Program | None = None
    elsewhere: str = ""
    """In a job, the host to which the engine passes the work of its model on, if it does."""

    @property
    def shown(self) -> str:
        """Where it is, for the user."""
        return self.program.name if self.program else self.address

    @property
    def setting(self) -> str:
        """The name of the setting that says where it is."""
        return program_name(self.provider) if self.program else addresses_name(self.provider)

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

    @property
    def here(self) -> bool:
        """Whether the work of the job stays on this computer."""
        return self.local and not self.elsewhere


def addresses_name(provider: str) -> str:
    return f"{provider.upper()}_BASE_URLS"


def keys_name(provider: str) -> str:
    return f"{provider.upper()}_API_KEYS"


def program_name(provider: str) -> str:
    return f"{provider.upper()}_PROGRAM"


def models_name(provider: str) -> str:
    return f"{provider.upper()}_MODELS"
