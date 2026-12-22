import json
from bpy.types import Operator
from bpy.props import StringProperty
from bpy_extras.io_utils import ImportHelper

from ..functions import get_addon_preferences


class ImportSettings(Operator, ImportHelper):
    bl_idname = "uv.pulsar_import_settings"
    bl_label = "Import Settings"
    bl_description = "Import add-on preferences from a JSON file"

    filename_ext = ".json"

    filter_glob: StringProperty(
        default="*.json",
        options={'HIDDEN'},
        maxlen=2000,
    )

    def execute(self, _context):
        try:
            with open(self.filepath, 'r', encoding='utf-8') as file:
                data = json.load(file)
        except Exception as e:
            self.report({'ERROR'}, f"Failed to read settings file: {e}")
            return {'CANCELLED'}

        if not isinstance(data, dict):
            self.report({'ERROR'}, "Invalid settings file format")
            return {'CANCELLED'}

        prefs = get_addon_preferences()
        valid_props = {
            prop.identifier: prop
            for prop in prefs.bl_rna.properties
            if not prop.is_readonly and prop.identifier not in {'rna_type', 'bl_idname'}
        }

        imported_count = 0
        for key, value in data.items():
            if key not in valid_props:
                continue
            try:
                setattr(prefs, key, value)
                imported_count += 1
            except (TypeError, ValueError):
                # Ignore une valeur devenue invalide (ex: ancien opérateur retiré d'un EnumProperty)
                continue

        self.report({'INFO'}, f"Imported {imported_count} setting(s)")
        return {'FINISHED'}
