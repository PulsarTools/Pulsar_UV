import math
from math import floor
import bpy
import bmesh
import random
from bpy.types import Operator
from bpy.props import (
    BoolProperty,
    FloatProperty,
    IntProperty,
    EnumProperty
)


def _snapshot_uv_state(context):
    """Sauvegarde en mémoire les coordonnées UV de toutes les faces des objets édités."""
    snapshot = {}
    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH':
            continue
        bm = bmesh.from_edit_mesh(ob.data)
        uv = bm.loops.layers.uv.active
        if not uv:
            continue
        snapshot[ob.name] = [
            (f.index, [l[uv].uv.copy() for l in f.loops])
            for f in bm.faces
        ]
    return snapshot


def _restore_uv_state(context, snapshot):
    """Restaure un état UV sauvegardé en mémoire."""
    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH' or ob.name not in snapshot:
            continue
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        bm.faces.ensure_lookup_table()
        uv = bm.loops.layers.uv.active
        if not uv:
            continue
        for f_idx, loop_uvs in snapshot[ob.name]:
            if f_idx < len(bm.faces):
                for l, saved_uv in zip(bm.faces[f_idx].loops, loop_uvs):
                    l[uv].uv = saved_uv.copy()
        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)


class UdimPacking(Operator):
    bl_idname = "uv.pulsar_udim_packing"
    bl_label = "Pack UVs"
    bl_description = "Pack islands based on 2d cursor position with pixel padding"
    bl_options = {'REGISTER', 'UNDO'}

    shape_method: EnumProperty(
        name="Shape Method",
        items=[
            ("CONVEX", "Convex", "Fast packing using convex hull"),
            ("AABB", "AABB", "Fastest packing using bounding boxes"),
            ("CONCAVE", "Concave", "Slower packing using exact geometry"),
        ],
        default="CONCAVE"
    )
    iterations: IntProperty(
        name="Iterations",
        description="Number of packing attempts with different island orientations to maximize UV space usage",
        default=6,
        min=1,
        max=64,
    )
    use_seed: BoolProperty(
        name="Use Random Seed",
        description="Randomize the UV layout before packing to find better solutions",
        default=False,
    )
    seed: IntProperty(
        name="Random Seed",
        default=0
    )
    scale: BoolProperty(
        name="Scale",
        default=True,
    )
    rotate: BoolProperty(
        name="Rotate",
        default=True,
    )
    margin_method: EnumProperty(
        name="Margin Method",
        items=[
            ("ADD", "Add", "Fast single-pass margin"),
            ("SCALED", "Scaled", "Use scale of existing UVs to multiply margin"),
            ("FRACTION", "Fraction", "Specify a precise fraction of final UV output (slower)"),
        ],
        default="ADD"
    )
    margin: FloatProperty(
        name="Margin",
        precision=4,
        default=0.002,
        step=0.1,
        min=0,
    )
    pin: BoolProperty(
        name="Pin",
        description="Lock Pinned Islands, Constrain islands containing any pinned UV's",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_selected_uv_islands_data(self, context):
        """Récupère toutes les îles UV sélectionnées avec leur bbox et signature géométrique."""
        uv_mode = context.scene.tool_settings.uv_select_mode
        use_sync = context.scene.tool_settings.use_uv_select_sync
        all_islands = []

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

                u_vals = []
                v_vals = []
                unique_uvs = set()
                uv_area = 0.0

                for f in island:
                    loops = f.loops
                    n = len(loops)
                    for i in range(n):
                        u1, v1 = loops[i][uv].uv
                        u2, v2 = loops[(i + 1) % n][uv].uv
                        u_vals.append(u1)
                        v_vals.append(v1)
                        unique_uvs.add((round(u1, 4), round(v1, 4)))
                        uv_area += (u1 * v2 - u2 * v1)

                if not u_vals:
                    continue

                min_u, max_u = min(u_vals), max(u_vals)
                min_v, max_v = min(v_vals), max(v_vals)
                bbox = (min_u, min_v, max_u, max_v)
                bbox_area = (max_u - min_u) * (max_v - min_v)
                abs_uv_area = abs(uv_area) * 0.5
                vert_degrees = tuple(sorted(len(f.loops) for f in island))

                triangles = []
                for f in island:
                    loops = f.loops
                    if len(loops) >= 3:
                        p0 = loops[0][uv].uv.copy()
                        for i in range(1, len(loops) - 1):
                            p1 = loops[i][uv].uv.copy()
                            p2 = loops[i + 1][uv].uv.copy()
                            triangles.append((p0, p1, p2))

                all_islands.append({
                    "ob": ob,
                    "face_indices": [f.index for f in island],
                    "bbox": bbox,
                    "area": bbox_area,
                    "uv_area": abs_uv_area,
                    "topo_sig": (len(island), vert_degrees, len(unique_uvs)),
                    "uv_points": sorted(unique_uvs),
                    "triangles": triangles,
                })

        return all_islands

    def _segments_intersect(self, a1, a2, b1, b2):
        def ccw(p1, p2, p3):
            return (p3.y - p1.y) * (p2.x - p1.x) - (p2.y - p1.y) * (p3.x - p1.x)
        d1 = ccw(a1, a2, b1)
        d2 = ccw(a1, a2, b2)
        d3 = ccw(b1, b2, a1)
        d4 = ccw(b1, b2, a2)
        return ((d1 > 1e-9 and d2 < -1e-9) or (d1 < -1e-9 and d2 > 1e-9)) and (
            (d3 > 1e-9 and d4 < -1e-9) or (d3 < -1e-9 and d4 > 1e-9)
        )

    def _point_in_tri(self, pt, t0, t1, t2):
        denom = (t1.y - t2.y) * (t0.x - t2.x) + (t2.x - t1.x) * (t0.y - t2.y)
        if abs(denom) < 1e-12:
            return False
        w0 = ((t1.y - t2.y) * (pt.x - t2.x) + (t2.x - t1.x) * (pt.y - t2.y)) / denom
        w1 = ((t2.y - t0.y) * (pt.x - t2.x) + (t0.x - t2.x) * (pt.y - t2.y)) / denom
        w2 = 1.0 - w0 - w1
        return (w0 > 1e-5) and (w1 > 1e-5) and (w2 > 1e-5)

    def islands_actually_overlap(self, isl_a, isl_b):
        """Vérifie si les polygones UV de deux îles se chevauchent réellement."""
        a_min_u, a_min_v, a_max_u, a_max_v = isl_a["bbox"]
        b_min_u, b_min_v, b_max_u, b_max_v = isl_b["bbox"]

        if (
            a_max_u <= b_min_u + 1e-5
            or a_min_u >= b_max_u - 1e-5
            or a_max_v <= b_min_v + 1e-5
            or a_min_v >= b_max_v - 1e-5
        ):
            return False

        tris_a = isl_a["triangles"]
        tris_b = isl_b["triangles"]

        for ta0, ta1, ta2 in tris_a:
            ta_min_u = min(ta0.x, ta1.x, ta2.x)
            ta_max_u = max(ta0.x, ta1.x, ta2.x)
            ta_min_v = min(ta0.y, ta1.y, ta2.y)
            ta_max_v = max(ta0.y, ta1.y, ta2.y)

            for tb0, tb1, tb2 in tris_b:
                if (
                    ta_max_u <= min(tb0.x, tb1.x, tb2.x) + 1e-5
                    or ta_min_u >= max(tb0.x, tb1.x, tb2.x) - 1e-5
                    or ta_max_v <= min(tb0.y, tb1.y, tb2.y) + 1e-5
                    or ta_min_v >= max(tb0.y, tb1.y, tb2.y) - 1e-5
                ):
                    continue

                if (
                    self._point_in_tri(ta0, tb0, tb1, tb2)
                    or self._point_in_tri(ta1, tb0, tb1, tb2)
                    or self._point_in_tri(ta2, tb0, tb1, tb2)
                ):
                    return True

                if (
                    self._point_in_tri(tb0, ta0, ta1, ta2)
                    or self._point_in_tri(tb1, ta0, ta1, ta2)
                    or self._point_in_tri(tb2, ta0, ta1, ta2)
                ):
                    return True

                edges_a = ((ta0, ta1), (ta1, ta2), (ta2, ta0))
                edges_b = ((tb0, tb1), (tb1, tb2), (tb2, tb0))
                for ea0, ea1 in edges_a:
                    for eb0, eb1 in edges_b:
                        if self._segments_intersect(ea0, ea1, eb0, eb1):
                            return True

        return False

    def are_islands_identical_and_stacked(self, isl_a, isl_b, tol=0.005):
        """Vérifie si deux îles ont la même topologie/forme UV ET sont empilées au même endroit."""
        if isl_a["topo_sig"] != isl_b["topo_sig"]:
            return False

        for ca, cb in zip(isl_a["bbox"], isl_b["bbox"]):
            if abs(ca - cb) > tol:
                return False

        max_area = max(isl_a["uv_area"], isl_b["uv_area"], 1e-7)
        if abs(isl_a["uv_area"] - isl_b["uv_area"]) / max_area > 0.02:
            return False

        pts_a = isl_a["uv_points"]
        pts_b = isl_b["uv_points"]
        tol_sq = tol * tol

        for pb_u, pb_v in pts_b:
            if not any((pa_u - pb_u) ** 2 + (pa_v - pb_v) ** 2 <= tol_sq for pa_u, pa_v in pts_a):
                return False

        return True

    def group_islands(self, islands, identical_only=False):
        """Regroupe les îles empilées (soit toutes les superpositions, soit uniquement les identiques)."""
        n = len(islands)
        visited = [False] * n
        groups = []

        for i in range(n):
            if visited[i]:
                continue
            group = [i]
            visited[i] = True
            stack = [i]
            while stack:
                curr = stack.pop()
                for j in range(n):
                    if visited[j]:
                        continue
                    if identical_only:
                        match = self.are_islands_identical_and_stacked(islands[curr], islands[j])
                    else:
                        match = self.islands_actually_overlap(islands[curr], islands[j])
                    if match:
                        visited[j] = True
                        group.append(j)
                        stack.append(j)

            group.sort(key=lambda idx: islands[idx]["area"], reverse=True)
            groups.append([islands[idx] for idx in group])

        return groups

    def pre_scale_uvs_to_unit_area(self, context):
        uv_mode = context.scene.tool_settings.uv_select_mode
        use_sync = context.scene.tool_settings.use_uv_select_sync

        total_area = 0.0
        selected_loops = []

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for f in bm.faces:
                if not f.select:
                    continue
                if use_sync:
                    is_f_sel = f.select
                elif uv_mode == 'VERTEX':
                    is_f_sel = any(l.uv_select_vert for l in f.loops)
                elif uv_mode == 'EDGE':
                    is_f_sel = any(l.uv_select_edge for l in f.loops)
                elif uv_mode == 'FACE':
                    is_f_sel = f.uv_select or all(l.uv_select_vert for l in f.loops)
                else:
                    is_f_sel = f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops)

                if is_f_sel and len(f.loops) >= 3:
                    area = 0.0
                    for i in range(len(f.loops)):
                        u1, v1 = f.loops[i][uv].uv
                        u2, v2 = f.loops[(i + 1) % len(f.loops)][uv].uv
                        area += (u1 * v2 - u2 * v1)
                    total_area += abs(area) * 0.5
                    for l in f.loops:
                        selected_loops.append(l[uv])

        if total_area > 0.000001 and selected_loops:
            factor = (0.80 / total_area) ** 0.5
            if abs(1.0 - factor) > 0.05:
                for l_uv in selected_loops:
                    l_uv.uv *= factor
                for ob in context.objects_in_mode_unique_data:
                    bmesh.update_edit_mesh(ob.data)

    def _is_face_uv_selected(self, f, use_sync, uv_mode):
        if not f.select:
            return False
        if use_sync:
            return f.select
        if uv_mode == 'VERTEX':
            return any(l.uv_select_vert for l in f.loops)
        if uv_mode == 'EDGE':
            return any(l.uv_select_edge for l in f.loops)
        if uv_mode == 'FACE':
            return f.uv_select or all(l.uv_select_vert for l in f.loops)
        return f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops)

    def _measure_packing_coverage(self, context, use_sync, uv_mode):
        """Mesure le taux d'occupation UV (aire UV des faces sélectionnées dans l'espace 0-1)."""
        total_area = 0.0
        min_u, min_v = float("inf"), float("inf")
        max_u, max_v = float("-inf"), float("-inf")

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue
            for f in bm.faces:
                if not self._is_face_uv_selected(f, use_sync, uv_mode) or len(f.loops) < 3:
                    continue
                area = 0.0
                for i in range(len(f.loops)):
                    u1, v1 = f.loops[i][uv].uv
                    u2, v2 = f.loops[(i + 1) % len(f.loops)][uv].uv
                    area += (u1 * v2 - u2 * v1)
                    if u1 < min_u:
                        min_u = u1
                    if u1 > max_u:
                        max_u = u1
                    if v1 < min_v:
                        min_v = v1
                    if v1 > max_v:
                        max_v = v1
                total_area += abs(area) * 0.5

        if total_area <= 1e-9 or max_u <= min_u or max_v <= min_v:
            return 0.0

        bbox_area = max(1.0, (max_u - min_u) * (max_v - min_v))
        return total_area / bbox_area

    def _jitter_orientations(self, context, rng, use_sync, uv_mode, allow_rotate):
        """Perturbe l'orientation initiale des îles (0°/90°/180°/270°) avant un essai."""
        if not allow_rotate:
            return
        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            visited = set()
            for seed in bm.faces:
                if seed in visited or not self._is_face_uv_selected(seed, use_sync, uv_mode):
                    continue
                island = {seed}
                stack = [seed]
                while stack:
                    cf = stack.pop()
                    for l in cf.loops:
                        v1, v2 = l.vert, l.link_loop_next.vert
                        uv1, uv2 = l[uv].uv.to_tuple(5), l.link_loop_next[uv].uv.to_tuple(5)
                        for rl in l.edge.link_loops:
                            of = rl.face
                            if of in island or not self._is_face_uv_selected(of, use_sync, uv_mode):
                                continue
                            if {rl.vert: rl[uv].uv.to_tuple(5), rl.link_loop_next.vert: rl.link_loop_next[uv].uv.to_tuple(5)}.get(v1) == uv1:
                                island.add(of)
                                stack.append(of)
                visited.update(island)

                angle = rng.choice((0.0, math.pi * 0.5, math.pi, math.pi * 1.5))
                if angle == 0.0:
                    continue
                cos_a, sin_a = math.cos(angle), math.sin(angle)
                for f in island:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = (u * cos_a - v * sin_a, u * sin_a + v * cos_a)

            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

    def _compute_islands_td_stats(self, context, use_sync, uv_mode):
        """Calcule la Texel Density relative (sqrt(uv_area / 3d_area)) de chaque île sélectionnée."""
        islands_info = []
        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue
            bm.faces.ensure_lookup_table()

            seed_faces = {f for f in bm.faces if self._is_face_uv_selected(f, use_sync, uv_mode)}
            visited = set()
            for seed in seed_faces:
                if seed in visited:
                    continue
                island = {seed}
                stack = [seed]
                while stack:
                    cf = stack.pop()
                    for l in cf.loops:
                        v1, v2 = l.vert, l.link_loop_next.vert
                        uv1, uv2 = l[uv].uv.to_tuple(5), l.link_loop_next[uv].uv.to_tuple(5)
                        for rl in l.edge.link_loops:
                            of = rl.face
                            if of in island or of not in seed_faces:
                                continue
                            if {rl.vert: rl[uv].uv.to_tuple(5), rl.link_loop_next.vert: rl.link_loop_next[uv].uv.to_tuple(5)}.get(v1) == uv1:
                                island.add(of)
                                stack.append(of)
                visited.update(island)

                area_3d = 0.0
                area_uv = 0.0
                for f in island:
                    # Aire 3D réelle (en tenant compte du scale monde)
                    area_3d += f.calc_area()
                    # Aire UV
                    loops = f.loops
                    a_uv = 0.0
                    for i in range(len(loops)):
                        u1, v1 = loops[i][uv].uv
                        u2, v2 = loops[(i + 1) % len(loops)][uv].uv
                        a_uv += (u1 * v2 - u2 * v1)
                    area_uv += abs(a_uv) * 0.5

                td = math.sqrt(area_uv / area_3d) if area_3d > 1e-9 else 0.0
                islands_info.append({
                    "ob": ob,
                    "face_indices": [f.index for f in island],
                    "area_3d": area_3d,
                    "td": td,
                })
        return islands_info

    def _upscale_below_average_islands(self, context, base_td_map, max_upscale, frozen_keys=None, step_boost=1.25):
        """Agrandit les îles sous la TD moyenne ou sous l'aire moyenne, en ignorant celles déjà bloquées."""
        if frozen_keys is None:
            frozen_keys = set()
        use_sync = context.scene.tool_settings.use_uv_select_sync
        uv_mode = context.scene.tool_settings.uv_select_mode
        current_stats = self._compute_islands_td_stats(context, use_sync, uv_mode)
        if len(current_stats) < 2:
            return []

        total_3d = sum(item["area_3d"] for item in current_stats)
        if total_3d <= 1e-9:
            return []

        weighted_avg_td = sum(item["td"] * item["area_3d"] for item in current_stats) / total_3d
        avg_3d_area = total_3d / len(current_stats)

        grown_keys = []
        by_ob = {}
        for item in current_stats:
            if item["td"] <= 1e-7:
                continue
            key = (item["ob"].name, tuple(sorted(item["face_indices"])))
            if key in frozen_keys:
                continue

            is_below_td = item["td"] < weighted_avg_td * 0.98
            is_small_island = item["area_3d"] < avg_3d_area * 0.90

            if not (is_below_td or is_small_island):
                continue

            base_td = base_td_map.get(key, item["td"])
            cur_ratio = item["td"] / max(base_td, 1e-7)
            if cur_ratio >= max_upscale - 1e-3:
                continue

            # Si TD < moyenne, rattraper d'abord la TD moyenne ; sinon agrandir progressivement
            if is_below_td:
                factor = min(weighted_avg_td / item["td"], max_upscale / cur_ratio)
            else:
                factor = min(step_boost, max_upscale / cur_ratio)

            if factor > 1.01:
                by_ob.setdefault(item["ob"], []).append((item["face_indices"], factor))
                grown_keys.append(key)

        for ob, tasks in by_ob.items():
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            bm.faces.ensure_lookup_table()
            for face_indices, factor in tasks:
                loops = [l for idx in face_indices for l in bm.faces[idx].loops]
                if not loops:
                    continue
                cu = sum(l[uv].uv.x for l in loops) / len(loops)
                cv = sum(l[uv].uv.y for l in loops) / len(loops)
                for l in loops:
                    u, v = l[uv].uv
                    l[uv].uv = (cu + (u - cu) * factor, cv + (v - cv) * factor)
            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        return grown_keys

    def _run_single_pack_step(self, context):
        """Exécute une passe complète (pack_islands + ajustement border) et retourne le score de couverture."""
        scene = context.scene
        props = scene.pulsar_uv
        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode
        lock_identical = getattr(props, "lock_stacked", False)
        lock_diff_overlap = getattr(props, "lock_overlapping_groups", False)
        use_custom_lock = lock_identical or lock_diff_overlap
        effective_rotate = False if lock_diff_overlap else self.rotate

        if props.pack_use_pixels:
            res = int(props.pack_tex_size)
            island_uv = props.pack_island_padding / res

            if self.scale and not use_custom_lock:
                self.pre_scale_uvs_to_unit_area(context)

            bpy.ops.uv.pack_islands(
                rotate=effective_rotate,
                scale=self.scale,
                margin_method='ADD',
                margin=island_uv,
                pin=self.pin,
                merge_overlap=False,
                shape_method=self.shape_method
            )
        else:
            bpy.ops.uv.pack_islands(
                rotate=effective_rotate,
                scale=self.scale,
                margin_method=self.margin_method,
                margin=self.margin,
                pin=self.pin,
                merge_overlap=False,
                shape_method=self.shape_method
            )

        if props.pack_use_pixels and self.scale:
            res = int(props.pack_tex_size)
            border_uv = props.pack_border_padding / res
            all_u = []
            all_v = []

            for ob in context.objects_in_mode_unique_data:
                bm = bmesh.from_edit_mesh(ob.data)
                uv = bm.loops.layers.uv.verify()
                for f in bm.faces:
                    if self._is_face_uv_selected(f, use_sync, uv_mode):
                        for l in f.loops:
                            all_u.append(l[uv].uv.x)
                            all_v.append(l[uv].uv.y)

            if all_u and all_v:
                cur_min_u, cur_max_u = min(all_u), max(all_u)
                cur_min_v, cur_max_v = min(all_v), max(all_v)
                cur_w = cur_max_u - cur_min_u
                cur_h = cur_max_v - cur_min_v
                target_span = 1.0 - (2.0 * border_uv)

                if cur_w > 1e-6 and cur_h > 1e-6 and target_span > 1e-6:
                    fit_scale = min(target_span / cur_w, target_span / cur_h)
                    new_w = cur_w * fit_scale
                    new_h = cur_h * fit_scale
                    offset_u = border_uv + (target_span - new_w) * 0.5
                    offset_v = border_uv + (target_span - new_h) * 0.5

                    for ob in context.objects_in_mode_unique_data:
                        bm = bmesh.from_edit_mesh(ob.data)
                        uv = bm.loops.layers.uv.verify()
                        for f in bm.faces:
                            if self._is_face_uv_selected(f, use_sync, uv_mode):
                                for l in f.loops:
                                    l[uv].uv.x = offset_u + (l[uv].uv.x - cur_min_u) * fit_scale
                                    l[uv].uv.y = offset_v + (l[uv].uv.y - cur_min_v) * fit_scale
                        bmesh.update_edit_mesh(ob.data)

        return self._measure_packing_coverage(context, use_sync, uv_mode)

    def _init_upscale_phase(self, context):
        use_sync = context.scene.tool_settings.use_uv_select_sync
        uv_mode = context.scene.tool_settings.uv_select_mode
        stats = self._compute_islands_td_stats(context, use_sync, uv_mode)
        stats.sort(key=lambda it: (it["td"] ** 2) * it["area_3d"])
        self._upscale_candidates = stats[:-1]
        self._upscale_idx = 0
        self._upscale_base_td = {
            (it["ob"].name, tuple(sorted(it["face_indices"]))): it["td"]
            for it in stats
        }
        self._upscale_best_total = sum((it["td"] ** 2) * it["area_3d"] for it in stats)
        self._upscale_largest_td = max(stats, key=lambda x: x["area_3d"])["td"] if stats else 0.0

    def _step_upscale_candidate(self, context):
        """Teste l'agrandissement d'une seule île candidate (1 étape = 1 tick modal fluide)."""
        if self._upscale_idx >= len(self._upscale_candidates):
            return False

        target_item = self._upscale_candidates[self._upscale_idx]
        self._upscale_idx += 1

        use_sync = context.scene.tool_settings.use_uv_select_sync
        uv_mode = context.scene.tool_settings.uv_select_mode
        max_up = getattr(context.scene.pulsar_uv, "pack_max_upscale", 2.5)
        ob = target_item["ob"]
        face_indices = target_item["face_indices"]
        key = (ob.name, tuple(sorted(face_indices)))
        base_td = self._upscale_base_td.get(key, target_item["td"])

        saved_shape = self.shape_method
        if saved_shape == 'CONCAVE':
            self.shape_method = 'CONVEX'

        try:
            # Tester 2 paliers rapides : fort (1.85x) puis modéré (1.35x)
            for boost in (min(max_up, 1.85), min(max_up, 1.35)):
                if boost <= 1.02:
                    continue
                step_backup = _snapshot_uv_state(context)
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                uv = bm.loops.layers.uv.active
                bm.faces.ensure_lookup_table()

                loops = [l for idx in face_indices for l in bm.faces[idx].loops]
                if not loops:
                    break
                cu = sum(l[uv].uv.x for l in loops) / len(loops)
                cv = sum(l[uv].uv.y for l in loops) / len(loops)
                for l in loops:
                    u, v = l[uv].uv
                    l[uv].uv = (cu + (u - cu) * boost, cv + (v - cv) * boost)
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

                cov = self._run_single_pack_step(context)
                new_stats = self._compute_islands_td_stats(context, use_sync, uv_mode)
                new_total_uv = sum((it["td"] ** 2) * it["area_3d"] for it in new_stats)
                new_largest_td = max(new_stats, key=lambda x: x["area_3d"])["td"] if new_stats else 0.0
                cur_item = next(
                    (x for x in new_stats if x["ob"] == ob and tuple(sorted(x["face_indices"])) == key),
                    None,
                )
                ratio_vs_base = (cur_item["td"] / max(base_td, 1e-7)) if cur_item else 1.0

                if (
                    ratio_vs_base <= max_up + 1e-3
                    and new_largest_td >= self._upscale_largest_td * 0.82
                    and new_total_uv > self._upscale_best_total * 1.002
                ):
                    self._upscale_best_total = new_total_uv
                    self._best_coverage = max(self._best_coverage, cov)
                    self._best_snapshot = _snapshot_uv_state(context)
                    break
                else:
                    _restore_uv_state(context, step_backup)
        finally:
            self.shape_method = saved_shape

        return True

    def _finalize_packing(self, context):
        """Restaure la meilleure itération, replace les îles verrouillées et applique le décalage UDIM."""
        scene = context.scene
        use_sync = scene.tool_settings.use_uv_select_sync

        if self._best_snapshot is not None:
            _restore_uv_state(context, self._best_snapshot)

        # Passe finale de précision en mode CONCAVE si Allow Scale a modifié l'échelle
        props = context.scene.pulsar_uv
        if getattr(props, "pack_allow_upscale", False) and self.shape_method == 'CONCAVE' and self._best_snapshot is not None:
            _restore_uv_state(context, self._best_snapshot)
            final_cov = self._run_single_pack_step(context)
            if final_cov >= self._best_coverage * 0.98:
                self._best_coverage = final_cov
                self._best_snapshot = _snapshot_uv_state(context)
            else:
                _restore_uv_state(context, self._best_snapshot)

        if self._locked_groups:
            for group in self._locked_groups:
                master = group[0]
                m_bm = bmesh.from_edit_mesh(master["ob"].data)
                m_uv = m_bm.loops.layers.uv.verify()
                m_bm.faces.ensure_lookup_table()

                sample_loops = [l for idx in master["face_indices"] for l in m_bm.faces[idx].loops]
                post_p0 = sample_loops[0][m_uv].uv.copy()
                pre_p0 = master["pre_p0"]
                pre_vec = master["pre_vec"]

                best_idx = max(range(len(sample_loops)), key=lambda i: (sample_loops[i][m_uv].uv - post_p0).length)
                post_p1 = sample_loops[best_idx][m_uv].uv.copy()
                post_vec = post_p1 - post_p0

                if pre_vec.length > 1e-7 and post_vec.length > 1e-7:
                    scale_ratio = post_vec.length / pre_vec.length
                    angle_delta = math.atan2(post_vec.y, post_vec.x) - math.atan2(pre_vec.y, pre_vec.x)
                else:
                    scale_ratio = 1.0
                    angle_delta = 0.0

                cos_a = math.cos(angle_delta)
                sin_a = math.sin(angle_delta)

                for slave in group[1:]:
                    s_bm = bmesh.from_edit_mesh(slave["ob"].data)
                    s_uv = s_bm.loops.layers.uv.verify()
                    s_bm.faces.ensure_lookup_table()

                    for idx in slave["face_indices"]:
                        f = s_bm.faces[idx]
                        for l in f.loops:
                            rel = (l[s_uv].uv - pre_p0) * scale_ratio
                            rx = rel.x * cos_a - rel.y * sin_a
                            ry = rel.x * sin_a + rel.y * cos_a
                            l[s_uv].uv = (post_p0.x + rx, post_p0.y + ry)

                        if use_sync:
                            f.select = True
                        else:
                            f.uv_select_set(True)
                            for l in f.loops:
                                l.uv_select_edge_set(True)
                                l.uv_select_vert_set(True)

            for ob in context.objects_in_mode_unique_data:
                bm = bmesh.from_edit_mesh(ob.data)
                if use_sync:
                    bm.select_flush_mode()
                else:
                    bm.uv_select_flush_mode()
                bmesh.update_edit_mesh(ob.data)

        if self._udim_offset_u != 0 or self._udim_offset_v != 0:
            bpy.ops.transform.translate(value=(self._udim_offset_u, self._udim_offset_v, 0))

        
        bpy.ops.ed.undo_push(message="Pack UVs")
        if context.area:
            context.area.header_text_set(None)
        if context.workspace:
            context.workspace.status_text_set(None)
        self.report({'INFO'}, f"Packed UVs ({self._num_iters} iter, coverage: {self._best_coverage * 100:.1f}%)")
                

    def _prepare_packing_state(self, context):
        scene = context.scene
        space_data = context.space_data
        props = scene.pulsar_uv
        use_sync = scene.tool_settings.use_uv_select_sync

        lock_identical = getattr(props, "lock_stacked", False)
        lock_diff_overlap = getattr(props, "lock_overlapping_groups", False)
        use_custom_lock = lock_identical or lock_diff_overlap
        effective_rotate = False if lock_diff_overlap else self.rotate

        if self.use_seed and not use_custom_lock:
            if not use_sync:
                bpy.ops.uv.pulsar_randomize_islands(
                    seed=self.seed,
                    translate_limit=10,
                    angle_limit=360 if self.rotate else 0
                )
            else:
                self.report({'INFO'}, "Need to disable UV Sync")
                return False

        self._locked_groups = []
        if use_custom_lock:
            islands = self.get_selected_uv_islands_data(context)
            raw_groups = self.group_islands(islands, identical_only=lock_identical)
            self._locked_groups = [g for g in raw_groups if len(g) > 1]

            if not self._locked_groups:
                if lock_identical:
                    self.report({'ERROR'}, "No identical stacked UV islands found")
                else:
                    self.report({'ERROR'}, "No overlapping UV islands found")
                return False

            for group in self._locked_groups:
                for slave in group[1:]:
                    bm = bmesh.from_edit_mesh(slave["ob"].data)
                    bm.faces.ensure_lookup_table()
                    for idx in slave["face_indices"]:
                        f = bm.faces[idx]
                        if use_sync:
                            f.select = False
                        else:
                            f.uv_select_set(False)
                            for l in f.loops:
                                l.uv_select_edge_set(False)
                                l.uv_select_vert_set(False)

            for ob in context.objects_in_mode_unique_data:
                bm = bmesh.from_edit_mesh(ob.data)
                if use_sync:
                    bm.select_flush_mode()
                else:
                    bm.uv_select_flush_mode()
                bmesh.update_edit_mesh(ob.data)

            for group in self._locked_groups:
                master = group[0]
                bm = bmesh.from_edit_mesh(master["ob"].data)
                uv = bm.loops.layers.uv.verify()
                bm.faces.ensure_lookup_table()

                sample_loops = [l for idx in master["face_indices"] for l in bm.faces[idx].loops]
                p0 = sample_loops[0][uv].uv.copy()
                p1 = max((l[uv].uv for l in sample_loops), key=lambda p: (p - p0).length).copy()
                master["pre_p0"] = p0
                master["pre_vec"] = p1 - p0

        cursor_position = tuple(space_data.cursor_location)
        self._udim_offset_u = floor(cursor_position[0])
        self._udim_offset_v = floor(cursor_position[1])

        if props.pack_use_pixels:
            res = int(props.pack_tex_size)
            border_uv = props.pack_border_padding / res
            if border_uv >= 0.45:
                self.report({'WARNING'}, "Border padding is too large for this texture resolution")
                return False

        self._num_iters = max(1, self.iterations) if effective_rotate else 1
        self._current_iter = 0
        self._cancel_snapshot = _snapshot_uv_state(context)

        # Si Allow Scale est coché : égaliser d'abord les îles dont la TD est sous la référence
        if getattr(props, "pack_allow_upscale", False):
            use_sync = context.scene.tool_settings.use_uv_select_sync
            uv_mode = context.scene.tool_settings.uv_select_mode
            max_up = getattr(props, "pack_max_upscale", 2.5)
            stats = self._compute_islands_td_stats(context, use_sync, uv_mode)
            if len(stats) >= 2:
                largest_island = max(stats, key=lambda x: x["area_3d"])
                ref_td = largest_island["td"]
                if ref_td > 1e-7:
                    by_ob = {}
                    for item in stats:
                        if 1e-7 < item["td"] < ref_td * 0.98:
                            factor = min(ref_td / item["td"], max_up)
                            if factor > 1.01:
                                by_ob.setdefault(item["ob"], []).append((item["face_indices"], factor))
                    for ob, tasks in by_ob.items():
                        me = ob.data
                        bm = bmesh.from_edit_mesh(me)
                        uv = bm.loops.layers.uv.active
                        bm.faces.ensure_lookup_table()
                        for face_indices, factor in tasks:
                            loops = [l for idx in face_indices for l in bm.faces[idx].loops]
                            if not loops:
                                continue
                            cu = sum(l[uv].uv.x for l in loops) / len(loops)
                            cv = sum(l[uv].uv.y for l in loops) / len(loops)
                            for l in loops:
                                u, v = l[uv].uv
                                l[uv].uv = (cu + (u - cu) * factor, cv + (v - cv) * factor)
                        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        # Prendre le snapshot APRÈS l'égalisation Allow Scale pour que toutes les itérations le conservent !
        self._base_snapshot = _snapshot_uv_state(context)
        self._best_snapshot = None
        self._best_coverage = -1.0
        self._rng = random.Random(self.seed if self.use_seed else 1337)
        self._effective_rotate = effective_rotate
        return True

    def execute(self, context):
        if not self._prepare_packing_state(context):
            return {'CANCELLED'}

        use_sync = context.tool_settings.use_uv_select_sync
        uv_mode = context.tool_settings.uv_select_mode

        for it in range(self._num_iters):
            if it > 0:
                _restore_uv_state(context, self._base_snapshot)
                self._jitter_orientations(context, self._rng, use_sync, uv_mode, allow_rotate=self._effective_rotate)
            cov = self._run_single_pack_step(context)
            if cov > self._best_coverage:
                self._best_coverage = cov
                self._best_snapshot = _snapshot_uv_state(context)

        self._finalize_packing(context)
        return {'FINISHED'}

    def invoke(self, context, event):
        if not self._prepare_packing_state(context):
            return {'CANCELLED'}

        if self._num_iters <= 1:
            cov = self._run_single_pack_step(context)
            self._best_coverage = cov
            self._best_snapshot = _snapshot_uv_state(context)
            self._finalize_packing(context)
            return {'FINISHED'}

        self._phase = "PACK"
        self._upscale_candidates = []
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.005, window=context.window)
        self._update_progress_ui(context, 0, self._num_iters)
        wm.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'ESC':
            self._cleanup_modal(context)
            _restore_uv_state(context, self._cancel_snapshot)
            self.report({'WARNING'}, "Packing cancelled")
            return {'CANCELLED'}

        if event.type == 'TIMER':
            use_sync = context.tool_settings.use_uv_select_sync
            uv_mode = context.tool_settings.uv_select_mode

            if self._phase == "PACK":
                if self._current_iter < self._num_iters:
                    if self._current_iter > 0:
                        _restore_uv_state(context, self._base_snapshot)
                        self._jitter_orientations(
                            context, self._rng, use_sync, uv_mode, allow_rotate=self._effective_rotate
                        )
                    cov = self._run_single_pack_step(context)
                    if cov > self._best_coverage:
                        self._best_coverage = cov
                        self._best_snapshot = _snapshot_uv_state(context)

                    self._current_iter += 1
                    self._update_progress_ui(context, self._current_iter, self._num_iters, label="Packing UVs")
                    return {'RUNNING_MODAL'}

                props = context.scene.pulsar_uv
                if getattr(props, "pack_allow_upscale", False) and not self._locked_groups:
                    if self._best_snapshot is not None:
                        _restore_uv_state(context, self._best_snapshot)
                    self._init_upscale_phase(context)
                    if self._upscale_candidates:
                        self._phase = "UPSCALE"
                        self._update_progress_ui(context, 0, len(self._upscale_candidates), label="Optimizing Scale")
                        return {'RUNNING_MODAL'}

            elif self._phase == "UPSCALE":
                if self._step_upscale_candidate(context):
                    self._update_progress_ui(
                        context, self._upscale_idx, len(self._upscale_candidates), label="Optimizing Scale"
                    )
                    return {'RUNNING_MODAL'}

            self._cleanup_modal(context)
            self._finalize_packing(context)
            return {'FINISHED'}

        return {'RUNNING_MODAL'}

    def _cleanup_modal(self, context):
        wm = context.window_manager
        if getattr(self, "_timer", None) is not None:
            wm.event_timer_remove(self._timer)
            self._timer = None
        if context.area:
            context.area.header_text_set(None)
        if context.workspace:
            context.workspace.status_text_set(None)

    def _update_progress_ui(self, context, current, total, label="Packing UVs"):
        pct = int(round((current / max(1, total)) * 100))
        filled = int(round((pct / 100.0) * 16))
        bar = "█" * filled + "░" * (16 - filled)
        msg = f"{label}: [{bar}] {pct}%  (Best coverage: {self._best_coverage * 100:.1f}%) — ESC to cancel"
        if context.area:
            context.area.header_text_set(msg)
            context.area.tag_redraw()
        if context.workspace:
            context.workspace.status_text_set(msg)
