import os

import bpy
import rna_keymap_ui
from bpy.types import AddonPreferences
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)
from .keymap import keymap_items
from .utils.ui_utils import (
    view3d_items,
    uv_editor_items,
    get_icons_set,
)


def update_addon_category(self, _context):
    panels = (
        "PULSARUV_PT_dummy",
        "PULSARUV_PT_uv_audit",
        "PULSARUV_PT_pack",
        "PULSARUV_PT_transform",
        "PULSARUV_PT_tools",
        "PULSARUV_PT_tweak",
        "PULSARUV_PT_stack",
        "PULSARUV_PT_select",
        "PULSARUV_PT_uv_clusters",
        "PULSARUV_PT_texel_density",
        "PULSARUV_PT_uv_sets",
        "PULSARUV_PT_checker_map",
        "PULSARUV_PT_help_settings",
    )

    sub_panels = (
        "PULSARUV_PT_pack_custom_padding",
        "PULSARUV_PT_pack_locks",
        "PULSARUV_PT_angle_helper",
        "PULSARUV_PT_texel_density_texture_settings",
        "PULSARUV_PT_texel_density_td_groups",
    )

    from .ui.panel import load_panel_states
    saved_states = load_panel_states()

    for panel_id in panels:
        panel_class = getattr(bpy.types, panel_id, None)
        if panel_class is None:
            continue
        bpy.utils.unregister_class(panel_class)
        panel_class.bl_category = self.category
        if saved_states.get(panel_id, True):
            panel_class.bl_options = {'DEFAULT_CLOSED'}
        else:
            panel_class.bl_options = set()
        bpy.utils.register_class(panel_class)

    for sub_panel_id in sub_panels:
        sub_panel_class = getattr(bpy.types, sub_panel_id, None)
        if sub_panel_class is None:
            continue
        bpy.utils.unregister_class(sub_panel_class)
        if saved_states.get(sub_panel_id, True):
            sub_panel_class.bl_options = {'DEFAULT_CLOSED'}
        else:
            sub_panel_class.bl_options = set()
        bpy.utils.register_class(sub_panel_class)


