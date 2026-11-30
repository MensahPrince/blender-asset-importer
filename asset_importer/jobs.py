"""Runs one import at a time, in small steps, so Blender stays responsive."""

from collections import Counter
from pathlib import Path

import bpy

from .importers.base import ADDED, EXISTS, FAILED, Progress, Result
from .library import ensure_registered, is_safe_to_change

_INTERVAL = 0.1
# Upper bound per step, so many instant results do not block the interface.
_MAX_EVENTS = 200


class ImportJob:
    def __init__(self, importer, entries, library: Path, overwrite: bool, options: dict):
        self.total = len(entries)
        self.counts = Counter()
        self.first_error = ""
        self.text = "Starting"
        self.cancelled = False
        self.finished = False
        self._partial = 0.0
        self._steps = self._run(importer, entries, library, overwrite, options)

    @staticmethod
    def _run(importer, entries, library, overwrite, options):
        ensure_registered(library)
        yield from importer.import_assets(entries, library, overwrite, options)

    @property
    def factor(self) -> float:
        done = self.counts.total() + self._partial
        return min(done / self.total, 1.0) if self.total else 1.0

    def step(self) -> None:
        """Handle the events that are ready, without waiting for more."""
        try:
            for _ in range(_MAX_EVENTS):
                event = next(self._steps)
                if event is None:  # Nothing ready yet.
                    return
                self._handle(event)
        except StopIteration:
            self.finished = True
        except Exception as ex:
            self.first_error = str(ex) or type(ex).__name__
            self.counts[FAILED] += self.total - self.counts.total()
            self.finished = True
            print(f"Asset Importer: {self.first_error}")

    def _handle(self, event) -> None:
        if isinstance(event, Progress):
            self._partial, self.text = event.done, event.text
        elif isinstance(event, Result):
            self._partial = 0.0
            self.counts[event.status] += 1
            if event.status == FAILED:
                self.first_error = self.first_error or event.message
                print(f"Asset Importer: {event.entry.name}: {event.message}")

    def cancel(self) -> None:
        if not self.finished:
            self._steps.close()  # Stops the background Blender.
            self.cancelled = self.finished = True

    def summary(self) -> str:
        text = (
            f"{self.counts[ADDED]} added, {self.counts[EXISTS]} already in library, "
            f"{self.counts[FAILED]} failed"
        )
        if self.cancelled:
            text = f"Cancelled: {text}"
        if self.counts[FAILED]:
            text += f": {self.first_error}"
        return text


current: ImportJob | None = None
last: ImportJob | None = None


def start(job: ImportJob) -> None:
    global current, last
    current, last = job, None
    # Persistent: opening another file must not abandon the import.
    bpy.app.timers.register(_tick, first_interval=0.0, persistent=True)
    _redraw()


def cancel() -> None:
    if current:
        current.cancel()
        _finish()


def forget() -> None:
    """Stop everything, when the add-on is disabled or Blender quits."""
    global current, last
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if current:
        current.cancel()
    current = last = None


def _tick():
    if current is None:
        return None
    current.step()
    if current.finished:
        _finish()
        return None
    _redraw()
    return _INTERVAL


def _finish() -> None:
    global current, last
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    current, last = None, current
    print(f"Asset Importer: {last.summary()}")
    refresh_library()
    _redraw()


def _areas():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            yield window, area


def refresh_library() -> None:
    if not is_safe_to_change():
        return
    for window, area in _areas():
        with bpy.context.temp_override(window=window, area=area):
            if bpy.ops.asset.library_refresh.poll():
                bpy.ops.asset.library_refresh()
                return


def _redraw() -> None:
    for _, area in _areas():
        if area.type == "VIEW_3D":
            area.tag_redraw()
