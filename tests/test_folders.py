"""folders: the names of the three instances, and where each system keeps their settings."""

import sys
from pathlib import Path

import pytest

from octoductai import folders


@pytest.fixture(autouse=True)
def from_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(folders.E2E_KEY)


@pytest.mark.parametrize("place", ["Lib/site-packages", "src"])  # `src` of another project
def test_the_installed_app_uses_the_plain_name_and_ignores_the_tests_variable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, place: str
) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "other"\n', encoding="utf-8")
    monkeypatch.setattr(folders, "__file__", str(tmp_path / place / "octoductai" / "folders.py"))
    monkeypatch.setenv(folders.E2E_KEY, str(tmp_path))
    assert folders.app_name() == "OctoductAI"
    assert folders.settings_dir().name == "OctoductAI"
    assert not folders.settings_dir().is_relative_to(tmp_path)


def test_running_from_source_uses_a_folder_of_its_own() -> None:
    assert folders.settings_dir().name == "OctoductAI Dev"


def test_the_end_to_end_tests_choose_their_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(folders.E2E_KEY, str(tmp_path))
    assert folders.env_file() == tmp_path / "OctoductAI E2E" / ".env"


@pytest.mark.skipif(sys.platform != "win32", reason="the folders of Windows")
def test_windows_keeps_the_settings_in_the_local_folder() -> None:
    assert folders.settings_dir().parent.name == "Local"


@pytest.mark.skipif(sys.platform == "win32", reason="the XDG folders")
def test_linux_keeps_the_settings_in_the_xdg_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    assert folders.env_file() == tmp_path / ".config" / "OctoductAI Dev" / ".env"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "chosen"))
    assert folders.env_file() == tmp_path / "chosen" / "OctoductAI Dev" / ".env"


def test_what_the_app_installs_has_its_place_too(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    if sys.platform == "win32":
        assert folders.data_dir() == folders.settings_dir()
    else:
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.delenv("XDG_DATA_HOME", raising=False)
        assert folders.data_dir() == tmp_path / ".local" / "share" / "OctoductAI Dev"
        monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "chosen"))
        assert folders.data_dir() == tmp_path / "chosen" / "OctoductAI Dev"
    monkeypatch.setenv(folders.E2E_KEY, str(tmp_path))
    assert folders.data_dir() == tmp_path / "OctoductAI E2E"