class PulsarUVPreferences(AddonPreferences):
    bl_idname = __package__

    # ======= Interface & Général ============
    category: StringProperty(
        name="Panel Category",
        description="Name of the sidebar tab in the 3D View and UV Editor",
        default="Pulsar UV",
        update=update_addon_category,
    )
    icon_style: EnumProperty(
        name="Icon Set",
        description="Theme for custom add-on icons",
        items=[
            ("LIGHT", "Light", ""),
            ("DARK", "Dark", ""),
        ],
        default="LIGHT",
    )
    assign_image_in_uv_editor: EnumProperty(
        name="Assign Checker in UV Editor",
        description="Automatically display the checker texture in the UV Editor background",
        items=[
            ("ENABLE", "Enable", ""),
            ("DISABLE", "Disable", ""),
        ],
        default="DISABLE",
    )
    checker_maps_path: StringProperty(
        name="Checker Maps Folder",
        description="Directory containing custom checker textures",
        default=os.path.join(os.path.dirname(__file__), "checker_maps"),
        maxlen=2000,
        subtype='DIR_PATH',
    )

    # ======= Valeurs par défaut des outils ============
    auto_disable_uv_sync: BoolProperty(
        name="Auto-Disable UV Sync",
        description="Automatically disable UV Sync instead of cancelling when an operator requires non-sync mode",
        default=False,
    )
    default_checker_style: EnumProperty(
        name="Default Checker Style",
        description="Default checker pattern style",
        items=[
            ("A", "Style A", ""),
            ("B", "Style B", ""),
        ],
        default="A",
    )
    default_checker_resolution: EnumProperty(
        name="Default Checker Resolution",
        description="Default resolution for checker textures",
        items=[
            ("1K", "1K", ""),
            ("2K", "2K", ""),
            ("4K", "4K", ""),
        ],
        default="2K",
    )
    default_td_texture_size: EnumProperty(
        name="Default Texture Size",
        description="Default target texture resolution (px) for Texel Density calculations",
        items=[
            ("512", "512", ""),
            ("1024", "1024", ""),
            ("2048", "2048", ""),
            ("4096", "4096", ""),
        ],
        default="2048",
    )
    default_texel_density: FloatProperty(
        name="Default Texel Density",
        description="Default target Texel Density (px/m)",
        default=512.0,
        min=1.0,
        soft_max=4096.0,
    )
    stitcher_clear_seam_default: BoolProperty(
        name="Clear 3D Seam on Stitch",
        description="Remove 3D seams by default when using UV Stitcher",
        default=True,
    )

    # ======= Unstack Overlapped UVs Defaults ============
    unstack_overlapped_distance: IntProperty(
        name="Unstack Overlapped Distance",
        description="Default UDIM tile distance when unstacking overlapped UVs",
        default=1,
        min=1,
    )
    unstack_overlapped_axis: EnumProperty(
        name="Unstack Overlapped Axis",
        description="Default axis when unstacking overlapped UVs",
        items=[
            ("U", "X", ""),
            ("-U", "-X", ""),
            ("V", "Y", ""),
            ("-V", "-Y", ""),
        ],
        default="U",
    )
    unstack_overlapped_keep_non_flipped: BoolProperty(
        name="Keep Non-Flipped in 0-1",
        description="Prioritize keeping non-flipped islands in the 0-1 tile",
        default=True,
    )

    # ======= Pie 3D View ============
    pie_3dview_left: EnumProperty(name="Left", items=view3d_items, default="CLEAR_SEAM")
    pie_3dview_right: EnumProperty(name="Right", items=view3d_items, default="MARK_SEAM")
    pie_3dview_bottom: EnumProperty(name="Bottom", items=view3d_items, default="UV_MENU")
    pie_3dview_top: EnumProperty(name="Top", items=view3d_items, default="uv.unwrap")
    pie_3dview_top_left: EnumProperty(name="Top Left", items=view3d_items, default="uv.pulsar_clear_all_seams")
    pie_3dview_top_right: EnumProperty(name="Top Right", items=view3d_items, default="uv.pulsar_align_uv")
    pie_3dview_bottom_left: EnumProperty(name="Bottom Left", items=view3d_items, default="uv.pulsar_toggle_color_mode")
    pie_3dview_bottom_right: EnumProperty(name="Bottom Right", items=view3d_items, default="uv.pulsar_invert_selection")

    pie_3dview_custom_op_left: StringProperty(default="")
    pie_3dview_custom_op_name_left: StringProperty(default="")
    pie_3dview_custom_op_right: StringProperty(default="")
    pie_3dview_custom_op_name_right: StringProperty(default="")
    pie_3dview_custom_op_top: StringProperty(default="")
    pie_3dview_custom_op_name_top: StringProperty(default="")
    pie_3dview_custom_op_bottom: StringProperty(default="")
    pie_3dview_custom_op_name_bottom: StringProperty(default="")
    pie_3dview_custom_op_top_left: StringProperty(default="")
    pie_3dview_custom_op_name_top_left: StringProperty(default="")
    pie_3dview_custom_op_top_right: StringProperty(default="")
    pie_3dview_custom_op_name_top_right: StringProperty(default="")
    pie_3dview_custom_op_bottom_left: StringProperty(default="")
    pie_3dview_custom_op_name_bottom_left: StringProperty(default="")
    pie_3dview_custom_op_bottom_right: StringProperty(default="")
    pie_3dview_custom_op_name_bottom_right: StringProperty(default="")

    # ========= Pie UV Editor ===============
    pie_uv_editor_left: EnumProperty(name="Left", items=uv_editor_items, default="uv.pulsar_split_faces_move")
    pie_uv_editor_right: EnumProperty(name="Right", items=uv_editor_items, default="uv.pulsar_align_uv")
    pie_uv_editor_bottom: EnumProperty(name="Bottom", items=uv_editor_items, default="uv.pulsar_invert_selection")
    pie_uv_editor_top: EnumProperty(name="Top", items=uv_editor_items, default="uv.pulsar_unfold")
    pie_uv_editor_top_left: EnumProperty(name="Top Left", items=uv_editor_items, default="uv.pulsar_distribute")
    pie_uv_editor_top_right: EnumProperty(name="Top Right", items=uv_editor_items, default="uv.pulsar_straighten")
    pie_uv_editor_bottom_left: EnumProperty(name="Bottom Left", items=uv_editor_items, default="uv.pulsar_unstack_islands")
    pie_uv_editor_bottom_right: EnumProperty(name="Bottom Right", items=uv_editor_items, default="uv.pulsar_stack_islands")

    pie_uv_editor_custom_op_left: StringProperty(default="")
    pie_uv_editor_custom_op_name_left: StringProperty(default="")
    pie_uv_editor_custom_op_right: StringProperty(default="")
    pie_uv_editor_custom_op_name_right: StringProperty(default="")
    pie_uv_editor_custom_op_top: StringProperty(default="")
    pie_uv_editor_custom_op_name_top: StringProperty(default="")
    pie_uv_editor_custom_op_bottom: StringProperty(default="")
    pie_uv_editor_custom_op_name_bottom: StringProperty(default="")
    pie_uv_editor_custom_op_top_left: StringProperty(default="")
    pie_uv_editor_custom_op_name_top_left: StringProperty(default="")
    pie_uv_editor_custom_op_top_right: StringProperty(default="")
    pie_uv_editor_custom_op_name_top_right: StringProperty(default="")
    pie_uv_editor_custom_op_bottom_left: StringProperty(default="")
    pie_uv_editor_custom_op_name_bottom_left: StringProperty(default="")
    pie_uv_editor_custom_op_bottom_right: StringProperty(default="")
    pie_uv_editor_custom_op_name_bottom_right: StringProperty(default="")

    # ======= Navigation Préférences & État UI ============
    tab: EnumProperty(
        items=[
            ("GENERAL", "General", ""),
            ("KEYMAP", "Keymap", ""),
            ("PIE_MENU", "Pie Menus", ""),
            ("HELP", "Help/Links", ""),
        ],
        default="GENERAL",
    )
    pie_tab: EnumProperty(
        items=[
            ("PIE_3D_VIEW", "3D View", ""),
            ("PIE_UV_EDITOR", "UV Editor", ""),
        ],
        default="PIE_3D_VIEW",
    )
    panel_states_json: StringProperty(
        name="Panel States",
        default="{}",
        options={'HIDDEN'},
    )

    def draw_keymap(self, context):
        def find_kmi(km, operator, pie_name):
            for km_item in km.keymap_items:
                if km_item.idname != operator:
                    continue
                if operator == 'wm.call_menu_pie':
                    if getattr(km_item.properties, "name", "") == pie_name:
                        return km_item
                else:
                    return km_item
            return None

        wm = context.window_manager
        kc = wm.keyconfigs.user
        layout = self.layout

        # Regrouper les items par section
        sections = {}
        for item in keymap_items:
            km_name, _, operator, _, _, _, _, _, pie_name = item[:9]
            section_name = item[9] if len(item) > 9 else "General"

            km = kc.keymaps.get(km_name)
            if not km:
                continue
            kmi = find_kmi(km, operator, pie_name)
            if kmi:
                sections.setdefault(section_name, []).append((km, kmi))

        # Affichage en 2 colonnes (comme MACHIN3tools) si la fenêtre est assez large
        use_two_cols = getattr(context.region, "width", 800) > 650
        if use_two_cols:
            split = layout.split(factor=0.5, align=False)
            col_left = split.column()
            col_right = split.column()
        else:
            col_left = layout.column()
            col_right = col_left

        left_sections = {"Pie Menus", "Tools", "Tweak"}

        for sec_name, entries in sections.items():
            target_col = col_left if sec_name in left_sections else col_right
            box = target_col.box()
            header = box.row()
            header.label(text=sec_name, icon='KEYINGSET')

            col = box.column(align=True)
            for km, kmi in entries:
                col.context_pointer_set("keymap", km)
                rna_keymap_ui.draw_kmi([], kc, km, kmi, col, 0)


    def _draw_pie_slots(self, layout, prefix):
        directions = (
            "left", "right", "top", "bottom",
            "top_left", "top_right", "bottom_left", "bottom_right",
        )
        for direction in directions:
            prop_name = f"{prefix}_{direction}"
            layout.prop(self, prop_name)
            if getattr(self, prop_name) == "CUSTOM_OP":
                layout.prop(self, f"{prefix}_custom_op_{direction}", text="   Operator")
                layout.prop(self, f"{prefix}_custom_op_name_{direction}", text="   Name")

    def draw(self, context):
        icons_coll = get_icons_set(context)
        layout = self.layout

        # Barre d'onglets principaux
        tab_row = layout.row()
        tab_row.prop(self, "tab", expand=True)

        if self.tab == 'GENERAL':
            use_two_cols = getattr(context.region, "width", 800) > 650
            if use_two_cols:
                main_split = layout.split(factor=0.5, align=False)
                col_left = main_split.column()
                col_right = main_split.column()
            else:
                col_left = layout.column()
                col_right = col_left

            # === COLONNE GAUCHE ===
            # 1. Interface & Apparence
            box = col_left.box()
            box.label(text="Interface & Appearance", icon='PREFERENCES')
            col = box.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False

            col.prop(self, "category", text="Panel Category")
            col.separator(factor=0.5)
            row = col.row(align=True)
            row.prop(self, "icon_style", text="Icon Set", expand=True)
            col.separator(factor=0.5)
            row = col.row(align=True)
            row.prop(self, "assign_image_in_uv_editor", text="Checker in UV Editor", expand=True)
            col.separator(factor=0.5)
            col.prop(self, "checker_maps_path", text="Checker Folder")

            # 2. Unstack Overlapped UVs Defaults
            box = col_left.box()
            box.label(text="Unstack Overlapped UVs Defaults", icon='UV_ISLANDSEL')
            col = box.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False

            col.prop(self, "unstack_overlapped_distance", text="Distance")
            col.separator(factor=0.5)
            row = col.row(align=True)
            row.prop(self, "unstack_overlapped_axis", text="Axis", expand=True)
            col.separator(factor=0.5)
            col.prop(self, "unstack_overlapped_keep_non_flipped")

            # === COLONNE DROITE ===
            # 3. Valeurs par défaut des outils & Workflow
            box = col_right.box()
            box.label(text="Tools & Workflow Defaults", icon='TOOL_SETTINGS')
            col = box.column(align=True)
            col.use_property_split = True
            col.use_property_decorate = False

            col.prop(self, "auto_disable_uv_sync")
            col.prop(self, "stitcher_clear_seam_default")
            col.separator(factor=0.8)

            row = col.row(align=True)
            row.prop(self, "default_checker_style", text="Checker Style", expand=True)
            col.separator(factor=0.4)
            row = col.row(align=True)
            row.prop(self, "default_checker_resolution", text="Checker Resolution", expand=True)
            col.separator(factor=0.8)

            row = col.row(align=True)
            row.prop(self, "default_td_texture_size", text="Texture Size (TD)", expand=True)
            col.separator(factor=0.4)
            col.prop(self, "default_texel_density", text="Target TD (px/m)")

            # === BAS DE PAGE : Import / Export Settings ===
            layout.separator(factor=0.5)
            row = layout.row(align=True)
            row.scale_y = 1.25
            row.operator("uv.pulsar_import_settings", icon_value=icons_coll["import_settings"].icon_id)
            row.operator("uv.pulsar_export_settings", icon_value=icons_coll["export_settings"].icon_id)


        elif self.tab == 'PIE_MENU':
            box = layout.box()
            row = box.row()
            row.prop(self, "pie_tab", expand=True)
            box.separator()
            if self.pie_tab == 'PIE_3D_VIEW':
                self._draw_pie_slots(box, "pie_3dview")
            else:
                self._draw_pie_slots(box, "pie_uv_editor")

        elif self.tab == 'KEYMAP':
            self.draw_keymap(context)

        elif self.tab == 'HELP':
            box = layout.box()
            col = box.column(align=True)
            col.scale_y = 1.3
            col.operator(
                "wm.url_open",
                text="GitHub / Documentation & Updates",
                icon='URL',
            ).url = "https://github.com/PulsarTools/Pulsar_UV"
            col.separator(factor=0.4)
            col.operator(
                "wm.url_open",
                text="Report a Bug on GitHub",
                icon='ERROR',
            ).url = "https://github.com/PulsarTools/Pulsar_UV/issues/new/choose"







