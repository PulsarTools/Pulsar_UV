import os
import math
import json

import bpy
from bpy.types import Panel, UIList, Menu, Operator

from ..functions import get_addon_preferences
from ..utils.ui_utils import get_icons_set


_PANEL_STATES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel_states.json")
_PANEL_STATES_CACHE = None


def load_panel_states():
    if os.path.isfile(_PANEL_STATES_FILE):
        try:
            with open(_PANEL_STATES_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _set_panel_closed_state(panel_id, is_closed):
    global _PANEL_STATES_CACHE
    if _PANEL_STATES_CACHE is None:
        _PANEL_STATES_CACHE = load_panel_states()

    if _PANEL_STATES_CACHE.get(panel_id) != is_closed:
        _PANEL_STATES_CACHE[panel_id] = is_closed
        try:
            with open(_PANEL_STATES_FILE, "w", encoding="utf-8") as f:
                json.dump(_PANEL_STATES_CACHE, f, indent=2)
        except Exception:
            pass
        

class PULSARUV_PT_uv_sync(Panel):
    bl_label = "UV Sync"
    bl_idname = "PULSARUV_PT_uv_sync"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        layout.operator("uv.pulsar_sync_mode", text="Toggle UV Sync", icon='UV_SYNC_SELECT')


class PULSARUV_PT_uv_sync_settings(Panel):
    bl_label = "UV Sync Settings"
    bl_parent_id = "PULSARUV_PT_uv_sync"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        addon_prefs = get_addon_preferences()
        layout.label(text="Sync Selected Elements")
        layout.prop(addon_prefs, "sync_selection", expand=True)
        layout.label(text="Sync Selection Mode")
        layout.prop(addon_prefs, "sync_uv_selction_mode", expand=True)


class PULSARUV_PT_tools(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_tools"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="TOOLS", icon='TOOL_SETTINGS')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        layout = self.layout
        layout.operator("uv.pulsar_restore_uvs", icon='MODIFIER')
        layout.operator(
            "uv.pulsar_seams_sharp_from_uv_islands",
            text="Mark Seams/Sharp from UV Islands",
            icon_value=icons_coll["sharp_edges_from_uv_islands"].icon_id,
        )
        props = context.scene.pulsar_uv
        row = layout.row(align=True)
        row.operator("uv.pulsar_smart_sharp", icon='LIGHT')
        sub = row.row(align=True)
        sub.scale_x = 0.65
        sub.prop(props, "smart_sharp_angle", text="")

        layout.operator("uv.pulsar_illegal_sharp_edge_finder", text="Illegal Sharp Edge Finder", icon='EDGESEL')
        row = layout.row(align=True)
        row.operator("uv.pulsar_clear_sharp_edges", text="Clear Sharp", icon='X')
        row.operator("uv.pulsar_legalize_sharp_edges", text="Legalize sharp", icon='EDGESEL')
        
        #row = layout.row(align=True)
        #row.operator("uv.pulsar_border_seam", icon_value=icons_coll["border_seam"].icon_id)
        #row.operator("uv.pulsar_mirror_seam", icon_value=icons_coll["mirror_seam"].icon_id)
        row = layout.row(align=True)
        row.operator("uv.pulsar_clear_all_seams", icon_value=icons_coll["clear_all_seams"].icon_id)

class PULSARUV_PT_angle_helper(Panel):
    bl_label = "Angle Helper"
    bl_idname = "PULSARUV_PT_angle_helper"
    bl_parent_id = "PULSARUV_PT_tools"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}
    bl_category = "Pulsar UV"
    
    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        props = context.scene.pulsar_uv

        row = layout.row(align=True)
        row.operator("uv.pulsar_get_edge_angle", text="Get Angle", icon='DRIVER_ROTATIONAL_DIFFERENCE')
        sub = row.row(align=True)
        sub.enabled = False
        sub.scale_x = 0.85
        sub.prop(props, "smart_sharp_measured_angle", text="")


class PULSARUV_PT_pack(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_pack"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="PACK", icon='PACKAGE')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        layout = self.layout
        props = context.scene.pulsar_uv

        row = layout.row()
        row.scale_y = 1.2
        op = row.operator("uv.pulsar_udim_packing", icon_value=icons_coll["udim_packing"].icon_id)
        op.iterations = props.pack_iterations
        op.shape_method = props.pack_shape_method

        row = layout.row(align=True)
        row.prop(props, "pack_iterations", text="Iterations")
        row.prop(props, "pack_shape_method", text="")
        
        row = layout.row(align=True)
        row.prop(props, "pack_allow_upscale", text="Allow Scale")
        if props.pack_allow_upscale:
            row.prop(props, "pack_max_upscale", text="Max")
        

class PULSARUV_PT_pack_custom_padding(Panel):
    bl_label = "Margins"
    bl_idname = "PULSARUV_PT_pack_custom_padding"
    bl_parent_id = "PULSARUV_PT_pack"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        props = context.scene.pulsar_uv

        layout.prop(props, "pack_use_pixels", text="Enable")

        col = layout.column(align=True)
        col.active = props.pack_use_pixels
        col.prop(props, "pack_tex_size", text="Size")
        row = col.row(align=True)
        row.prop(props, "pack_island_padding", text="Island")
        row.prop(props, "pack_border_padding", text="Border")


class PULSARUV_PT_pack_locks(Panel):
    bl_label = "Locks"
    bl_idname = "PULSARUV_PT_pack_locks"
    bl_parent_id = "PULSARUV_PT_pack"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        props = context.scene.pulsar_uv

        row = layout.row(align=True)
        row.prop(props, "lock_stacked", text="Lock Identical", toggle=True)
        row.prop(props, "lock_overlapping_groups", text="Lock Overlapping", toggle=True)


class PULSARUV_PT_tweak(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_tweak"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="TWEAK", icon='SHADERFX')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        layout = self.layout
        row = layout.row(align=True)
        row.operator("uv.pulsar_unwrap_selected", icon_value=icons_coll["unwrap_selected"].icon_id)
        row.operator("uv.pulsar_straighten_island",
                     icon_value=icons_coll["straighten_island"].icon_id)
        row = layout.row(align=True)
        row.operator('uv.pulsar_straighten',
                     icon_value=icons_coll["straighten"].icon_id).gridify = False
        row.operator('uv.pulsar_straighten', text="Gridify",
                     icon_value=icons_coll["gridify"].icon_id).gridify = True
        row = layout.row(align=True) 
        row.operator("uv.pulsar_distribute", icon_value=icons_coll["distribute"].icon_id)
        row.operator("uv.pulsar_match_islands", icon_value=icons_coll["match_islands"].icon_id) 

        row = layout.row(align=True)
        row.operator("uv.pulsar_split_faces_move", text="Split Faces",
                     icon_value=icons_coll["split_faces_move"].icon_id)
        row.operator("uv.pulsar_merge_islands", text="Merge Islands", icon='AUTOMERGE_ON')
             
         
        # row = layout.row(align=True)
        # row.operator("uv.pulsar_lazy_unwrap")
        # row.label(text="")


class PULSARUV_PT_align(Panel):
    bl_label = "Align"
    bl_idname = "PULSARUV_PT_align"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        scene = context.scene
        icons_coll = get_icons_set(context)
        layout = self.layout

        row = layout.row(align=True)
        # First column
        col = row.column(align=True)
        col.label(text="")
        col.operator('uv.pulsar_align_uv', text='', icon_value=icons_coll["align_uv_min_x"].icon_id).align_uv = 'MIN_U'
        # Second column
        col = row.column(align=True)
        col.scale_x = 3.15
        col.operator('uv.pulsar_align_uv', text='', icon_value=icons_coll["align_uv_max_y"].icon_id).align_uv = 'MAX_V'
        col.operator('uv.pulsar_align_uv', text='', icon_value=icons_coll["align_uv_min_y"].icon_id).align_uv = 'MIN_V'
        # Third column
        col = row.column(align=True)
        col.label(text="")
        col.operator('uv.pulsar_align_uv', text='', icon_value=icons_coll["align_uv_max_x"].icon_id).align_uv = 'MAX_U'
        row = layout.row(align=True)
        row.label(text="Mode")
        row.prop(scene.pulsar_uv, "align_mode", expand=True)


class PULSARUV_PT_stack(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_stack"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="STACK", icon='DOCUMENTS')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        layout = self.layout
        row = layout.row(align=True)
        row.operator("uv.pulsar_stack_islands", icon_value=icons_coll["stack_islands"].icon_id)
        row.operator("uv.pulsar_stack_similar_islands", text="Stack Similar",
                     icon_value=icons_coll["stack_similar_islands"].icon_id)
        row = layout.row(align=True)
        row.operator("uv.pulsar_unstack_islands", text="Unstack", icon_value=icons_coll["unstack_islands"].icon_id)
        row.operator("uv.pulsar_unstack_overlapped_uvs", icon_value=icons_coll["unstack_overlapped_uvs"].icon_id)
        row = layout.row(align=True)
        layout.operator("uv.pulsar_restack_islands", icon='NODE_COMPOSITING')
        # row.label(text="")
        props = context.scene.pulsar_uv
        layout.operator(
            "uv.pulsar_show_stacked_flipped",
            text="Show Stacked/Flipped",
            icon='OUTLINER_OB_LIGHTPROBE',
            depress=props.show_stacked_flipped_live,
        )


class PULSARUV_PT_pins(Panel):
    bl_label = "Pins"
    bl_idname = "PULSARUV_PT_pins"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"

    def draw(self, context):
        icons_coll = get_icons_set(context)
        layout = self.layout
        row = layout.row(align=True)
        row.operator("uv.pin", text="Pin", icon_value=icons_coll["pin_uv"].icon_id).clear = False
        row.operator("uv.pin", text="Unpin", icon_value=icons_coll["unpin_uv"].icon_id).clear = True
        row = layout.row(align=True)
        row.operator("uv.pulsar_clear_all_pins", icon_value=icons_coll["clear_all_pins"].icon_id)
        row.label(text="")


class PULSARUV_PT_transform(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_transform"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="TRANSFORM", icon='EMPTY_ARROWS')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        props = context.scene.pulsar_uv
        scene = context.scene
        icons_coll = get_icons_set(context)
        layout = self.layout
        row = layout.row(align=True)
        distance = scene.pulsar_uv.move_distance
        
        # Move sur 2 lignes : titre en haut, distance + flèches en dessous
        distance = scene.pulsar_uv.move_distance
        col = layout.column(align=True)
        col.label(text="Move")
        
        row = col.row(align=True)
        row.operator_context = 'EXEC_DEFAULT'
        row.prop(scene.pulsar_uv, "move_distance", text="")

        row.operator("transform.translate", text="",
                     icon_value=icons_coll["move_left"].icon_id).value = (-distance, 0, 0)
        row.operator("transform.translate", text="",
                     icon_value=icons_coll["move_right"].icon_id).value = (distance, 0, 0)
        row.operator("transform.translate", text="",
                     icon_value=icons_coll["move_up"].icon_id).value = (0, distance, 0)
        row.operator("transform.translate", text="",
                     icon_value=icons_coll["move_down"].icon_id).value = (0, -distance, 0)
        
        # Rotate

        col = layout.column(align=True)
        col.label(text="Rotation")

        # 1. Ligne de presets rapides avec symbole °
        row_presets = col.row(align=True)
        for val, lbl in ((5.0, "5°"), (15.0, "15°"), (22.5, "22.5°"), (45.0, "45°"), (90.0, "90°"), (180.0, "180°")):
            is_active = abs(math.degrees(props.island_rotation_angle) - val) < 0.05
            op = row_presets.operator("uv.pulsar_set_rotation_angle", text=lbl, depress=is_active)
            op.angle = val

        

        # 2. Champ custom (avec ° à droite) + boutons CCW et CW équilibrés
        row_act = col.row(align=True)
        row_act.scale_y = 1.25

        sub_field = row_act.row(align=True)
        sub_field.scale_x = 0.85
        sub_field.prop(props, "island_rotation_angle", text="")

        op_cw = row_act.operator(
            "uv.pulsar_rotate_islands",
            text="CW",
            icon_value=icons_coll["rotate_cw"].icon_id,
        )
        op_cw.cw = True
        
        op_ccw = row_act.operator(
            "uv.pulsar_rotate_islands",
            text="CCW",
            icon_value=icons_coll["rotate_ccw"].icon_id,
        )
        op_ccw.cw = False
        
        col.separator()

        row_mode = col.row(align=True)
        row_mode.label(text="Mode")
        row_mode.prop(props, "island_rotation_mode", expand=True)
                
        col.separator(factor=1.0)
        
        # Scale compact
        col = layout.column(align=True)
        col.label(text="Scale")

        row = col.row(align=True)
        row.prop(scene.pulsar_uv, "island_scale_x", text="X")
        row.prop(
            scene.pulsar_uv,
            "island_scale_lock_axis",
            text="",
            icon='LOCKED' if scene.pulsar_uv.island_scale_lock_axis else 'UNLOCKED',
        )
        row.prop(scene.pulsar_uv, "island_scale_y", text="Y")

        col.separator(factor=0.5)

        row_scale_btn = col.row(align=True)
        row_scale_btn.scale_y = 1.25
        row_scale_btn.operator("uv.pulsar_scale_islands", icon_value=icons_coll["scale"].icon_id)

        col.separator(factor=0.5)

        row_scale_mode = col.row(align=True)
        row_scale_mode.label(text="Mode")
        row_scale_mode.prop(scene.pulsar_uv, "island_scale_mode", expand=True)

        col.separator()

        row = layout.row(align=True)
        row.operator_context = 'EXEC_DEFAULT'
        row.operator("transform.mirror", text="Flip X",
                     icon_value=icons_coll["mirror_x"].icon_id).constraint_axis = (True, False, False)
        row.operator("transform.mirror", text="Flip Y",
                     icon_value=icons_coll["mirror_y"].icon_id).constraint_axis = (False, True, False)
        row = layout.row(align=True)
        row.operator("uv.pulsar_orient_islands", icon_value=icons_coll["orient_islands"].icon_id)
        row.operator("uv.pulsar_orient_to_edge", icon_value=icons_coll["orient_to_edge"].icon_id)
        row = layout.row(align=True)
        row.operator("uv.pulsar_randomize_islands", text="Randomize",
                     icon_value=icons_coll["randomize_islands"].icon_id)
        row.operator("uv.pulsar_fit_to_bounds", icon_value=icons_coll["fit_to_bounds"].icon_id)


class PULSARUV_PT_select(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_select"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="SELECT", icon='RESTRICT_SELECT_OFF')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        props = context.scene.pulsar_uv
        icons_coll = get_icons_set(context)
        layout = self.layout
        row = layout.row(align=True)
        row.operator("uv.pulsar_select_island_border",
                     text="Island border", icon_value=icons_coll["select_island_border"].icon_id)
        row.operator("uv.pulsar_select_similar_islands",
                     text="Similar Islands", icon_value=icons_coll["select_similar_islands"].icon_id)
        row = layout.row(align=True)
        row.operator("uv.pulsar_invert_selection", icon_value=icons_coll["invert_selection"].icon_id)
        row.operator("uv.pulsar_select_flipped_islands", text="Flipped Islands",
                     icon_value=icons_coll["select_flipped_islands"].icon_id)
                
        col = layout.column(align=True)
        col.label(text="Select by Texel Density:")

        col.separator(factor=0.7)

        row = col.row(align=True)
        row.prop(props, "td_select_mode", expand=True)

        col.separator(factor=0.7)

        if props.td_select_mode == 'VALUE':
            row_val = col.row(align=True)
            row_val.prop(props, "td_select_target_value", text="TD (px/m)")
            row_val.operator("uv.pulsar_sample_td_for_select", text="", icon='EYEDROPPER')
            col.separator(factor=0.5)
            col.prop(props, "td_select_tolerance", text="Tolerance", slider=True)
        else:
            col.prop(props, "td_select_percentile", text="Percentile", slider=True)


class PULSARUV_PT_display(Panel):
    bl_label = "Display"
    bl_idname = "PULSARUV_PT_display"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"

    def draw(self, context):
        icons_coll = get_icons_set(context)
        col = self.layout.column(align=True)
        col.operator("uv.pulsar_toggle_material",
                     icon_value=icons_coll["toggle_material"].icon_id)
        col.operator("uv.pulsar_toggle_color_mode",
                     icon_value=icons_coll["toggle_color_mode"].icon_id)
        col.operator("uv.pulsar_toggle_grid_type",
                     icon_value=icons_coll["toggle_grid_type"].icon_id)

      
class PULSARUV_PT_quick_presets(Panel):
    bl_label = "Quick Presets"
    bl_idname = "PULSARUV_PT_quick_presets"
    bl_parent_id = "PULSARUV_PT_checker_map"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"

    @classmethod
    def poll(cls, _context):
        return get_addon_preferences().checker_map == "BUILT-IN"

    def draw(self, context):
        pass


class PULSARUV_PT_checker_map(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_checker_map"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="CHECKER MAP", icon='MATERIAL_DATA')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        layout = self.layout
        props = context.scene.pulsar_uv

        # Ligne 1 : Style A et Style B côte à côte
        row = layout.row(align=True)
        row.scale_y = 1.25
        op_a = row.operator("uv.pulsar_create_checker_material", text="Style A", icon='TEXTURE')
        op_a.checker_style = "A"

        op_b = row.operator("uv.pulsar_create_checker_material", text="Style B", icon='TEXTURE')
        op_b.checker_style = "B"

        # Ligne 2 : Setting Tiling + affichage en direct de la résolution effective
        row = layout.row(align=True)
        row.label(text="Tiling")
        row.prop(props, "checker_tiling", text="")

        layout.separator()

        effective_px = int(round(1024 * props.checker_tiling))
        box = layout.box()
        row = box.row(align=True)
        row.label(text="Preview Size:", icon='UV')
        row.label(text=f"{effective_px} x {effective_px} px")

        layout.separator()

        # Ligne 3 : Retirer tous les matériaux checker
        row = layout.row(align=True)
        row.operator(
            "uv.pulsar_remove_all_checker_materials",
            text="Remove All Checker Materials",
            icon_value=icons_coll["remove_all_checker_materials"].icon_id if "remove_all_checker_materials" in icons_coll else 0,
            icon='NONE' if "remove_all_checker_materials" in icons_coll else 'TRASH',
        )


class PULSARUV_PT_checker_map_horizontal_rectangle(Panel):
    bl_label = "Horizontal Rectangle"
    bl_parent_id = "PULSARUV_PT_quick_presets"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="64x32")
        prop.width, prop.height = 64, 32
        prop = row.operator("uv.pulsar_create_checker_material", text="128x64")
        prop.width, prop.height = 128, 64
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="256x128")
        prop.width, prop.height = 256, 128
        prop = row.operator("uv.pulsar_create_checker_material", text="512x256")
        prop.width, prop.height = 512, 256
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="1024x512")
        prop.width, prop.height = 1024, 512
        prop = row.operator("uv.pulsar_create_checker_material", text="2048x1024")
        prop.width, prop.height = 2048, 1024
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="4096x2048")
        prop.width, prop.height = 4096, 2048
        prop = row.operator("uv.pulsar_create_checker_material", text="8192x4096")
        prop.width, prop.height = 8192, 4096


class PULSARUV_PT_checker_map_vertical_rectangle(Panel):
    bl_label = "Vertical Rectangle"
    bl_parent_id = "PULSARUV_PT_quick_presets"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="32x64")
        prop.width, prop.height = 32, 64
        prop = row.operator("uv.pulsar_create_checker_material", text="64x128")
        prop.width, prop.height = 64, 128
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="128x256")
        prop.width, prop.height = 128, 256
        prop = row.operator("uv.pulsar_create_checker_material", text="256x512")
        prop.width, prop.height = 256, 512
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="512x1024")
        prop.width, prop.height = 512, 1024
        prop = row.operator("uv.pulsar_create_checker_material", text="1024x2048")
        prop.width, prop.height = 1024, 2048
        row = layout.row(align=True)
        prop = row.operator("uv.pulsar_create_checker_material", text="2048x4096")
        prop.width, prop.height = 2048, 4096
        prop = row.operator("uv.pulsar_create_checker_material", text="4096x8192")
        prop.width, prop.height = 4096, 8192


