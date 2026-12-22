# pyright: reportInvalidTypeForm=false
import os
import json
import bpy
import math
from bpy.types import PropertyGroup
from bpy.app.handlers import persistent
from .operators.uv_clusters import _on_cluster_name_updated
from bpy.props import (
    IntProperty,
    FloatProperty,
    FloatVectorProperty,
    EnumProperty,
    StringProperty,
    BoolProperty,
    CollectionProperty,
    PointerProperty,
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
        print(f"[Pulsar UV] Failed to save TD presets: {e}")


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
        print(f"[Pulsar UV] Failed to load TD presets: {e}")
        return False


def refresh_td_group_colors_in_viewport(context):
    """Met à jour l'overlay GPU des groupes TD dans le viewport."""
    if not context or not getattr(context, "scene", None):
        return
    props = getattr(context.scene, "pulsar_uv", None)
    if not props or not getattr(props, "td_show_groups_live", False):
        return

    from .operators.texel_density import _rebuild_td_groups_gpu_batch
    _rebuild_td_groups_gpu_batch(context)

    if getattr(context, "screen", None):
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()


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
    if context and context.scene and hasattr(context.scene, "pulsar_uv"):
        export_td_presets_to_disk(context.scene.pulsar_uv)


def _deferred_init_presets():
    """Initialise les presets par défaut en dehors du cycle draw() de l'interface."""
    scene = bpy.context.scene
    if scene and hasattr(scene, "pulsar_uv"):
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

def ensure_td_groups_loaded(props):
    """Charge automatiquement les groupes du preset actif si la liste de la scène est encore vide."""
    if not props:
        return
    ensure_default_hero_prop_preset(props)
    if len(props.td_groups) == 0 and len(props.td_presets) > 0:
        idx = max(0, min(props.td_active_preset_index, len(props.td_presets) - 1))
        load_preset_into_active_groups(props, idx)

_TD_PRESET_ENUM_CACHE = []

def get_td_preset_enum_items(self, context):
    global _TD_PRESET_ENUM_CACHE
    if len(self.td_presets) == 0:
        if not bpy.app.timers.is_registered(_deferred_init_presets):
            bpy.app.timers.register(_deferred_init_presets, first_interval=0.01)
        _TD_PRESET_ENUM_CACHE = [("0", "Hero prop", "Default Hero prop preset", 0)]
        return _TD_PRESET_ENUM_CACHE

    items = []
    for idx, preset in enumerate(self.td_presets):
        items.append((str(idx), preset.name, f"Load preset '{preset.name}'", idx))
    if not items:
        items.append(('NONE', "None", "No presets available", 0))

    _TD_PRESET_ENUM_CACHE = items
    return _TD_PRESET_ENUM_CACHE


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

_CHECKER_SRC_CACHE = {}

def _get_cached_src_grid(src_img):
    """Met en cache le tableau numpy RGBA pleine résolution de l'image source."""
    import numpy as np

    w, h = src_img.size[0], src_img.size[1]
    cache_key = (src_img.name, w, h)
    cached = _CHECKER_SRC_CACHE.get(cache_key)
    if cached is not None:
        return cached

    pixels = np.empty(w * h * 4, dtype=np.float32)
    src_img.pixels.foreach_get(pixels)
    grid = pixels.reshape((h, w, 4))

    _CHECKER_SRC_CACHE[cache_key] = grid
    return grid

def apply_checker_tiling(context, tiling):
    import numpy as np

    tiling = max(0.01, float(tiling))
    active_viewport_img = None

    for mat in bpy.data.materials:
        if not mat.name.startswith("uv_checker_material") or not mat.use_nodes:
            continue

        nt = mat.node_tree
        tex_node = next((n for n in nt.nodes if n.type == 'TEX_IMAGE'), None)
        if not tex_node or not tex_node.image:
            continue

        for node in nt.nodes:
            if node.type == 'MAPPING':
                node.inputs["Scale"].default_value = (tiling, tiling, 1.0)

        src_name = mat.get("_pulsar_src_image_name")
        if not src_name:
            src_name = tex_node.image.name
            mat["_pulsar_src_image_name"] = src_name

        src_img = bpy.data.images.get(src_name)
        if not src_img or src_img.size[0] == 0 or src_img.size[1] == 0:
            continue

        if abs(tiling - 1.0) < 1e-4:
            tex_node.image = src_img
            active_viewport_img = src_img
            continue

        grid = _get_cached_src_grid(src_img)
        gh, gw = grid.shape[0], grid.shape[1]

        buf_name = f"uv_checker_solid_buf_{src_name}"[:63]
        buf_img = bpy.data.images.get(buf_name)
        if not buf_img or buf_img.size[0] != gw or buf_img.size[1] != gh:
            if buf_img:
                bpy.data.images.remove(buf_img)
            buf_img = bpy.data.images.new(buf_name, width=gw, height=gh, alpha=True)

        y_idx = (np.arange(gh) * tiling).astype(np.int32) % gh
        x_idx = (np.arange(gw) * tiling).astype(np.int32) % gw
        tiled = np.ascontiguousarray(grid[np.ix_(y_idx, x_idx)])

        buf_img.pixels.foreach_set(tiled.ravel())
        buf_img.update()

        tex_node.image = buf_img
        active_viewport_img = buf_img

    if active_viewport_img and getattr(context, "screen", None):
        for area in context.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                cur_img = area.spaces.active.image
                if cur_img and cur_img.name.startswith("uv_checker_"):
                    area.spaces.active.image = active_viewport_img


def _on_checker_tiling_changed(self, context):
    apply_checker_tiling(context, self.checker_tiling)


class PULSAR_OT_watch_td_select_deselect(bpy.types.Operator):
    """Ferme Select by Texel Density et désélectionne immédiatement dès le premier clic dans le Viewport 3D ou l'UV Editor."""
    bl_idname = "uv.pulsar_watch_td_select_deselect"
    bl_label = "Watch TD Select Deselect"
    bl_options = {'INTERNAL'}

    def modal(self, context, event):
        settings = None
        for attr_name in dir(context.scene):
            if attr_name.startswith("pulsar"):
                prop = getattr(context.scene, attr_name, None)
                if hasattr(prop, "show_select_by_td"):
                    settings = prop
                    break

        if not settings or not settings.show_select_by_td:
            return {'FINISHED'}

        # Ne ferme pas automatiquement le panneau lorsque l'utilisateur est en mode "VALUE"
        if getattr(settings, "td_select_mode", None) == 'VALUE':
            return {'PASS_THROUGH'}

        if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            for window in context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type in {'VIEW_3D', 'IMAGE_EDITOR'}:
                        in_side_region = any(
                            r.type != 'WINDOW' and
                            (r.x <= event.mouse_x <= r.x + r.width and r.y <= event.mouse_y <= r.y + r.height)
                            for r in area.regions
                        )
                        if in_side_region:
                            continue

                        for region in area.regions:
                            if region.type == 'WINDOW':
                                if (region.x <= event.mouse_x <= region.x + region.width and
                                    region.y <= event.mouse_y <= region.y + region.height):
                                    # 1. Ferme le panneau Select by Texel Density
                                    settings.show_select_by_td = False

                                    # 2. Désélectionne immédiatement dans la zone cliquée
                                    with context.temp_override(area=area, region=region):
                                        if area.type == 'IMAGE_EDITOR':
                                            if context.mode == 'EDIT_MESH':
                                                bpy.ops.uv.select_all(action='DESELECT')
                                        elif area.type == 'VIEW_3D':
                                            if context.mode == 'EDIT_MESH':
                                                bpy.ops.mesh.select_all(action='DESELECT')
                                            elif context.mode == 'OBJECT':
                                                bpy.ops.object.select_all(action='DESELECT')

                                    # 3. Rafraîchit le panneau UI
                                    for r in area.regions:
                                        if r.type == 'UI':
                                            r.tag_redraw()

                                    # 4. Laisse passer le clic pour sélectionner l'élément sous la souris s'il y en a un
                                    return {'PASS_THROUGH'}

        return {'PASS_THROUGH'}

    def invoke(self, context, event):
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}


