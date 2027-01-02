"""texts: the catalog and the code fit together, and a value never breaks a text."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path
from string import Formatter

import octoductai
from octoductai.texts import catalog, text

CATALOG = {f"{group}.{name}": entry for group, names in catalog().items() for name, entry in names.items()}
SOURCES = {
    str(path): ast.parse(path.read_text("utf-8")) for path in Path(octoductai.__path__[0]).rglob("*.py")
}


def calls() -> Iterator[tuple[str, set[str]]]:
    """Every use of a text in the code: its key and the names of the values it gets."""
    for tree in SOURCES.values():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "text":
                [key] = node.args
                assert isinstance(key, ast.Constant), f"line {node.lineno}: write the key out, for this test"
                yield str(key.value), {str(value.arg) for value in node.keywords}


def words_in_code(tree: ast.Module) -> Iterator[str]:
    """The strings with two words in a row, but for docstrings; a text of one word looks like a name."""
    two_words = re.compile(r"[A-Za-z]{2,} [a-z]{2,}")
    skipped: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            skipped.update(ast.walk(node))
        elif node not in skipped and isinstance(node, ast.Constant) and two_words.search(str(node.value)):
            yield str(node.value)


def test_the_code_uses_every_text_of_the_catalog_and_no_other() -> None:
    assert {key for key, _ in calls()} == set(CATALOG)


def test_only_the_command_line_names_its_options() -> None:
    package = Path(octoductai.__path__[0])
    core = {
        str(node.args[0].value)
        for path, tree in SOURCES.items()
        if not Path(path).is_relative_to(package / "cli")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "text"
        and isinstance(node.args[0], ast.Constant)
    }
    assert [key for key in core if re.search(r"`-|`octoductai (?!setup)", CATALOG[key])] == []


def test_every_text_gets_the_values_it_names() -> None:
    for key, values in calls():
        parts = [part[1:] for part in Formatter().parse(CATALOG[key]) if part[1] is not None]
        assert {name for name, _, _ in parts} == values, key
        assert all(part[1:] == ("", None) for part in parts), f"{key}: only a name goes between the braces"


def test_no_text_for_the_user_is_left_in_the_code() -> None:
    for module, tree in SOURCES.items():
        assert list(words_in_code(tree)) == [], module


def test_no_form_of_an_argument_is_left_in_the_code() -> None:
    for module, tree in SOURCES.items():
        forms = [
            one.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            for one in node.keywords
            if one.arg in {"metavar", "help", "description"}
        ]
        assert not any(isinstance(form, ast.Constant) for form in forms), module


def test_a_brace_in_a_value_stays_as_it_is() -> None:
    value = "{name} {0} {} {{ %s"
    assert f"`{value}`" in text("settings.missing", path=value)
