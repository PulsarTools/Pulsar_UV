from bpy.types import Menu

from ..functions import get_addon_preferences
from ..utils.ui_utils import get_operator_name, get_icons_set


class Pie3dView(Menu):
    bl_idname = "PULSARUV_MT_pie_3dview"
    bl_label = "PIE menu - 3D View"

    def pie_item(self, context, pie_property, custom_op, custom_op_name):
        icons_coll = get_icons_set(context, pie_menu=True)
        layout = self.layout
        pie = layout.menu_pie()
        if pie_property == "UV_MENU":
            self.uv_menu(context, pie)
        elif pie_property == "MARK_SEAM":
            pie.operator("mesh.mark_seam", text="Mark Seam",
                         icon_value=icons_coll["mark_seam"].icon_id).clear = False
        elif pie_property == "CLEAR_SEAM":
            pie.operator("mesh.mark_seam", text="Clear Seam",
                         icon_value=icons_coll["clear_seam"].icon_id).clear = True
        elif pie_property == "CUSTOM_OP":
            if custom_op_name:
                op_name = custom_op_name
            else:
                op_name = get_operator_name(context, custom_op)
            pie.operator("uv.pulsar_execute_custom_op", text=op_name).exec_op = custom_op
        elif pie_property == "DISABLE":
            pie.separator()
        elif pie_property == "pulsar.uv_cutter":
            pie.operator("pulsar.uv_cutter", text="UV Cutter", icon='MOD_EDGESPLIT')
        elif pie_property == "pulsar.uv_stitcher":
            pie.operator("pulsar.uv_stitcher", text="UV Stitcher", icon='AUTOMERGE_ON')        
        elif pie_property == "uv.pulsar_smart_uv_plus":
            pie.operator("uv.pulsar_smart_uv_plus", text="Smart UV+", icon='MOD_UVPROJECT')

        elif pie_property == "uv.pulsar_check_uv_integrity":
            pie.operator("uv.pulsar_check_uv_integrity", text="Check UV Integrity", icon='EDGESEL')

        else:
            if pie_property == "uv.unwrap":
                icon_name = "unwrap"
            elif pie_property.startswith("uv.pulsar_"):
                icon_name = pie_property[10:]
            elif pie_property.startswith("pulsar."):
                icon_name = pie_property[7:]
            else:
                icon_name = pie_property[11:]

            icon_aliases = {
                "align_uv": "align_uv_min_y",
                "seams_sharp_from_uv_islands": "sharp_edges_from_uv_islands",
            }
            icon_name = icon_aliases.get(icon_name, icon_name)

            if icon_name in icons_coll:
                pie.operator(pie_property, icon_value=icons_coll[icon_name].icon_id)
            else:
                pie.operator(pie_property)


    def uv_menu(self, context, pie):
        tool_settings = context.tool_settings
        split = pie.split()
        box = split.box().column()
        box.operator("uv.unwrap")
        box.prop(tool_settings, "use_edge_path_live_unwrap")
        box.operator("uv.smart_project")
        box.operator("uv.project_from_view")
        box.operator("uv.lightmap_pack")
        box.operator("uv.follow_active_quads")
        box.operator("uv.cube_project")
        box.operator("uv.cylinder_project")
        box.operator("uv.sphere_project")
        box.operator("uv.project_from_view")
        box.operator("uv.project_from_view", text="Project from View (Bounds)").camera_bounds = True
        box.operator("uv.reset")

    def draw(self, context):
        addon_prefs = get_addon_preferences()
        if not addon_prefs:
            return
        
        self.pie_item(context,
                      addon_prefs.pie_3dview_left,
                      addon_prefs.pie_3dview_custom_op_left,
                      addon_prefs.pie_3dview_custom_op_name_left)  # 4
        self.pie_item(context,
                      addon_prefs.pie_3dview_right,
                      addon_prefs.pie_3dview_custom_op_right,
                      addon_prefs.pie_3dview_custom_op_name_right)  # 6
        self.pie_item(context,
                      addon_prefs.pie_3dview_bottom,
                      addon_prefs.pie_3dview_custom_op_bottom,
                      addon_prefs.pie_3dview_custom_op_name_bottom)  # 2
        self.pie_item(context,
                      addon_prefs.pie_3dview_top,
                      addon_prefs.pie_3dview_custom_op_top,
                      addon_prefs.pie_3dview_custom_op_name_top)  # 8
        self.pie_item(context,
                      addon_prefs.pie_3dview_top_left,
                      addon_prefs.pie_3dview_custom_op_top_left,
                      addon_prefs.pie_3dview_custom_op_name_top_left)  # 7
        self.pie_item(context,
                      addon_prefs.pie_3dview_top_right,
                      addon_prefs.pie_3dview_custom_op_top_right,
                      addon_prefs.pie_3dview_custom_op_name_top_right)  # 9
        self.pie_item(context,
                      addon_prefs.pie_3dview_bottom_left,
                      addon_prefs.pie_3dview_custom_op_bottom_left,
                      addon_prefs.pie_3dview_custom_op_name_bottom_left)  # 1
        self.pie_item(context,
                      addon_prefs.pie_3dview_bottom_right,
                      addon_prefs.pie_3dview_custom_op_bottom_right,
                      addon_prefs.pie_3dview_custom_op_name_bottom_right)  # 3
