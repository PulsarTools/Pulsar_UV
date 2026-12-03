from math import sqrt
from collections import defaultdict

import bmesh
from bpy.types import Operator

from ..utils.uv_utils import (
    get_bbox,
    calc_bbox_center,
    collect_island_params,
)


class MatchIslands(Operator):
    bl_idname = "uv.pulsar_match_islands"
    bl_label = "Match Islands"
    bl_description = "Make near-identical islands identical"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_uv_islands(self, bm, uv, uv_mode):
        """Sépare tous les îlots UV et indique lesquels sont sélectionnés."""
        all_faces = [f for f in bm.faces if f.select]
        visited_all = set()
        selected_islands = []
        unselected_islands = []

        for seed in all_faces:
            if seed in visited_all:
                continue
            island = {seed}
            stack = [seed]
            while stack:
                curr_f = stack.pop()
                for l in curr_f.loops:
                    v1 = l.vert
                    v2 = l.link_loop_next.vert
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)

                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue
                        r_v1 = radial_l.vert
                        r_v2 = radial_l.link_loop_next.vert
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)

                        other_uv_map = {r_v1: r_uv1, r_v2: r_uv2}
                        if other_uv_map.get(v1) == uv1 and other_uv_map.get(v2) == uv2:
                            island.add(other_f)
                            stack.append(other_f)

            visited_all.update(island)

            # Vérifier si cet îlot contient la sélection active selon le mode UV
            is_selected = False
            for f in island:
                if uv_mode == 'VERTEX':
                    if any(l.uv_select_vert for l in f.loops):
                        is_selected = True
                elif uv_mode == 'EDGE':
                    if any(l.uv_select_edge for l in f.loops):
                        is_selected = True
                elif uv_mode == 'FACE':
                    if f.uv_select or all(l.uv_select_vert for l in f.loops):
                        is_selected = True
                else:
                    if f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops):
                        is_selected = True
                if is_selected:
                    break

            if is_selected:
                selected_islands.append(island)
            else:
                unselected_islands.append(island)

        return selected_islands, unselected_islands

    def build_map(self, target_bbox, target_coords):
        num_coords = len(target_coords)
        subdivisions = 2
        if num_coords > 1000:
            subdivisions = 4
        if num_coords > 4000:
            subdivisions = 8
        if num_coords > 20000:
            subdivisions = 12

        areas = defaultdict(list)
        min_pt, max_pt = target_bbox
        min_u, min_v = min_pt
        max_u, max_v = max_pt

        bbox_width = max_u - min_u
        bbox_height = max_v - min_v
        if bbox_width == 0 or bbox_height == 0:
            areas[(min_u, min_v)] = list(target_coords)
            return areas

        width = bbox_width / subdivisions
        height = bbox_height / subdivisions
        start_point_u = min_u
        start_point_v = min_v
        next_point_u = start_point_u

        for _ in range(subdivisions):
            start_point_v += height
            for _ in range(subdivisions):
                next_point_u += width
                area_center = (next_point_u - width / 2, start_point_v - height / 2)
                u1, v1 = next_point_u, start_point_v
                u2, v2 = area_center
                length = sqrt((u1 - u2) ** 2 + (v1 - v2) ** 2)
                min_length = length + (length / 100) * 5
                u1, v1 = area_center
                for point in target_coords:
                    u2, v2 = point
                    dist = sqrt((u1 - u2) ** 2 + (v1 - v2) ** 2)
                    if dist < min_length:
                        areas[area_center].append(point)
                if not areas[area_center]:
                    del areas[area_center]
            next_point_u = start_point_u
        return areas

    def find_closest_point(self, areas, current_point, target_coords):
        min_length = float('inf')
        min_length_area = float('inf')
        area_coords = None

        u1, v1 = current_point
        for area, coords in areas.items():
            u2, v2 = area
            length = sqrt((u1 - u2) ** 2 + (v1 - v2) ** 2)
            if length < min_length_area:
                min_length_area = length
                area_coords = coords

        if not area_coords:
            area_coords = target_coords

        target_point = current_point
        for point in area_coords:
            u2, v2 = point
            length = sqrt((u1 - u2) ** 2 + (v1 - v2) ** 2)
            if length < min_length:
                min_length = length
                target_point = point
        return target_point

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        target_island = None
        target_uv = None
        objects_islands = []

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            selected_islands, unselected_islands = self.get_uv_islands(bm, uv, uv_mode)
            objects_islands.append((me, bm, uv, unselected_islands))

            if not target_island and selected_islands:
                target_island = next(iter(selected_islands))
                target_uv = uv

        if not target_island:
            self.report({'INFO'}, "Select one reference island first")
            return {'CANCELLED'}

        target_stats = collect_island_params(target_uv, target_island)
        target_coords = {l[target_uv].uv[:] for f in target_island for l in f.loops}

        target_bbox = get_bbox(target_uv, target_island)
        target_bbox_center = calc_bbox_center(target_bbox)

        min_pt, max_pt = target_bbox
        bbox_min_u, bbox_min_v = min_pt
        bbox_max_u, bbox_max_v = max_pt

        tolerance_u = ((bbox_max_u - bbox_min_u) / 100) * 15
        tolerance_v = ((bbox_max_v - bbox_min_v) / 100) * 15

        target_bbox_center_u, target_bbox_center_v = target_bbox_center
        min_tol_u = target_bbox_center_u - tolerance_u
        max_tol_u = target_bbox_center_u + tolerance_u
        min_tol_v = target_bbox_center_v - tolerance_v
        max_tol_v = target_bbox_center_v + tolerance_v

        areas = self.build_map(target_bbox, target_coords)

        for me, bm, uv, unselected_islands in objects_islands:
            modified = False
            for island in unselected_islands:
                island_stats = collect_island_params(uv, island)
                if island_stats == target_stats:
                    bbox = get_bbox(uv, island)
                    bbox_center_u, bbox_center_v = calc_bbox_center(bbox)
                    if (min_tol_u < bbox_center_u < max_tol_u
                            and min_tol_v < bbox_center_v < max_tol_v):

                        island_loops = {l for f in island for l in f.loops}
                        island_uvs = defaultdict(set)
                        for l in island_loops:
                            coord = l[uv].uv[:]
                            island_uvs[coord].add(l)

                        for uv_vert, loops_to_move in island_uvs.items():
                            new_co = self.find_closest_point(areas, uv_vert, target_coords)
                            for l in loops_to_move:
                                l[uv].uv = new_co
                        modified = True

            if modified:
                bmesh.update_edit_mesh(me)

        return {'FINISHED'}
