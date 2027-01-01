"""End to end: the built package, installed as a user gets it, is OctoductAI and no checkout."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from octoductai.folders import E2E_KEY

pytestmark = pytest.mark.e2e

CHECKOUT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The folder that holds the package, installed from its wheel, not in editable mode."""
    folder = tmp_path_factory.mktemp("package")

    def pip(*arguments: str | Path) -> None:
        command = [sys.executable, "-m", "pip", "--quiet", "--disable-pip-version-check", *arguments]
        subprocess.run(command, check=True)

    pip("wheel", "--no-deps", "--no-build-isolation", "--wheel-dir", folder, CHECKOUT)
    [wheel] = folder.glob("*.whl")
    pip("install", "--no-deps", "--no-index", "--target", folder / "lib", wheel)
    return folder / "lib"


def run(installed: Path, *arguments: str | Path) -> str:
    """What Python prints with the installed package before the checkout's."""
    env = {**os.environ, "PYTHONPATH": str(installed)}
    done = subprocess.run([sys.executable, "-P", *arguments], env=env, capture_output=True, check=True)
    return done.stdout.decode("utf-8").strip()


def test_an_installed_package_uses_the_folders_of_the_installed_app(installed: Path, tmp_path: Path) -> None:
    assert os.environ[E2E_KEY] == str(tmp_path)
    code = "from octoductai import folders; print(folders.__file__); print(folders.env_file())"
    module, env = map(Path, run(installed, "-c", code).splitlines())
    assert module.is_relative_to(installed)
    assert env.parent.name == "OctoductAI"
    assert not env.is_relative_to(tmp_path)


def test_an_installed_package_brings_the_example_and_the_texts(installed: Path, tmp_path: Path) -> None:
    chosen = tmp_path / "chosen.env"
    run(installed, "-m", "octoductai", "--env", chosen, "setup")
    example = CHECKOUT / "src" / "octoductai" / ".env.example"
    assert chosen.read_text(encoding="utf-8") == example.read_text(encoding="utf-8")


def test_an_installed_package_brings_the_list_of_comfy_cli(installed: Path) -> None:
    folder = Path("octoductai", "providers", "comfyui")
    for name in ("comfy-cli.txt", "prompts.json"):
        assert (installed / folder / name).read_bytes() == (CHECKOUT / "src" / folder / name).read_bytes()
