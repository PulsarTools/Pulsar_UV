from bpy.types import Operator
import bmesh
from ..utils.uv_utils import clear_all_seams


class ClearAllSeams(Operator):
    bl_idname = "uv.pulsar_clear_all_seams"
    bl_label = "Clear All Seams"
    bl_description = "Clear all seams on selected objects (Object or Edit mode)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return True
        if context.mode == 'OBJECT':
            return any(ob.type == 'MESH' for ob in context.selected_objects)
        return False

    def execute(self, context):
        is_edit = (context.mode == 'EDIT_MESH')

        if is_edit:
            target_meshes = {ob.data for ob in context.objects_in_mode_unique_data if ob.type == 'MESH'}
        else:
            target_meshes = {ob.data for ob in context.selected_objects if ob.type == 'MESH'}

        if not target_meshes:
            return {'CANCELLED'}

        for me in target_meshes:
            if is_edit:
                bm = bmesh.from_edit_mesh(me)
                clear_all_seams(bm)
                bmesh.update_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)
                clear_all_seams(bm)
                bm.to_mesh(me)
                bm.free()
                me.update()

        self.report({'INFO'}, f"Cleared seams on {len(target_meshes)} mesh(es).")
        return {'FINISHED'}
