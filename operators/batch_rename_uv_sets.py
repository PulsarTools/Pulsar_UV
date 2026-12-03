import bpy
from bpy.types import Operator
from bpy.props import StringProperty, BoolProperty
import bmesh

# Presse-papiers UV en mémoire : {(nom_objet, index_face, index_boucle): (u, v)}
_UV_SET_CLIPBOARD = {}


class BatchRenameUvMap(Operator):
    bl_idname = "uv.pulsar_batch_rename_uv_sets"
    bl_label = "Batch rename"
    bl_description = "batch rename active UV set for all selected objects."
    bl_options = {'REGISTER', 'UNDO'}

    new_name: StringProperty(
        name="New Name",
        description="Name to apply to the UV map across all selected objects",
        default="UVMap",
    )

    match_active_index: BoolProperty(
        name="Use Active UV Index",
        description="Rename the UV map at the same index as the active object's active UV map",
        default=True,
    )

    def invoke(self, context, event):
        
        ob = context.active_object
        active_idx = ob.data.uv_layers.active_index if (ob and ob.type == 'MESH' and ob.data.uv_layers) else 0

        names_at_index = set()
        for sel_ob in context.selected_objects:
            if sel_ob.type == 'MESH' and active_idx < len(sel_ob.data.uv_layers):
                names_at_index.add(sel_ob.data.uv_layers[active_idx].name)

        if len(names_at_index) == 1:
            self.new_name = next(iter(names_at_index))
        else:
            self.new_name = ""

        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "new_name")
    
    @classmethod
    def poll(cls, context):
        selected_meshes = [ob for ob in context.selected_objects if ob.type == 'MESH']
        return len(selected_meshes) > 1

    def execute(self, context):
        if not self.new_name.strip():
            self.report({'WARNING'}, "UV map name cannot be empty")
            return {'CANCELLED'}

        active_idx = 0
        active_ob = context.active_object
        if active_ob and active_ob.type == 'MESH' and active_ob.data.uv_layers:
            active_idx = active_ob.data.uv_layers.active_index

        renamed_count = 0
        for ob in context.selected_objects:
            if ob.type != 'MESH' or not ob.data.uv_layers:
                continue

            uv_layers = ob.data.uv_layers
            if self.match_active_index:
                if 0 <= active_idx < len(uv_layers):
                    uv_layers[active_idx].name = self.new_name
                    renamed_count += 1
            else:
                if uv_layers.active:
                    uv_layers.active.name = self.new_name
                    renamed_count += 1

        self.report({'INFO'}, f"Renamed UV map on {renamed_count} object(s)")
        return {'FINISHED'}


class BatchAddUvMap(Operator):
    bl_idname = "uv.pulsar_batch_add_uv_map"
    bl_label = "Add UV Set"
    bl_description = "Add a new UV set to all selected mesh objects"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(ob.type == 'MESH' for ob in context.selected_objects)

    def execute(self, context):
        initial_mode = context.object.mode if context.object else 'OBJECT'
        if initial_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        try:
            added_count = 0
            target_name = None
            active_ob = context.active_object

            if active_ob and active_ob.type == 'MESH' and active_ob in context.selected_objects:
                if len(active_ob.data.uv_layers) < 8:
                    new_layer = active_ob.data.uv_layers.new()
                    if new_layer is not None:
                        active_ob.data.uv_layers.active = new_layer
                        target_name = new_layer.name
                        added_count += 1

            for ob in context.selected_objects:
                if ob.type != 'MESH' or ob == active_ob:
                    continue
                if len(ob.data.uv_layers) < 8:
                    new_layer = ob.data.uv_layers.new(name=target_name) if target_name else ob.data.uv_layers.new()
                    if new_layer is not None:
                        ob.data.uv_layers.active = new_layer
                        added_count += 1

            # Synchroniser l'index de la liste UV Sets avec le nouvel UV Set actif
            if active_ob and active_ob.type == 'MESH' and active_ob.data.uv_layers:
                if hasattr(context.scene, "atom_uv"):
                    context.scene.pulsar_uv.batch_uv_active_index = active_ob.data.uv_layers.active_index
        finally:
            if initial_mode != 'OBJECT' and context.object:
                bpy.ops.object.mode_set(mode=initial_mode)

        if added_count == 0:
            self.report({'WARNING'}, "Maximum UV sets limit (8) reached or no valid mesh selected")
        else:
            self.report({'INFO'}, f"Added UV set on {added_count} object(s)")

        return {'FINISHED'}


