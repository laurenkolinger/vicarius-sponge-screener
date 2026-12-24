"""Tests for screener/custom_species.py: genera and species added while screening."""

import json
from pathlib import Path

import pytest

from screener.custom_species import (
    CUSTOM_GUIDE_FILE,
    add_to_guide,
    add_to_run_guide,
    clean_name,
    guide_names,
    load_custom_species,
    new_code,
    read_guide,
    run_guide,
    save_custom_species,
)
from screener.species import Species


@pytest.mark.parametrize(
    "typed, wanted",
    [
        ("cinachyrella", "Cinachyrella"),
        ("  CINACHYRELLA  ", "Cinachyrella"),
        ("cinachyrella   apion", "Cinachyrella apion"),
        ("Cinachyrella sp.", "Cinachyrella sp."),
        ("cinachyrella spp.", "Cinachyrella spp."),
    ],
)
def test_clean_name(typed, wanted):
    assert clean_name(typed) == wanted


@pytest.mark.parametrize("bad", ["", "ab", "a1b2", "<script>", "Cina/../x", "one two three four", "x" * 90, 3, None])
def test_bad_name(bad):
    with pytest.raises(ValueError, match="^name"):
        clean_name(bad)


@pytest.mark.parametrize(
    "name, taken, wanted",
    [
        ("Cinachyrella", [], "CINA"),
        ("Cinachyrella apion", [], "CAPI"),
        ("Cinachyrella sp.", [], "CINA"),
        ("Aka", [], "AKAX"),
    ],
)
def test_new_code(name, taken, wanted):
    assert new_code(name, taken) == wanted


def test_new_code_steps_past_a_taken_code():
    assert new_code("Cinachyrella", ["CINA"]) == "CINB"


def test_new_code_runs_out_loudly():
    taken = ["CINA"] + ["CIN" + chr(letter) for letter in range(65, 91)]
    with pytest.raises(ValueError, match="^name"):
        new_code("Cinachyrella", taken)


def test_saved_species_come_back(tmp_path: Path):
    item = Species(code="CINA", name="Cinachyrella", part="", default_pin="")
    save_custom_species(tmp_path, [item])
    assert load_custom_species(tmp_path, ["ACAU"]) == [item]


def test_no_file_means_no_added_species(tmp_path: Path):
    assert load_custom_species(tmp_path, []) == []


def test_bad_rows_are_skipped(tmp_path: Path, capsys):
    (tmp_path / "custom_species.csv").write_text(
        "Code,ScientificName\nACAU,Copy of a built-in\nbad,Lower case code\nCINA,\nCINB,Cinachyrella\nCINB,Twice\n", encoding="utf-8"
    )
    assert [item.code for item in load_custom_species(tmp_path, ["ACAU"])] == ["CINB"]
    assert "skipped" in capsys.readouterr().err


def test_excel_marker_at_the_start_keeps_every_row(tmp_path: Path):
    (tmp_path / "custom_species.csv").write_text("\ufeffCode,ScientificName\nCINA,Cinachyrella\n", encoding="utf-8")
    assert [item.code for item in load_custom_species(tmp_path, [])] == ["CINA"]


@pytest.mark.parametrize("content", [b"\xff\xfe\x00 not text", b"Other,Columns\nA,B\n", b"Code,ScientificName\nCINA,x\x00y\n"])
def test_unreadable_file_moves_aside_and_the_app_still_starts(tmp_path: Path, content: bytes, capsys):
    (tmp_path / "custom_species.csv").write_bytes(content)
    load_custom_species(tmp_path, [])
    if not (tmp_path / "custom_species.csv").exists():
        aside = list(tmp_path.glob("custom_species.csv.damaged-*"))
        assert len(aside) == 1 and aside[0].read_bytes() == content
        assert "could not be read" in capsys.readouterr().err


