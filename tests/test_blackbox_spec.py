"""The black-box kit's OpenAPI file stays true to the server's routes and version."""

from pathlib import Path

import pytest

from screener import config
from screener.server import _Handler

yaml = pytest.importorskip("yaml", reason="PyYAML is not installed; env/bin/pip install -r requirements.txt")

SPEC = Path(__file__).resolve().parent.parent / "blackbox" / "openapi.yaml"


@pytest.fixture(scope="module")
def spec():
    """The parsed blackbox/openapi.yaml."""
    return yaml.safe_load(SPEC.read_text(encoding="utf-8"))


def test_every_documented_route_and_method_is_served(spec):
    for path, methods in spec["paths"].items():
        served = _Handler.EXACT_ROUTES.get(path)
        assert served is not None, f"{path} is in the spec but the server has no such route"
        for method in methods:
            assert method.upper() in served, f"{method.upper()} {path} is in the spec but not served"


def test_spec_version_is_the_module_version(spec):
    assert spec["info"]["version"] == config.VERSION
