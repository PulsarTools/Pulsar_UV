import bpy
import bmesh
from bpy.types import Operator, UIList
from bpy.app.handlers import persistent

CLUSTER_LAYER_NAME = "pulsar_uv_cluster"

def _get_target_mesh_objects(context):
    """Retourne tous les objets Mesh sélectionnés ou en mode Édition."""
    if getattr(context, "mode", "") == 'EDIT_MESH':
        obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH' and hasattr(ob, "pulsar_uv_obj")]
    else:
        obs = [ob for ob in getattr(context, "selected_objects", []) if ob and ob.type == 'MESH' and hasattr(ob, "pulsar_uv_obj")]
    if not obs:
        act = getattr(context, "active_object", None)
        if act and act.type == 'MESH' and hasattr(act, "pulsar_uv_obj"):
            obs = [act]
    return obs

def _get_or_create_cluster_layer(bm, create=False):
    layer = bm.faces.layers.int.get(CLUSTER_LAYER_NAME)
    if layer is None and create:
        layer = bm.faces.layers.int.new(CLUSTER_LAYER_NAME)
    return layer

def _collect_uv_islands(bm, uv, only_selected_uv=False, use_sync=False, uv_mode='FACE'):
    visited = set()
    islands = []

    for seed in bm.faces:
        if seed.hide or seed in visited:
            continue
        if not use_sync and not seed.select:
            continue

        island = {seed}
        stack = [seed]
        while stack:
            cf = stack.pop()
            for l in cf.loops:
                uv1 = l[uv].uv.to_tuple(5)
                uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                edge_uv = frozenset((uv1, uv2))
                for rl in l.edge.link_loops:
                    of = rl.face
                    if of in island or of.hide:
                        continue
                    if not use_sync and not of.select:
                        continue
                    r_uv1 = rl[uv].uv.to_tuple(5)
                    r_uv2 = rl.link_loop_next[uv].uv.to_tuple(5)
                    if frozenset((r_uv1, r_uv2)) == edge_uv:
                        island.add(of)
                        stack.append(of)
        visited.update(island)

        if only_selected_uv:
            if use_sync:
                is_sel = any(f.select for f in island)
            elif uv_mode == 'VERTEX':
                is_sel = any(l.uv_select_vert for f in island for l in f.loops)
            elif uv_mode == 'EDGE':
                is_sel = any(l.uv_select_edge for f in island for l in f.loops)
            else:
                is_sel = any(f.uv_select for f in island)
            if not is_sel:
                continue

        islands.append(island)
    return islands

def refresh_object_cluster_counts(context, ob):
    if not ob or ob.type != 'MESH' or not hasattr(ob, "pulsar_uv_obj"):
        return
    obj_props = ob.pulsar_uv_obj
    if not obj_props.uv_clusters:
        return

    counts = {c.cluster_id: 0 for c in obj_props.uv_clusters}
    me = ob.data
    is_edit = (getattr(context, "mode", "") == 'EDIT_MESH' and me.is_editmode)
    bm = bmesh.from_edit_mesh(me) if is_edit else bmesh.new()
    if not is_edit:
        bm.from_mesh(me)
    try:
        uv = bm.loops.layers.uv.active
        layer = _get_or_create_cluster_layer(bm, create=False)
        if uv is not None and layer is not None:
            for island in _collect_uv_islands(bm, uv, only_selected_uv=False, use_sync=True):
                cids = {f[layer] for f in island if f[layer] in counts}
                for cid in cids:
                    counts[cid] += 1
    finally:
        if not is_edit:
            bm.free()

    for c in obj_props.uv_clusters:
        c.island_count = counts.get(c.cluster_id, 0)
        c.obj_name = ob.name

def sync_aggregated_cluster_list(context):
    """Reconstruit la liste affichée dans l'UI à partir de tous les objets sélectionnés/édités."""
    scene = getattr(context, "scene", None)
    props = getattr(scene, "pulsar_uv", None)
    if not props:
        return

    obs = _get_target_mesh_objects(context)
    # Mémoriser la sélection courante (obj_name, cluster_id)
    prev_key = None
    if 0 <= props.uv_clusters_index < len(props.uv_clusters):
        cur = props.uv_clusters[props.uv_clusters_index]
        prev_key = (cur.obj_name, cur.cluster_id)

    props.uv_clusters.clear()
    new_idx = 0
    for ob in obs:
        refresh_object_cluster_counts(context, ob)
        for c in ob.pulsar_uv_obj.uv_clusters:
            item = props.uv_clusters.add()
            item.name = c.name
            item.cluster_id = c.cluster_id
            item.island_count = c.island_count
            item.obj_name = ob.name
            if prev_key == (ob.name, c.cluster_id):
                new_idx = len(props.uv_clusters) - 1

    props.uv_clusters_index = min(new_idx, max(0, len(props.uv_clusters) - 1))

def refresh_cluster_counts(context):
    sync_aggregated_cluster_list(context)