def test_guide_without_a_species_list_is_refused(tmp_path: Path):
    (tmp_path / "guide").mkdir()
    (tmp_path / "guide" / "guide.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="^guide"):
        add_to_guide(tmp_path, Species(code="CINA", name="Cinachyrella", part="", default_pin=""))


def test_skipped_rows_keep_a_copy_before_any_rewrite(tmp_path: Path):
    content = "Code,ScientificName\nbad,Lower case code\nCINA,Cinachyrella\n"
    (tmp_path / "custom_species.csv").write_text(content, encoding="utf-8")
    load_custom_species(tmp_path, [])
    copies = list(tmp_path.glob("custom_species.csv.before-skip-*"))
    assert len(copies) == 1 and copies[0].read_text(encoding="utf-8") == content


def test_folder_that_refuses_the_move_still_starts(tmp_path: Path, monkeypatch):
    (tmp_path / "custom_species.csv").write_bytes(b"Other,Columns\nA,B\n")

    def refuse(*args):
        raise PermissionError("read-only")

    monkeypatch.setattr("screener.custom_species.os.replace", refuse)
    assert load_custom_species(tmp_path, []) == []


def test_guide_entry_left_on_another_name_is_corrected(tmp_path: Path):
    add_to_guide(tmp_path, Species(code="CINA", name="Cinachyra", part="", default_pin=""))
    add_to_guide(tmp_path, Species(code="CINA", name="Cinachyrella", part="", default_pin=""))
    guide = json.loads((tmp_path / "guide" / "guide.json").read_text(encoding="utf-8"))
    assert [entry["name"] for entry in guide["species"]] == ["Cinachyrella"]


def test_guide_with_a_stray_item_still_takes_a_species(tmp_path: Path):
    (tmp_path / "guide").mkdir()
    (tmp_path / "guide" / "guide.json").write_text('{"species": ["stray"]}', encoding="utf-8")
    add_to_guide(tmp_path, Species(code="CINA", name="Cinachyrella", part="", default_pin=""))
    guide = json.loads((tmp_path / "guide" / "guide.json").read_text(encoding="utf-8"))
    assert guide["species"][1]["code"] == "CINA"


def test_guide_entry_is_added_once(tmp_path: Path):
    item = Species(code="CINA", name="Cinachyrella", part="", default_pin="")
    add_to_guide(tmp_path, item)
    add_to_guide(tmp_path, item)
    guide = json.loads((tmp_path / "guide" / "guide.json").read_text(encoding="utf-8"))
    assert [entry["code"] for entry in guide["species"]] == ["CINA"]
    assert guide["species"][0]["images"] == []


# ----- a VICARIUS run's own guide entries -----


def shipped_guide(folder: Path, species: list) -> Path:
    """Write a shipped guide.json with the given entries and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "guide.json"
    path.write_text(json.dumps({"species": species}), encoding="utf-8")
    return path


def species(code: str, name: str) -> Species:
    """Build an added species."""
    return Species(code=code, name=name, part="", default_pin="")


def test_run_guide_entry_goes_to_the_run_and_the_shipped_guide_is_unchanged(tmp_path: Path):
    shipped = shipped_guide(tmp_path / "code", [{"code": "ACAU", "name": "Aplysina cauliformis", "images": ["a.jpg"]}])
    before = shipped.read_bytes()
    run = tmp_path / "run"
    run.mkdir()
    add_to_run_guide(run, shipped, species("CINA", "Cinachyrella"))
    add_to_run_guide(run, shipped, species("CINA", "Cinachyrella"))
    assert shipped.read_bytes() == before
    own = json.loads((run / CUSTOM_GUIDE_FILE).read_text(encoding="utf-8"))
    assert [entry["code"] for entry in own["species"]] == ["CINA"]
    assert [entry["code"] for entry in run_guide(shipped, run)["species"]] == ["ACAU", "CINA"]
    assert guide_names(run_guide(shipped, run)) == {"ACAU": "Aplysina cauliformis", "CINA": "Cinachyrella"}


@pytest.mark.parametrize(
    "shipped_entries, own_entries, where",
    [
        ([{"code": "CINA", "name": "Cinachyra alloclada"}], [], "the species guide"),
        ([], [{"code": "CINA", "name": "Cinachyra"}], "this run"),
    ],
)
def test_run_guide_refuses_a_code_that_already_names_another_species(tmp_path: Path, shipped_entries, own_entries, where):
    shipped = shipped_guide(tmp_path / "code", shipped_entries)
    run = tmp_path / "run"
    run.mkdir()
    (run / CUSTOM_GUIDE_FILE).write_text(json.dumps({"species": own_entries}), encoding="utf-8")
    before = (run / CUSTOM_GUIDE_FILE).read_bytes()
    with pytest.raises(ValueError) as caught:
        add_to_run_guide(run, shipped, species("CINA", "Cinachyrella"))
    message = str(caught.value)
    assert message.startswith("name: Cinachyrella would take the code CINA") and where in message
    assert message.count(". ") == 0 and "\n" not in message
    assert (run / CUSTOM_GUIDE_FILE).read_bytes() == before


def test_run_guide_takes_a_species_the_shipped_guide_already_names_the_same(tmp_path: Path):
    shipped = shipped_guide(tmp_path / "code", [{"code": "CINA", "name": "Cinachyrella", "images": []}])
    run = tmp_path / "run"
    run.mkdir()
    add_to_run_guide(run, shipped, species("CINA", "Cinachyrella"))
    assert [entry["code"] for entry in run_guide(shipped, run)["species"]] == ["CINA"]


def test_run_guide_without_a_shipped_guide_holds_the_run_entries(tmp_path: Path):
    run = tmp_path / "run"
    run.mkdir()
    add_to_run_guide(run, tmp_path / "no-guide" / "guide.json", species("CINA", "Cinachyrella"))
    assert [entry["code"] for entry in run_guide(tmp_path / "no-guide" / "guide.json", run)["species"]] == ["CINA"]
    assert not (tmp_path / "no-guide").exists()


@pytest.mark.parametrize("text", ["{broken", "[]", '{"species": {}}', '"text"'])
def test_damaged_guide_files_are_refused(tmp_path: Path, text: str):
    path = tmp_path / "guide.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="^guide: "):
        read_guide(path)
    run = tmp_path / "run"
    run.mkdir()
    (run / CUSTOM_GUIDE_FILE).write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="^guide: "):
        add_to_run_guide(run, tmp_path / "absent.json", species("CINA", "Cinachyrella"))
    assert (run / CUSTOM_GUIDE_FILE).read_text(encoding="utf-8") == text
