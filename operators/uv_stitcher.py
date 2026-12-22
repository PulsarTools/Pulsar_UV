import math
import numpy as np
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty, EnumProperty, IntProperty, FloatProperty
from mathutils import Vector
from ..utils.unfold_utils import unfold_around_edges

from ..utils.uv_utils import (
    universal_rotation_matrix,
    scale_matrix,
    translate_matrix,
)


class PULSARUV_OT_UvStitcher(Operator):
    bl_idname = "pulsar.uv_stitcher"
    bl_label = "UV Stitcher"
    bl_description = "Align, merge, or close UV seams along selected edges and unfold nearby UVs"
    bl_options = {'REGISTER', 'UNDO'}

    clear_seam: BoolProperty(
        name="Clear 3D Seam",
        description="Remove 3D seam mark on stitched edges",
        default=True,
    )
    match_scale: BoolProperty(
        name="Match Edge Scale",
        description="Scale the moved island to match the target edge length before stitching",
        default=True,
    )
    anchor_mode: EnumProperty(
        name="Anchor",
        description="Which island stays in place when merging two islands",
        items=[
            ('LARGEST', "Largest Island", "Keep the largest UV island fixed and move the smaller one"),
            ('ACTIVE', "Active Face Island", "Keep the island containing the active face fixed"),
        ],
        default='LARGEST',
    )
    relax_radius: FloatProperty(
        name="Unfold Radius",
        description="Radius in UV space around the sewn seam to unfold (0 = stitch only, >= 1 = whole island)",
        default=1.0,
        min=0.0,
        soft_max=1.0,
        max=10.0,
        precision=3,
    )
    relax_method: EnumProperty(
        name="Unfold Method",
        description="Algorithm used to unfold UVs around the sewn seam",
        items=[
            ('ANGLE_BASED', "Angle Based", "Standard angular unfold around the seam"),
            ('CONFORMAL', "Conformal", "Conformal LSCM unfold around the seam"),
            ('MINIMUM_STRETCH', "Minimize Stretch", "Organic relaxation that reduces UV stretching"),
        ],
        default='ANGLE_BASED',
    )
    relax_iterations: IntProperty(
        name="Iterations",
        description="Number of relaxation steps when using Minimize Stretch",
        default=15,
        min=1,
        max=100,
    )
    auto_fix_overlaps: BoolProperty(
        name="Auto-Fix Overlaps",
        description="Automatically detect and resolve flipped or overlapping UVs after unfolding",
        default=True,
    )

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        layout.prop(self, "clear_seam")
        layout.prop(self, "match_scale")
        layout.prop(self, "anchor_mode")
        layout.separator()
        layout.prop(self, "relax_radius")
        if self.relax_radius > 0.0:
            layout.prop(self, "relax_method")
            if self.relax_method == 'MINIMUM_STRETCH':
                layout.prop(self, "relax_iterations")
            layout.prop(self, "auto_fix_overlaps")

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def _collect_uv_islands(self, bm, uv):
        visited = set()
        islands = []
        for seed in bm.faces:
            if not seed.select or seed.hide or seed in visited:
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
                        if of in island or not of.select or of.hide:
                            continue
                        r_uv1 = rl[uv].uv.to_tuple(5)
                        r_uv2 = rl.link_loop_next[uv].uv.to_tuple(5)
                        if frozenset((r_uv1, r_uv2)) == edge_uv:
                            island.add(of)
                            stack.append(of)
            visited.update(island)
            islands.append(island)
        return islands

    def _island_uv_area(self, uv, island):
        area = 0.0
        for f in island:
            loops = f.loops
            a = 0.0
            for i in range(len(loops)):
                u1, v1 = loops[i][uv].uv
                u2, v2 = loops[(i + 1) % len(loops)][uv].uv
                a += (u1 * v2 - u2 * v1)
            area += abs(a) * 0.5
        return area

    def execute(self, context):
        scene = context.scene
        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode
        objs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']

        if not objs:
            return {'CANCELLED'}

        total_stitched = 0
        stitched_edges_by_obj = {}

        for ob in objs:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            bm.edges.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            bm.verts.ensure_lookup_table()

            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            # 1. Collecter les arêtes sélectionnées
            target_edges = set()
            if use_sync:
                for e in bm.edges:
                    if e.select and not e.hide:
                        target_edges.add(e)
            else:
                for f in bm.faces:
                    if not f.select or f.hide:
                        continue
                    for l in f.loops:
                        if uv_mode == 'EDGE' and getattr(l, "uv_select_edge", False):
                            target_edges.add(l.edge)
                        elif uv_mode == 'VERTEX' and getattr(l, "uv_select_vert", False) and getattr(l.link_loop_next, "uv_select_vert", False):
                            target_edges.add(l.edge)
                        elif uv_mode == 'FACE' and getattr(f, "uv_select", False):
                            for rl in l.edge.link_loops:
                                if rl.face != f and rl.face.select and not rl.face.hide and getattr(rl.face, "uv_select", False):
                                    target_edges.add(l.edge)

            if not target_edges:
                continue

            islands = self._collect_uv_islands(bm, uv)
            face_to_island = {}
            for idx, isl in enumerate(islands):
                for f in isl:
                    face_to_island[f] = idx

            active_face = bm.faces.active
            active_isl_idx = face_to_island.get(active_face, -1)

            # 2. Séparer les arêtes inter-îles et intra-île
            pair_edges = {}
            intra_edges = set()

            for e in target_edges:
                linked_selected_loops = [l for l in e.link_loops if l.face in face_to_island]
                if len(linked_selected_loops) < 2:
                    continue
                l_a, l_b = linked_selected_loops[0], linked_selected_loops[1]
                isl_a = face_to_island[l_a.face]
                isl_b = face_to_island[l_b.face]

                if isl_a != isl_b:
                    key = (min(isl_a, isl_b), max(isl_a, isl_b))
                    if isl_a < isl_b:
                        pair_edges.setdefault(key, []).append((l_a, l_b))
                    else:
                        pair_edges.setdefault(key, []).append((l_b, l_a))
                else:
                    intra_edges.add(e)

            obj_stitched_indices = set()

            # 3. Fusion rigide pour chaque paire d'îles distinctes
            for (idx_a, idx_b), loop_pairs in pair_edges.items():
                isl_a = islands[idx_a]
                isl_b = islands[idx_b]

                if self.anchor_mode == 'ACTIVE' and active_isl_idx in (idx_a, idx_b):
                    target_is_a = (active_isl_idx == idx_a)
                else:
                    target_is_a = (self._island_uv_area(uv, isl_a) >= self._island_uv_area(uv, isl_b))

                if target_is_a:
                    source_isl = isl_b
                    ordered_pairs = [(la, lb) for la, lb in loop_pairs]
                else:
                    source_isl = isl_a
                    ordered_pairs = [(lb, la) for la, lb in loop_pairs]

                vert_to_target_uv = {}
                vert_to_source_uv = {}
                for l_tgt, l_src in ordered_pairs:
                    for lt in (l_tgt, l_tgt.link_loop_next):
                        vert_to_target_uv[lt.vert] = lt[uv].uv.copy()
                    for ls in (l_src, l_src.link_loop_next):
                        vert_to_source_uv[ls.vert] = ls[uv].uv.copy()

                shared_verts = [v for v in vert_to_target_uv if v in vert_to_source_uv]
                if len(shared_verts) < 2:
                    continue

                best_v1, best_v2 = shared_verts[0], shared_verts[1]
                best_dist = -1.0
                for i in range(len(shared_verts)):
                    for j in range(i + 1, len(shared_verts)):
                        d = (vert_to_target_uv[shared_verts[i]] - vert_to_target_uv[shared_verts[j]]).length
                        if d > best_dist:
                            best_dist = d
                            best_v1, best_v2 = shared_verts[i], shared_verts[j]

                t1, t2 = vert_to_target_uv[best_v1], vert_to_target_uv[best_v2]
                s1, s2 = vert_to_source_uv[best_v1], vert_to_source_uv[best_v2]

                vec_t = t2 - t1
                vec_s = s2 - s1
                if vec_t.length <= 1e-8 or vec_s.length <= 1e-8:
                    continue

                angle = math.atan2(vec_t.y, vec_t.x) - math.atan2(vec_s.y, vec_s.x)
                scale_ratio = (vec_t.length / vec_s.length) if self.match_scale else 1.0

                rot_mat = universal_rotation_matrix(context, angle, tuple(s1))
                scl_mat = scale_matrix((scale_ratio, scale_ratio), tuple(s1))
                tr_mat = translate_matrix(t1.x - s1.x, t1.y - s1.y)
                xform = np.dot(tr_mat, np.dot(rot_mat, scl_mat))

                for f in source_isl:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = xform.dot(np.array([u, v, 1.0]))[:2]

                for f in source_isl:
                    for l in f.loops:
                        if l.vert in vert_to_target_uv:
                            l[uv].uv = vert_to_target_uv[l.vert]

                for l_tgt, _ in ordered_pairs:
                    obj_stitched_indices.add(l_tgt.edge.index)
                    if self.clear_seam:
                        l_tgt.edge.seam = False

                total_stitched += 1

            # 4. Soudure directe pour les chaînes d'arêtes intra-île
            if intra_edges:
                intra_edge_indices = {e.index for e in intra_edges}
                intra_verts = {v for e in intra_edges for v in e.verts}
                for v in intra_verts:
                    loops_to_weld = [
                        l for l in v.link_loops
                        if l.face.select and not l.face.hide
                        and (l.edge.index in intra_edge_indices or l.link_loop_prev.edge.index in intra_edge_indices)
                    ]
                    if len(loops_to_weld) >= 2:
                        avg_uv = sum((l[uv].uv for l in loops_to_weld), Vector((0.0, 0.0))) / len(loops_to_weld)
                        for l in loops_to_weld:
                            l[uv].uv = avg_uv.copy()
                for e in intra_edges:
                    obj_stitched_indices.add(e.index)
                    if self.clear_seam:
                        e.seam = False
                total_stitched += 1

            if obj_stitched_indices:
                stitched_edges_by_obj[ob.name] = obj_stitched_indices

            bmesh.update_edit_mesh(me)

        if total_stitched == 0:
            self.report({'WARNING'}, "Select shared border edges or an open UV seam to stitch.")
            return {'CANCELLED'}

        # 5. Unfold local via la fonction commune (avec préservation Procrustes 2D)
        if self.relax_radius > 0.0 and stitched_edges_by_obj:
            unfold_around_edges(
                context=context,
                objs_target_edges=stitched_edges_by_obj,
                radius=self.relax_radius,
                method=self.relax_method,
                iterations=self.relax_iterations,
                auto_fix_overlaps=self.auto_fix_overlaps,
            )

        self.report({'INFO'}, f"Stitched & unfolded {total_stitched} UV seam(s).")
        return {'FINISHED'}
