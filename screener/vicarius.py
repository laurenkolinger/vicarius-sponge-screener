"""Where Sponge Screener keeps things when the VICARIUS desktop runs it (``screener.py --vicarius``).

VICARIUS mints run folders under ``<module folder>/inprocess/`` and every run
folder is a screening data folder. The video chunk cache, converted copies
and the bucket listing go to a work folder off the synced drive, named in
``config/vicarius.ini``:

    [vicarius]
    work_root = /mnt/rip/vicarius_data/sponge_screener
    # runs_root = <module folder>/inprocess   (optional; this is the default)

The variable VICARIUS_SPONGE_SCREENER_WORK_ROOT, when set, names the work
folder in place of the file's value. The work folder must already exist, or
its parent must be a mount point, so an unmounted disk is refused rather than
filled in on the system disk: an unmounted disk is an empty folder on the
system disk, not a mount point, and the work folder made on the mounted disk
is not there. The module's data folder in the data home is made by the
platform's drive layout tool, never by the screener. A work folder inside the
module folder is refused, because the drive sync copies everything there.
"""

import configparser
import os
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Union

SECTION = "vicarius"
WORK_ROOT_KEY = "work_root"
WORK_ROOT_ENV = "VICARIUS_SPONGE_SCREENER_WORK_ROOT"
ENVIRONMENT_SOURCE = "the environment"
RUNS_ROOT_KEY = "runs_root"
CACHE_FOLDER = "cache"
RUNS_FOLDER = "inprocess"
CONTROL_CATEGORY = "Cc"


class VicariusConfigError(ValueError):
    """config/vicarius.ini is missing, unreadable, or names a folder the screener must not use."""


@dataclass(frozen=True)
class VicariusPaths:
    """The folders of VICARIUS mode.

    Attributes:
        runs_root: The folder VICARIUS mints run folders in.
        cache_dir: The video chunk cache, converted copies and bucket listing,
            ``<work_root>/cache``.
    """

    runs_root: Path
    cache_dir: Path


def _absolute_folder(raw: Any, key: str, source: Union[Path, str]) -> Path:
    """Check one folder setting from the ini file.

    Args:
        raw: The text from the file.
        key: The setting name, for messages.
        source: The ini file, or the environment, for messages.

    Returns:
        The folder as an absolute, normalized path.

    Raises:
        VicariusConfigError: When the value is blank, holds a control
            character, or is not an absolute path.
    """
    text = (raw or "").strip()
    if not text:
        raise VicariusConfigError(f"{key}: blank in {source}; give an absolute folder path")
    if any(unicodedata.category(char) == CONTROL_CATEGORY for char in text):
        raise VicariusConfigError(f"{key}: holds a control character in {source}")
    if not os.path.isabs(text):
        raise VicariusConfigError(f"{key}: {text!r} in {source} is not an absolute path")
    return Path(os.path.normpath(text))


def load_vicarius_paths(ini_path: Path, module_dir: Path) -> VicariusPaths:
    """Read config/vicarius.ini and work out the folders of VICARIUS mode.

    Args:
        ini_path: The ini file, normally ``<clone>/config/vicarius.ini``.
        module_dir: The module folder, the parent of the clone, which the
            drive sync copies.

    Returns:
        The runs folder (``runs_root``, default ``<module_dir>/inprocess``)
        and the cache folder (``<work_root>/cache``). A non-blank
        VICARIUS_SPONGE_SCREENER_WORK_ROOT names the work folder in place of
        the file's ``work_root``, which must still be present and valid.

    Raises:
        VicariusConfigError: When the file is missing or unreadable, has no
            ``[vicarius]`` section or ``work_root``, a folder value is blank,
            relative or holds a control character, the work folder sits
            inside the module folder, or the work folder does not exist and
            its parent is not a mount point.
    """
    source = Path(ini_path)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(source, encoding="utf-8") as handle:
            parser.read_file(handle)
    except FileNotFoundError as error:
        raise VicariusConfigError(f"{source}: missing; it names the work folder for VICARIUS mode") from error
    except (OSError, UnicodeDecodeError, configparser.Error) as error:
        raise VicariusConfigError(f"{source}: unreadable ({type(error).__name__}: {error})") from error
    if not parser.has_section(SECTION):
        raise VicariusConfigError(f"{source}: no [{SECTION}] section")
    settings = parser[SECTION]
    if WORK_ROOT_KEY not in settings:
        raise VicariusConfigError(f"{WORK_ROOT_KEY}: missing from [{SECTION}] in {source}")
    work_root = _absolute_folder(settings.get(WORK_ROOT_KEY), WORK_ROOT_KEY, source)
    override = os.environ.get(WORK_ROOT_ENV, "")
    if override.strip():
        work_root = _absolute_folder(override, WORK_ROOT_ENV, ENVIRONMENT_SOURCE)
    module = Path(os.path.abspath(module_dir))
    if work_root == module or module in work_root.parents:
        raise VicariusConfigError(
            f"{WORK_ROOT_KEY}: {work_root} is inside the module folder {module}, which the drive sync copies; "
            "name a folder off the synced drive, such as /mnt/rip/vicarius_data/sponge_screener"
        )
    if not work_root.is_dir() and not os.path.ismount(work_root.parent):
        raise VicariusConfigError(
            f"{WORK_ROOT_KEY}: {work_root} does not exist and its parent {work_root.parent} is not a mounted disk; "
            "is that disk mounted? Create the folder by hand on the right disk to use another place"
        )
    if RUNS_ROOT_KEY in settings:
        runs_root = _absolute_folder(settings.get(RUNS_ROOT_KEY), RUNS_ROOT_KEY, source)
    else:
        runs_root = module / RUNS_FOLDER
    return VicariusPaths(runs_root=runs_root, cache_dir=work_root / CACHE_FOLDER)