class BatchRemoveUvMap(Operator):
    bl_idname = "uv.pulsar_batch_remove_uv_map"
    bl_label = "Remove UV Set"
    bl_description = "Remove the active UV set (by index) from all selected mesh objects"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return any(ob.type == 'MESH' and len(ob.data.uv_layers) > 0 for ob in context.selected_objects)

    def execute(self, context):
        initial_mode = context.object.mode if context.object else 'OBJECT'
        if initial_mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        try:
            active_idx = 0
            active_ob = context.active_object
            if active_ob and active_ob.type == 'MESH' and active_ob.data.uv_layers:
                active_idx = active_ob.data.uv_layers.active_index

            removed_count = 0
            for ob in context.selected_objects:
                if ob.type != 'MESH' or not ob.data.uv_layers:
                    continue
                uv_layers = ob.data.uv_layers
                if 0 <= active_idx < len(uv_layers):
                    uv_layers.remove(uv_layers[active_idx])
                    removed_count += 1

            # Synchroniser l'index de la liste UV Sets après suppression
            if active_ob and active_ob.type == 'MESH' and hasattr(context.scene, "atom_uv"):
                new_idx = active_ob.data.uv_layers.active_index if active_ob.data.uv_layers else 0
                context.scene.pulsar_uv.batch_uv_active_index = max(0, new_idx)
        finally:
            if initial_mode != 'OBJECT' and context.object:
                bpy.ops.object.mode_set(mode=initial_mode)

        self.report({'INFO'}, f"Removed UV set on {removed_count} object(s)")
        return {'FINISHED'}



class CopyUvSet(Operator):
    bl_idname = "uv.pulsar_copy_uv_set"
    bl_label = "Copy UVs"
    bl_description = "Copy selected UVs from the active UV set to paste into another UV set"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'} and any(
            ob.type == 'MESH' and ob.data.uv_layers.active is not None
            for ob in context.selected_objects
        )

    def execute(self, context):
        global _UV_SET_CLIPBOARD
        _UV_SET_CLIPBOARD.clear()

        copied_loops = 0
        is_edit = (context.mode == 'EDIT_MESH')
        obs = (
            [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
            if is_edit
            else [ob for ob in context.selected_objects if ob.type == 'MESH']
        )

        for ob in obs:
            me = ob.data
            if is_edit:
                bm = bmesh.from_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)

            uv = bm.loops.layers.uv.active
            if uv is None:
                if not is_edit:
                    bm.free()
                continue

            for f in bm.faces:
                if is_edit and not f.select:
                    continue
                for loop_idx, l in enumerate(f.loops):
                    _UV_SET_CLIPBOARD[(ob.name, f.index, loop_idx)] = tuple(l[uv].uv)
                    copied_loops += 1

            if not is_edit:
                bm.free()

        if copied_loops == 0:
            self.report({'WARNING'}, "No faces selected to copy UVs from")
            return {'CANCELLED'}

        self.report({'INFO'}, f"Copied UVs ({copied_loops} loops)")
        return {'FINISHED'}


class PasteUvSet(Operator):
    bl_idname = "uv.pulsar_paste_uv_set"
    bl_label = "Paste UVs"
    bl_description = "Paste previously copied UVs into the currently active UV set"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_UV_SET_CLIPBOARD) and context.mode in {'EDIT_MESH', 'OBJECT'}

    def execute(self, context):
        if not _UV_SET_CLIPBOARD:
            self.report({'WARNING'}, "UV clipboard is empty")
            return {'CANCELLED'}

        pasted_loops = 0
        is_edit = (context.mode == 'EDIT_MESH')
        obs = (
            [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
            if is_edit
            else [ob for ob in context.selected_objects if ob.type == 'MESH']
        )

        for ob in obs:
            me = ob.data
            if is_edit:
                bm = bmesh.from_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)

            uv = bm.loops.layers.uv.active
            if uv is None:
                if not is_edit:
                    bm.free()
                continue

            for f in bm.faces:
                for loop_idx, l in enumerate(f.loops):
                    saved_uv = _UV_SET_CLIPBOARD.get((ob.name, f.index, loop_idx))
                    if saved_uv is not None:
                        l[uv].uv = saved_uv
                        pasted_loops += 1

            if is_edit:
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
            else:
                bm.to_mesh(me)
                bm.free()
                me.update()

        if pasted_loops == 0:
            self.report({'WARNING'}, "No matching geometry found for pasted UVs")
            return {'CANCELLED'}

        self.report({'INFO'}, f"Pasted UVs ({pasted_loops} loops)")
        return {'FINISHED'}
        