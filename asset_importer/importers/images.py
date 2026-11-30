import os
import re
import struct
from collections import defaultdict
from pathlib import Path

from .base import AssetEntry
from .packing import OUTPUT_SUFFIX, PackingImporter, brush_names

# Best precision first: decides between versions of the same image.
_SUFFIXES = (".tif", ".tiff", ".psd", ".psb", ".exr", ".png", ".tga", ".bmp", ".webp")
_SUFFIXES += (".jpg", ".jpeg")
_SKIP_FOLDERS = {"icons", "icon", "thumbnails", "thumbs", "previews", "preview"}
_SKIP_MAPS = re.compile(
    r"[_\-. ](normals?|nrm|nor|diffuse|albedo|basecolou?r|colou?r|rough(ness)?"
    r"|metal(lic|ness)?|specular|gloss(iness)?|ao|occlusion|emissive|preview|thumb)$",
    re.IGNORECASE,
)
_NAME_SUFFIX = re.compile(r"[_\-. ](height|alpha|disp|displacement|bump)$", re.IGNORECASE)


def _clean(stem: str) -> str:
    return _NAME_SUFFIX.sub("", stem) or stem


def _tiff_bits(data) -> int:
    order = "<" if data.read(2) == b"II" else ">"
    magic, offset = struct.unpack(order + "HI", data.read(6))
    if magic != 42:  # BigTIFF: only used for high-end files.
        return 16
    data.seek(offset)
    (count,) = struct.unpack(order + "H", data.read(2))
    for _ in range(count):
        tag, _type, number, value = struct.unpack(order + "HHI4s", data.read(12))
        if tag == 258:  # BitsPerSample, stored elsewhere when it does not fit.
            if number > 2:
                data.seek(struct.unpack(order + "I", value)[0])
                value = data.read(2)
            return struct.unpack(order + "H", value[:2])[0]
    return 1


def is_low_precision(path: Path) -> bool:
    """Whether the image has at most 256 levels, which can show as steps."""
    suffix = path.suffix.lower()
    try:
        with path.open("rb") as data:
            if suffix == ".png":
                return data.read(25)[24] <= 8
            if suffix in {".psd", ".psb"}:
                return struct.unpack(">H", data.read(24)[22:24])[0] <= 8
            if suffix in {".tif", ".tiff"}:
                return _tiff_bits(data) <= 8
    except (OSError, IndexError, struct.error):
        return False  # Broken files are reported when importing.
    return suffix != ".exr"


def _find(root: Path) -> tuple[list[Path], list[Path]]:
    images, blends = [], []
    for folder, subfolders, files in os.walk(root):
        subfolders[:] = [
            s for s in subfolders if s.lower() not in _SKIP_FOLDERS and s[0] != "."
        ]
        for name in files:
            path = Path(folder, name)
            if name.startswith("."):
                continue
            if path.suffix.lower() in _SUFFIXES and not _SKIP_MAPS.search(path.stem):
                images.append(path)
            elif path.suffix == ".blend" and not name.endswith(OUTPUT_SUFFIX):
                blends.append(path)
    return sorted(images), blends


class ImageImporter(PackingImporter):
    id = "IMAGE"
    label = "Brushes from Images"
    icon = "IMAGE_DATA"

    def discover(self, root: Path) -> list[AssetEntry]:
        images, blends = _find(root)

        # Images that belong to a brush file are imported along with that file.
        taken = []
        for blend in blends:
            try:
                taken.append((blend.parent, {n.lower() for n in brush_names(blend)}))
            except OSError as ex:
                print(f"Asset Importer: skipped {blend}: {ex}")

        best = {}
        for path in images:
            name = _clean(path.stem)
            if any(f in path.parents and name.lower() in names for f, names in taken):
                continue
            key = path.parent, name.lower()
            rank = _SUFFIXES.index(path.suffix.lower())
            if key not in best or rank < best[key][0]:
                best[key] = rank, name, path

        # Folders with the same name get their full path as category.
        folders = defaultdict(set)
        for _, _, path in best.values():
            folders[path.parent.name.lower()].add(path.parent)
        pack = f"{root.resolve().name or 'Root'} - Images"
        entries = []
        for _, name, path in best.values():
            folder = path.parent
            category = folder.name or pack
            if len(folders[folder.name.lower()]) > 1 and folder != root:
                category = " - ".join(folder.relative_to(root).parts)
            low = is_low_precision(path)
            entries.append(AssetEntry(name, path, category, None, pack, low))
        return sorted(entries, key=lambda e: (e.category, e.name))

    def job(self, entries, options):
        return {
            "blend": "",
            "preset": options["preset"],
            "mid_grey": options["mid_grey"],
            "items": [
                {"name": e.name, "preview": "", "image": str(e.path)} for e in entries
            ],
        }
