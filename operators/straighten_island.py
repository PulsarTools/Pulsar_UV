import bpy
import bmesh
from bpy.types import Operator
from bpy.props import EnumProperty, BoolProperty
from ..utils.uv_utils import fit_island_faces_to_01


class StraightenIsland(Operator):
    bl_idname = "uv.pulsar_straighten_island"
    bl_label = "Straighten Island"
    bl_description = "Straightens the selected edges and relaxes faces around"
    bl_options = {'REGISTER', 'UNDO'}

    method: EnumProperty(
        name="Method",
        items=[
            ("ANGLE_BASED", "Angle Based", ""),
            ("CONFORMAL", "Conformal", ""),
        ],
        default="CONFORMAL"
    )
    pin: BoolProperty(
        name="Pin",
        default=False,
    )
    fill_holes: BoolProperty(
        name="Fill Holes",
        default=True,
    )
    correct_aspect: BoolProperty(
        name="Correct Aspect",
        default=False,
    )
    use_subsurf_data: BoolProperty(
        name="Use Subdivision Surface",
        default=False,
    )
    fit_to_01: BoolProperty(
        name="Fit to 0-1",
        description="Place the island inside the 0-1 UV space (scales down only if larger than 0-1)",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_uv_island_faces(self, bm, uv, seed_faces):
        visited = set(seed_faces)
        stack = list(seed_faces)

        while stack:
            f = stack.pop()
            for l in f.loops:
                uv1 = l[uv].uv.to_tuple(5)
                uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                edge_uv = frozenset((uv1, uv2))

                for radial_l in l.edge.link_loops:
                    other_f = radial_l.face
                    if other_f in visited or not other_f.select:
                        continue
                    r_uv1 = radial_l[uv].uv.to_tuple(5)
                    r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                    if frozenset((r_uv1, r_uv2)) == edge_uv:
                        visited.add(other_f)
                        stack.append(other_f)
        return visited

    def straighten_selected_chain(self, bm, uv, selected_loops):
        adj = {}
        edges = set()
        for l in selected_loops:
            p1 = l[uv].uv.to_tuple(5)
            p2 = l.link_loop_next[uv].uv.to_tuple(5)
            if p1 == p2:
                continue
            edge = tuple(sorted((p1, p2)))
            if edge not in edges:
                edges.add(edge)
                adj.setdefault(p1, []).append(p2)
                adj.setdefault(p2, []).append(p1)

        if not edges:
            return set()

        endpoints = [pt for pt, neighbors in adj.items() if len(neighbors) == 1]
        start_pt = endpoints[0] if endpoints else next(iter(adj))

        ordered_pts = [start_pt]
        visited_pts = {start_pt}
        curr = start_pt
        while True:
            next_pts = [n for n in adj.get(curr, []) if n not in visited_pts]
            if not next_pts:
                break
            curr = next_pts[0]
            visited_pts.add(curr)
            ordered_pts.append(curr)

        if len(ordered_pts) < 2:
            return set()

        lengths = []
        for i in range(len(ordered_pts) - 1):
            u_a, v_a = ordered_pts[i]
            u_b, v_b = ordered_pts[i + 1]
            lengths.append(((u_b - u_a) ** 2 + (v_b - v_a) ** 2) ** 0.5)

        total_length = sum(lengths)
        u1, v1 = ordered_pts[0]
        u2, v2 = ordered_pts[-1]
        du = u2 - u1
        dv = v2 - v1

        if abs(du) >= abs(dv):
            sign = 1.0 if du >= 0 else -1.0
            mid_u = (u1 + u2) / 2.0
            avg_v = (v1 + v2) / 2.0
            start_u = mid_u - sign * (total_length / 2.0)

            new_positions = {ordered_pts[0]: (start_u, avg_v)}
            curr_u = start_u
            for i, length in enumerate(lengths):
                curr_u += sign * length
                new_positions[ordered_pts[i + 1]] = (curr_u, avg_v)
        else:
            sign = 1.0 if dv >= 0 else -1.0
            avg_u = (u1 + u2) / 2.0
            mid_v = (v1 + v2) / 2.0
            start_v = mid_v - sign * (total_length / 2.0)

            new_positions = {ordered_pts[0]: (avg_u, start_v)}
            curr_v = start_v
            for i, length in enumerate(lengths):
                curr_v += sign * length
                new_positions[ordered_pts[i + 1]] = (avg_u, curr_v)

        pinned_new_coords = set()
        for f in bm.faces:
            if not f.select:
                continue
            for l in f.loops:
                pt = l[uv].uv.to_tuple(5)
                if pt in new_positions:
                    new_co = new_positions[pt]
                    l[uv].uv = new_co
                    pinned_new_coords.add((round(new_co[0], 5), round(new_co[1], 5)))

        return pinned_new_coords

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            selected_loops = []
            seed_faces = set()
            for f in bm.faces:
                if not f.select:
                    continue
                for l in f.loops:
                    is_selected = False
                    if scene.tool_settings.uv_select_mode == 'VERTEX':
                        if l.uv_select_vert and l.link_loop_next.uv_select_vert:
                            is_selected = True
                    else:
                        if l.uv_select_edge:
                            is_selected = True

                    if is_selected:
                        selected_loops.append(l)
                        seed_faces.add(f)

            if not selected_loops:
                continue

            island_faces = self.get_uv_island_faces(bm, uv, seed_faces)

            initial_pins = {l[uv] for f in bm.faces for l in f.loops if l[uv].pin_uv}
            initial_seams = {e for e in bm.edges if e.seam}
            initial_edge_sel = {l for f in bm.faces for l in f.loops if l.uv_select_edge}
            initial_vert_sel = {l for f in bm.faces for l in f.loops if l.uv_select_vert}

            pinned_coords = self.straighten_selected_chain(bm, uv, selected_loops)
            if not pinned_coords:
                continue

            for e in bm.edges:
                e.seam = False

            for f in island_faces:
                for l in f.loops:
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                    edge_uv = frozenset((uv1, uv2))
                    is_border = True
                    for radial_l in l.edge.link_loops:
                        if radial_l == l or radial_l.face not in island_faces:
                            continue
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                        if frozenset((r_uv1, r_uv2)) == edge_uv:
                            is_border = False
                            break
                    if is_border:
                        l.edge.seam = True

            for f in bm.faces:
                for l in f.loops:
                    pt = (round(l[uv].uv[0], 5), round(l[uv].uv[1], 5))
                    if f in island_faces:
                        l[uv].pin_uv = (pt in pinned_coords) or (self.pin and l[uv] in initial_pins)
                    else:
                        l[uv].pin_uv = True

            for f in bm.faces:
                is_target = f in island_faces
                f.uv_select_set(is_target)
                for l in f.loops:
                    l.uv_select_edge_set(is_target)
                    l.uv_select_vert_set(is_target)

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

            bpy.ops.uv.unwrap(
                method=self.method,
                fill_holes=self.fill_holes,
                correct_aspect=self.correct_aspect,
                use_subsurf_data=self.use_subsurf_data,
                margin=0
            )
            
            if self.fit_to_01:
                fit_island_faces_to_01(island_faces, uv)

            for e in bm.edges:
                e.seam = (e in initial_seams)

            for f in bm.faces:
                for l in f.loops:
                    pt = (round(l[uv].uv[0], 5), round(l[uv].uv[1], 5))
                    l[uv].pin_uv = (l[uv] in initial_pins) or (self.pin and pt in pinned_coords)

            for f in bm.faces:
                f.uv_select_set(False)
                for l in f.loops:
                    l.uv_select_edge_set(l in initial_edge_sel)
                    l.uv_select_vert_set(l in initial_vert_sel)

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        return {'FINISHED'}
        