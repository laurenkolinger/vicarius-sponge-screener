"""Smoke level for Sponge Screener: it starts, its page and main read answer,
a bad request is refused cleanly, and the lock page works.

No test reaches the real bucket, a GPU or a live port.
"""

import json
import re
import time

import pytest

from sponge_screener_client.api.health import get_health
from sponge_screener_client.api.species import get_species

pytestmark = pytest.mark.smoke
HEALTH_LIMIT_SECONDS = 1.0
SEMVER = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
COMMIT_ID = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")


def body(response) -> dict:
    """Decode a JSON answer from a generated-client or httpx response."""
    return json.loads(response.content)


def visible_text(html: str) -> str:
    """Return the words a person reads on a page: tags removed, runs of white space made one space."""
    return SPACE.sub(" ", TAG.sub(" ", html)).replace(" .", ".")


def test_health_names_the_running_code_and_answers_fast(client, expected):
    started = time.monotonic()
    response = get_health.sync_detailed(client=client)
    elapsed = time.monotonic() - started
    assert response.status_code == 200
    health = body(response)
    assert elapsed < HEALTH_LIMIT_SECONDS, f"health took {elapsed:.2f} s"
    assert health["ok"] is True and health["status"] == "ok"
    assert health["module"] == expected["module"]
    assert SEMVER.fullmatch(health["version"])
    assert health["contract"] == expected["contract"]
    assert health["commit"] is None or COMMIT_ID.fullmatch(health["commit"])
    assert health["locked"] is False
    assert health["runs"] is False, "the kit runs the screener standalone, without run folders"


def test_main_page_answers_html(http):
    page = http.get("/", headers={"Accept": "text/html"})
    assert page.status_code == 200
    assert page.headers["Content-Type"].startswith("text/html")
    assert "<title>Sponge Lab by VICAR</title>" in page.text, "the standalone page carries the Sponge Lab name"


def test_species_route_lists_the_committed_species(client, expected):
    response = get_species.sync_detailed(client=client)
    assert response.status_code == 200
    answer = body(response)
    assert len(answer["species"]) == expected["species_count"]
    first = answer["species"][0]
    assert {"code": first["code"], "name": first["name"]} == expected["first_species"]
    assert answer["annotator"] == ""


def test_a_post_without_the_page_header_is_refused_cleanly(http):
    response = http.post("/api/settings", json={"annotator": "LO"})
    assert response.status_code == 403
    assert response.headers["Content-Type"].startswith("application/json")
    assert "X-Screener" in response.json()["error"]
    assert http.get("/api/health").status_code == 200, "the server outlives the refusal"


def test_lock_page_and_locked_api_while_the_registry_says_locked(http, locked, expected):
    page = http.get("/", headers={"Accept": "text/html"})
    assert page.status_code == 200
    assert expected["lock_sentence"] in visible_text(page.text)
    assert "mailto:lauren.olinger@uvi.edu" in page.text
    api = http.get("/api/species")
    assert api.status_code == 423
    assert api.json()["locked"] is True
    assert http.get("/api/health").json()["locked"] is True
