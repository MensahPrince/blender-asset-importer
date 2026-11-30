"""Shared by brush importers: builds one packed file per category."""

import json
import queue
import subprocess
import tempfile
import threading
from abc import abstractmethod
from collections.abc import Iterator
from itertools import groupby
from pathlib import Path
from urllib.parse import quote

import bpy

from ..library import ensure_catalogs
from .base import ADDED, EXISTS, FAILED, AssetEntry, Importer, Progress, Result

_WORKER = Path(__file__).with_name("brush_worker.py")
OUTPUT_SUFFIX = ".brushes.blend"
_TAG = "@ASSET_IMPORTER@"  # Keep in sync with brush_worker.py.


def _catalog(entry: AssetEntry) -> str:
    category = entry.category or "Uncategorized"
    return "Brushes/" + category.replace(":", "-").replace("/", "-")


def _target(entry: AssetEntry, library: Path) -> Path:
    """One file per category, directly in the asset folder."""
    # The pack keeps equally named categories of different packs apart, and the
    # suffix keeps us from replacing files that are not ours.
    pack = quote(entry.pack, safe=" []+(),&'")
    category = quote(entry.category or "Uncategorized", safe=" []+(),&'")
    return library / f"{pack} - {category}{OUTPUT_SUFFIX}"


def brush_names(blend: Path) -> list[str]:
    # Blender refuses to load from the file that is currently open.
    if bpy.data.filepath and Path(bpy.data.filepath).resolve() == blend.resolve():
        return [b.name for b in bpy.data.brushes if b.library is None]
    with bpy.data.libraries.load(str(blend)) as (src, _dst):
        return list(src.brushes)


def _run_worker(job: dict) -> Iterator[dict | None]:
    """Build one file in a background Blender, yielding its messages.

    Yields None while there are none. Closing the iterator kills the worker.
    """
    with tempfile.TemporaryDirectory(prefix="asset_importer_") as tmp:
        job_file = Path(tmp) / "job.json"
        job_file.write_text(json.dumps(job), encoding="utf-8")
        command = [bpy.app.binary_path, "--background", "--factory-startup"]
        command += ["--disable-autoexec", "--python-exit-code", "1"]
        command += ["--python", str(_WORKER), "--", str(job_file)]
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
            errors="replace",
        )
        lines = queue.SimpleQueue()

        def read():
            # Must not touch bpy: this is not the main thread.
            for line in process.stdout:
                if line.startswith(_TAG):
                    lines.put(line.removeprefix(_TAG))
            lines.put(None)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            while True:
                try:
                    line = lines.get_nowait()
                except queue.Empty:
                    yield None
                    continue
                if line is None:
                    break
                yield json.loads(line)
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
            reader.join()
            process.stdout.close()


class PackingImporter(Importer):
    def source_key(self, entry: AssetEntry) -> str:
        """Entries of one category can share a job when their keys are equal."""
        return ""

    @abstractmethod
    def job(self, entries: list[AssetEntry], options: dict) -> dict:
        """The importer-specific part of the worker job, including its items."""

    def import_assets(self, entries, library, overwrite, options):
        catalogs = ensure_catalogs(library, {_catalog(e) for e in entries})

        def key(entry):
            return self.source_key(entry), str(_target(entry, library))

        for _, group in groupby(sorted(entries, key=key), key=key):
            yield from self._import_file(list(group), library, catalogs, overwrite, options)

    def _import_file(self, entries, library, catalogs, overwrite, options):
        target = _target(entries[0], library)
        try:
            existing = brush_names(target) if target.exists() else []
        except OSError as ex:
            yield from (Result(e, FAILED, f"cannot read {target}: {ex}") for e in entries)
            return

        todo = {}
        for entry in entries:
            if entry.name in existing and not overwrite:
                yield Result(entry, EXISTS)
            else:
                todo[entry.name] = entry
        if not todo:
            return

        temp = target.with_name(f".{target.stem}.tmp.blend")
        job = {
            "target": str(target),
            "temp": str(temp),
            "catalog": catalogs[_catalog(entries[0])],
            "existing": existing,
            **self.job(list(todo.values()), options),
        }
        try:
            count = len(todo)
            label = entries[0].category or "Uncategorized"
            yield Progress(0.0, f"{label}: opening")
            for message in _run_worker(job):
                if message is None:
                    yield None
                elif "progress" in message:
                    text = f"{label}: {message['text']}"
                    yield Progress(message["progress"] * count, text)
                else:
                    status = FAILED if message["error"] else ADDED
                    yield Result(todo.pop(message["name"]), status, message["error"])
        finally:
            temp.unlink(missing_ok=True)
        # Anything left means the worker crashed, for example out of memory.
        for entry in todo.values():
            yield Result(entry, FAILED, f"background Blender failed on {target.name}")
