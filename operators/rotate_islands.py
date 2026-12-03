from math import radians

import bpy
import bmesh
from bpy.props import BoolProperty
from bpy.types import Operator


class RotateIslands(Operator):
    bl_idname = "uv.pulsar_rotate_islands"
    bl_label = "Rotate islands"
    bl_description = "Rotate the selected islands"
    bl_options = {'REGISTER', 'UNDO'}

    cw: BoolProperty(
        default=True,
        options={'HIDDEN'},
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def _has_uv_selection(self, context):
        use_sync = context.scene.tool_settings.use_uv_select_sync
        uv_mode = context.scene.tool_settings.uv_select_mode

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            if not bm.loops.layers.uv.active:
                continue

            if use_sync:
                if any(v.select for v in bm.verts):
                    return True
            else:
                for f in bm.faces:
                    if not f.select:
                        continue
                    if uv_mode == 'VERTEX' and any(l.uv_select_vert for l in f.loops):
                        return True
                    if uv_mode == 'EDGE' and any(l.uv_select_edge for l in f.loops):
                        return True
                    if uv_mode == 'FACE' and (f.uv_select or all(l.uv_select_vert for l in f.loops)):
                        return True
                    if uv_mode == 'ISLAND' and (f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops)):
                        return True
        return False

    def execute(self, context):
        if not self._has_uv_selection(context):
            self.report({'WARNING'}, "Select island(s) first")
            return {'CANCELLED'}

        scene = context.scene
        angle = scene.pulsar_uv.island_rotation_angle
        if self.cw:
            angle = -angle

        if scene.pulsar_uv.island_rotation_mode == "LOCAL":
            space_data = context.space_data
            current_pivot_point = space_data.pivot_point
            space_data.pivot_point = 'INDIVIDUAL_ORIGINS'
            bpy.ops.transform.rotate(value=angle, use_proportional_edit=False)
            space_data.pivot_point = current_pivot_point

        if scene.pulsar_uv.island_rotation_mode == "GLOBAL":
            bpy.ops.transform.rotate(value=angle, use_proportional_edit=False)
        return {'FINISHED'}

class PULSARUV_OT_set_rotation_angle(bpy.types.Operator):
    bl_idname = "uv.pulsar_set_rotation_angle"
    bl_label = "Set Rotation Angle"
    bl_description = "Set the rotation angle preset"
    bl_options = {'INTERNAL'}

    angle: bpy.props.FloatProperty(name="Angle", default=90.0)

    def execute(self, context):
        context.scene.pulsar_uv.island_rotation_angle = radians(self.angle)
        return {'FINISHED'}