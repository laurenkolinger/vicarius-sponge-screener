"""Tests for the requirements files: every package is pinned to the version the suite was run with.

An install on another machine from an unpinned line can get an OpenCV or a
numpy that behaves differently from the tested one, so a line without an
exact version fails here.
"""

import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REQUIREMENT_FILES = ("requirements.txt", "requirements-track.txt")
# A package name, two equals signs and a version of digits and dots.
PINNED_LINE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==\d+(\.\d+)*$")


def package_lines(path: Path) -> list:
    """Return the package lines of one requirements file, without comments and blank lines."""
    lines = [line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines()]
    return [line for line in lines if line]


@pytest.mark.parametrize("name", REQUIREMENT_FILES)
def test_every_package_is_pinned_to_one_version(name):
    lines = package_lines(PROJECT_ROOT / name)
    assert lines, f"{name} lists no package"
    unpinned = [line for line in lines if not PINNED_LINE.match(line)]
    assert unpinned == [], f"{name}: pin each package with ==<version>"
