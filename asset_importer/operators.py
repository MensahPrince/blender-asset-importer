import time
from pathlib import Path

import bpy

from . import jobs
from .importers import IMPORTERS
from .importers.base import FAILED, AssetEntry
from .library import is_registered, is_safe_to_change
from .preferences import get_preferences


class ASSETIMPORTER_OT_scan(bpy.types.Operator):
    bl_idname = "asset_importer.scan"
    bl_label = "Scan Source"
    bl_description = "Look for assets in the source folder"

    @classmethod
    def poll(cls, context):
        return jobs.current is None

    def execute(self, context):
        state = context.window_manager.asset_importer
        state.items.clear()
        state.active_index = 0

        library = get_preferences(context).library_path
        root = Path(bpy.path.abspath(library))
        if not library or not root.is_dir():
            self.report({"ERROR"}, "Set a valid source folder first")
            return {"CANCELLED"}

        try:
            entries = IMPORTERS[state.asset_type].discover(root)
        except (NotImplementedError, OSError) as ex:
            self.report({"ERROR"}, str(ex))
            return {"CANCELLED"}

        for entry in entries:
            item = state.items.add()
            item.name = entry.name
            item.path = str(entry.path)
            item.category = entry.category
            item.preview = str(entry.preview or "")
            item.pack = entry.pack
            item.low_precision = entry.low_precision
        self.report({"INFO"}, f"Found {len(entries)} asset(s)")
        return {"FINISHED"}


class ASSETIMPORTER_OT_import_selected(bpy.types.Operator):
    bl_idname = "asset_importer.import_selected"
    bl_label = "Import Selected"
    bl_description = "Import every checked asset"

    @classmethod
    def poll(cls, context):
        return jobs.current is None and any(
            i.selected for i in context.window_manager.asset_importer.items
        )

    def execute(self, context):
        state = context.window_manager.asset_importer
        importer = IMPORTERS[state.asset_type]
        # Snapshot first: loading may invalidate references to the items.
        entries = [
            AssetEntry(
                i.name,
                Path(i.path),
                i.category,
                Path(i.preview) if i.preview else None,
                i.pack,
            )
            for i in state.items
            if i.selected
        ]
        library = get_preferences(context).output_directory()
        if not is_registered(library) and not is_safe_to_change():
            self.report({"ERROR"}, "Switch to Object Mode for the first import")
            return {"CANCELLED"}
        options = {"preset": state.preset, "mid_grey": state.mid_grey}
        job = jobs.ImportJob(importer, entries, library, state.overwrite, options)
        if not bpy.app.background:
            jobs.start(job)
            return {"FINISHED"}

        # No interface to keep responsive, and timers do not run.
        while not job.finished:
            job.step()
            time.sleep(0.02)
        level = {"WARNING"} if job.counts[FAILED] else {"INFO"}
        self.report(level, job.summary())
        return {"FINISHED"}


class ASSETIMPORTER_OT_cancel(bpy.types.Operator):
    bl_idname = "asset_importer.cancel"
    bl_label = "Cancel Import"
    bl_description = "Stop importing. Categories that are already finished are kept"

    @classmethod
    def poll(cls, context):
        return jobs.current is not None

    def execute(self, context):
        jobs.cancel()
        self.report({"INFO"}, jobs.last.summary())
        return {"FINISHED"}


class ASSETIMPORTER_OT_select(bpy.types.Operator):
    bl_idname = "asset_importer.select"
    bl_label = "Select"
    bl_description = "Check or uncheck every asset"

    value: bpy.props.BoolProperty()

    def execute(self, context):
        for item in context.window_manager.asset_importer.items:
            item.selected = self.value
        return {"FINISHED"}


register, unregister = bpy.utils.register_classes_factory(
    (
        ASSETIMPORTER_OT_scan,
        ASSETIMPORTER_OT_import_selected,
        ASSETIMPORTER_OT_cancel,
        ASSETIMPORTER_OT_select,
    )
)
