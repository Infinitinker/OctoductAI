"""Where a provider answers: one address with its key, and the names of the settings that hold them."""

from dataclasses import dataclass, field
from ipaddress import ip_address
from urllib.parse import urlsplit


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


def addresses_name(provider: str) -> str:
    return f"{provider.upper()}_BASE_URLS"


def keys_name(provider: str) -> str:
    return f"{provider.upper()}_API_KEYS"
