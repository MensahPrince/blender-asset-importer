from pathlib import Path

from .base import AssetEntry
from .packing import OUTPUT_SUFFIX, PackingImporter, brush_names

_IMAGE_SUFFIXES = {".png", ".tif", ".tiff", ".jpg", ".jpeg", ".exr", ".psd"}
_ALPHA_SUFFIX = "_height"


def _index_images(folder: Path) -> tuple[dict[str, Path], dict[str, Path]]:
    """Map lowercase brush names to their icon and alpha files."""
    icons, alphas = {}, {}
    for file in sorted(folder.rglob("*")):
        if file.suffix.lower() not in _IMAGE_SUFFIXES:
            continue
        key = file.stem.lower()
        if file.parent.name.lower() == "icons":
            icons[key] = file
        else:
            alphas[key.removesuffix(_ALPHA_SUFFIX)] = file
    return icons, alphas


class BrushImporter(PackingImporter):
    id = "BRUSH"
    label = "Brushes from Blend Files"
    icon = "BRUSH_DATA"

    def discover(self, root: Path) -> list[AssetEntry]:
        entries = []
        for blend in sorted(root.rglob("*.blend")):
            if blend.name.endswith(OUTPUT_SUFFIX):  # Our own output.
                continue
            try:
                names = brush_names(blend)
            except OSError as ex:
                print(f"Asset Importer: skipped {blend}: {ex}")
                continue
            icons, alphas = _index_images(blend.parent)
            for name in names:
                icon, alpha = icons.get(name.lower()), alphas.get(name.lower())
                # Skips Blender's default brushes saved along with the pack.
                if icon or alpha:
                    category = alpha.parent.name if alpha else ""
                    pack = f"{blend.parent.name} - {blend.stem}"
                    entries.append(AssetEntry(name, blend, category, icon, pack))
        return sorted(entries, key=lambda e: (str(e.path), e.category, e.name))

    def source_key(self, entry):
        return str(entry.path)

    def job(self, entries, options):
        return {
            "blend": str(entries[0].path),
            "items": [{"name": e.name, "preview": str(e.preview or "")} for e in entries],
        }
