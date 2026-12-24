"""The kit's own rule: no black-box test imports the screener package."""

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.smoke
SCREENER_IMPORT = re.compile(r"^\s*(from|import)\s+screener\b", re.MULTILINE)


def test_no_test_imports_the_screener_package():
    offenders = [path.name for path in Path(__file__).parent.glob("*.py") if SCREENER_IMPORT.search(path.read_text(encoding="utf-8"))]
    assert offenders == []
