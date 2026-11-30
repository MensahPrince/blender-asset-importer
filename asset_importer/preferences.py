from pathlib import Path

import bpy

from .library import default_directory


class ASSETIMPORTER_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    library_path: bpy.props.StringProperty(
        name="Source Folder",
        description="Folder to scan for asset packs. It is never modified",
        subtype="DIR_PATH",
    )

    output_path: bpy.props.StringProperty(
        name="Asset Folder",
        description="Where imported asset files go. Empty: Blender's default asset folder",
        subtype="DIR_PATH",
    )

    def draw(self, context):
        self.layout.prop(self, "library_path")
        self.layout.prop(self, "output_path")
        if not self.output_path:
            self.layout.label(text=f"Default: {default_directory()}", icon="INFO")

    def output_directory(self) -> Path:
        if self.output_path:
            return Path(bpy.path.abspath(self.output_path))
        return default_directory()


def get_preferences(context):
    return context.preferences.addons[__package__].preferences


register, unregister = bpy.utils.register_classes_factory((ASSETIMPORTER_Preferences,))
