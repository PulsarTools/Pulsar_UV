import numpy as np
from collections import defaultdict

import bmesh
from bpy.types import Operator

from ..utils.uv_utils import (
    get_uv_edges,
    calc_slope,
    get_bbox,
    calc_bbox_center,
    min_angle_to_axis,
    universal_rotation_matrix,
)


class OrientIslands(Operator):
    bl_idname = "uv.pulsar_orient_islands"
    bl_label = "Orient Islands"
    bl_description = "Rotate Island(s) to the nearest axis"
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

    def get_uv_edges_coordinates(self, uv, island):
        island_loops = {l for f in island for l in f.loops}
        border_loops = set()

        for f in island:
            for l in f.loops:
                uv1 = l[uv].uv.to_tuple(5)
                uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                edge_uv = frozenset((uv1, uv2))
                is_border = True
                for radial_l in l.edge.link_loops:
                    if radial_l == l or radial_l.face not in island:
                        continue
                    r_uv1 = radial_l[uv].uv.to_tuple(5)
                    r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                    if frozenset((r_uv1, r_uv2)) == edge_uv:
                        is_border = False
                        break
                if is_border:
                    border_loops.add(l)

        uv_edges_co = get_uv_edges(uv, border_loops)
        return uv_edges_co

    def collect_uv_edges_angles(self, context, uv_edges_co):
        uv_edges_angles = []
        for uv_edge_co in uv_edges_co:
            point_a, point_b = uv_edge_co
            slope = calc_slope(context, point_a, point_b)
            uv_edges_angles.append(slope)
        return uv_edges_angles

    def get_rotation_angle(self, uv_edges_angles):
        if not uv_edges_angles:
            return 0.0
        corner_counter = defaultdict(int)
        for angle in uv_edges_angles:
            corner_counter[angle] += 1

        current_angle, number_angles = corner_counter.popitem()

        for angle in corner_counter:
            if number_angles < corner_counter[angle]:
                current_angle = angle
                number_angles = corner_counter[angle]
        return current_angle

    def rotate_island(self, context, uv, island, rotation_angle):
        bbox = get_bbox(uv, island)
        pivot = calc_bbox_center(bbox)

        angle = min_angle_to_axis(rotation_angle)
        rotation = universal_rotation_matrix(context, angle, pivot)

        for f in island:
            for l in f.loops:
                u, v = l[uv].uv
                l[uv].uv = rotation.dot(np.array([u, v, 1]))[:2]

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                uv_edges_co = self.get_uv_edges_coordinates(uv, island)
                uv_edges_angles = self.collect_uv_edges_angles(context, uv_edges_co)
                rotation_angle = self.get_rotation_angle(uv_edges_angles)
                self.rotate_island(context, uv, island, rotation_angle)
            bmesh.update_edit_mesh(me)
        return {'FINISHED'}
