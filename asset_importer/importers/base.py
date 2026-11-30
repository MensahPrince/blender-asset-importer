from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ADDED, EXISTS, FAILED = "ADDED", "EXISTS", "FAILED"


@dataclass(frozen=True)
class AssetEntry:
    name: str
    path: Path  # File that contains the asset.
    category: str = ""
    preview: Path | None = None
    pack: str = ""
    low_precision: bool = False


@dataclass(frozen=True)
class Result:
    entry: AssetEntry
    status: str
    message: str = ""


@dataclass(frozen=True)
class Progress:
    done: float  # Progress of unreported entries, counted in entries.
    text: str


class Importer(ABC):
    id: str
    label: str
    icon: str = "FILE"

    @abstractmethod
    def discover(self, root: Path) -> list[AssetEntry]:
        """Find assets under root. Must not modify Blender data."""

    @abstractmethod
    def import_assets(
        self, entries: list[AssetEntry], library: Path, overwrite: bool, options: dict
    ) -> Iterator[Result | Progress | None]:
        """Save assets into an asset library, yielding one Result per entry.

        Must not block: yield None when waiting, and Progress to show activity.
        Closing the iterator cancels the import and must clean up.
        """
