import os
import json
import bpy
import math
from bpy.types import PropertyGroup
from bpy.props import (
    IntProperty,
    FloatProperty,
    FloatVectorProperty,
    EnumProperty,
    StringProperty,
    BoolProperty,
    CollectionProperty,
)

_is_loading_presets = False


def get_td_presets_filepath():
    """Retourne le chemin permanent dans le dossier CONFIG utilisateur de Blender."""
    config_dir = bpy.utils.user_resource('CONFIG', path="pulsar_uv", create=True)
    return os.path.join(config_dir, "td_presets.json")


def save_active_groups_to_preset(props, preset_index):
    """Sauvegarde les groupes actuels dans le preset indiqué sans déclencher de boucle update."""
    global _is_loading_presets
    if 0 <= preset_index < len(props.td_presets):
        was_loading = _is_loading_presets
        _is_loading_presets = True
        try:
            preset = props.td_presets[preset_index]
            preset.groups.clear()
            for grp in props.td_groups:
                item = preset.groups.add()
                item.group_id = grp.group_id
                item.name = grp.name
                item.td_value = grp.td_value
                item.texture_size = grp.texture_size
                item.color = grp.color
        finally:
            _is_loading_presets = was_loading


def export_td_presets_to_disk(props):
    """Sauvegarde tous les presets et le preset actif dans le fichier JSON global."""
    global _is_loading_presets
    if _is_loading_presets:
        return

    if 0 <= props.td_active_preset_index < len(props.td_presets):
        save_active_groups_to_preset(props, props.td_active_preset_index)

    data = {
        "active_index": props.td_active_preset_index,
        "presets": []
    }
    for preset in props.td_presets:
        p_dict = {
            "name": preset.name,
            "groups": []
        }
        for grp in preset.groups:
            p_dict["groups"].append({
                "group_id": grp.group_id,
                "name": grp.name,
                "td_value": round(float(grp.td_value), 3),
                "color": [round(float(c), 4) for c in grp.color],
            })
        data["presets"].append(p_dict)

    try:
        filepath = get_td_presets_filepath()
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[UV Toolkit] Failed to save TD presets: {e}")


def import_td_presets_from_disk(props):
    """Charge les presets depuis le fichier JSON global s'il existe."""
    global _is_loading_presets
    filepath = get_td_presets_filepath()
    if not os.path.exists(filepath):
        return False

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)

        presets_list = data.get("presets", [])
        if not presets_list:
            return False

        _is_loading_presets = True
        try:
            props.td_presets.clear()
            for p_dict in presets_list:
                preset = props.td_presets.add()
                preset.name = p_dict.get("name", "Preset")
                for g_dict in p_dict.get("groups", []):
                    item = preset.groups.add()
                    item.group_id = g_dict.get("group_id", 1)
                    item.name = g_dict.get("name", "Group")
                    item.td_value = g_dict.get("td_value", 512.0)
                    item.texture_size = props.td_texture_size
                    col = g_dict.get("color", [0.2, 0.6, 1.0])
                    r_c = col[0] if len(col) > 0 else 0.2
                    g_c = col[1] if len(col) > 1 else 0.6
                    b_c = col[2] if len(col) > 2 else 1.0
                    item.color = (r_c, g_c, b_c)

            active_idx = max(0, min(data.get("active_index", 0), len(props.td_presets) - 1))
            props.td_active_preset_index = active_idx
            load_preset_into_active_groups(props, active_idx)
        finally:
            _is_loading_presets = False
        return True
    except Exception as e:
        print(f"[UV Toolkit] Failed to load TD presets: {e}")
        return False


def refresh_td_group_colors_in_viewport(context):
    """Met à jour les couleurs dans le viewport si le calque UVToolkit_TD_Groups est actif."""
    if not context or context.mode != 'EDIT_MESH':
        return
    import bmesh
    props = context.scene.pulsar_uv
    group_colors = {}
    for g in props.td_groups:
        r, gr, b = g.color
        group_colors[g.group_id] = (r, gr, b, 1.0)
    unassigned_color = (0.18, 0.18, 0.18, 1.0)

    for ob in context.objects_in_mode_unique_data:
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        color_layer = bm.loops.layers.color.get("UVToolkit_TD_Groups")
        if color_layer is None:
            continue
        group_layer = bm.faces.layers.int.get("pulsar_uv_td_group")
        for f in bm.faces:
            gid = f[group_layer] if group_layer else 0
            rgba = group_colors.get(gid, unassigned_color)
            for l in f.loops:
                l[color_layer] = rgba
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)


