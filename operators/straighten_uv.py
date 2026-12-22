import numpy as np
from math import sqrt

import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty

from ..utils.uv_utils import (
    calc_slope,
    min_angle_to_axis,
    universal_rotation_matrix,
    fit_island_faces_to_01,
)

TOP = 0
BOTTOM = 1
RIGHT = 2
LEFT = 3


class Straighten(Operator):
    bl_idname = "uv.pulsar_straighten"
    bl_label = "Straighten UVs"
    bl_description = "Align the selected quad faces into a clean rectangular grid"
    bl_options = {'UNDO', 'REGISTER'}

    reshape_all: BoolProperty(
        name="Reshape All",
        default=False
    )
    gridify: BoolProperty(
        name="Gridify",
        default=False
    )
    fit_to_01: BoolProperty(
        name="Fit to 0-1",
        description="Place the island inside the 0-1 UV space (scales down only if larger than 0-1)",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def straighten(self, bm, uv, seams, context):

        def get_parallel_edge(edge, face):
            v0, v1 = edge.verts
            for e in face.edges:
                if v0 not in e.verts and v1 not in e.verts:
                    return e
            return None

        def get_uv_vert(loop):
            uv_co = loop[uv].uv.to_tuple(5)
            return [l for l in loop.vert.link_loops if l[uv].uv.to_tuple(5) == uv_co]

        def calc_average_edges_length(faces, island_seams):
            # Calculer le ratio global UV / 3D sur les premières faces
            sample_faces = list(faces)[:8]
            sum_edges_length = 0.0
            sum_uv_edges_length = 0.0
            number_of_edges = 0

            for f in sample_faces:
                for l in f.loops:
                    next_l = l.link_loop_next
                    u1, v1 = l[uv].uv
                    u2, v2 = next_l[uv].uv
                    uv_len = sqrt((u1 - u2) ** 2 + (v1 - v2) ** 2)
                    sum_edges_length += l.edge.calc_length()
                    sum_uv_edges_length += uv_len
                    number_of_edges += 1

            edges = {e for f in faces for e in f.edges}
            edges_length = {}

            if self.gridify or sum_edges_length <= 1e-8 or sum_uv_edges_length <= 1e-8:
                avg_len = (sum_uv_edges_length / number_of_edges) if number_of_edges > 0 else 0.05
                for e in edges:
                    edges_length[e] = avg_len
                return edges_length

            ratio_uv_to_3d = sum_uv_edges_length / sum_edges_length

            while edges:
                init_edge = edges.pop()
                visited_faces = set()
                edges_ring = [init_edge]
                stack = [init_edge]

                while stack:
                    edge = stack.pop()
                    if edge.index in island_seams and edge != init_edge:
                        continue
                    for f in edge.link_faces:
                        if f in faces and f not in visited_faces:
                            visited_faces.add(f)
                            next_edge = get_parallel_edge(edge, f)
                            if next_edge is not None:
                                edges_ring.append(next_edge)
                                if next_edge.index not in island_seams:
                                    stack.append(next_edge)

                for e in edges_ring:
                    edges.discard(e)

                avg_3d = sum(e.calc_length() for e in edges_ring) / len(edges_ring)
                avg_uv = avg_3d * ratio_uv_to_3d
                for e in edges_ring:
                    edges_length[e] = avg_uv

            return edges_length

        def align_initial_face(init_face, uv_coords, edges_length, edges_direction):
            l0, l1, l2, l3 = init_face.loops[0], init_face.loops[1], init_face.loops[2], init_face.loops[3]

            epsilon = 1e-4
            slope = calc_slope(context, l0[uv].uv, l1[uv].uv)
            angle = min_angle_to_axis(slope)
            pivot = l0[uv].uv.to_tuple(6)
            rotation = universal_rotation_matrix(context, angle, pivot)

            for l in init_face.loops:
                for shared_l in get_uv_vert(l):
                    u, v = shared_l[uv].uv
                    uv_coords[shared_l] = tuple(rotation.dot(np.array([u, v, 1.0]))[:2])

            l0_U, l0_V = uv_coords[l0]
            l1_U, l1_V = uv_coords[l1]
            l2_U, l2_V = uv_coords[l2]
            l3_U, l3_V = uv_coords[l3]

            uv_vert_1 = get_uv_vert(l1)
            uv_vert_2 = get_uv_vert(l2)
            uv_vert_3 = get_uv_vert(l3)

            len_0 = edges_length.get(l0.edge, 0.05)
            len_1 = edges_length.get(l1.edge, 0.05)

            if abs(l0_V - l1_V) < epsilon:
                if l0_V > l3_V:
                    edges_direction[l0.edge] = TOP
                    edges_direction[l2.edge] = BOTTOM
                    if l0_U > l1_U:
                        edges_direction[l1.edge] = LEFT
                        edges_direction[l3.edge] = RIGHT
                        for l in uv_vert_1:
                            uv_coords[l] = (l0_U - len_0, uv_coords[l][1])
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U, l1_V - len_1)
                        l2_U, l2_V = uv_coords[l2]
                    else:
                        edges_direction[l1.edge] = RIGHT
                        edges_direction[l3.edge] = LEFT
                        for l in uv_vert_1:
                            uv_coords[l] = (l0_U + len_0, uv_coords[l][1])
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U, l1_V - len_1)
                        l2_U, l2_V = uv_coords[l2]
                else:
                    edges_direction[l0.edge] = BOTTOM
                    edges_direction[l2.edge] = TOP
                    if l0_U > l1_U:
                        edges_direction[l1.edge] = LEFT
                        edges_direction[l3.edge] = RIGHT
                        for l in uv_vert_1:
                            uv_coords[l] = (l0_U - len_0, uv_coords[l][1])
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U, l1_V + len_1)
                        l2_U, l2_V = uv_coords[l2]
                    else:
                        edges_direction[l1.edge] = RIGHT
                        edges_direction[l3.edge] = LEFT
                        for l in uv_vert_1:
                            uv_coords[l] = (l0_U + len_0, uv_coords[l][1])
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U, l1_V + len_1)
                        l2_U, l2_V = uv_coords[l2]

                for l in uv_vert_3:
                    uv_coords[l] = (l0_U, l2_V)
            else:
                if l0_V > l1_V:
                    edges_direction[l1.edge] = BOTTOM
                    edges_direction[l3.edge] = TOP
                    if l0_U > l3_U:
                        edges_direction[l0.edge] = RIGHT
                        edges_direction[l2.edge] = LEFT
                        for l in uv_vert_1:
                            uv_coords[l] = (uv_coords[l][0], l0_V - len_0)
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U - len_1, l1_V)
                        l2_U, l2_V = uv_coords[l2]
                    else:
                        edges_direction[l0.edge] = LEFT
                        edges_direction[l2.edge] = RIGHT
                        for l in uv_vert_1:
                            uv_coords[l] = (uv_coords[l][0], l0_V - len_0)
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U + len_1, l1_V)
                        l2_U, l2_V = uv_coords[l2]
                else:
                    edges_direction[l1.edge] = TOP
                    edges_direction[l3.edge] = BOTTOM
                    if l0_U > l3_U:
                        edges_direction[l0.edge] = RIGHT
                        edges_direction[l2.edge] = LEFT
                        for l in uv_vert_1:
                            uv_coords[l] = (uv_coords[l][0], l0_V + len_0)
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U - len_1, l1_V)
                        l2_U, l2_V = uv_coords[l2]
                    else:
                        edges_direction[l0.edge] = LEFT
                        edges_direction[l2.edge] = RIGHT
                        for l in uv_vert_1:
                            uv_coords[l] = (uv_coords[l][0], l0_V + len_0)
                        l1_U, l1_V = uv_coords[l1]
                        for l in uv_vert_2:
                            uv_coords[l] = (l1_U + len_1, l1_V)
                        l2_U, l2_V = uv_coords[l2]

                for l in uv_vert_3:
                    uv_coords[l] = (l2_U, l0_V)

        def align_faces(init_face, faces, edges_direction, edges_length, uv_coords, island_seams):
            def get_other_edges(init_edge, face, v0, v1):
                other_edges = {}
                last_edge = None
                for init_vert in (v0, v1):
                    for e in face.edges:
                        if e == init_edge:
                            continue
                        if init_vert in e.verts:
                            other_edges[init_vert] = e
                        if v0 not in e.verts and v1 not in e.verts:
                            last_edge = e
                return other_edges, last_edge

            def face_loop_from_vert(face, vert):
                for l in face.loops:
                    if l.vert == vert:
                        return l
                return None

            def edge_processing(init_edge, other_edges, last_edge, face, v0, v1):
                if init_edge not in edges_direction or v0 not in other_edges or v1 not in other_edges or last_edge is None:
                    return False

                edge1 = other_edges[v0]
                edge2 = other_edges[v1]
                edge3 = last_edge

                l0 = face_loop_from_vert(face, v0)
                l1 = face_loop_from_vert(face, v1)
                l2 = face_loop_from_vert(face, edge1.other_vert(v0))
                l3 = face_loop_from_vert(face, edge2.other_vert(v1))
                if not all((l0, l1, l2, l3)) or l0 not in uv_coords or l1 not in uv_coords:
                    return False

                uv_vert_0 = get_uv_vert(l2)
                uv_vert_1 = get_uv_vert(l3)

                l0_U, l0_V = uv_coords[l0]
                l1_U, l1_V = uv_coords[l1]
                edge_length = edges_length.get(edge1, 0.05)
                direction = edges_direction[init_edge]

                if direction == TOP:
                    for l in uv_vert_0:
                        uv_coords[l] = (l0_U, l0_V + edge_length)
                    for l in uv_vert_1:
                        uv_coords[l] = (l1_U, l1_V + edge_length)
                    if l0_U > l1_U:
                        edges_direction[edge1] = RIGHT
                        edges_direction[edge2] = LEFT
                    else:
                        edges_direction[edge1] = LEFT
                        edges_direction[edge2] = RIGHT
                    edges_direction[edge3] = TOP

                elif direction == RIGHT:
                    for l in uv_vert_0:
                        uv_coords[l] = (l0_U + edge_length, l0_V)
                    for l in uv_vert_1:
                        uv_coords[l] = (l1_U + edge_length, l1_V)
                    if l0_V > l1_V:
                        edges_direction[edge1] = TOP
                        edges_direction[edge2] = BOTTOM
                    else:
                        edges_direction[edge1] = BOTTOM
                        edges_direction[edge2] = TOP
                    edges_direction[edge3] = RIGHT

                elif direction == BOTTOM:
                    for l in uv_vert_0:
                        uv_coords[l] = (l0_U, l0_V - edge_length)
                    for l in uv_vert_1:
                        uv_coords[l] = (l1_U, l1_V - edge_length)
                    if l0_U > l1_U:
                        edges_direction[edge1] = RIGHT
                        edges_direction[edge2] = LEFT
                    else:
                        edges_direction[edge1] = LEFT
                        edges_direction[edge2] = RIGHT
                    edges_direction[edge3] = BOTTOM

                elif direction == LEFT:
                    for l in uv_vert_0:
                        uv_coords[l] = (l0_U - edge_length, l0_V)
                    for l in uv_vert_1:
                        uv_coords[l] = (l1_U - edge_length, l1_V)
                    if l0_V > l1_V:
                        edges_direction[edge1] = TOP
                        edges_direction[edge2] = BOTTOM
                    else:
                        edges_direction[edge1] = BOTTOM
                        edges_direction[edge2] = TOP
                    edges_direction[edge3] = LEFT

                return True

            visited_faces = {init_face}
            stack = [e for e in init_face.edges if e.index not in island_seams]
            while stack:
                current_edge = stack.pop()
                for f in current_edge.link_faces:
                    if f not in visited_faces and f in faces:
                        v0 = current_edge.verts[0]
                        v1 = current_edge.verts[1]
                        other_edges, last_edge = get_other_edges(current_edge, f, v0, v1)
                        if edge_processing(current_edge, other_edges, last_edge, f, v0, v1):
                            visited_faces.add(f)
                            for e in f.edges:
                                if e != current_edge and e.index not in island_seams:
                                    stack.append(e)

        def get_selected_uv_islands(bm, uv, uv_mode):
            seed_faces = set()
            for f in bm.faces:
                if not f.select:
                    continue
                if uv_mode == 'VERTEX' and any(l.uv_select_vert for l in f.loops):
                    seed_faces.add(f)
                elif uv_mode == 'EDGE' and any(l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)
                elif uv_mode == 'FACE' and f.uv_select:
                    seed_faces.add(f)
                elif uv_mode == 'ISLAND' and (f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops)):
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

        uv_mode = context.scene.tool_settings.uv_select_mode

        for island in get_selected_uv_islands(bm, uv, uv_mode):
            island_seams = set()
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
                        island_seams.add(l.edge.index)

            if self.properties.reshape_all:
                faces = {f for f in island if len(f.verts) == 4}
            else:
                faces = set()
                for f in island:
                    if len(f.verts) != 4:
                        continue
                    if uv_mode == 'VERTEX' and all(l.uv_select_vert for l in f.loops):
                        faces.add(f)
                    elif uv_mode == 'EDGE' and all(l.uv_select_edge for l in f.loops):
                        faces.add(f)
                    elif f.uv_select:
                        faces.add(f)

            if faces:
                init_face = bm.faces.active if (bm.faces.active in faces) else next(iter(faces))
                uv_coords = {}
                edges_direction = {}
                edges_length = calc_average_edges_length(faces, island_seams)

                align_initial_face(init_face, uv_coords, edges_length, edges_direction)
                align_faces(init_face, faces, edges_direction, edges_length, uv_coords, island_seams)

                for l, co in uv_coords.items():
                    l[uv].uv = co

                if self.fit_to_01:
                    fit_island_faces_to_01(island, uv)

    def execute(self, context):
        if context.scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            self.straighten(bm, uv, set(), context)
            bmesh.update_edit_mesh(me)
        return {'FINISHED'}


