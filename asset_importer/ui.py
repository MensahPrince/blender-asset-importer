import bpy

from . import jobs
from .importers.base import ADDED, EXISTS, FAILED
from .preferences import get_preferences


class ASSETIMPORTER_UL_items(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_prop):
        row = layout.row(align=True)
        row.prop(item, "selected", text="")
        row.label(text=item.name)
        if item.category:
            row.label(text=item.category)
        if item.low_precision:
            row.label(text="", icon="INFO")


class ASSETIMPORTER_PT_main(bpy.types.Panel):
    bl_label = "Asset Importer"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Assets"

    def draw(self, context):
        layout = self.layout
        state = context.window_manager.asset_importer
        job = jobs.current

        col = layout.column()
        col.enabled = job is None  # A running import uses these settings.
        col.prop(get_preferences(context), "library_path", text="")
        col.prop(state, "asset_type")
        col.operator("asset_importer.scan", icon="FILE_REFRESH")
        col.template_list(
            "ASSETIMPORTER_UL_items", "", state, "items", state, "active_index"
        )
        row = col.row(align=True)
        row.operator("asset_importer.select", text="All").value = True
        row.operator("asset_importer.select", text="None").value = False
        if state.asset_type == "IMAGE":
            col.row().prop(state, "preset", expand=True)
            col.prop(state, "mid_grey")
            low = sum(i.low_precision and i.selected for i in state.items)
            if low:
                col.label(text=f"{low} are 8-bit: may show steps", icon="INFO")
        col.prop(state, "overwrite")

        if job:
            layout.progress(factor=job.factor, text=f"{job.factor:.0%}")
            layout.label(text=job.text)
            layout.operator("asset_importer.cancel", icon="CANCEL")
            return
        layout.operator("asset_importer.import_selected", icon="IMPORT")
        if jobs.last:
            self.draw_summary(layout.column(align=True), jobs.last)

    def draw_summary(self, layout, job):
        if job.cancelled:
            layout.label(text="Cancelled", icon="CANCEL")
        for status, label in ((ADDED, "added"), (EXISTS, "already in library")):
            if job.counts[status]:
                layout.label(text=f"{job.counts[status]} {label}", icon="CHECKMARK")
        if job.counts[ADDED]:
            layout.label(text="Not listed? Refresh the asset shelf", icon="INFO")
        if job.counts[FAILED]:
            layout.label(text=f"{job.counts[FAILED]} failed", icon="ERROR")
            layout.label(text=job.first_error)


register, unregister = bpy.utils.register_classes_factory(
    (ASSETIMPORTER_UL_items, ASSETIMPORTER_PT_main)
)
