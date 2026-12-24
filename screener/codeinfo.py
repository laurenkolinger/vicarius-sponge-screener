"""Name the code that is running: version, contract number and commit.

The version and the contract number come from ``module.yaml`` at the clone
root, the only place the version is written. The commit comes from one
read-only ``git rev-parse HEAD`` call. The health route reads all three once,
when the server is made, so a health answer never waits on git.

Standard library only; nothing is written.

Example::

    >>> read_version()            # the top-level version: line of module.yaml
    '1.3.0'
"""

import functools
import re
import subprocess
from pathlib import Path
from typing import Dict, Optional

# The clone root: the folder holding module.yaml and the screener package.
REPO_DIR = Path(__file__).resolve().parent.parent
CONTRACT_FILE = "module.yaml"
# The real module.yaml is about 8 KB; anything far larger is not ours.
MAX_CONTRACT_BYTES = 256 * 1024
# A top-level version or contract line, quoted or not, comment allowed.
VERSION_LINE = re.compile(r"""^version:[ \t]*["']?([0-9]+\.[0-9]+\.[0-9]+)["']?[ \t]*(?:#.*)?$""", re.MULTILINE)
CONTRACT_LINE = re.compile(r"""^contract:[ \t]*([0-9]+)[ \t]*(?:#.*)?$""", re.MULTILINE)
# A full commit id: SHA-1 (40 hex characters) or SHA-256 (64).
COMMIT_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
GIT_BIN = "git"
GIT_TIMEOUT_SECONDS = 2.0
# No optional lock files, no prompt, plain text: reading the commit changes nothing.
GIT_ENV = {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C", "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}


class ContractError(RuntimeError):
    """module.yaml is missing, unreadable, too large, not UTF-8, or lacks a version line."""


def read_contract_text(repo: Path = REPO_DIR) -> str:
    """Return the text of the clone's module.yaml.

    Args:
        repo: The clone root.

    Returns:
        The file's text, decoded as UTF-8.

    Raises:
        ContractError: Naming the file when it is missing, not a regular file,
            larger than MAX_CONTRACT_BYTES, unreadable, or not UTF-8.
    """
    path = Path(repo) / CONTRACT_FILE
    try:
        if not path.is_file():
            raise ContractError(f"Sponge Screener found no contract file at {path}.")
        with path.open("rb") as handle:
            data = handle.read(MAX_CONTRACT_BYTES + 1)
    except OSError as error:
        raise ContractError(f"Sponge Screener could not read its contract file {path}: {error}") from error
    if len(data) > MAX_CONTRACT_BYTES:
        raise ContractError(f"Sponge Screener's contract file {path} is larger than {MAX_CONTRACT_BYTES} bytes.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ContractError(f"Sponge Screener's contract file {path} is not UTF-8 text: {error}") from error


def read_version(repo: Path = REPO_DIR) -> str:
    """Return the MAJOR.MINOR.PATCH version on module.yaml's top-level version line.

    Raises:
        ContractError: When the file cannot be read or has no such line.
    """
    found = VERSION_LINE.search(read_contract_text(repo))
    if found is None:
        raise ContractError(f"Sponge Screener found no version: line in {Path(repo) / CONTRACT_FILE}.")
    return found.group(1)


def read_contract_number(repo: Path = REPO_DIR) -> Optional[int]:
    """Return the contract number module.yaml names, or None when it names none.

    Raises:
        ContractError: When the file cannot be read.
    """
    found = CONTRACT_LINE.search(read_contract_text(repo))
    return int(found.group(1)) if found else None


def read_commit(repo: Path = REPO_DIR, git_bin: str = GIT_BIN) -> Optional[str]:
    """Return the full commit the clone has checked out, or None when git cannot say.

    Args:
        repo: The clone root.
        git_bin: The git program to run.

    Returns:
        A 40 or 64 character commit id, or None outside a git checkout, when
        git is missing, fails, or takes longer than GIT_TIMEOUT_SECONDS.
    """
    try:
        reply = subprocess.run([git_bin, "--no-optional-locks", "-C", str(repo), "rev-parse", "HEAD"],
                               capture_output=True, timeout=GIT_TIMEOUT_SECONDS, env=GIT_ENV, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    text = reply.stdout.decode("ascii", errors="replace").strip()
    return text if reply.returncode == 0 and COMMIT_ID.fullmatch(text) else None


@functools.lru_cache(maxsize=1)
def running_code() -> Dict[str, object]:
    """Return {version, commit, contract} of the code this process runs, read once and kept.

    Raises:
        ContractError: When module.yaml has no version, as importing
            screener.config already would.
    """
    return {"version": read_version(), "commit": read_commit(), "contract": read_contract_number()}