def update_td_tex_size_global(self, context):
    global _is_loading_presets
    was_loading = _is_loading_presets
    _is_loading_presets = True
    try:
        for grp in self.td_groups:
            if grp.texture_size != self.td_texture_size:
                grp.texture_size = self.td_texture_size
    finally:
        _is_loading_presets = was_loading
    if getattr(self, "td_show_live", False):
        from .operators.texel_density import _rebuild_td_gpu_batch
        _rebuild_td_gpu_batch(context)
        if getattr(context, "screen", None):
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()


def on_td_group_modified(self, context):
    """Déclenché lorsqu'un nom, une valeur TD ou une couleur de groupe est modifié."""
    global _is_loading_presets
    if _is_loading_presets:
        return
    refresh_td_group_colors_in_viewport(context)
    if context and context.scene and hasattr(context.scene, "atom_uv"):
        export_td_presets_to_disk(context.scene.pulsar_uv)


def _deferred_init_presets():
    """Initialise les presets par défaut en dehors du cycle draw() de l'interface."""
    scene = bpy.context.scene
    if scene and hasattr(scene, "atom_uv"):
        ensure_default_hero_prop_preset(scene.pulsar_uv)
        for area in bpy.context.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                area.tag_redraw()
    return None


def ensure_default_hero_prop_preset(props):
    """Charge les presets depuis le disque ou crée le preset 'Hero prop' par défaut."""
    global _is_loading_presets
    if len(props.td_presets) > 0:
        return

    if import_td_presets_from_disk(props):
        return

    _is_loading_presets = True
    try:
        preset = props.td_presets.add()
        preset.name = "Hero prop"

        defaults = [
            (1, "Standard", 2048.0, (0.0, 0.85, 1.0)),   # Cyan
            (2, "Medium", 1500.0, (0.15, 0.90, 0.25)),   # Vert
            (3, "Small", 1024.0, (1.0, 0.85, 0.0)),      # Jaune
            (4, "Unseen", 128.0, (0.95, 0.15, 0.15)),    # Rouge
        ]
        for gid, name, td_val, col in defaults:
            item = preset.groups.add()
            item.group_id = gid
            item.name = name
            item.td_value = td_val
            item.texture_size = props.td_texture_size
            item.color = col

        props.td_active_preset_index = 0
        load_preset_into_active_groups(props, 0)
    finally:
        _is_loading_presets = False

    export_td_presets_to_disk(props)


def load_preset_into_active_groups(props, preset_index):
    """Charge les groupes d'un preset dans la liste active."""
    global _is_loading_presets
    if 0 <= preset_index < len(props.td_presets):
        was_loading = _is_loading_presets
        _is_loading_presets = True
        try:
            preset = props.td_presets[preset_index]
            props.td_groups.clear()
            for item in preset.groups:
                grp = props.td_groups.add()
                grp.group_id = item.group_id
                grp.name = item.name
                grp.td_value = item.td_value
                grp.texture_size = props.td_texture_size
                grp.color = item.color
            props.td_groups_index = 0
        finally:
            _is_loading_presets = was_loading


def get_td_preset_enum_items(self, context):
    if len(self.td_presets) == 0:
        if not bpy.app.timers.is_registered(_deferred_init_presets):
            bpy.app.timers.register(_deferred_init_presets, first_interval=0.01)
        return [("0", "Hero prop", "Default Hero prop preset", 0)]
    items = []
    for idx, preset in enumerate(self.td_presets):
        items.append((str(idx), preset.name, f"Load preset '{preset.name}'", idx))
    return items


def get_td_active_preset_enum(self):
    if len(self.td_presets) == 0:
        return 0
    return min(max(self.td_active_preset_index, 0), len(self.td_presets) - 1)


def set_td_active_preset_enum(self, value):
    ensure_default_hero_prop_preset(self)
    save_active_groups_to_preset(self, self.td_active_preset_index)
    self.td_active_preset_index = value
    load_preset_into_active_groups(self, value)
    export_td_presets_to_disk(self)
    if bpy.context:
        refresh_td_group_colors_in_viewport(bpy.context)


def get_td_active_preset_name(self):
    if len(self.td_presets) == 0:
        return "Hero prop"
    if 0 <= self.td_active_preset_index < len(self.td_presets):
        return self.td_presets[self.td_active_preset_index].name
    return ""