_UPDATING_TD_PERCENTILE = False

def _update_td_percentile_selection(self, context):
    if not self.show_select_by_td: return
    global _UPDATING_TD_PERCENTILE
    if _UPDATING_TD_PERCENTILE or context is None or context.mode != 'EDIT_MESH':
        return
    _UPDATING_TD_PERCENTILE = True
    try:
        if hasattr(bpy.ops.uv, "pulsar_select_by_td_percentile"):
            bpy.ops.uv.pulsar_select_by_td_percentile('EXEC_DEFAULT')
    finally:
        _UPDATING_TD_PERCENTILE = False

    if self.show_select_by_td:
        bpy.ops.uv.pulsar_watch_td_select_deselect('INVOKE_DEFAULT')

def _on_toggle_illegal_sharp(self, context):
    if self.show_illegal_sharp_actions:
        def _run_scan():
            for window in bpy.context.window_manager.windows:
                areas = window.screen.areas
                target_area = next((a for a in areas if a.type == 'VIEW_3D'), None) or next((a for a in areas if a.type == 'IMAGE_EDITOR'), None)
                if target_area is not None:
                    region = next((r for r in target_area.regions if r.type == 'WINDOW'), None)
                    with bpy.context.temp_override(window=window, area=target_area, region=region):
                        if bpy.ops.uv.pulsar_illegal_sharp_edge_finder.poll():
                            bpy.ops.uv.pulsar_illegal_sharp_edge_finder('INVOKE_DEFAULT')
                    return None
            return None

        bpy.app.timers.register(_run_scan, first_interval=0.01)

