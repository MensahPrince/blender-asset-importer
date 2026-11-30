"""Asset-type importers. To add a type, write a module and list it here."""

from .brushes import BrushImporter

IMPORTERS = {importer.id: importer for importer in (BrushImporter(),)}