def _on_cluster_name_updated(self, context):
    """Propage le renommage dans la liste UI vers l'objet propriétaire."""
    if not self.obj_name or self.cluster_id <= 0:
        return
    ob = bpy.data.objects.get(self.obj_name)
    if ob and hasattr(ob, "pulsar_uv_obj"):
        for c in ob.pulsar_uv_obj.uv_clusters:
            if c.cluster_id == self.cluster_id:
                c.name = self.name
                break

class PULSARUV_UL_uv_clusters(UIList):
    bl_idname = "PULSARUV_UL_uv_clusters"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "name", text="", emboss=False, icon='OUTLINER_OB_GROUP_INSTANCE')
        if item.obj_name:
            obj_lbl = row.row(align=True)
            obj_lbl.scale_x = 0.85
            obj_lbl.label(text=f"[{item.obj_name}]")
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.label(text=f"{item.island_count} island{'s' if item.island_count != 1 else ''}")

class PULSARUV_OT_uv_cluster_add(Operator):
    bl_idname = "uv.pulsar_uv_cluster_add"
    bl_label = "Add UV Cluster"
    bl_description = "Create a new UV Cluster group on the active object"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        ob = getattr(context, "active_object", None)
        return bool(ob and ob.type == 'MESH' and hasattr(ob, "pulsar_uv_obj"))

    def execute(self, context):
        ob = context.active_object
        obj_props = ob.pulsar_uv_obj
        used_ids = {c.cluster_id for c in obj_props.uv_clusters}
        next_id = 1
        while next_id in used_ids:
            next_id += 1

        item = obj_props.uv_clusters.add()
        item.cluster_id = next_id
        item.name = f"Cluster {next_id}"
        item.obj_name = ob.name
        obj_props.uv_clusters_index = len(obj_props.uv_clusters) - 1

        sync_aggregated_cluster_list(context)
        # Sélectionner le nouveau cluster dans la liste agrégée
        props = context.scene.pulsar_uv
        for i, it in enumerate(props.uv_clusters):
            if it.obj_name == ob.name and it.cluster_id == next_id:
                props.uv_clusters_index = i
                break
        return {'FINISHED'}

class PULSARUV_OT_uv_cluster_remove(Operator):
    bl_idname = "uv.pulsar_uv_cluster_remove"
    bl_label = "Remove UV Cluster"
    bl_description = "Delete the selected UV Cluster group from its owner object"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "pulsar_uv", None)
        return bool(props and 0 <= props.uv_clusters_index < len(props.uv_clusters))

    def execute(self, context):
        props = context.scene.pulsar_uv
        entry = props.uv_clusters[props.uv_clusters_index]
        ob = bpy.data.objects.get(entry.obj_name) or context.active_object
        if ob and ob.type == 'MESH' and hasattr(ob, "pulsar_uv_obj"):
            target_id = entry.cluster_id
            me = ob.data
            is_edit = (context.mode == 'EDIT_MESH' and me.is_editmode)
            bm = bmesh.from_edit_mesh(me) if is_edit else bmesh.new()
            if not is_edit:
                bm.from_mesh(me)
            try:
                layer = _get_or_create_cluster_layer(bm, create=False)
                if layer is not None:
                    for f in bm.faces:
                        if f[layer] == target_id:
                            f[layer] = 0
                    if is_edit:
                        bmesh.update_edit_mesh(me)
                    else:
                        bm.to_mesh(me)
            finally:
                if not is_edit:
                    bm.free()

            obj_props = ob.pulsar_uv_obj
            for i, c in enumerate(obj_props.uv_clusters):
                if c.cluster_id == target_id:
                    obj_props.uv_clusters.remove(i)
                    obj_props.uv_clusters_index = min(max(0, i - 1), len(obj_props.uv_clusters) - 1)
                    break

        sync_aggregated_cluster_list(context)
        return {'FINISHED'}

class PULSARUV_OT_uv_cluster_assign(Operator):
    bl_idname = "uv.pulsar_uv_cluster_assign"
    bl_label = "Assign"
    bl_description = "Assign selected UV islands to the active UV Cluster (on its owner object)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "pulsar_uv", None)
        return context.mode == 'EDIT_MESH' and bool(props and 0 <= props.uv_clusters_index < len(props.uv_clusters))

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        entry = props.uv_clusters[props.uv_clusters_index]
        ob = bpy.data.objects.get(entry.obj_name)
        if not ob or ob.type != 'MESH' or not ob.data.is_editmode:
            self.report({'WARNING'}, f"Object '{entry.obj_name}' must be in Edit Mode")
            return {'CANCELLED'}

        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode

        bm = bmesh.from_edit_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        if uv is None:
            return {'CANCELLED'}

        layer = _get_or_create_cluster_layer(bm, create=True)
        assigned_islands = 0
        for island in _collect_uv_islands(bm, uv, only_selected_uv=True, use_sync=use_sync, uv_mode=uv_mode):
            for f in island:
                f[layer] = entry.cluster_id
            assigned_islands += 1
        bmesh.update_edit_mesh(ob.data)

        if assigned_islands == 0:
            self.report({'WARNING'}, f"Select at least one UV island on '{ob.name}' to assign")
            return {'CANCELLED'}

        sync_aggregated_cluster_list(context)
        self.report({'INFO'}, f"Assigned {assigned_islands} island(s) to '{entry.name}' [{ob.name}]")
        return {'FINISHED'}


