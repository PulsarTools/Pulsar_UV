import math
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty, FloatProperty
from mathutils import Vector
from ..utils.uv_utils import(
    refresh_all_active_uv_overlays,
    backup_island_uvs,
    set_operator_adjusting
)

class StackSimilarIslands(Operator):
    bl_idname = "uv.pulsar_stack_similar_islands"
    bl_label = "Stack Similar"
    bl_description = "Detect similar UV islands, match their exact edge orientation, and enable Show Stacked/Flipped"
    bl_options = {'REGISTER', 'UNDO'}

    match_scale: BoolProperty(
        name="Match Scale",
        description="Scale similar islands to match the reference island size",
        default=True,
    )

    scale_tolerance: FloatProperty(
        name="Max Scale Difference",
        description="Maximum allowed size difference between islands to be considered similar (0 = exact same size, 1 = any size)",
        default=0.25,
        min=0.0,
        max=1.0,
        subtype='FACTOR',
    )

    allow_flip: BoolProperty(
        name="Allow Flip",
        description="Allow mirroring if a similar island is flipped compared to the reference",
        default=True,
    )

    match_3d_orientation: BoolProperty(
        name="Match 3D Edge Direction",
        description="On symmetric islands (squares, circles), align edges that point in the same 3D direction",
        default=True,
    )

    auto_show_stacked: BoolProperty(
        name="Auto Show Stacked/Flipped",
        description="Automatically turn on Show Stacked/Flipped visualization after stacking",
        default=True,
    )

    tolerance: FloatProperty(
        name="Similarity Tolerance",
        description="Tolerance for comparing island proportions and angles",
        default=0.05,
        min=0.001,
        max=0.5,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_selected_uv_islands(self, context):
        uv_mode = context.scene.tool_settings.uv_select_mode
        use_sync = context.scene.tool_settings.use_uv_select_sync
        results = []

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            seed_faces = set()
            for f in bm.faces:
                if not f.select:
                    continue
                if use_sync:
                    seed_faces.add(f)
                elif uv_mode == 'VERTEX':
                    if any(l.uv_select_vert for l in f.loops):
                        seed_faces.add(f)
                elif uv_mode == 'EDGE':
                    if any(l.uv_select_edge for l in f.loops):
                        seed_faces.add(f)
                elif uv_mode == 'FACE':
                    if f.uv_select or all(l.uv_select_vert for l in f.loops):
                        seed_faces.add(f)
                else:
                    if f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops):
                        seed_faces.add(f)

            visited = set()
            for seed in seed_faces:
                if seed in visited:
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
                            if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                island.add(other_f)
                                stack.append(other_f)
                visited.update(island)
                results.append((ob, me, bm, uv, island))

        return results

    def analyze_island(self, ob, uv, island):
        """Calcule la signature topologique, les points UV uniques et la direction 3D de chaque point."""
        face_count = len(island)
        vert_degrees = sorted(len(f.loops) for f in island)
        world_mat = ob.matrix_world

        uv_points_map = {}
        uv_3d_pos_map = {}
        signed_area = 0.0
        weighted_angle_err = 0.0
        total_edge_len = 0.0

        
        for f in island:
            loops = f.loops
            n = len(loops)
            for i in range(n):
                u1, v1 = loops[i][uv].uv
                u2, v2 = loops[(i + 1) % n][uv].uv
                signed_area += (u1 * v2 - u2 * v1)

                du = u2 - u1
                dv = v2 - v1
                edge_len = math.hypot(du, dv)
                if edge_len > 1e-7:
                    angle = abs(math.atan2(dv, du)) % (math.pi * 0.5)
                    err = min(angle, (math.pi * 0.5) - angle)
                    weighted_angle_err += err * edge_len
                    total_edge_len += edge_len

                key = (round(u1, 5), round(v1, 5))
                if key not in uv_points_map:
                    uv_points_map[key] = Vector((u1, v1))
                    uv_3d_pos_map[key] = world_mat @ loops[i].vert.co

        keys = list(uv_points_map.keys())
        unique_pts = [uv_points_map[k] for k in keys]
        unique_3d_pts = [uv_3d_pos_map[k] for k in keys]

        if not unique_pts:
            return None

        centroid = sum(unique_pts, Vector((0.0, 0.0))) / len(unique_pts)
        centroid_3d = sum(unique_3d_pts, Vector((0.0, 0.0, 0.0))) / len(unique_3d_pts)

        # Vecteurs normalisés 3D depuis le centre de l'îlot (pour comparer haut/bas/gauche/droite en 3D)
        dir_3d_vecs = []
        for p3 in unique_3d_pts:
            d3 = p3 - centroid_3d
            if d3.length > 1e-7:
                d3.normalize()
            dir_3d_vecs.append(d3)

        dists = sorted((p - centroid).length for p in unique_pts)
        max_dist = dists[-1] if dists[-1] > 1e-7 else 1.0
        norm_dists = [d / max_dist for d in dists]

        straightness_error = (weighted_angle_err / total_edge_len) if total_edge_len > 1e-7 else 0.0
        topo_sig = (face_count, tuple(vert_degrees), len(unique_pts))

        return {
            "topo_sig": topo_sig,
            "norm_dists": norm_dists,
            "centroid": centroid,
            "max_dist": max_dist,
            "unique_pts": unique_pts,
            "dir_3d_vecs": dir_3d_vecs,
            "is_flipped": signed_area < 0.0,
            "straightness_error": straightness_error,
        }

    def are_islands_similar(self, info_a, info_b):
        if info_a["topo_sig"] != info_b["topo_sig"]:
            return False

        # Vérification de la différence d'échelle relative (ex: petit cercle vs grand cercle)
        size_a = info_a["max_dist"]
        size_b = info_b["max_dist"]
        max_size = max(size_a, size_b)
        if max_size > 1e-7:
            size_diff_ratio = abs(size_a - size_b) / max_size
            if size_diff_ratio > self.scale_tolerance:
                return False
        
        for da, db in zip(info_a["norm_dists"], info_b["norm_dists"]):
            if abs(da - db) > self.tolerance:
                return False
        return True

    def find_best_alignment(self, ref_info, target_info):
        """
        Trouve la rotation qui superpose les sommets UV tout en départageant
        les symétries (carrés, cercles) grâce à la direction 3D des sommets.
        """
        ref_pts = ref_info["unique_pts"]
        tgt_pts = target_info["unique_pts"]
        ref_dirs_3d = ref_info["dir_3d_vecs"]
        tgt_dirs_3d = target_info["dir_3d_vecs"]
        ref_c = ref_info["centroid"]
        tgt_c = target_info["centroid"]

        scale = (ref_info["max_dist"] / target_info["max_dist"]) if (self.match_scale and target_info["max_dist"] > 1e-7) else 1.0

        ref_vecs = [p - ref_c for p in ref_pts]
        tgt_vecs = [(p - tgt_c) * scale for p in tgt_pts]

        anchor_idx = max(range(len(tgt_vecs)), key=lambda i: tgt_vecs[i].length)
        anchor_vec = tgt_vecs[anchor_idx]
        if anchor_vec.length <= 1e-7:
            return 0.0, False, scale

        best_score = float("inf")
        best_angle = 0.0
        best_flip = False

        needs_flip = (ref_info["is_flipped"] != target_info["is_flipped"])
        flip_modes = [needs_flip] if self.allow_flip else [False]
        norm_scale = ref_info["max_dist"] if ref_info["max_dist"] > 1e-7 else 1.0

        for flip_x in flip_modes:
            f_anchor = Vector((-anchor_vec.x, anchor_vec.y)) if flip_x else anchor_vec
            f_anchor_angle = math.atan2(f_anchor.y, f_anchor.x)

            for r_vec in ref_vecs:
                if abs(r_vec.length - f_anchor.length) > (norm_scale * self.tolerance * 2.0):
                    continue

                rot_angle = math.atan2(r_vec.y, r_vec.x) - f_anchor_angle
                cos_a = math.cos(rot_angle)
                sin_a = math.sin(rot_angle)

                uv_err = 0.0
                dir_3d_penalty = 0.0

                for t_idx, tv in enumerate(tgt_vecs):
                    vx = -tv.x if flip_x else tv.x
                    vy = tv.y
                    rx = vx * cos_a - vy * sin_a
                    ry = vx * sin_a + vy * cos_a
                    rot_v = Vector((rx, ry))

                    # Trouver le sommet de référence UV le plus proche
                    closest_r_idx = min(range(len(ref_vecs)), key=lambda ri: (rot_v - ref_vecs[ri]).length)
                    uv_err += (rot_v - ref_vecs[closest_r_idx]).length / norm_scale

                    # Départager les symétries (carré/cercle) en comparant la direction 3D (Z haut/bas, etc.)
                    if self.match_3d_orientation:
                        d_tgt = tgt_dirs_3d[t_idx]
                        d_ref = ref_dirs_3d[closest_r_idx]
                        # Plus le produit scalaire est proche de 1.0, plus les arêtes pointent dans le même sens 3D
                        dot_3d = max(-1.0, min(1.0, d_tgt.dot(d_ref)))
                        dir_3d_penalty += (1.0 - dot_3d)

                # L'erreur UV est prioritaire (poids 100), la direction 3D départage les rotations symétriques
                total_score = (uv_err * 100.0) + (dir_3d_penalty * 0.1)

                if total_score < best_score:
                    best_score = total_score
                    best_angle = rot_angle
                    best_flip = flip_x

        return best_angle, best_flip, scale

    _is_fresh_invoke = False

    def invoke(self, context, event):
        self._is_fresh_invoke = True
        return self.execute(context)

    def execute(self, context):
        islands_raw = self.get_selected_uv_islands(context)
        if len(islands_raw) < 2:
            self.report({'WARNING'}, "Select at least 2 UV islands to stack similar")
            return {'CANCELLED'}

        analyzed = []
        for ob, me, bm, uv, island in islands_raw:
            info = self.analyze_island(ob, uv, island)
            if info:
                analyzed.append((ob, me, bm, uv, island, info))

        used = [False] * len(analyzed)
        groups = []
        for i in range(len(analyzed)):
            if used[i]:
                continue
            group = [analyzed[i]]
            used[i] = True
            for j in range(i + 1, len(analyzed)):
                if not used[j] and self.are_islands_similar(analyzed[i][5], analyzed[j][5]):
                    group.append(analyzed[j])
                    used[j] = True
            if len(group) > 1:
                groups.append(group)

        # Signature des groupes détectés pour éviter tout recalcul inutile pendant le glissement d'un slider
        current_sig = tuple(
            tuple((item[0].name, tuple(sorted(f.index for f in item[4]))) for item in grp)
            for grp in groups
        )
        if not self._is_fresh_invoke and getattr(self, "_last_groups_sig", None) == current_sig:
            return {'FINISHED'}
        self._last_groups_sig = current_sig

        if not groups:
            if self._is_fresh_invoke:
                self.report({'INFO'}, "No similar UV islands found")
            self._is_fresh_invoke = False
            return {'FINISHED'}

        stacked_count = 0
        modified_meshes = set()

        for group in groups:
            ref_idx = min(
                range(len(group)),
                key=lambda idx: (
                    group[idx][5]["is_flipped"],
                    round(group[idx][5]["straightness_error"], 5),
                    -round(group[idx][5]["max_dist"], 5),
                    group[idx][0].name,
                    min(f.index for f in group[idx][4]),
                ),
            )
            ref_ob, ref_me, ref_bm, ref_uv, ref_island, ref_info = group[ref_idx]
            backup_island_uvs(ref_ob.name, ref_bm, ref_uv, ref_island, overwrite=self._is_fresh_invoke)
            ref_c = ref_info["centroid"]

            for idx, (ob, me, bm, uv, island, info) in enumerate(group):
                if idx == ref_idx:
                    continue

                backup_island_uvs(ob.name, bm, uv, island, overwrite=self._is_fresh_invoke)
                rot_angle, flip_x, scale = self.find_best_alignment(ref_info, info)
                tgt_c = info["centroid"]
                cos_a = math.cos(rot_angle)
                sin_a = math.sin(rot_angle)

                for f in island:
                    for l in f.loops:
                        v = (l[uv].uv - tgt_c) * scale
                        vx = -v.x if flip_x else v.x
                        vy = v.y
                        rx = vx * cos_a - vy * sin_a
                        ry = vx * sin_a + vy * cos_a
                        l[uv].uv = (ref_c.x + rx, ref_c.y + ry)

                modified_meshes.add(me)
                stacked_count += 1

        for me in modified_meshes:
            bmesh.update_edit_mesh(me)

        props = getattr(context.scene, "pulsar_uv", None)
        if self._is_fresh_invoke and self.auto_show_stacked and props and not getattr(props, "show_stacked_flipped_live", False):
            bpy.ops.uv.pulsar_show_stacked_flipped()
        else:
            refresh_all_active_uv_overlays(context)

        if self._is_fresh_invoke:
            self.report({'INFO'}, f"Aligned and stacked {stacked_count} similar island(s)")
        self._is_fresh_invoke = False
        return {'FINISHED'}
