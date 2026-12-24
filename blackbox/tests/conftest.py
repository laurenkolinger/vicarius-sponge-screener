"""Fixtures for Sponge Screener's black-box tests.

The tests reach the screener only over HTTP, through the generated client
or its httpx client; nothing under blackbox/tests imports the screener package.
"""

import json
import os
from pathlib import Path

import pytest

LOCKED_REGISTRY = {"schema_version": 1, "updated": "2026-12-24 00:00 AST",
                   "locks": {"sponge_screener": {"locked": True, "by": "LO", "ts": "2026-12-24 00:00 AST"}}}


@pytest.fixture(scope="session")
def expected() -> dict:
    """The values in fixtures/expected.json, derived by hand from the committed config files."""
    return json.loads((Path(os.environ["BLACKBOX_FIXTURES"]) / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture
def http(client):
    """The generated client's httpx client, for requests that need their own headers."""
    return client.get_httpx_client()


@pytest.fixture
def locked(expose):
    """Write the locked registry the instance reads, and put the unlocked copy back afterwards."""
    path = Path(expose["BLACKBOX_LOCKS_PATH"])
    unlocked = path.read_text(encoding="utf-8")
    path.write_text(json.dumps(LOCKED_REGISTRY), encoding="utf-8")
    yield path
    path.write_text(unlocked, encoding="utf-8")