class PULSARUV_OT_uv_cluster_select(Operator):
    bl_idname = "uv.pulsar_uv_cluster_select"
    bl_label = "Select"
    bl_description = "Select all UV islands belonging to the active UV Cluster"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "pulsar_uv", None)
        return context.mode == 'EDIT_MESH' and bool(props and 0 <= props.uv_clusters_index < len(props.uv_clusters))

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        entry = props.uv_clusters[props.uv_clusters_index]
        target_ob = bpy.data.objects.get(entry.obj_name)
        use_sync = scene.tool_settings.use_uv_select_sync
        selected_islands = 0

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            uv = bm.loops.layers.uv.active
            layer = _get_or_create_cluster_layer(bm, create=False)
            if uv is None:
                continue

            target_faces = set()
            if ob == target_ob and layer is not None:
                for island in _collect_uv_islands(bm, uv, only_selected_uv=False, use_sync=use_sync):
                    if any(f[layer] == entry.cluster_id for f in island):
                        target_faces.update(island)
                        selected_islands += 1

            if use_sync:
                for f in bm.faces:
                    f.select = (f in target_faces)
                bm.select_flush_mode()
            else:
                for f in bm.faces:
                    is_t = (f in target_faces)
                    f.uv_select = is_t
                    for l in f.loops:
                        l.uv_select_vert = is_t
                        l.uv_select_edge = is_t
            bmesh.update_edit_mesh(ob.data)

        sync_aggregated_cluster_list(context)
        self.report({'INFO'}, f"Selected {selected_islands} island(s) in '{entry.name}' [{entry.obj_name}]")
        return {'FINISHED'}


class PULSARUV_OT_uv_cluster_clear(Operator):
    bl_idname = "uv.pulsar_uv_cluster_clear"
    bl_label = "Clear"
    bl_description = "Remove selected UV islands (or all islands in the active cluster) from its owner object"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = getattr(context.scene, "pulsar_uv", None)
        return context.mode == 'EDIT_MESH' and bool(props and 0 <= props.uv_clusters_index < len(props.uv_clusters))

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        entry = props.uv_clusters[props.uv_clusters_index]
        ob = bpy.data.objects.get(entry.obj_name)
        if not ob or ob.type != 'MESH' or not ob.data.is_editmode:
            return {'CANCELLED'}

        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode

        bm = bmesh.from_edit_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        layer = _get_or_create_cluster_layer(bm, create=False)
        if uv is None or layer is None:
            return {'CANCELLED'}

        sel_islands = _collect_uv_islands(bm, uv, only_selected_uv=True, use_sync=use_sync, uv_mode=uv_mode)
        target_islands = [isl for isl in sel_islands if any(f[layer] == entry.cluster_id for f in isl)]

        if not target_islands:
            all_islands = _collect_uv_islands(bm, uv, only_selected_uv=False, use_sync=use_sync)
            target_islands = [isl for isl in all_islands if any(f[layer] == entry.cluster_id for f in isl)]

        cleared = 0
        for isl in target_islands:
            for f in isl:
                f[layer] = 0
            cleared += 1
        bmesh.update_edit_mesh(ob.data)

        sync_aggregated_cluster_list(context)
        self.report({'INFO'}, f"Cleared {cleared} island(s) from '{entry.name}' [{ob.name}]")
        return {'FINISHED'}


_msgbus_owner = object()


def _on_selection_or_mode_changed():
    ctx = getattr(bpy, "context", None)
    if ctx and getattr(ctx, "scene", None):
        sync_aggregated_cluster_list(ctx)


@persistent
def _on_blend_load_refresh_clusters(dummy):
    sync_aggregated_cluster_list(bpy.context)
    _subscribe_cluster_msgbus()


def _subscribe_cluster_msgbus():
    bpy.msgbus.clear_by_owner(_msgbus_owner)
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.LayerObjects, "active"),
        owner=_msgbus_owner,
        args=(),
        notify=_on_selection_or_mode_changed,
    )
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.Object, "mode"),
        owner=_msgbus_owner,
        args=(),
        notify=_on_selection_or_mode_changed,
    )


def register_cluster_handlers():
    if _on_blend_load_refresh_clusters not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_blend_load_refresh_clusters)
    _subscribe_cluster_msgbus()


def unregister_cluster_handlers():
    bpy.msgbus.clear_by_owner(_msgbus_owner)
    if _on_blend_load_refresh_clusters in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_blend_load_refresh_clusters)
