"""The on-disk asset library that imported assets are saved to."""

import os
import uuid
from pathlib import Path

import bpy

LIBRARY_NAME = "Asset Importer"
_CATALOG_FILE = "blender_assets.cats.txt"
_HEADER = "# Asset catalog definitions for Blender.\n\nVERSION 1\n\n"
_NAMESPACE = uuid.UUID("6b1f7c0e-93d4-4e0a-8a6e-2f8f6f0f4c11")


def default_directory() -> Path:
    """Blender's default asset folder, or where Blender would put it."""
    libraries = [
        lib for lib in bpy.context.preferences.filepaths.asset_libraries if lib.path
    ]
    for library in libraries:
        if library.name == "User Library":
            return Path(bpy.path.abspath(library.path))
    if libraries:
        return Path(bpy.path.abspath(libraries[0].path))
    return Path.home() / "Documents" / "Blender" / "Assets"


def ensure_registered(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    libraries = bpy.context.preferences.filepaths.asset_libraries
    for library in libraries:
        if library.path and Path(bpy.path.abspath(library.path)).resolve() == directory.resolve():
            return
    libraries.new(name=LIBRARY_NAME, directory=str(directory))


def ensure_catalogs(directory: Path, paths: set[str]) -> dict[str, str]:
    """Return {catalog path: id}, adding missing catalogs and keeping the rest."""
    file = directory / _CATALOG_FILE
    text = file.read_text(encoding="utf-8") if file.exists() else _HEADER
    known = {}
    for line in text.splitlines():
        parts = line.split(":")
        if len(parts) == 3 and not line.startswith("#"):
            known.setdefault(parts[1], parts[0])

    new_lines = []
    for path in sorted(paths - known.keys()):
        known[path] = str(uuid.uuid5(_NAMESPACE, path))
        new_lines.append(f"{known[path]}:{path}:{path.replace('/', '-')}\n")
    if new_lines:
        if not text.endswith("\n"):
            text += "\n"
        temp = file.with_name(file.name + ".tmp")
        temp.write_text(text + "".join(new_lines), encoding="utf-8")
        os.replace(temp, file)
    return known
