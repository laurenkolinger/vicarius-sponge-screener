"""Tests for tools/install_dock_app.sh: what makes the dock app restart a running screener.

The dock app restarts a running server when anything the server reads at start
is newer than the process. The version is read from module.yaml at start, so
module.yaml must count, or a version raise alone leaves the old version in the
health answer until the next restart.
"""

import re
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCK_SCRIPT = PROJECT_ROOT / "tools" / "install_dock_app.sh"
CODE_MTIME = re.compile(r"^code_mtime\(\) \{\n.*?^\}\n", re.MULTILINE | re.DOTALL)
# The fake stat prints this time for module.yaml and 1 for every other file.
MODULE_YAML_TIME = "999"


def make_project(root: Path) -> Path:
    """Lay out the files code_mtime looks at: screener.py, a package, a config folder and module.yaml."""
    (root / "screener").mkdir(parents=True)
    (root / "config").mkdir()
    for name in ("screener.py", "screener/server.py", "config/settings.csv", "module.yaml"):
        (root / name).write_text("x\n", encoding="utf-8")
    return root


def make_fake_stat(folder: Path) -> Path:
    """Write a stat stand-in that answers `stat -f %m FILE...` with one time per file."""
    folder.mkdir()
    fake = folder / "stat"
    fake.write_text('#!/bin/sh\nshift 2\nfor f in "$@"; do\n  case "$f" in\n'
                    f'    */module.yaml) echo {MODULE_YAML_TIME} ;;\n    *) echo 1 ;;\n  esac\ndone\n',
                    encoding="utf-8")
    fake.chmod(0o755)
    return folder


def test_code_mtime_counts_module_yaml(tmp_path):
    """code_mtime reports module.yaml's time, so a version raise alone restarts the server."""
    function = CODE_MTIME.search(DOCK_SCRIPT.read_text(encoding="utf-8"))
    assert function is not None, f"no code_mtime function in {DOCK_SCRIPT}"
    project = make_project(tmp_path / "project")
    fake_bin = make_fake_stat(tmp_path / "bin")
    script = f'PROJECT="{project}"\n{function.group(0)}code_mtime\n'
    reply = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False,
                           env={"PATH": f"{fake_bin}:/usr/bin:/bin"})
    assert reply.returncode == 0, reply.stderr
    assert reply.stdout.strip() == MODULE_YAML_TIME