def _on_cluster_name_updated(self, context):
    if not self.obj_name or self.cluster_id <= 0:
        return
    ob = bpy.data.objects.get(self.obj_name)
    if ob and hasattr(ob, "pulsar_uv_obj"):
        for c in ob.pulsar_uv_obj.uv_clusters:
            if c.cluster_id == self.cluster_id:
                if c.name != self.name:
                    c.name = self.name
                break
    

class PulsarUVClusterItem(bpy.types.PropertyGroup):
    name: bpy.props.StringProperty(
        name="Cluster Name",
        default="Cluster",
        update=_on_cluster_name_updated,
    )
    cluster_id: bpy.props.IntProperty(name="Cluster ID", default=0)
    island_count: bpy.props.IntProperty(name="Islands", default=0)
    obj_name: bpy.props.StringProperty(name="Object Name", default="")

class PulsarUVObjectProperties(bpy.types.PropertyGroup):
    uv_clusters: bpy.props.CollectionProperty(type=PulsarUVClusterItem)
    uv_clusters_index: bpy.props.IntProperty(name="Active Cluster Index", default=0)


def on_pack_by_udims_update(self, context):
    if not self.pack_by_udims:
        # Remet la grille à 1x1 dans l'UV Editor dès qu'on décoche
        if context.space_data and context.space_data.type == 'IMAGE_EDITOR':
            context.space_data.uv_editor.tile_grid_shape = (1, 1)
        elif context.screen:
            for area in context.screen.areas:
                if area.type == 'IMAGE_EDITOR':
                    for space in area.spaces:
                        if space.type == 'IMAGE_EDITOR':
                            space.uv_editor.tile_grid_shape = (1, 1)


