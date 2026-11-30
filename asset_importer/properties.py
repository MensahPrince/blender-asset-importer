import bpy

from .importers import IMPORTERS

# Built once: Blender needs enum strings to stay referenced.
_TYPE_ITEMS = [
    (imp.id, imp.label, "", imp.icon, i) for i, imp in enumerate(IMPORTERS.values())
]


def _clear_results(self, context):
    self.items.clear()
    self.active_index = 0


class ASSETIMPORTER_Item(bpy.types.PropertyGroup):
    # `name` is inherited from PropertyGroup.
    path: bpy.props.StringProperty()
    category: bpy.props.StringProperty()
    preview: bpy.props.StringProperty()
    pack: bpy.props.StringProperty()
    low_precision: bpy.props.BoolProperty()
    selected: bpy.props.BoolProperty(name="Import", default=True)


class ASSETIMPORTER_State(bpy.types.PropertyGroup):
    asset_type: bpy.props.EnumProperty(
        name="Type", items=_TYPE_ITEMS, update=_clear_results
    )
    items: bpy.props.CollectionProperty(type=ASSETIMPORTER_Item)
    active_index: bpy.props.IntProperty()
    preset: bpy.props.EnumProperty(
        name="Preset",
        items=(
            ("STAMP", "Stamp", "Drag to place and size the image once"),
            ("STROKE", "Stroke", "Repeat the image along the stroke"),
        ),
    )
    mid_grey: bpy.props.BoolProperty(
        name="Mid-Grey Is Flat",
        description="For height maps: lighter than mid-grey raises, darker lowers. "
        "Otherwise black is flat and white raises",
    )
    overwrite: bpy.props.BoolProperty(
        name="Replace Existing",
        description="Re-import assets already in the library, discarding edits to them",
    )


_classes = (ASSETIMPORTER_Item, ASSETIMPORTER_State)


def register():
    for cls in _classes:
        bpy.utils.register_class(cls)
    # Scan results are per-session, so they live outside the saved scene.
    bpy.types.WindowManager.asset_importer = bpy.props.PointerProperty(
        type=ASSETIMPORTER_State, options={"SKIP_SAVE"}
    )


def unregister():
    del bpy.types.WindowManager.asset_importer
    for cls in reversed(_classes):
        bpy.utils.unregister_class(cls)
