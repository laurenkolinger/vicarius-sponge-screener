"""One screening dataset: its data folder, store, settings, watched stretches, added species, and queues.

Standalone, the screener has one workspace, the ``--data-dir`` folder. In
VICARIUS mode every run folder is a workspace of its own, opened the first
time a request names that run, so two runs never share a sighting, an ID
counter, a settings file, or a tracking queue.

settings.json is read again whenever the file on disk changes (its inode,
modification time or size), because one server lives for days and a person
may edit export_root by hand between sightings. A re-read that finds a file
that is not a JSON object (a typo, or an editor caught halfway through a
write) keeps the settings in memory and leaves the file where it is; only the
first open sets an unreadable file aside, as load_settings does.
"""

import json
import sys
import threading
from pathlib import Path
from typing import Any, Callable, List, Mapping, Optional, Sequence, Tuple

from screener import runstate
from screener.coverage import WATCHED_FILE, WatchStore
from screener.custom_species import load_custom_species, save_custom_species
from screener.settings import Settings, load_settings, save_settings, validate_annotator
from screener.species import PIN_KEYS, Species, validate_pins
from screener.store import ObservationStore
from screener.tracking import Tracker
from screener.video_export import VideoExporter

SETTINGS_FILE = "settings.json"
SETTINGS_FIELDS = ("annotator", "pins")
EXPORTS_FOLDER = "exports"
NO_ANNOTATOR = "annotator: empty; type your initials in the Annotator field first"

TrackerFactory = Callable[[ObservationStore], Tracker]
VideoExportFactory = Callable[["Workspace"], VideoExporter]
FileSignature = Optional[Tuple[int, int, int]]