def set_td_active_preset_name(self, value):
    ensure_default_hero_prop_preset(self)
    if 0 <= self.td_active_preset_index < len(self.td_presets) and value.strip():
        self.td_presets[self.td_active_preset_index].name = value.strip()
        export_td_presets_to_disk(self)

_syncing_scale_axes = False


def _on_scale_x_changed(self, context):
    global _syncing_scale_axes
    if _syncing_scale_axes:
        return
    if getattr(self, "island_scale_lock_axis", True):
        _syncing_scale_axes = True
        try:
            self.island_scale_y = self.island_scale_x
        finally:
            _syncing_scale_axes = False


def _on_scale_y_changed(self, context):
    global _syncing_scale_axes
    if _syncing_scale_axes:
        return
    if getattr(self, "island_scale_lock_axis", True):
        _syncing_scale_axes = True
        try:
            self.island_scale_x = self.island_scale_y
        finally:
            _syncing_scale_axes = False


def _on_scale_lock_changed(self, context):
    if getattr(self, "island_scale_lock_axis", True):
        self.island_scale_y = self.island_scale_x

class PulsarUVTdGroup(PropertyGroup):
    group_id: IntProperty(name="ID", default=1)
    name: StringProperty(
        name="Group Name",
        default="TD Group",
        update=on_td_group_modified,
    )
    td_value: FloatProperty(
        name="TD (px/m)",
        description="Independent Texel Density for this group",
        default=512.0,
        min=0.1,
        step=100,
        precision=1,
        update=on_td_group_modified,
    )
    texture_size: EnumProperty(
        name="Texture Size",
        items=[
            ("256", "256", "256 px"),
            ("512", "512", "512 px"),
            ("1024", "1024", "1024 px"),
            ("2048", "2048", "2048 px"),
            ("4096", "4096", "4096 px"),
            ("8192", "8192", "8192 px"),
        ],
        default="1024",
    )
    color: FloatVectorProperty(
        name="Group Color",
        subtype='COLOR',
        size=3,
        min=0.0,
        max=1.0,
        default=(0.2, 0.6, 1.0),
        update=on_td_group_modified,
    )


class PulsarUVTdPreset(PropertyGroup):
    name: StringProperty(name="Preset Name", default="Preset")
    groups: CollectionProperty(type=PulsarUVTdGroup)


def update_batch_uv_index(self, context):
    idx = self.batch_uv_active_index
    for ob in context.selected_objects:
        if ob.type == 'MESH' and 0 <= idx < len(ob.data.uv_layers):
            if ob.data.uv_layers.active_index != idx:
                ob.data.uv_layers.active_index = idx


def update_lock_stacked(self, context):
    if self.lock_stacked and self.lock_overlapping_groups:
        self.lock_overlapping_groups = False


def update_lock_overlapping_groups(self, context):
    if self.lock_overlapping_groups and self.lock_stacked:
        self.lock_stacked = False

def update_live_td_on_prop_change(self, context):
    if getattr(self, "td_show_live", False):
        from .operators.texel_density import _rebuild_td_gpu_batch
        _rebuild_td_gpu_batch(context)
        if getattr(context, "screen", None):
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

def _on_checker_tiling_changed(self, context):
    tiling = max(0.01, float(self.checker_tiling))
    for mat in bpy.data.materials:
        if not mat.name.startswith("uv_checker_material") or not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type == 'MAPPING':
                node.inputs["Scale"].default_value = (tiling, tiling, 1.0)


_UPDATING_TD_PERCENTILE = False


def _update_td_percentile_selection(self, context):
    global _UPDATING_TD_PERCENTILE
    if _UPDATING_TD_PERCENTILE or context is None or context.mode != 'EDIT_MESH':
        return
    _UPDATING_TD_PERCENTILE = True
    try:
        if hasattr(bpy.ops.uv, "pulsar_select_by_td_percentile"):
            bpy.ops.uv.pulsar_select_by_td_percentile('EXEC_DEFAULT')
    finally:
        _UPDATING_TD_PERCENTILE = False


