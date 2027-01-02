"""The modules: what they import is a dependency with a name."""

import ast
import re
import sys
import tomllib
from importlib.metadata import packages_distributions
from pathlib import Path

import octoductai

PACKAGE = Path(octoductai.__path__[0])
SOURCES = {
    path.relative_to(PACKAGE).as_posix(): ast.parse(path.read_text("utf-8")) for path in PACKAGE.rglob("*.py")
}
PROJECT = Path(__file__).parents[1] / "pyproject.toml"


def test_every_package_that_is_imported_is_a_dependency_by_name() -> None:
    nodes = [node for tree in SOURCES.values() for node in ast.walk(tree)]
    imported = {name.name for node in nodes if isinstance(node, ast.Import) for name in node.names}
    imported |= {str(node.module) for node in nodes if isinstance(node, ast.ImportFrom)}
    others = {name.partition(".")[0] for name in imported} - sys.stdlib_module_names - {"octoductai"}
    packages = packages_distributions()
    named = tomllib.loads(PROJECT.read_text("utf-8"))["project"]["dependencies"]
    assert {packages[name][0] for name in others} <= {re.split(r"[^\w-]", one)[0] for one in named}
