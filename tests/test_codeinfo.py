"""Tests for screener.codeinfo: the version, contract and commit the health route reports."""

import subprocess
from pathlib import Path

import pytest

from screener import codeinfo, config

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def write_contract(folder: Path, text: str) -> Path:
    """Write a module.yaml with the given text into folder and return the folder."""
    (folder / "module.yaml").write_text(text, encoding="utf-8")
    return folder


def test_the_version_is_read_from_module_yaml_only():
    """screener.config.VERSION is the version: line of the clone's module.yaml."""
    text = (PROJECT_ROOT / "module.yaml").read_text(encoding="utf-8")
    assert f'version: "{config.VERSION}"' in text
    assert codeinfo.read_version() == config.VERSION


@pytest.mark.parametrize("line, expected", [
    ('version: "2.0.1"\n', "2.0.1"),
    ("version: 2.0.1   # comment\n", "2.0.1"),
    ("version: '0.0.9'\n", "0.0.9"),
])
def test_read_version_accepts_quoted_unquoted_and_commented(tmp_path, line, expected):
    assert codeinfo.read_version(write_contract(tmp_path, "name: x\n" + line)) == expected


@pytest.mark.parametrize("text", ["name: x\n", '  version: "1.0.0"\n', 'version: "1.0"\n', "version: one\n", ""])
def test_read_version_refuses_a_file_without_a_top_level_semver_line(tmp_path, text):
    with pytest.raises(codeinfo.ContractError, match="no version: line"):
        codeinfo.read_version(write_contract(tmp_path, text))


def test_missing_too_large_and_binary_contracts_are_refused_with_the_path(tmp_path):
    with pytest.raises(codeinfo.ContractError, match="no contract file"):
        codeinfo.read_version(tmp_path)
    (tmp_path / "module.yaml").write_bytes(b"version: 1.0.0\n" + b"#" * (codeinfo.MAX_CONTRACT_BYTES + 1))
    with pytest.raises(codeinfo.ContractError, match="larger than"):
        codeinfo.read_version(tmp_path)
    (tmp_path / "module.yaml").write_bytes(b"version: 1.0.0\n\xff\xfe")
    with pytest.raises(codeinfo.ContractError, match="not UTF-8"):
        codeinfo.read_version(tmp_path)
    (tmp_path / "module.yaml").unlink()
    (tmp_path / "module.yaml").mkdir()
    with pytest.raises(codeinfo.ContractError, match="no contract file"):
        codeinfo.read_version(tmp_path)


def test_contract_number_is_read_or_none(tmp_path):
    assert codeinfo.read_contract_number(PROJECT_ROOT) == 2
    assert codeinfo.read_contract_number(write_contract(tmp_path, 'version: "1.0.0"\n')) is None
    assert codeinfo.read_contract_number(write_contract(tmp_path, "contract: 3  # next\n")) == 3


def test_commit_is_a_full_id_or_none_outside_a_checkout(tmp_path):
    commit = codeinfo.read_commit(PROJECT_ROOT)
    assert commit is None or codeinfo.COMMIT_ID.fullmatch(commit)
    assert codeinfo.read_commit(tmp_path) is None


def checkout_head():
    """Return the commit `git rev-parse HEAD` names for the clone, or None outside a checkout."""
    reply = subprocess.run(["git", "-C", str(PROJECT_ROOT), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return reply.stdout.strip() if reply.returncode == 0 else None


def test_commit_is_the_checkouts_head():
    """read_commit and running_code name the very commit git has checked out, never None in a checkout."""
    head = checkout_head()
    if head is None:
        pytest.skip("the tests run outside a git checkout")
    assert codeinfo.read_commit(PROJECT_ROOT) == head
    assert codeinfo.running_code()["commit"] == head


def test_commit_is_none_when_git_is_missing_or_hangs(tmp_path, monkeypatch):
    assert codeinfo.read_commit(PROJECT_ROOT, git_bin=str(tmp_path / "no-such-git")) is None

    def hang(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=codeinfo.GIT_TIMEOUT_SECONDS)

    monkeypatch.setattr(codeinfo.subprocess, "run", hang)
    assert codeinfo.read_commit(PROJECT_ROOT) is None


def test_commit_refuses_an_answer_that_is_not_a_commit_id(tmp_path, monkeypatch):
    fake = tmp_path / "git"
    fake.write_text("#!/bin/sh\necho 'not-a-commit; rm -rf /'\n", encoding="utf-8")
    fake.chmod(0o755)
    assert codeinfo.read_commit(PROJECT_ROOT, git_bin=str(fake)) is None


def test_running_code_names_all_three_and_is_read_once():
    first = codeinfo.running_code()
    assert set(first) == {"version", "commit", "contract"}
    assert first["version"] == config.VERSION and first["contract"] == 2
    assert codeinfo.running_code() is first
