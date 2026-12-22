from math import floor
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import EnumProperty, BoolProperty

from ..utils.uv_utils import (
    get_objects_seams,
    get_islands,
    get_bbox,
    refresh_all_active_uv_overlays,
)

class RestackIslands(Operator):
    bl_idname = "uv.pulsar_restack_islands"
    bl_label = "Re-stack"
    bl_description = "Bring UV islands from outside tiles back into the 0-1 space to re-stack them"
    bl_options = {'REGISTER', 'UNDO'}

    axis: EnumProperty(
        name="Axis",
        description="UV axis to bring back into 0-1 space",
        items=(
            ('BOTH', "Both (U & V)", "Bring islands back along both U and V axes"),
            ('U', "U Only", "Bring islands back along U axis only"),
            ('V', "V Only", "Bring islands back along V axis only"),
        ),
        default='BOTH',
    )

    selected_only: BoolProperty(
        name="Selected Only",
        description="Only re-stack currently selected UV islands",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_island_center(self, uv, island):
        sum_u = 0.0
        sum_v = 0.0
        count = 0
        for f in island:
            for l in f.loops:
                sum_u += l[uv].uv.x
                sum_v += l[uv].uv.y
                count += 1
        if count == 0:
            return None
        return sum_u / count, sum_v / count

    def is_island_selected(self, context, island):
        if context.scene.tool_settings.use_uv_select_sync:
            return any(f.select for f in island)
        return any(l.uv_select_edge or l.uv_select_vert for f in island for l in f.loops)

    def execute(self, context):
        objects_seams = get_objects_seams(context)
        restacked_count = 0

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            seams = objects_seams.get(ob, set())
            islands = list(get_islands(bm, seams, has_selected_faces=False, islands_with_hidden_faces=True))

            for island in islands:
                if self.selected_only and not self.is_island_selected(context, island):
                    continue

                center = self.get_island_center(uv, island)
                if center is None:
                    continue

                center_u, center_v = center

                # Calcul du décalage entier (ex: 1.4 -> 1.0, -0.6 -> -1.0, 0.5 -> 0.0)
                shift_u = float(floor(center_u)) if self.axis in {'BOTH', 'U'} else 0.0
                shift_v = float(floor(center_v)) if self.axis in {'BOTH', 'V'} else 0.0

                if shift_u == 0.0 and shift_v == 0.0:
                    continue

                for f in island:
                    for l in f.loops:
                        l[uv].uv.x -= shift_u
                        l[uv].uv.y -= shift_v

                restacked_count += 1

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        if restacked_count == 0:
            self.report({'INFO'}, "All islands already inside the 0-1 space. Cancelling operation.")
        else:
            refresh_all_active_uv_overlays(context)
            self.report({'INFO'}, f"Done.")

        return {'FINISHED'}
