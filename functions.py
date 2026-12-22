import bpy

def get_addon_preferences():
    addons = bpy.context.preferences.addons
    if __package__ in addons:
        return addons[__package__].preferences
    for key, addon in addons.items():
        if key == "pulsar_uv" or key.endswith(".pulsar_uv"):
            return addon.preferences
    return None