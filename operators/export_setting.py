import json
from bpy.types import Operator
from bpy.props import StringProperty
from bpy_extras.io_utils import ExportHelper

from ..functions import get_addon_preferences


class ExportSettings(Operator, ExportHelper):
    bl_idname = "uv.pulsar_export_settings"
    bl_label = "Export Settings"
    bl_description = "Export add-on preferences to a file"

    filename_ext = ".json"

    filter_glob: StringProperty(
        default="*.json",
        options={'HIDDEN'},
        maxlen=2000,
    )

    def execute(self, _context):
        prefs = get_addon_preferences()
        data = {}

        # Récupère automatiquement toutes les propriétés définies dans PulsarUVPreferences
        for prop in prefs.bl_rna.properties:
            if prop.is_readonly or prop.identifier in {'rna_type', 'bl_idname'}:
                continue
            val = getattr(prefs, prop.identifier)
            # Convertit les tableaux/vecteurs Blender (couleurs, etc.) en listes JSON valides
            if hasattr(val, "__iter__") and not isinstance(val, str):
                val = list(val)
            data[prop.identifier] = val

        with open(self.filepath, 'w', encoding='utf-8') as file:
            json.dump(data, file, indent=4, ensure_ascii=False)

        self.report({'INFO'}, "Settings exported successfully")
        return {'FINISHED'}
