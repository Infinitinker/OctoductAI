"""settings: the addresses and keys, what is refused without showing its value, and who may read the file."""

import sys
from pathlib import Path

import pytest

from switcherooai import settings
from switcherooai.contract.endpoint import Endpoint
from switcherooai.providers import PROVIDERS
from switcherooai.settings import EXAMPLE, SettingsError, load_settings, make_env


@pytest.fixture
def env(tmp_path: Path) -> Path:
    """A settings file that only its owner may read."""
    path = tmp_path / "chosen.env"
    path.touch(mode=0o600)
    return path


def test_a_key_belongs_to_the_address_at_its_place(env: Path) -> None:
    env.write_text(
        "OLLAMA_BASE_URLS=http://127.0.0.1:1; https://a.example/ ;https://b.example;\nOLLAMA_API_KEYS=;second\n",
        encoding="utf-8",
    )
    endpoints = load_settings(env).of("ollama")
    assert [(end.number, end.address, end.key) for end in endpoints] == [
        (1, "http://127.0.0.1:1", ""),
        (2, "https://a.example", "second"),
        (3, "https://b.example", ""),
    ]


def test_a_setting_that_is_not_named_has_the_value_of_the_example(env: Path) -> None:
    env.write_text("OLLAMA_BASE_URLS=\nUNSLOTH_API_KEYS=mine\n", encoding="utf-8")
    loaded = load_settings(env)
    assert loaded.of("ollama") == ()
    [unsloth] = loaded.of("unsloth")
    assert (unsloth.address, unsloth.key) == ("http://127.0.0.1:8888", "mine")
    assert {endpoint.provider for endpoint in loaded.endpoints} == set(PROVIDERS) - {"ollama"}


def test_a_missing_default_file_gives_the_example(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(settings, "env_file", lambda: tmp_path / "missing" / ".env")
    assert [endpoint.provider for endpoint in load_settings().endpoints] == list(PROVIDERS)
    assert not any(endpoint.key for endpoint in load_settings().endpoints)


@pytest.mark.parametrize(
    ("address", "local"),
    [
        ("http://127.0.0.1:8188", True),
        ("http://127.1.2.3", True),
        ("http://[::1]:80", True),
        ("http://LOCALHOST:1", True),
        ("http://engine.localhost", False),
        ("http://192.168.0.2:8188", False),
        ("https://localhost.example", False),
        ("https://127.0.0.1.example", False),
    ],
)
def test_only_the_loopback_is_this_computer(address: str, *, local: bool) -> None:
    assert Endpoint("ollama", 1, address).local is local


@pytest.mark.parametrize(
    "address",
    [
        "secret.example",
        "ftp://secret.example",
        "file:///secret",
        "http://",
        "http://user:secret@a.example",
        "http://a.example/?key=secret",
        "http://a.example/#secret",
        "http://a.example?",
        "http://a.example#",
        "http://a.example/v1",
        "http://a.example:secret",
        "http://a.example:99999",
        "http://[secret",
        "http://a.example/a secret",
        "http://a.example;;http://secret.example",
    ],
)
def test_an_address_that_cannot_be_used_names_the_setting_alone(env: Path, address: str) -> None:
    env.write_text(f"OPENROUTER_BASE_URLS='{address}'\n", encoding="utf-8")
    with pytest.raises(SettingsError, match="`OPENROUTER_BASE_URLS`") as raised:
        load_settings(env)
    assert "secret" not in str(raised.value)
    assert raised.value.__cause__ is None


@pytest.mark.parametrize("key", ["sec ret", "secret\\nmore", "secręt"])
def test_a_key_that_cannot_be_used_names_the_setting_alone(env: Path, key: str) -> None:
    env.write_text(f'UNSLOTH_API_KEYS="{key}"\n', encoding="utf-8")
    with pytest.raises(SettingsError, match="`UNSLOTH_API_KEYS`") as raised:
        load_settings(env)
    assert "sec" not in str(raised.value)


def test_a_key_with_no_address_is_refused(env: Path) -> None:
    env.write_text("UNSLOTH_API_KEYS=one;secret\n", encoding="utf-8")
    with pytest.raises(SettingsError, match="`UNSLOTH_API_KEYS` has more keys") as raised:
        load_settings(env)
    assert "secret" not in str(raised.value)


def test_a_key_is_taken_as_it_is_written(env: Path) -> None:
    env.write_text("UNSLOTH_API_KEYS=a${HOME}b\n", encoding="utf-8")
    assert load_settings(env).of("unsloth")[0].key == "a${HOME}b"


def test_an_endpoint_never_shows_its_key() -> None:
    assert "secret" not in repr(Endpoint("ollama", 1, "http://127.0.0.1", "secret"))


def test_a_new_file_is_the_example_and_is_never_made_twice(tmp_path: Path) -> None:
    path = tmp_path / "new" / ".env"
    assert make_env(path) == (path, True)
    assert path.read_text(encoding="utf-8") == EXAMPLE.read_text(encoding="utf-8")
    if sys.platform != "win32":
        assert path.stat().st_mode & 0o777 == 0o600
    path.write_text("OLLAMA_API_KEYS=mine\n", encoding="utf-8")
    assert make_env(path) == (path, False)
    assert path.read_text(encoding="utf-8") == "OLLAMA_API_KEYS=mine\n"


def test_a_file_that_cannot_be_made_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="is a folder"):
        make_env(tmp_path)
    (tmp_path / "taken").touch()
    with pytest.raises(SettingsError, match="could not be made"):
        make_env(tmp_path / "taken" / ".env")


def test_a_chosen_file_that_cannot_be_used_is_named(env: Path, tmp_path: Path) -> None:
    env.write_bytes("OLLAMA_API_KEYS=ż".encode("cp1250"))
    for path, problem in (
        (env, "UTF-8"),
        (tmp_path, "is a folder"),
        (tmp_path / "typo.env", "does not exist"),
    ):
        with pytest.raises(SettingsError, match=problem) as raised:
            load_settings(path)
        assert str(path) in str(raised.value)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such modes")
@pytest.mark.parametrize("mode", [0o644, 0o640, 0o604, 0o620])
def test_a_file_that_others_can_open_is_refused(env: Path, mode: int) -> None:
    env.write_text("OLLAMA_API_KEYS=secret\n", encoding="utf-8")
    env.chmod(mode)
    with pytest.raises(SettingsError, match="chmod 600") as raised:
        load_settings(env)
    assert "secret" not in str(raised.value)
