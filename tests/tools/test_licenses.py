"""tools/licenses.py: which licenses pass, and how one is found."""

from importlib.metadata import PathDistribution
from pathlib import Path

import pytest
from licenses import allowed, license_of


@pytest.mark.parametrize(
    ("expression", "passes"),
    [
        ("MIT", True),
        ("MIT-0", True),
        ("BSD-3-Clause AND MIT", True),
        ("LicenseRef-Other OR Apache-2.0", True),
        ("MIT AND LicenseRef-Other", False),
        ("GPL-2.0-only", False),
        ("", False),
        ("MIT AND ?", False),
        ("PSF-2.0 AND ?", False),
    ],
)
def test_only_licenses_of_the_list_pass(expression: str, *, passes: bool) -> None:
    assert allowed(expression) is passes


@pytest.mark.parametrize(
    ("line", "found"),
    [
        ("License-Expression: ISC", "ISC"),
        ("Classifier: License :: OSI Approved :: MIT License", "MIT"),
        ("License: something of its own", ""),
        ("License: BSD-3-Clause", "BSD-3-Clause"),
        ("Classifier: License :: OSI Approved :: Python Software Foundation License", "PSF-2.0"),
        # Short for more than one license of Python, so without the classifier it says too little.
        ("License: PSF", ""),
        ("Classifier: License :: OSI Approved :: Python License (CNRI Python License)", "?"),
        ("Classifier: License :: Other/Proprietary License", "?"),
    ],
)
def test_a_license_comes_from_the_expression_or_the_classifiers(
    tmp_path: Path, line: str, found: str
) -> None:
    (tmp_path / "METADATA").write_text(f"Metadata-Version: 2.4\nName: made-up\n{line}\n", encoding="utf-8")
    assert license_of(PathDistribution(tmp_path)) == found
