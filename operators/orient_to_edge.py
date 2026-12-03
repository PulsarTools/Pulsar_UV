import numpy as np

import bmesh
from bpy.types import Operator

from ..utils.uv_utils import (
    calc_slope,
    min_angle_to_axis,
    get_bbox,
    calc_bbox_center,
    universal_rotation_matrix,
)


class OrientToEdge(Operator):
    bl_idname = "uv.pulsar_orient_to_edge"
    bl_label = "Orient from Edge"
    bl_description = "Rotates UV island(s) by orienting selected edges to the nearest axis"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_selected_uv_islands(self, bm, uv, uv_mode):
        """Trouve uniquement les îlots UV contenant une sélection réelle dans Blender 5."""
        seed_faces = set()
        for f in bm.faces:
            if not f.select:
                continue
            if uv_mode == 'VERTEX':
                if any(l.uv_select_vert for l in f.loops):
                    seed_faces.add(f)
            elif uv_mode == 'EDGE':
                if any(l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)
            elif uv_mode == 'FACE':
                if f.uv_select:
                    seed_faces.add(f)
            else:  # ISLAND
                if f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)

        visited_all = set()
        islands = []

        for seed in seed_faces:
            if seed in visited_all:
                continue
            island = {seed}
            stack = [seed]
            while stack:
                curr_f = stack.pop()
                for l in curr_f.loops:
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                    edge_uv = frozenset((uv1, uv2))
                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                        if frozenset((r_uv1, r_uv2)) == edge_uv:
                            island.add(other_f)
                            stack.append(other_f)
            visited_all.update(island)
            islands.append(island)

        return islands

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        oriented_count = 0

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                seen = set()
                selected_uv_verts_co = []

                for f in island:
                    for l in f.loops:
                        if uv_mode == 'VERTEX':
                            if l.uv_select_vert:
                                co = l[uv].uv.to_tuple(5)
                                if co not in seen:
                                    seen.add(co)
                                    selected_uv_verts_co.append(l[uv].uv.copy())
                        else:
                            if l.uv_select_edge:
                                co1 = l[uv].uv.to_tuple(5)
                                co2 = l.link_loop_next[uv].uv.to_tuple(5)
                                if co1 not in seen:
                                    seen.add(co1)
                                    selected_uv_verts_co.append(l[uv].uv.copy())
                                if co2 not in seen:
                                    seen.add(co2)
                                    selected_uv_verts_co.append(l.link_loop_next[uv].uv.copy())

                if len(selected_uv_verts_co) < 2:
                    continue

                point_a = selected_uv_verts_co[0]
                point_b = selected_uv_verts_co[-1]

                bbox = get_bbox(uv, island)
                bbox_center = calc_bbox_center(bbox)

                slope = calc_slope(context, point_a, point_b)
                angle = min_angle_to_axis(slope)

                rotation = universal_rotation_matrix(context, angle, bbox_center)
                for f in island:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = rotation.dot(np.array([u, v, 1]))[:2]
                oriented_count += 1

            bmesh.update_edit_mesh(me)

        if oriented_count == 0:
            self.report({'WARNING'}, "Select an edge or 2 vertices first")
            return {'CANCELLED'}

        return {'FINISHED'}