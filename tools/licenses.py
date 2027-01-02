"""Check that every package of the environment is under a license that lets OctoductAI use it.

OctoductAI is under the GPL, version 3 or later, so a package needs a license that fits it. A new one goes
on the list only after a look at whether it does. Run it in the environment of docs/development.md, from the
repository root: python tools/licenses.py
"""

from importlib.metadata import Distribution, distributions

ALLOWED = frozenset(
    {
        "0BSD",
        "Apache-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "ISC",
        "MIT",
        "MIT-0",
        "MIT-CMU",
        "MPL-2.0",
        "PSF-2.0",
    }
)
"""The allow list, as SPDX identifiers."""

CLASSIFIERS = {
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: BSD License": "BSD-3-Clause",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
}
"""How a package names its license when it has no SPDX expression. Of the BSD ones, this asks for the most."""


def license_of(package: Distribution) -> str:
    """The package's license as an SPDX expression, "" when it names none and `?` for one not known here."""
    given = package.metadata.get("License-Expression")
    if given:
        return str(given)
    named = [name for name in package.metadata.get_all("Classifier") or [] if name.startswith("License ::")]
    # The oldest field may hold anything, even a whole license, so only an identifier of the list counts.
    old = package.metadata.get("License") or ""
    return " AND ".join(CLASSIFIERS.get(name, "?") for name in named) or (old if old in ALLOWED else "")


def allowed(expression: str) -> bool:
    """Whether one of the choices has only licenses of the list; one with brackets is left to a person."""
    return any(all(part in ALLOWED for part in choice.split(" AND ")) for choice in expression.split(" OR "))


def main() -> None:
    refused = []
    for package in sorted(distributions(), key=lambda package: package.name.lower()):
        if package.name == "octoductai":
            continue
        expression = license_of(package)
        print(f"{package.name}: {expression or '?'}")
        if not allowed(expression):
            refused.append(package.name)
    if refused:
        raise SystemExit(f"Not on the allow list in tools/licenses.py: {', '.join(refused)}")


if __name__ == "__main__":
    main()