_TD_GROUP_ISLAND_COUNTS = {}
_TD_GROUP_COUNTS_STAMP = None


def _get_td_group_island_counts(context):
    """Compte le nombre d'îles UV par group_id sur les objets sélectionnés/édités."""
    global _TD_GROUP_ISLAND_COUNTS, _TD_GROUP_COUNTS_STAMP
    import bmesh

    obs = (
        [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
        if context.mode == 'EDIT_MESH'
        else [ob for ob in context.selected_objects if ob.type == 'MESH']
    )

    # Empreinte légère pour éviter de recalculer à chaque micro-mouvement de souris
    stamp = (context.mode, tuple((ob.name, len(ob.data.polygons), len(ob.data.uv_layers)) for ob in obs))
    if _TD_GROUP_COUNTS_STAMP == stamp and _TD_GROUP_ISLAND_COUNTS:
        return _TD_GROUP_ISLAND_COUNTS

    counts = {}
    for ob in obs:
        me = ob.data
        if not me.uv_layers:
            continue

        is_edit = (context.mode == 'EDIT_MESH' and me.is_editmode)
        if is_edit:
            bm = bmesh.from_edit_mesh(me)
        else:
            bm = bmesh.new()
            bm.from_mesh(me)

        layer = bm.faces.layers.int.get("pulsar_uv_td_group")
        uv = bm.loops.layers.uv.active
        if layer is None or uv is None:
            if not is_edit:
                bm.free()
            continue

        visited = set()
        for seed in bm.faces:
            if seed in visited:
                continue
            gid = seed[layer]
            island = {seed}
            stack = [seed]
            while stack:
                curr_f = stack.pop()
                for l in curr_f.loops:
                    v1 = l.vert
                    v2 = l.link_loop_next.vert
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island:
                            continue
                        r_v1 = radial_l.vert
                        r_v2 = radial_l.link_loop_next.vert
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                        if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                            island.add(other_f)
                            stack.append(other_f)

            visited.update(island)
            if gid > 0:
                counts[gid] = counts.get(gid, 0) + 1

        if not is_edit:
            bm.free()

    _TD_GROUP_ISLAND_COUNTS = counts
    _TD_GROUP_COUNTS_STAMP = stamp
    return counts


class PULSARUV_UL_uv_sets(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        # Vérifier si tous les objets Mesh sélectionnés ont le même nom à cet index
        selected_meshes = [ob for ob in context.selected_objects if ob.type == 'MESH']
        names_at_index = set()

        for ob in selected_meshes:
            if index < len(ob.data.uv_layers):
                names_at_index.add(ob.data.uv_layers[index].name)

        row = layout.row(align=True)
        if len(names_at_index) > 1:
            # Plusieurs noms différents détectés : affichage atténué distinct
            sub = row.row(align=True)
            sub.active = False
            sub.label(text="multiple names", icon='GROUP_UVS')
        else:
            row.prop(item, "name", text="", emboss=False, icon='GROUP_UVS')

        # Icône appareil photo (active_render) à droite comme dans Blender
        icon_render = 'RESTRICT_RENDER_OFF' if item.active_render else 'RESTRICT_RENDER_ON'
        row.prop(item, "active_render", text="", icon=icon_render, emboss=False)


class PULSARUV_PT_uv_sets(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_uv_sets"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="UV SETS", icon='MOD_UVPROJECT')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        ob = context.active_object

        if ob and ob.type == 'MESH':
            me = ob.data
            props = context.scene.pulsar_uv

            # Garder l'index du panneau synchronisé si l'utilisateur change de couche via les propriétés de Blender
            if props.batch_uv_active_index != me.uv_layers.active_index:
                # Affichage synchronisé via props.batch_uv_active_index
                pass

            row = layout.row()
            col = row.column()

            col.template_list(
                "PULSARUV_UL_uv_sets",
                "uvmaps",
                me,
                "uv_layers",
                props,
                "batch_uv_active_index",
                rows=3,
            )

            col = row.column(align=True)
            col.operator("uv.pulsar_batch_add_uv_map", icon='ADD', text="")
            col.operator("uv.pulsar_batch_remove_uv_map", icon='REMOVE', text="")

            layout.operator("uv.pulsar_batch_rename_uv_sets", text="Batch Rename UV Sets", icon='GREASEPENCIL')
            
            row = layout.row(align=True)
            row.operator("uv.pulsar_copy_uv_set", text="Copy UVs", icon='COPYDOWN')
            row.operator("uv.pulsar_paste_uv_set", text="Paste UVs", icon='PASTEDOWN')            
        else:
            layout.label(text="No active mesh object", icon='INFO')


class PULSARUV_PT_help_settings(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_help_settings"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="HELP/SETTINGS", icon='PRESET')
        col.separator(factor=0.7)

    documentation = "https://github.com/PulsarTools?tab=repositories"
    tutorials = "https://github.com/PulsarTools?tab=repositories"

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        icons_coll = get_icons_set(context)
        col = self.layout.column(align=True)
        col.operator(
            "uv.pulsar_open_addon_settings",
            icon_value=icons_coll["settings"].icon_id
        )
        col.operator(
            "uv.pulsar_hotkeys", text="List of Hotkeys",
            icon_value=icons_coll["hotkeys"].icon_id
        )
        col.operator(
            "wm.url_open", text="Documentation",
            icon_value=icons_coll["documentation"].icon_id
        ).url = self.documentation
        col.operator(
            "wm.url_open", text="Tutorials",
            icon_value=icons_coll["tutorials"].icon_id
        ).url = self.tutorials


class PULSARUV_UL_texel_density_td_groups(UIList):
    bl_idname = "PULSARUV_UL_texel_density_td_groups"
    
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        counts = _get_td_group_island_counts(context)
        isl_count = counts.get(item.group_id, 0)

        row = layout.row(align=True)
        sub = row.row(align=True)
        sub.scale_x = 0.35
        sub.prop(item, "color", text="")
        row.prop(item, "name", text="", emboss=False)

        info_row = row.row(align=True)
        info_row.alignment = 'RIGHT'
        info_row.label(text=f"{int(item.td_value)} px/m ({isl_count})")


class PULSARUV_PT_texel_density(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_texel_density"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = "Pulsar UV"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="TEXEL DENSITY", icon='TEXTURE_DATA')
        col.separator(factor=0.7)


    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        scene = context.scene
        props = scene.pulsar_uv
        layout = self.layout

        # Bloc Current TD + boutons d'action collés ensemble
        col_current = layout.column(align=True)
        box_current = col_current.box()
        row = box_current.row(align=True)
        row.label(text="Current TD (px/m)")
        row.prop(props, "td_value", text="")

        row = col_current.row(align=True)
        row.operator("uv.pulsar_get_texel_density", text="Get TD", icon='EYEDROPPER')
        row.operator("uv.pulsar_set_texel_density", text="Set TD", icon='CHECKMARK')
        col_current.operator("uv.pulsar_adjust_td_to_unselected", text="Adjust TD To Unselected")

        layout.separator()

        # Barre d'affichage Viewport
        split = layout.split(factor=0.18, align=True)
        split.scale_y = 1.2
        split.operator("uv.pulsar_refresh_live_td_viewport", text="", icon='FILE_REFRESH')
        split.operator(
            "uv.pulsar_toggle_live_td_viewport",
            text="Show TD in Viewport",
            icon='COLOR',
            depress=props.td_show_live,
        )


class PULSARUV_PT_texel_density_texture_settings(Panel):
    bl_label = "Texture Settings"
    bl_idname = "PULSARUV_PT_texel_density_texture_settings"
    bl_parent_id = "PULSARUV_PT_texel_density"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        props = context.scene.pulsar_uv

        col_target = layout.column(align=True)
        row = col_target.row(align=True)
        row.label(text="Texture Size")
        row.prop(props, "td_texture_size", text="")

        row = col_target.row(align=True)
        row.label(text="Target TD (px/m)")
        row.prop(props, "td_reference_value", text="")
        

class PULSARUV_PT_texel_density_td_groups(Panel):
    bl_label = "TD Groups"
    bl_idname = "PULSARUV_PT_texel_density_td_groups"
    bl_parent_id = "PULSARUV_PT_texel_density"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        props = context.scene.pulsar_uv

        # Barre de Presets JSON (sélecteur + renommage + ajout/suppression)
        box_preset = layout.box()
        row_p = box_preset.row(align=True)
        row_p.prop(props, "td_preset_enum", text="", icon='PRESET')
        row_p.prop(props, "td_active_preset_name", text="")
        row_p.operator("uv.pulsar_td_preset_add", text="", icon='ADD')
        row_p.operator("uv.pulsar_td_preset_remove", text="", icon='REMOVE')


        row = layout.row()
        row.template_list(
            "PULSARUV_UL_texel_density_td_groups",
            "",
            props,
            "td_groups",
            props,
            "td_groups_index",
            rows=3,
        )

        col = row.column(align=True)
        col.operator("uv.pulsar_td_group_add", icon='ADD', text="")
        col.operator("uv.pulsar_td_group_remove", icon='REMOVE', text="")

        # Ligne 1 : Assign (gauche) + Auto apply group... (droite)
        split = layout.split(factor=0.5, align=True)
        split.operator("uv.pulsar_td_group_assign", text="Assign", icon='CHECKMARK')
        split.prop(props, "td_auto_apply_density", text="Auto apply group...")

        # Ligne 2 : Apply TD (gauche, sous Assign) + All Groups (droite, sous Auto apply group...)
        split = layout.split(factor=0.5, align=True)
        split.operator("uv.pulsar_td_group_apply", text="Apply TD", icon='FILE_REFRESH')
        split.prop(props, "td_apply_all_groups", text="All Groups")

        # Ligne 3 : Select
        row = layout.row(align=True)
        row.operator("uv.pulsar_td_group_select", text="Select", icon='RESTRICT_SELECT_OFF')

        # Ligne 4 : Show TD Groups
        row = layout.row(align=True)
        row.prop(props, "td_show_groups_live", text="Show TD Groups", icon='HIDE_OFF', toggle=True)
      
        
class PULSARUV_PT_uv_audit(Panel):
    bl_label = ""
    bl_idname = "PULSARUV_PT_uv_audit"
    bl_space_type = 'IMAGE_EDITOR'
    bl_region_type = 'UI'
    bl_category = 'Pulsar UV'
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        _set_panel_closed_state(self.bl_idname, True)
        col = self.layout.column(align=True)
        col.separator(factor=0.35)
        row = col.row(align=True)
        row.separator(factor=1.5)
        box = row.box()
        box.scale_y = 1.0
        sub = box.row(align=True)
        sub.separator(factor=1.0)
        sub.label(text="UV AUDIT", icon='FAKE_USER_ON')
        col.separator(factor=0.7)

    def draw(self, context):
        _set_panel_closed_state(self.bl_idname, False)
        layout = self.layout
        col = layout.column(align=True)
        col.scale_y = 1.15
        col.operator("uv.pulsar_uv_stats_report", icon='INFO')
        col.operator("uv.pulsar_check_uv_integrity", icon='ZOOM_ALL')
        layout.operator("uv.pulsar_check_uv_margins", text="Margins Check", icon='FULLSCREEN_ENTER')
        