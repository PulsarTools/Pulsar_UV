import math
import numpy as np
import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty, EnumProperty
from mathutils import Vector

from ..utils.uv_utils import universal_rotation_matrix, scale_matrix, translate_matrix


class MergeUVIslands(Operator):
    bl_idname = "uv.pulsar_merge_islands"
    bl_label = "Merge Islands"
    bl_description = "Smartly align, match scale, and stitch UV islands along shared 3D edges"
    bl_options = {'REGISTER', 'UNDO'}

    clear_seam: BoolProperty(
        name="Clear 3D Seam",
        description="Remove 3D seam mark on merged edges",
        default=True,
    )
    match_scale: BoolProperty(
        name="Match Edge Scale",
        description="Scale the moved island to match the target edge length before stitching",
        default=True,
    )
    anchor_mode: EnumProperty(
        name="Anchor",
        description="Which island stays in place during merge",
        items=[
            ('LARGEST', "Largest Island", "Keep the largest UV island fixed and move the smaller one"),
            ('ACTIVE', "Active Face Island", "Keep the island containing the active face fixed"),
        ],
        default='LARGEST',
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def _collect_uv_islands(self, bm, uv):
        """Retourne la liste des îles UV (sets de BMFaces) sur les faces sélectionnées en 3D."""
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
        if scene.tool_settings.use_uv_select_sync:
            self.report({'WARNING'}, "Disable UV Sync to merge UV islands")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        merged_pairs = 0

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            islands = self._collect_uv_islands(bm, uv)
            if len(islands) < 2:
                continue

            face_to_island = {}
            for idx, isl in enumerate(islands):
                for f in isl:
                    face_to_island[f] = idx

            active_face = bm.faces.active
            active_isl_idx = face_to_island.get(active_face, -1)

            # Trouver les paires d'arêtes partagées en 3D entre deux îles distinctes
            pair_edges = {}  # (isl_a, isl_b) -> list of (loop_a, loop_b)
            has_explicit_edge_sel = False

            for f in bm.faces:
                if not f.select or f.hide or f not in face_to_island:
                    continue
                isl_a = face_to_island[f]
                for l in f.loops:
                    edge_selected = (
                        l.uv_select_edge
                        if uv_mode == 'EDGE'
                        else (l.uv_select_vert and l.link_loop_next.uv_select_vert)
                    )
                    if edge_selected:
                        has_explicit_edge_sel = True

                    for rl in l.edge.link_loops:
                        of = rl.face
                        if of == f or of not in face_to_island:
                            continue
                        isl_b = face_to_island[of]
                        if isl_a == isl_b:
                            continue

                        # Vérifier si la sélection correspond au mode UV actif
                        if uv_mode in {'VERTEX', 'EDGE'}:
                            r_sel = (
                                rl.uv_select_edge
                                if uv_mode == 'EDGE'
                                else (rl.uv_select_vert and rl.link_loop_next.uv_select_vert)
                            )
                            if not (edge_selected or r_sel):
                                continue
                        else:
                            if not (f.uv_select and of.uv_select):
                                continue

                        key = (min(isl_a, isl_b), max(isl_a, isl_b))
                        if isl_a < isl_b:
                            pair_edges.setdefault(key, []).append((l, rl))
                        else:
                            pair_edges.setdefault(key, []).append((rl, l))

            if not pair_edges:
                continue

            # Traiter chaque paire d'îles connectées
            for (idx_a, idx_b), loop_pairs in pair_edges.items():
                isl_a = islands[idx_a]
                isl_b = islands[idx_b]

                # Déterminer quelle île reste fixe (target) et quelle île bouge (source)
                if self.anchor_mode == 'ACTIVE' and active_isl_idx in (idx_a, idx_b):
                    target_is_a = (active_isl_idx == idx_a)
                else:
                    area_a = self._island_uv_area(uv, isl_a)
                    area_b = self._island_uv_area(uv, isl_b)
                    target_is_a = (area_a >= area_b)

                if target_is_a:
                    target_isl, source_isl = isl_a, isl_b
                    ordered_pairs = [(la, lb) for la, lb in loop_pairs]
                else:
                    target_isl, source_isl = isl_b, isl_a
                    ordered_pairs = [(lb, la) for la, lb in loop_pairs]

                # Construire les correspondances sommet 3D -> UV cible et UV source
                vert_to_target_uv = {}
                vert_to_source_uv = {}
                for l_tgt, l_src in ordered_pairs:
                    # l_tgt et l_src parcourent l'arête en sens opposé sur un maillage manifold
                    for lt in (l_tgt, l_tgt.link_loop_next):
                        vert_to_target_uv[lt.vert] = lt[uv].uv.copy()
                    for ls in (l_src, l_src.link_loop_next):
                        vert_to_source_uv[ls.vert] = ls[uv].uv.copy()

                shared_verts = [v for v in vert_to_target_uv if v in vert_to_source_uv]
                if len(shared_verts) < 2:
                    continue

                # Choisir les deux sommets les plus éloignés sur la couture pour une rotation ultra-précise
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

                # 1. Angle exact entre le segment source et le segment cible
                angle = math.atan2(vec_t.y, vec_t.x) - math.atan2(vec_s.y, vec_s.x)
                # 2. Ratio d'échelle pour que les deux bords aient la même longueur
                scale_ratio = (vec_t.length / vec_s.length) if self.match_scale else 1.0

                rot_mat = universal_rotation_matrix(context, angle, tuple(s1))
                scl_mat = scale_matrix((scale_ratio, scale_ratio), tuple(s1))
                tr_mat = translate_matrix(t1.x - s1.x, t1.y - s1.y)
                xform = np.dot(tr_mat, np.dot(rot_mat, scl_mat))

                # Transformer toute l'île source d'un bloc rigide (0 déformation interne !)
                for f in source_isl:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = xform.dot(np.array([u, v, 1.0]))[:2]

                # 3. Souder exactement les sommets UV partagés le long de la couture
                for f in source_isl:
                    for l in f.loops:
                        if l.vert in vert_to_target_uv:
                            l[uv].uv = vert_to_target_uv[l.vert]

                # 4. Retirer la Seam 3D sur les arêtes fusionnées
                if self.clear_seam:
                    for l_tgt, _ in ordered_pairs:
                        l_tgt.edge.seam = False

                merged_pairs += 1

            bmesh.update_edit_mesh(me)

        if merged_pairs == 0:
            self.report({'WARNING'}, "Select shared border edges or two adjacent UV islands to merge")
            return {'CANCELLED'}
                       
        self.report({'INFO'}, f"Merged {merged_pairs} UV island seam(s)")
        return {'FINISHED'}