def _on_checker_custom_image_changed(self, context):
    if self.checker_custom_image and hasattr(bpy.ops.uv, "pulsar_create_checker_material"):
        bpy.ops.uv.pulsar_create_checker_material('EXEC_DEFAULT', checker_style="CUSTOM")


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
        default=16.0,
        min=0.0,
        step=100,
        precision=1,
    )
    pack_border_padding: FloatProperty(
        name="Border (px)",
        description="Space in pixels between UV islands and UV border",
        default=8.0,
        min=0.0,
        step=100,
        precision=1,
    )
    pack_allow_diagonal: bpy.props.BoolProperty(
        name="Diagonal Rotations (Slower)",
        description="Test 30°, 45°, and 60° angles in addition to 90° steps. May improve packing on curved/irregular islands, but takes longer",
        default=False,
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

    angle_helper_measured_angle: FloatProperty(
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

    show_select_by_td: bpy.props.BoolProperty(
        name="Select by Texel Density",
        description="Show or hide Select by Texel Density options",
        default=False,
        update=_update_td_percentile_selection
    )

    uv_clusters: bpy.props.CollectionProperty(type=PulsarUVClusterItem)
    uv_clusters_index: bpy.props.IntProperty(name="Active Cluster Index", default=0)
    pack_lock_uv_clusters: bpy.props.BoolProperty(
        name="Lock UV Clusters",
        description="Keep UV islands belonging to the same UV Cluster locked together during packing",
        default=True,
    )

    show_angle_helper: BoolProperty(
        name="Angle Helper",
        description="Toggle Angle Helper settings",
        default=False,
    )
    show_unwrap_operators: BoolProperty(
        name="Unwrap Operators",
        description="Toggle Unwrap Operators settings",
        default=False,
    )
    show_udim_section: BoolProperty(
        name="UDIMs",
        description="Show or hide UDIM tools",
        default=False,
    )
    show_pack_options: BoolProperty(
        name="Options",
        description="Show or hide packing options",
        default=False,
    )
    show_pack_margins: BoolProperty(
        name="Margins",
        description="Show or hide packing margins",
        default=False,
    )
    show_pack_locks: BoolProperty(
        name="Locks",
        description="Show or hide packing locks",
        default=False,
    )
    show_align_section: BoolProperty(
        name="Align",
        description="Show or hide Align operators",
        default=False,
    )
    show_transform_move: bpy.props.BoolProperty(
        name="Move",
        description="Toggle Move settings",
        default=False,
    )

    show_transform_rotate: bpy.props.BoolProperty(
        name="Rotate",
        description="Toggle Rotate settings",
        default=False,
    )

    show_transform_scale: bpy.props.BoolProperty(
        name="Scale",
        description="Toggle Scale settings",
        default=False,
    )

    show_dummy_button1: bpy.props.BoolProperty(
        name="Dummy Button 1",
        description="Toggle Dummy Button 1",
        default=False,
    )

    show_illegal_sharp_actions: bpy.props.BoolProperty(
        name="Show Illegal Sharp Actions",
        description="Display Clear Sharp and Legalize Sharp actions when illegal sharp edges are detected",
        default=False,
    )

    show_td_texture_settings: bpy.props.BoolProperty(
    name="Texture Settings",
    description="Show or hide Texture Settings",
    default=False,
    )

    show_td_groups: bpy.props.BoolProperty(
    name="TD Groups",
    description="Show or hide Texel Density Groups",
    default=False,
    )

    pack_by_udims: bpy.props.BoolProperty(
    name="Pack by UDIMs",
    description="Pack each UDIM group into its assigned tile separately",
    default=True,
    update=on_pack_by_udims_update,
    )
    checker_use_custom: BoolProperty(
        name="Custom Checker",
        description="Toggle custom checker texture selector",
        default=False,
    )
    checker_custom_image: PointerProperty(
        name="Custom Image",
        description="Custom image texture to use as UV checker map",
        type=bpy.types.Image,
        update=_on_checker_custom_image_changed,
    )

class PulsarSmartUVSettings(bpy.types.PropertyGroup):
    unfold: bpy.props.BoolProperty(
        name="Unfold",
        description="Unwrap islands after projection and micro-island merging for distortion-free UVs",
        default=False,
    )
    angle_limit: bpy.props.FloatProperty(
        name="Angle",
        description="Angle threshold for Smart UV projection",
        default=math.radians(66.0),
        min=math.radians(1.0),
        max=math.radians(89.0),
        subtype='ANGLE',
    )
    merge_micro: bpy.props.BoolProperty(
        name="Merge Micro-Islands",
        description="Weld tiny islands to their largest adjacent neighbor",
        default=True,
    )
    micro_threshold: bpy.props.FloatProperty(
        name="Threshold",
        description="Relative surface area threshold below which islands are welded",
        default=0.5,
        min=0.01,
        max=10.0,
        subtype='PERCENTAGE',
    )
    clear_seams: bpy.props.BoolProperty(
        name="Clear Seams",
        description="Clear existing seams on selected faces before projecting",
        default=True,
    )
    mark_seams: bpy.props.BoolProperty(
        name="Seams",
        description="Automatically mark seams from final UV islands",
        default=True,
    )
    auto_align: bpy.props.BoolProperty(
        name="Align",
        description="Align islands along horizontal/vertical axes",
        default=True,
    )
    pixel_margin: bpy.props.IntProperty(
        name="Margin (px)",
        description="Spacing between UV islands in pixels",
        default=8,
        min=0,
        max=256,
    )
    #Option pour Straighten Islands / Straighten UVs / Gridify Islands
    fit_to_01: bpy.props.BoolProperty(
        name="Fit to 0-1",
        description="Place straightened islands inside the 0-1 UV space (scales down only if larger)",
        default=False,
    )
    texture_size: bpy.props.EnumProperty(
        name="Texture Size",
        description="Target texture resolution used to calculate exact pixel margin",
        items=[
            ('256', "256", "256 x 256 px"),
            ('512', "512", "512 x 512 px"),
            ('1024', "1024", "1024 x 1024 px"),
            ('2048', "2048", "2048 x 2048 px"),
            ('4096', "4096", "4096 x 4096 px"),
            ('8192', "8192", "8192 x 8192 px"),
        ],
        default='2048',
    )

def on_udim_group_name_update(self, context):
    new_name = self.name.strip()
    old_name = self.prev_name

    if not new_name:
        self.name = old_name or "UDIM_Group"
        return

    if new_name == old_name:
        return

    scene = context.scene
    existing_names = {g.name for g in scene.pulsar_udim_groups if g != self}
    if new_name in existing_names:
        idx = 1
        while f"{new_name}_{idx:02d}" in existing_names:
            idx += 1
        self.name = f"{new_name}_{idx:02d}"
        return

    if old_name:
        for obj in scene.objects:
            if obj.type == 'MESH' and obj.pulsar_udim_group == old_name:
                obj.pulsar_udim_group = new_name

    self.prev_name = new_name


class PULSAR_PG_UDIMGroup(bpy.types.PropertyGroup):
    name: StringProperty(
        name="Group Name",
        default="UDIM_Group",
        update=on_udim_group_name_update,
    )
    prev_name: StringProperty(default="")
    object_count: IntProperty(name="Objects", default=0)
    island_count: IntProperty(name="Islands", default=0)
    target_tile: IntProperty(name="Tile", default=1, min=1, max=999)
    is_locked: BoolProperty(
        name="Lock",
        default=False,
        description="Prevent UDIM Allocate from changing this group's tile"
    )

class PULSAR_PG_UDIMSettings(bpy.types.PropertyGroup):
    filter_text: StringProperty(
        name="Prefix",
        default="",
        description="Filter objects by name (leave empty for all mesh objects)"
    )
    udim_detect_ignore_hidden: BoolProperty(
    name="Ignore Hidden",
    description="Ignore hidden objects in active collection and sub-collections",
    default=True
    )
    udim_detect_mode: EnumProperty(
    name="Mode",
    description="Auto-Search behaviour",
    items=[
        ('REPLACE', "Replace", "Clear existing UDIM groups before importing new groups", 'FILE_REFRESH', 0),
        ('ADD', "Add to Groups", "Add UDIM groups to existing groups", 'ADD', 1),
    ],
    default='REPLACE'
    )
    show_detect_options: BoolProperty(
        name="Detection Options",
        description="Afficher ou masquer les options de détection UDIM",
        default=False
    )


def on_udim_group_index_update(self, context):
    scene = context.scene
    if not scene.pulsar_udim_groups or not (0 <= scene.pulsar_udim_index < len(scene.pulsar_udim_groups)):
        return

    active_grp = scene.pulsar_udim_groups[scene.pulsar_udim_index]
    grp_objects = [o for o in scene.objects if o.type == 'MESH' and o.pulsar_udim_group == active_grp.name]
    if not grp_objects:
        return

    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    for o in list(context.selected_objects):
        o.select_set(False)

    for obj in grp_objects:
        obj.select_set(True)
    context.view_layer.objects.active = grp_objects[0]

    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.select_all(action='SELECT')


def register_udim_props():
    bpy.utils.register_class(PULSAR_PG_UDIMGroup)
    bpy.utils.register_class(PULSAR_PG_UDIMSettings)
    bpy.types.Scene.pulsar_udim_groups = CollectionProperty(type=PULSAR_PG_UDIMGroup)
    bpy.types.Scene.pulsar_udim_index = IntProperty(
        name="Active UDIM Group",
        default=0,
        update=on_udim_group_index_update,
    )
    bpy.types.Scene.pulsar_udim_settings = bpy.props.PointerProperty(type=PULSAR_PG_UDIMSettings)
    bpy.types.Object.pulsar_udim_group = StringProperty(name="UDIM Group", default="")


def unregister_udim_props():
    del bpy.types.Object.pulsar_udim_group
    del bpy.types.Scene.pulsar_udim_settings
    del bpy.types.Scene.pulsar_udim_index
    del bpy.types.Scene.pulsar_udim_groups
    bpy.utils.unregister_class(PULSAR_PG_UDIMSettings)
    bpy.utils.unregister_class(PULSAR_PG_UDIMGroup)


def apply_user_preferences_defaults(scene):
    """Applique les valeurs par défaut définies dans PulsarUVPreferences à la scène."""
    if not scene or not hasattr(scene, "pulsar_uv"):
        return
    from .functions import get_addon_preferences
    prefs = get_addon_preferences()
    if not prefs:
        return

    props = scene.pulsar_uv
    if hasattr(prefs, "default_td_texture_size"):
        props.td_texture_size = prefs.default_td_texture_size
        props.pack_tex_size = prefs.default_td_texture_size
    if hasattr(prefs, "default_texel_density"):
        props.td_value = prefs.default_texel_density
        props.td_reference_value = prefs.default_texel_density


@persistent
def _on_load_post_apply_defaults(_dummy):
    if bpy.context.scene:
        apply_user_preferences_defaults(bpy.context.scene)