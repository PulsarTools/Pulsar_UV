import bpy

from ..functions import get_addon_preferences
from ..register import icons_collections

# EnumProperty: [(identifier, name, description), ...]
uv_editor_items = [
    # --- Tools & Unwrap ---
    ("uv.pulsar_smart_uv_plus", "Smart UV+", ""),
    ("uv.pulsar_unfold", "Unwrap Selected", ""),
    ("uv.pulsar_normalize", "Normalize / Fit to Bounds", ""),
    ("uv.pulsar_seams_sharp_from_uv_islands", "Seams from UV Islands", ""),
    ("uv.pulsar_clear_all_seams", "Clear All Seams", ""),
    ("uv.pulsar_check_uv_integrity", "Check UV Integrity", ""),

    # --- Pack ---
    ("uv.pulsar_udim_packing", "Pack UVs", ""),

    # --- Tweak ---
    ("uv.pulsar_straighten", "Straighten UVs", ""),
    ("uv.pulsar_straighten_island", "Straighten Island", ""),
    ("uv.pulsar_distribute", "Distribute", ""),
    ("uv.pulsar_split_faces_move", "Split Faces", ""),
    ("pulsar.uv_cutter", "UV Cutter", ""),
    ("pulsar.uv_stitcher", "UV Stitcher", ""),

    # --- Transform & Align ---
    ("uv.pulsar_align_uv", "Align UV", ""),
    ("uv.pulsar_orient_islands", "Orient Islands", ""),
    ("uv.pulsar_orient_to_edge", "Orient to Edge", ""),
    ("uv.pulsar_randomize_islands", "Randomize Islands", ""),

    # --- Stack ---
    ("uv.pulsar_stack_islands", "Stack Islands", ""),
    ("uv.pulsar_stack_similar_islands", "Stack Similar Islands", ""),
    ("uv.pulsar_unstack_islands", "Unstack Islands", ""),
    ("uv.pulsar_restack_islands", "Restack Islands", ""),
    ("uv.pulsar_match_islands", "Match Islands", ""),

    # --- Select ---
    ("uv.pulsar_invert_selection", "Invert Selection", ""),
    ("uv.pulsar_select_island_border", "Select Island Border", ""),
    ("uv.pulsar_select_similar_islands", "Select Similar Islands", ""),
    ("uv.pulsar_select_flipped_islands", "Select Flipped Islands", ""),

    # --- Checker & Shading ---
    ("uv.pulsar_toggle_material", "Toggle Checker Material", ""),
    ("uv.pulsar_toggle_color_mode", "Toggle Color Mode", ""),
    ("uv.pulsar_remove_all_checker_materials", "Remove All Checker Materials", ""),

    # --- Native & Special ---
    ("PIN", "Pin", ""),
    ("UNPIN", "Unpin", ""),
    ("MARK_SEAM", "Mark Seam", ""),
    ("CLEAR_SEAM", "Clear Seam", ""),
    ("CUSTOM_OP", "Custom Operator", ""),
    ("DISABLE", "-Disable Slot-", ""),
]

view3d_items = [
    # --- Tools & Unwrap ---
    ("uv.unwrap", "Unwrap", ""),
    ("uv.pulsar_smart_uv_plus", "Smart UV+", ""),
    ("uv.pulsar_seams_sharp_from_uv_islands", "Seams from UV Islands", ""),
    ("uv.pulsar_clear_all_seams", "Clear All Seams", ""),
    ("uv.pulsar_check_uv_integrity", "Check UV Integrity", ""),

    # --- Tweak ---
    ("pulsar.uv_cutter", "UV Cutter", ""),
    ("pulsar.uv_stitcher", "UV Stitcher", ""),

    # --- Transform & Select ---
    ("uv.pulsar_align_uv", "Align UVs", ""),
    ("uv.pulsar_invert_selection", "Invert Selection", ""),

    # --- Checker & Shading ---
    ("uv.pulsar_toggle_material", "Toggle Checker Material", ""),
    ("uv.pulsar_toggle_color_mode", "Toggle Color Mode", ""),
    ("uv.pulsar_remove_all_checker_materials", "Remove All Checker Materials", ""),

    # --- Native & Special ---
    ("MARK_SEAM", "Mark Seam", ""),
    ("CLEAR_SEAM", "Clear Seam", ""),
    ("UV_MENU", "UV Menu", ""),
    ("CUSTOM_OP", "Custom Operator", ""),
    ("DISABLE", "-Disable Slot-", ""),
]


def get_operator_name(context, custom_op):
    parts = custom_op.split(".")
    if len(parts) > 3 and hasattr(bpy.ops, parts[2]):
        op_category = getattr(bpy.ops, parts[2])
        op_id_end_line = parts[3].find("(")
        op_id = parts[3][:op_id_end_line] if op_id_end_line != -1 else parts[3]
        if hasattr(op_category, op_id):
            return getattr(op_category, op_id).get_rna_type().name
    return "Unknown Operator"


def get_icons_set(context, pie_menu=False):
    addon_prefs = get_addon_preferences()
    icon_style = addon_prefs.icon_style if addon_prefs else 'LIGHT'
    if icon_style == 'LIGHT' or pie_menu:
        return icons_collections.get("light") or icons_collections.get("dark")
    return icons_collections.get("dark") or icons_collections.get("light")