class PulsarUVProperties(PropertyGroup):
    checker_map_width: IntProperty(name="Width", min=0)
    checker_map_height: IntProperty(name="Height", min=0)
    move_distance: FloatProperty(name="Distance", default=1.0, min=0, step=0.1)
    
    island_rotation_angle: bpy.props.FloatProperty(
        name="Rotation Angle",
        description="Angle in degrees used by Clockwise and Counterclockwise buttons",
        default=1.5707964,  # 90 degrés en radians
        min=0.0,
        max=6.2831855,      # 360 degrés en radians
        subtype='ANGLE',
        step=100,
        precision=1,
    )
    island_rotation_mode: bpy.props.EnumProperty(
        name="Rotation Mode",
        description="Pivot mode used when rotating UV islands",
        items=[
            ("LOCAL", "Local", "Rotate each selected island from its center"),
            ("GLOBAL", "Global", "Rotate all selected islands as a group"),
        ],
        default="LOCAL",
    )   
    align_mode: EnumProperty(
        name="Mode",
        items=[("VERTICES", "Vertices", ""), ("ISLANDS", "Islands", "")],
    )
    island_scale_lock_axis: bpy.props.BoolProperty(
        name="Lock Axis",
        description="Keep X and Y scale values synchronized",
        default=True,
        update=_on_scale_lock_changed,
    )
    island_scale_x: bpy.props.FloatProperty(
        name="X",
        default=1.0,
        min=0.001,
        soft_max=10.0,
        update=_on_scale_x_changed,
    )
    island_scale_y: bpy.props.FloatProperty(
        name="Y",
        default=1.0,
        min=0.001,
        soft_max=10.0,
        update=_on_scale_y_changed,
    )
    island_scale_mode: EnumProperty(
        name="Scale Mode",
        items=[
            ("LOCAL", "Local", "Scale each selected island from its center"),
            ("GLOBAL", "Global", "Scale all selected islands as a group"), 
        ],
        default="GLOBAL",
    )
    uv_layer_name: StringProperty(name="")
    uv_layer_index: IntProperty(name="", min=1, default=1)

    pack_use_pixels: BoolProperty(name="Pixel Padding", default=True)
    pack_tex_size: EnumProperty(
        name="Texture Size",
        items=[
            ("256", "256", ""), ("512", "512", ""), ("1024", "1024", ""),
            ("2048", "2048", ""), ("4096", "4096", ""), ("8192", "8192", ""),
        ],
        default="2048",
    )
    pack_iterations: bpy.props.IntProperty(
        name="Iterations",
        description="Number of packing attempts with different island orientations to maximize UV coverage",
        default=6,
        min=1,
        max=64,
    )
    pack_shape_method: bpy.props.EnumProperty(
        name="Shape Method",
        description="Method used to approximate island shapes during packing",
        items=[
            ("CONCAVE", "Concave", "Exact geometry packing (best density, slower)"),
            ("CONVEX", "Convex", "Fast packing using convex hull"),
            ("AABB", "AABB", "Fastest packing using bounding boxes"),
        ],
        default="CONCAVE",
    )
    pack_island_padding: FloatProperty(
        name="Island (px)",
        description="Space in pixels between UV islands",
        default=8.0,
        min=0.0,
        step=100,
        precision=1,
    )
    pack_border_padding: FloatProperty(
        name="Border (px)",
        description="Space in pixels between UV islands and UV border",
        default=16.0,
        min=0.0,
        step=100,
        precision=1,
    )

    # --- Propriétés Texel Density ---
    td_texture_size: EnumProperty(
        name="Texture Size",
        description="Shared texture resolution in pixels",
        items=[
            ("256", "256", "256 px"),
            ("512", "512", "512 px"),
            ("1024", "1024", "1024 px"),
            ("2048", "2048", "2048 px"),
            ("4096", "4096", "4096 px"),
            ("8192", "8192", "8192 px"),
        ],
        default="1024",
        update=update_td_tex_size_global,     
    )
    td_value: FloatProperty(
        name="Texel Density (px/m)",
        description="Texel Density value, in pixels per meter",
        default=512.0,
        min=0.1,
        step=100,
        precision=1,
    )
    td_reference_value: FloatProperty(
        name="Target Texel Density (px/m)",
        description="Target Texel Density used as green center for Show TD in Viewport",
        default=2048.0,
        min=0.1,
        step=100,
        precision=1,
        update=update_live_td_on_prop_change,     
    )
    td_show_live: BoolProperty(
        name="Show TD in Viewport",
        description="Display real-time Texel Density heatmap in the 3D Viewport",
        default=False,
    )
    td_show_groups_live: BoolProperty(
        name="Show Groups",
        description="Toggle TD Group color visualization in the 3D Viewport",
        default=False,
    )
    show_stacked_flipped_live: bpy.props.BoolProperty(
        name="Show Stacked/Flipped Islands",
        default=False,
    )

    # --- Groupes et Presets ---
    td_groups: CollectionProperty(type=PulsarUVTdGroup)
    td_groups_index: IntProperty(name="Active TD Group Index", default=0)

    td_presets: CollectionProperty(type=PulsarUVTdPreset)
    td_active_preset_index: IntProperty(default=0)
    td_preset_enum: EnumProperty(
        name="Preset",
        description="Select a Texel Density group preset",
        items=get_td_preset_enum_items,
        get=get_td_active_preset_enum,
        set=set_td_active_preset_enum,
    )
    td_active_preset_name: StringProperty(
        name="Preset Name",
        description="Rename the active preset",
        get=get_td_active_preset_name,
        set=set_td_active_preset_name,
    )
    td_apply_all_groups: bpy.props.BoolProperty(
        name="All Groups",
        description="Apply Texel Density to all groups of the selected preset at once",
        default=False,
    )
    batch_uv_active_index: bpy.props.IntProperty(
        name="Active UV Map Index",
        description="Synchronized active UV map index across all selected objects",
        default=0,
        min=0,
        update=update_batch_uv_index,
    )
    lock_stacked: bpy.props.BoolProperty(
        name="Lock Identical",
        description="Keep identical stacked UV islands locked together during packing",
        default=False,
        update=update_lock_stacked,
    )

    lock_overlapping_groups: bpy.props.BoolProperty(
        name="Lock Overlapping Groups",
        description="Lock together any overlapping UV islands (even with different shapes) during packing",
        default=False,
        update=update_lock_overlapping_groups,
    )
    smart_sharp_angle: FloatProperty(
        name="Angle Threshold",
        description="(0 = all seams sharp, 180 = all seams smooth. Default = 120)",
        default=math.radians(120.0),
        min=0.0,
        max=math.pi,
        subtype='ANGLE',
        precision=0,
    )
    smart_sharp_measured_angle: FloatProperty(
        name="Measured Angle",
        description="Average dihedral angle (in degrees) of the selected edges in World Space",
        default=math.radians(0.0),
        min=0.0,
        max=math.pi,
        subtype='ANGLE',
        precision=0,
    )
    td_auto_apply_density: BoolProperty(
        name="Auto Apply Group Density",
        description="Automatically scale assigned UV islands to the group's Texel Density",
        default=True,
    )
    checker_tiling: bpy.props.FloatProperty(
        name="Tiling",
        description="UV repeat multiplier applied to the 1024px base checker map (max 8.0 = 8192 px)",
        default=1.0,
        min=0.1,
        max=8.0,
        soft_min=0.25,
        soft_max=8.0,
        step=5,
        precision=2,
        update=_on_checker_tiling_changed,
    )
    pack_allow_upscale: bpy.props.BoolProperty(
        name="Allow Scale (Fill Space)",
        description="Gradually upscale islands below average Texel Density to fill empty UV space without reducing main islands' TD",
        default=False,
    )
    pack_max_upscale: bpy.props.FloatProperty(
        name="Max Upscale",
        description="Maximum scale multiplier allowed for low-TD islands",
        default=1.5,
        min=1.05,
        max=16.0,
        step=5,
        precision=2,
    )
    td_select_percentile: bpy.props.IntProperty(
        name="TD Percentile",
        description="Define UV islands to select based on their Texel Density percentile. (lower = stricter selection)",
        default=25,
        min=1,
        max=100,
        subtype='PERCENTAGE',
        update=_update_td_percentile_selection,
    )
    td_select_mode: bpy.props.EnumProperty(
        name="TD Select Mode",
        description="Select UV islands",
        items=[
            ('LOWEST', "Lowest", "Select lowest Texel Density"),
            ('HIGHEST', "Highest", "Select highest Texel Density"),
            ('VALUE', "Value", "Select islands matching a specific Texel Density value within a tolerance"),
        ],
        default='LOWEST',
        update=_update_td_percentile_selection,
    )
    td_select_target_value: bpy.props.FloatProperty(
        name="Target TD",
        description="Target Texel Density value (px/m) to match",
        default=512.0,
        min=0.1,
        max=100000.0,
        step=100,
        precision=1,
        update=_update_td_percentile_selection,
    )
    td_select_tolerance: bpy.props.FloatProperty(
        name="Tolerance",
        description="Allowed error margin around the target Texel Density (%)",
        default=5.0,
        min=0.0,
        max=100.0,
        subtype='PERCENTAGE',
        precision=1,
        update=_update_td_percentile_selection,
    )