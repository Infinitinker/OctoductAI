"""End to end: the package as a user gets it, with the packages it names, apart from the checkout.

These are the only tests that use the network: pip gets the packages that the installed app needs.
"""

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from octoductai.folders import E2E_KEY

pytestmark = pytest.mark.e2e

CHECKOUT = Path(__file__).resolve().parents[2]
PINS = CHECKOUT / "tools" / "constraints.txt"
SOURCE = CHECKOUT / "src" / "octoductai"
PROGRAMS = "Scripts" if sys.platform == "win32" else "bin"
# What an installed app would take from the computer it runs on, or from these tests.
NOT_KEPT = ("PYTHON", "XDG_", "WIN_PD_", "OCTODUCTAI")


@pytest.fixture(scope="module")
def programs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folder with the programs of a new environment that holds the package and what it needs."""
    folder = tmp_path_factory.mktemp("package")

    def pip(*arguments: str | Path) -> None:
        command = [sys.executable, "-m", "pip", "--quiet", "--disable-pip-version-check", *arguments]
        subprocess.run(command, check=True)

    pip("wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", folder, CHECKOUT)
    [wheel] = folder.glob("*.whl")
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", folder / "venv"], check=True)
    pip("--python", folder / "venv", "install", wheel, "-c", PINS)
    return folder / "venv" / PROGRAMS


def run(programs: Path, home: Path, program: str, *arguments: str | Path) -> str:
    """What a program of the environment prints, with its folders in the test's own."""
    kept = {name: value for name, value in os.environ.items() if not name.startswith(NOT_KEPT)}
    # What platformdirs takes for the folder of the user's programs, on each system.
    folders = {"WIN_PD_OVERRIDE_LOCAL_APPDATA": str(home), "XDG_CONFIG_HOME": str(home)}
    # The installed app must not follow the last one.
    env = {**kept, **folders, "XDG_DATA_HOME": str(home), E2E_KEY: str(home / "e2e")}
    done = subprocess.run([programs / program, *arguments], env=env, capture_output=True, check=True)
    return done.stdout.decode("utf-8").strip()


def test_the_installed_command_has_the_version_and_the_texts(programs: Path, tmp_path: Path) -> None:
    project = tomllib.loads((CHECKOUT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert run(programs, tmp_path, "octoductai", "--version") == f"octoductai {project['version']}"
    assert "Have a text model answer a prompt." in run(programs, tmp_path, "octoductai", "--help")


def test_setup_makes_the_settings_in_the_folder_of_the_installed_app(programs: Path, tmp_path: Path) -> None:
    home = tmp_path / "home"
    run(programs, home, "octoductai", "setup")
    made = home / "OctoductAI" / ".env"
    assert made.read_text(encoding="utf-8") == (SOURCE / ".env.example").read_text(encoding="utf-8")
    assert [path.name for path in home.iterdir()] == ["OctoductAI"]


def test_every_module_finds_the_packages_it_needs(programs: Path, tmp_path: Path) -> None:
    code = (
        "import pathlib, pkgutil, octoductai, openai, httpx2, mcp;"
        "[__import__(one.name) for one in pkgutil.walk_packages(octoductai.__path__, 'octoductai.')"
        " if not one.name.endswith('__main__')];"
        "print(pathlib.Path(octoductai.__file__).parent)"
    )
    installed = Path(run(programs, tmp_path, "python", "-c", code))
    assert installed.is_relative_to(programs.parent)
    for name in ("comfyui/comfy-cli.txt", "comfyui/prompts.json", "openrouter/models.json"):
        file = Path("providers", name)
        assert (installed / file).read_bytes() == (SOURCE / file).read_bytes()
