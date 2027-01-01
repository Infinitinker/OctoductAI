"""The texts for the user, from the catalog of one language: `en.json` beside this file.

`text("settings.missing", path=path)` gives the text `missing` of the group `settings` with its value filled
in. Which rules the texts follow is in docs/interface-texts.md.
"""

import json
from functools import cache
from pathlib import Path

# The language of every text: the name of its catalog.
LANGUAGE = "en"


@cache
def catalog() -> dict[str, dict[str, str]]:
    """The groups of texts."""
    path = Path(__file__).with_name(f"{LANGUAGE}.json")
    groups: dict[str, dict[str, str]] = json.loads(path.read_text(encoding="utf-8"))
    return groups


def text(key: str, /, **values: object) -> str:
    """The text with its values filled in; a brace in a value stays as it is."""
    group, _, name = key.partition(".")
    return catalog()[group][name].format(**values)