class Workspace:
    """The store, settings, watched stretches, added species, tracker, and video export of one data folder.

    Attributes:
        name: The VICARIUS run folder name, or None for the standalone data folder.
        data_dir: The folder with observations.csv, videos_screened.csv,
            frames/, crops/, tracks/, trash/, .lock, settings.json,
            watched.json, and custom_species.csv.
        identity: ``(device, inode)`` of data_dir when it was opened, so a run
            folder deleted and made again under the same name is noticed.
        project_file: The run's project.json, or None standalone.
        store: The ObservationStore of data_dir.
        watch: The watched stretches of every video, kept in watched.json.
        tracker: The tracking queue that writes into this store's tracks/.
        video_export: The background job that renders this data folder's
            videos with their IDs drawn on, or None when no factory was given.
        export_lock: Held while a package of this data folder is written.
    """

    def __init__(
        self,
        data_dir: Path,
        species: Sequence[Species],
        site_names: Mapping[str, str],
        make_tracker: TrackerFactory,
        default_export_root: Optional[Path] = None,
        name: Optional[str] = None,
        project_file: Optional[Path] = None,
        make_video_export: Optional[VideoExportFactory] = None,
    ) -> None:
        """Open the data folder, read its settings and added species, and start its tracker.

        Args:
            data_dir: The data folder. It is created when missing.
            species: The list from load_species.
            site_names: ``{site code: site name}``.
            make_tracker: Builds the tracker for a store.
            default_export_root: The export folder when settings.json names
                none; None keeps the app default.
            name: The run folder name, or None standalone.
            project_file: The run's project.json, or None standalone.
            make_video_export: Builds the video export job for this workspace, or None for none.

        Raises:
            ValueError, StoreError: From ObservationStore.
            OSError: When settings.json exists and cannot be read.
        """
        self.name = name
        self.data_dir = Path(data_dir)
        self.project_file = project_file
        self._added_species = load_custom_species(self.data_dir, [item.code for item in species])
        self._species = [*species, *self._added_species]
        self.store = ObservationStore(self.data_dir, self._species, site_names)
        self.watch = WatchStore(self.data_dir / WATCHED_FILE)
        self.export_lock = threading.Lock()
        folder = self.data_dir.stat()
        # A folder made again under the same name usually gets a new inode; when
        # the disk reuses the old one, the settings re-read still sees the new
        # folder's missing or different settings.json.
        self.identity = (folder.st_dev, folder.st_ino)
        self._settings_path = self.data_dir / SETTINGS_FILE
        self._default_export_root = default_export_root
        self._settings_lock = threading.Lock()
        self._settings_signature = self._signature()
        self._settings = load_settings(self._settings_path, self._species, default_export_root)
        self.tracker = make_tracker(self.store)
        self.video_export: Optional[VideoExporter] = make_video_export(self) if make_video_export is not None else None

    def close(self) -> None:
        """Stop this workspace's video export job, then its tracker."""
        if self.video_export is not None:
            self.video_export.close()
        self.tracker.close()

    # ----- species -----

    @property
    def species(self) -> List[Species]:
        """The species list of this data folder: the configured species, then the added ones."""
        with self._settings_lock:
            return list(self._species)

    def find_or_add_species(self, name: str, new_species: Callable[[List[str]], Species], add_guide_entry: Callable[[Species], None]) -> Species:
        """Return the species with this name, adding it to this data folder's list when it is new.

        Args:
            name: The cleaned name, compared without regard to case.
            new_species: Builds the new species from the codes already taken.
            add_guide_entry: Writes its guide entry. It runs first, so a guide
                that cannot take the species leaves the list unchanged.

        Returns:
            The known or the added species.

        Raises:
            ValueError: From new_species when no code is free.
            OSError: When the guide or custom_species.csv cannot be written.
        """
        with self._settings_lock:
            known = next((item for item in self._species if item.name.casefold() == name.casefold()), None)
            if known is not None:
                return known
            added = new_species([item.code for item in self._species])
            add_guide_entry(added)
            save_custom_species(self.data_dir, [*self._added_species, added])
            self._added_species.append(added)
            self._species.append(added)
            self.store.add_species(added)
            return added

    # ----- settings -----

    def _signature(self) -> FileSignature:
        """Return ``(inode, modification time in ns, size)`` of settings.json, or None when it is missing."""
        try:
            status = self._settings_path.stat()
        except FileNotFoundError:
            return None
        return (status.st_ino, status.st_mtime_ns, status.st_size)

    def _refresh(self) -> None:
        """Read settings.json again when the file changed on disk; call with the settings lock held.

        The file's signature is taken once, before the read, so an edit made
        during the read is caught by the next call. A file that cannot be read,
        or that is not a JSON object, keeps the settings in memory, stays where
        it is, and prints one stderr line, so a hand edit in progress never
        resets the pins or the annotator.
        """
        try:
            signature = self._signature()
            if signature == self._settings_signature:
                return
            self._settings_signature = signature
            if signature is not None and not self._parses_as_object():
                sys.stderr.write(
                    f"settings: {self._settings_path} is not a JSON object right now; keeping the settings in memory "
                    "until the file is fixed\n"
                )
                return
            self._settings = load_settings(self._settings_path, self._species, self._default_export_root)
        except OSError as error:
            sys.stderr.write(f"settings: could not read {self._settings_path} ({error}); keeping the settings in memory\n")

    def _parses_as_object(self) -> bool:
        """Say whether settings.json holds a JSON object right now.

        Returns:
            True for a JSON object; False for anything else, including text that is not UTF-8.

        Raises:
            OSError: When the file cannot be read.
        """
        try:
            return isinstance(json.loads(self._settings_path.read_bytes().decode("utf-8")), dict)
        except (ValueError, RecursionError):
            return False

    def settings(self) -> Settings:
        """Return a copy of the current settings, read again first when settings.json changed on disk."""
        with self._settings_lock:
            self._refresh()
            return Settings(self._settings.annotator, dict(self._settings.pins), self._settings.export_root)

    def annotator(self) -> str:
        """Return the annotator initials, refusing when nobody has typed any.

        Raises:
            ValueError: NO_ANNOTATOR when settings.json holds no initials.
        """
        current = self.settings().annotator
        if not current:
            raise ValueError(NO_ANNOTATOR)
        return current

    def pinned_codes(self) -> List[str]:
        """Return the species codes on the number keys, in keyboard order."""
        pins = self.settings().pins
        return [pins[key] for key in PIN_KEYS if pins[key] is not None]

    def update_settings(self, fields: Any) -> None:
        """Change the annotator or the pins and save settings.json.

        Args:
            fields: A JSON object with ``annotator`` and/or ``pins``.

        Raises:
            ValueError: Starting with ``settings``, ``annotator``, ``pins``,
                or ``pins.<key>`` when the object has other fields, no field,
                or a field that fails its check. Nothing is saved.
            OSError: When settings.json cannot be written.
        """
        if not isinstance(fields, Mapping):
            raise ValueError(f"settings: expected a JSON object, got {type(fields).__name__}")
        unknown = [name for name in fields if name not in SETTINGS_FIELDS]
        if unknown:
            raise ValueError(f"settings: unknown field {unknown[0]!r}; expected {' or '.join(SETTINGS_FIELDS)}")
        if not fields:
            raise ValueError(f"settings: nothing to change; send {' or '.join(SETTINGS_FIELDS)}")
        with self._settings_lock:
            self._refresh()
            annotator = self._settings.annotator
            pins = dict(self._settings.pins)
            if "annotator" in fields:
                annotator = validate_annotator(fields["annotator"])
            if "pins" in fields:
                pins = validate_pins(fields["pins"], self._species)
            changed = Settings(annotator, pins, self._settings.export_root)
            save_settings(self._settings_path, changed)
            self._settings = changed
            self._settings_signature = self._signature()

    # ----- run bookkeeping -----

    def note_screening(self) -> None:
        """Mark the run's Screen videos step running in project.json (standalone: nothing)."""
        if self.project_file is not None:
            runstate.mark_step(self.project_file, runstate.SCREEN_STEP, runstate.SCREEN_STEP_NAME, runstate.RUNNING)

    def note_export(self, package: str, rows: int) -> None:
        """Mark the run's export step completed and log the export in project.json (standalone: nothing).

        Args:
            package: The package folder name.
            rows: How many sightings it holds.
        """
        if self.project_file is not None:
            runstate.record_export(self.project_file, self.settings().annotator, package, rows)
