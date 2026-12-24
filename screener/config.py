"""Constants and folder locations shared by every Sponge Lab module.

Every tunable number in the app lives here under a name, so no module carries
an unexplained literal.
"""

import os
from pathlib import Path

from screener.codeinfo import read_version

# The version is written once, on the version: line of module.yaml.
VERSION = read_version()

APP_ROOT = Path(__file__).resolve().parent.parent

# The public UVI bucket that holds the TCRMP videos, and the only part of it
# the app may read.
BUCKET_URL = "https://uviai.s3.us-west-2.amazonaws.com"
KEY_PREFIX = "TCRMP_video_ondeck/"
MAX_KEY_LENGTH = 1024

# Relay tuning. One connection from St. Thomas to us-west-2 delivers about
# 11 to 20 Mbps and the 2024 videos run at 52 Mbps, so the relay fetches many
# chunks at once.
CHUNK_SIZE = 4 * 1024 * 1024
RELAY_WORKERS = 16
READ_AHEAD_CHUNKS = 24
CHUNK_RETRIES = 3
CACHE_CAP_BYTES = 60 * 1024 ** 3
CACHE_KEEP_SECONDS = 600
CATALOG_MAX_AGE_SECONDS = 86400

HOST = "127.0.0.1"
# Standalone port (python3 screener.py on a laptop), and the port the VICARIUS
# desktop opens the module on (python3 screener.py --vicarius).
PORT = 8770
VICARIUS_PORT = 5098
MAX_BODY_BYTES = 120 * 1024 * 1024

# Extensions Chrome plays directly, and every extension the catalog lists.
PLAYABLE_EXTENSIONS = frozenset({"mp4", "m4v", "mov"})
VIDEO_EXTENSIONS = frozenset({"mp4", "m4v", "mov", "mts", "m2t", "avi", "mxf", "wmv"})

# Sighting limits.
CROP_SIZE = 512
MAX_IMAGE_BYTES = 40 * 1024 * 1024
MAX_NOTE_LENGTH = 500
MAX_TIME_SECONDS = 86400
TALLY_TARGET = 3

# No default initials: the annotator field starts on the initials VICARIUS
# signs a person in with, then on what the data folder remembers, and is blank
# otherwise (VICARIUS rule: never a default such as LO). A sighting refuses to
# save until the field holds initials.
DEFAULT_ANNOTATOR = ""

# Sponge tracking. OpenCV lives only in the Python of .venv-track, so the
# server runs track_worker.py there, one sighting at a time, in the
# background. Without that Python the app works as before: marks stay where
# they were clicked.
TRACK_PYTHON = APP_ROOT / ".venv-track" / "bin" / "python"
TRACK_WORKER = APP_ROOT / "screener" / "track_worker.py"
# A job decodes about 27 seconds of video and usually takes 3 to 30 seconds;
# one that has not answered after this long is stopped and counts as failed.
TRACK_TIMEOUT_SECONDS = 300.0
# A failed job waits this long before the page's next request queues it again.
TRACK_RETRY_SECONDS = 300.0

# Export packages land here unless data/settings.json names another folder
# (for example the synced OnDeck folder in Google Drive). The environment
# variable SCREENER_EXPORT_ROOT sets the default for a fresh install.
DEFAULT_EXPORT_ROOT = Path(os.environ.get("SCREENER_EXPORT_ROOT", str(APP_ROOT / "exports")))


# The January counts the coverage grid of a VICARIUS run compares with: an earlier
# observations.csv, read in place and never written. module.yaml declares this
# location as locations.january_reference; the environment variable overrides the
# default. Standalone, the grid reads reference_observations.csv in the data folder.
REFERENCE_ENV = "VICARIUS_SPONGE_SCREENER_JANUARY_REFERENCE"
DEFAULT_REFERENCE_FILE = "/mnt/rip/vicarius_data/sponge_screener/reference_observations.csv"


def reference_file() -> Path:
    """Return the January reference file a VICARIUS run reads.

    Returns:
        The path in the VICARIUS_SPONGE_SCREENER_JANUARY_REFERENCE environment
        variable when set, otherwise DEFAULT_REFERENCE_FILE.

    Raises:
        ValueError: Starting with the variable's name when its value is not an
            absolute path.
    """
    value = os.environ.get(REFERENCE_ENV) or DEFAULT_REFERENCE_FILE
    if not os.path.isabs(value):
        raise ValueError(f"{REFERENCE_ENV}: expected an absolute file path, got {value!r}")
    return Path(value)


def data_dir() -> Path:
    """Return the folder that holds sightings, images, and settings.

    Returns:
        The path in the SCREENER_DATA_DIR environment variable when set,
        otherwise ``<app root>/data``.
    """
    return Path(os.environ.get("SCREENER_DATA_DIR", str(APP_ROOT / "data")))


def cache_dir() -> Path:
    """Return the folder that holds video chunks, converted files, and listings.

    Returns:
        The path in the SCREENER_CACHE_DIR environment variable when set,
        otherwise ``<app root>/cache``.
    """
    return Path(os.environ.get("SCREENER_CACHE_DIR", str(APP_ROOT / "cache")))


GUIDE_FOLDER = "guide"


def guide_dir() -> Path:
    """Return the species guide folder used when the app has no data folder of its own (VICARIUS mode).

    Returns:
        ``<app root>/data/guide``, where tools/fetch_guide_images.py writes the
        reference photos and guide.json.
    """
    return APP_ROOT / "data" / GUIDE_FOLDER


def config_dir() -> Path:
    """Return the folder that holds species.csv and sites.csv."""
    return APP_ROOT / "config"


def static_dir() -> Path:
    """Return the folder that holds the page, its script, and its stylesheet."""
    return APP_ROOT / "static"
