import math
from math import floor
import bpy
import bmesh
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
import random
from bpy.types import Operator
from bpy.props import (
    BoolProperty,
    FloatProperty,
    IntProperty,
    EnumProperty
)
from .uv_clusters import CLUSTER_LAYER_NAME
from .udim_manager import update_uv_editor_grid_tiles

#UDIM
def _tile_to_offset(tile_num):
    idx = max(0, tile_num - 1)
    return idx % 10, idx // 10

def _rasterize_triangles(tris, res_u, res_v, min_u, min_v, scale):
    """Rastérise une liste de triangles 2D [(p0, p1, p2), ...] dans un masque booléen NumPy (res_v, res_u)."""
    mask = np.zeros((res_v, res_u), dtype=bool)
    if not tris:
        return mask

    ys, xs = np.mgrid[0:res_v, 0:res_u]
    px = xs.astype(np.float64) + 0.5
    py = ys.astype(np.float64) + 0.5

    for p0, p1, p2 in tris:
        x0 = (p0[0] - min_u) * scale
        y0 = (p0[1] - min_v) * scale
        x1 = (p1[0] - min_u) * scale
        y1 = (p1[1] - min_v) * scale
        x2 = (p2[0] - min_u) * scale
        y2 = (p2[1] - min_v) * scale

        bx0 = max(0, int(math.floor(min(x0, x1, x2))))
        bx1 = min(res_u, int(math.ceil(max(x0, x1, x2))) + 1)
        by0 = max(0, int(math.floor(min(y0, y1, y2))))
        by1 = min(res_v, int(math.ceil(max(y0, y1, y2))) + 1)
        if bx1 <= bx0 or by1 <= by0:
            continue

        sub_x = px[by0:by1, bx0:bx1]
        sub_y = py[by0:by1, bx0:bx1]

        e0 = (x1 - x0) * (sub_y - y0) - (y1 - y0) * (sub_x - x0)
        e1 = (x2 - x1) * (sub_y - y1) - (y2 - y1) * (sub_x - x1)
        e2 = (x0 - x2) * (sub_y - y2) - (y0 - y2) * (sub_x - x2)

        inside = ((e0 >= -1e-6) & (e1 >= -1e-6) & (e2 >= -1e-6)) | (
            (e0 <= 1e-6) & (e1 <= 1e-6) & (e2 <= 1e-6)
        )
        mask[by0:by1, bx0:bx1] |= inside

    return mask


def _dilate_mask_fast(mask, pad_px):
    """Dilatation morphologique rapide via FFT 2D (complexité constante quelle que soit la taille de pad_px)."""
    if pad_px <= 0:
        return mask
    h, w = mask.shape
    ky, kx = np.ogrid[-pad_px:pad_px + 1, -pad_px:pad_px + 1]
    selem = ((kx * kx + ky * ky) <= ((pad_px + 0.35) ** 2)).astype(np.float64)
    fh = h + 2 * pad_px
    fw = w + 2 * pad_px
    a = np.zeros((fh, fw), dtype=np.float64)
    b = np.zeros((fh, fw), dtype=np.float64)
    a[:h, :w] = mask.astype(np.float64)
    b[:selem.shape[0], :selem.shape[1]] = selem
    conv = np.fft.irfft2(np.fft.rfft2(a) * np.fft.rfft2(b), s=(fh, fw))
    return conv[pad_px:pad_px + h, pad_px:pad_px + w] > 0.25

def _find_valid_positions_fft(canvas_fft, grid_h, grid_w, mask):
    """Calcule en une seule FFT 2D toutes les positions (gy, gx) sans collision sur la grille."""
    mh, mw = mask.shape
    vh = grid_h - mh + 1
    vw = grid_w - mw + 1
    if vh <= 0 or vw <= 0:
        return np.zeros((0, 0), dtype=bool)

    mask_f = np.zeros((grid_h, grid_w), dtype=np.float64)
    # Inverser le masque pour la corrélation croisée via FFT
    mask_f[:mh, :mw] = mask[::-1, ::-1].astype(np.float64)
    corr = np.fft.irfft2(canvas_fft * np.fft.rfft2(mask_f), s=(grid_h, grid_w))
    # Les indices valides commencent à (mh - 1, mw - 1)
    overlap = corr[mh - 1:mh - 1 + vh, mw - 1:mw - 1 + vw]
    return overlap < 0.25

def _compute_best_orthogonal_angle(tris, center):
    """Trouve l'angle exact (entre -45° et +45°) qui minimise l'aire de la bounding box (redresse les îles inclinées)."""
    if not tris:
        return 0.0
    pts = np.array([p for t in tris for p in t], dtype=np.float64)
    cx, cy = center
    dx = pts[:, 0] - cx
    dy = pts[:, 1] - cy

    # Balayage vectorisé de -45° à +45° par pas de 0.5° (180 angles calculés d'un coup en NumPy)
    cand_angles = np.deg2rad(np.linspace(-45.0, 45.0, 181))
    cos_a = np.cos(cand_angles)[:, None]
    sin_a = np.sin(cand_angles)[:, None]

    rx = dx[None, :] * cos_a - dy[None, :] * sin_a
    ry = dx[None, :] * sin_a + dy[None, :] * cos_a
    areas = (rx.max(axis=1) - rx.min(axis=1)) * (ry.max(axis=1) - ry.min(axis=1))

    best_idx = int(np.argmin(areas))
    return float(cand_angles[best_idx])


class UdimPacking(Operator):
    bl_idname = "uv.pulsar_udim_packing"
    bl_label = "Pack UVs"
    bl_description = "Pack UV islands deterministically with strict UV Cluster locking and pixel padding"
    bl_options = {'REGISTER', 'UNDO'}

    shape_method: EnumProperty(
        name="Shape Method",
        items=[
            ("CONVEX", "Convex", "Fast packing using convex hull"),
            ("AABB", "AABB", "Fastest packing using bounding boxes"),
            ("CONCAVE", "Concave", "Exact concave shape packing"),
        ],
        default="CONCAVE"
    )
    iterations: IntProperty(
        name="Iterations",
        description="Number of rotation/placement search passes to maximize UV space usage",
        default=6,
        min=1,
        max=64,
    )
    use_seed: BoolProperty(
        name="Use Random Seed",
        description="Randomize island order/rotation search with a seed",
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
            ("FRACTION", "Fraction", "Specify a precise fraction of final UV output"),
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
        description="Lock Pinned Islands",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return True
        if context.mode == 'OBJECT':
            scene = context.scene
            props = getattr(scene, "pulsar_uv", None)
            udim_groups = getattr(scene, "pulsar_udim_groups", [])
            if props and getattr(props, "pack_by_udims", False) and len(udim_groups) > 0:
                return True
            return any(obj.type == 'MESH' for obj in context.selected_objects)
        return False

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

    def get_selected_uv_islands_data(self, context):
        """Récupère toutes les îles UV sélectionnées avec leur bbox, aire 3D/UV et triangles."""
        uv_mode = context.scene.tool_settings.uv_select_mode
        use_sync = context.scene.tool_settings.use_uv_select_sync
        all_islands = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()
            pin_layer = bm.loops.layers.bool.get(".pin_uv")

            seed_faces = {f for f in bm.faces if self._is_face_uv_selected(f, use_sync, uv_mode)}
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
                area_3d = 0.0
                is_pinned = False
                triangles = []

                for f in island:
                    area_3d += f.calc_area()
                    loops = f.loops
                    n = len(loops)
                    if pin_layer is not None and any(l[pin_layer] for l in loops):
                        is_pinned = True
                    for i in range(n):
                        u1, v1 = loops[i][uv].uv
                        u2, v2 = loops[(i + 1) % n][uv].uv
                        u_vals.append(u1)
                        v_vals.append(v1)
                        unique_uvs.add((round(u1, 4), round(v1, 4)))
                        uv_area += (u1 * v2 - u2 * v1)
                    if n >= 3:
                        p0 = (loops[0][uv].uv.x, loops[0][uv].uv.y)
                        for i in range(1, n - 1):
                            p1 = (loops[i][uv].uv.x, loops[i][uv].uv.y)
                            p2 = (loops[i + 1][uv].uv.x, loops[i + 1][uv].uv.y)
                            triangles.append((p0, p1, p2))

                if not u_vals:
                    continue

                min_u, max_u = min(u_vals), max(u_vals)
                min_v, max_v = min(v_vals), max(v_vals)
                abs_uv_area = abs(uv_area) * 0.5
                vert_degrees = tuple(sorted(len(f.loops) for f in island))
                td = math.sqrt(abs_uv_area / area_3d) if area_3d > 1e-9 else 0.0

                all_islands.append({
                    "ob": ob,
                    "face_indices": [f.index for f in island],
                    "bbox": (min_u, min_v, max_u, max_v),
                    "area": (max_u - min_u) * (max_v - min_v),
                    "uv_area": abs_uv_area,
                    "area_3d": area_3d,
                    "td": td,
                    "is_pinned": is_pinned,
                    "topo_sig": (len(island), vert_degrees, len(unique_uvs)),
                    "uv_points": sorted(unique_uvs),
                    "triangles": triangles,
                })

        return all_islands

    def _segments_intersect(self, a1, a2, b1, b2):
        def ccw(p1, p2, p3):
            return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])
        d1 = ccw(a1, a2, b1)
        d2 = ccw(a1, a2, b2)
        d3 = ccw(b1, b2, a1)
        d4 = ccw(b1, b2, a2)
        return ((d1 > 1e-9 and d2 < -1e-9) or (d1 < -1e-9 and d2 > 1e-9)) and (
            (d3 > 1e-9 and d4 < -1e-9) or (d3 < -1e-9 and d4 > 1e-9)
        )

    def _point_in_tri(self, pt, t0, t1, t2):
        denom = (t1[1] - t2[1]) * (t0[0] - t2[0]) + (t2[0] - t1[0]) * (t0[1] - t2[1])
        if abs(denom) < 1e-12:
            return False
        w0 = ((t1[1] - t2[1]) * (pt[0] - t2[0]) + (t2[0] - t1[0]) * (pt[1] - t2[1])) / denom
        w1 = ((t2[1] - t0[1]) * (pt[0] - t2[0]) + (t0[0] - t2[0]) * (pt[1] - t2[1])) / denom
        w2 = 1.0 - w0 - w1
        return (w0 > 1e-5) and (w1 > 1e-5) and (w2 > 1e-5)

    def islands_actually_overlap(self, isl_a, isl_b):
        a_min_u, a_min_v, a_max_u, a_max_v = isl_a["bbox"]
        b_min_u, b_min_v, b_max_u, b_max_v = isl_b["bbox"]
        if (
            a_max_u <= b_min_u + 1e-5
            or a_min_u >= b_max_u - 1e-5
            or a_max_v <= b_min_v + 1e-5
            or a_min_v >= b_max_v - 1e-5
        ):
            return False

        for ta0, ta1, ta2 in isl_a["triangles"]:
            for tb0, tb1, tb2 in isl_b["triangles"]:
                if (
                    self._point_in_tri(ta0, tb0, tb1, tb2)
                    or self._point_in_tri(ta1, tb0, tb1, tb2)
                    or self._point_in_tri(ta2, tb0, tb1, tb2)
                    or self._point_in_tri(tb0, ta0, ta1, ta2)
                    or self._point_in_tri(tb1, ta0, ta1, ta2)
                    or self._point_in_tri(tb2, ta0, ta1, ta2)
                ):
                    return True
                for ea0, ea1 in ((ta0, ta1), (ta1, ta2), (ta2, ta0)):
                    for eb0, eb1 in ((tb0, tb1), (tb1, tb2), (tb2, tb0)):
                        if self._segments_intersect(ea0, ea1, eb0, eb1):
                            return True
        return False

    def are_islands_identical_and_stacked(self, isl_a, isl_b, tol=0.005):
        if isl_a["topo_sig"] != isl_b["topo_sig"]:
            return False
        for ca, cb in zip(isl_a["bbox"], isl_b["bbox"]):
            if abs(ca - cb) > tol:
                return False
        max_area = max(isl_a["uv_area"], isl_b["uv_area"], 1e-7)
        if abs(isl_a["uv_area"] - isl_b["uv_area"]) / max_area > 0.02:
            return False
        pts_a = isl_a["uv_points"]
        tol_sq = tol * tol
        for pb_u, pb_v in isl_b["uv_points"]:
            if not any((pa_u - pb_u) ** 2 + (pa_v - pb_v) ** 2 <= tol_sq for pa_u, pa_v in pts_a):
                return False
        return True

    def group_islands(self, islands, identical_only=False):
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
                    match = (
                        self.are_islands_identical_and_stacked(islands[curr], islands[j])
                        if identical_only
                        else self.islands_actually_overlap(islands[curr], islands[j])
                    )
                    if match:
                        visited[j] = True
                        group.append(j)
                        stack.append(j)
            groups.append([islands[idx] for idx in group])
        return groups

    def _build_pack_units(self, context, islands):
        """Regroupe les îles en unités de packing rigides (chaque cluster ou groupe verrouillé = 1 unité)."""
        props = context.scene.pulsar_uv
        lock_identical = getattr(props, "lock_stacked", False)
        lock_diff_overlap = getattr(props, "lock_overlapping_groups", False)
        lock_clusters = getattr(props, "pack_lock_uv_clusters", False) or getattr(props, "lock_uv_clusters", False)

        used_keys = set()
        units = []

        if lock_clusters:
            clusters_by_key = {}
            for isl in islands:
                ob = isl["ob"]
                bm = bmesh.from_edit_mesh(ob.data)
                layer = bm.faces.layers.int.get(CLUSTER_LAYER_NAME)
                if layer is None:
                    continue
                bm.faces.ensure_lookup_table()
                c_ids = {bm.faces[idx][layer] for idx in isl["face_indices"] if bm.faces[idx][layer] > 0}
                if c_ids:
                    cid = next(iter(c_ids))
                    clusters_by_key.setdefault((ob.name, cid), []).append(isl)

            for key, grp in clusters_by_key.items():
                if grp:
                    units.append({"islands": grp, "is_locked_group": len(grp) > 1})
                    for it in grp:
                        used_keys.add((it["ob"].name, tuple(sorted(it["face_indices"]))))

        remaining = [
            isl for isl in islands
            if (isl["ob"].name, tuple(sorted(isl["face_indices"]))) not in used_keys
        ]
        if lock_identical or lock_diff_overlap:
            raw_groups = self.group_islands(remaining, identical_only=lock_identical)
            for grp in raw_groups:
                units.append({"islands": grp, "is_locked_group": len(grp) > 1})
        else:
            for isl in remaining:
                units.append({"islands": [isl], "is_locked_group": False})

        for unit in units:
            all_tris = []
            tot_uv_area = 0.0
            tot_3d_area = 0.0
            pinned = False
            for isl in unit["islands"]:
                all_tris.extend(isl["triangles"])
                tot_uv_area += isl["uv_area"]
                tot_3d_area += isl["area_3d"]
                if isl["is_pinned"]:
                    pinned = True

            xs = [p[0] for t in all_tris for p in t]
            ys = [p[1] for t in all_tris for p in t]
            min_u, max_u = min(xs), max(xs)
            min_v, max_v = min(ys), max(ys)
            unit["triangles"] = all_tris
            unit["bbox"] = (min_u, min_v, max_u, max_v)
            unit["center"] = ((min_u + max_u) * 0.5, (min_v + max_v) * 0.5)
            unit["uv_area"] = tot_uv_area
            unit["area_3d"] = tot_3d_area
            unit["td"] = math.sqrt(tot_uv_area / tot_3d_area) if tot_3d_area > 1e-9 else 0.0
            unit["is_pinned"] = pinned
            unit["scale_mult"] = 1.0

        return units

    def _transform_tris(self, tris, center, angle_rad, scale_mult):
        cx, cy = center
        cos_a = math.cos(angle_rad)
        sin_a = math.sin(angle_rad)
        out = []
        for p0, p1, p2 in tris:
            t_pts = []
            for px, py in (p0, p1, p2):
                dx = (px - cx) * scale_mult
                dy = (py - cy) * scale_mult
                t_pts.append((dx * cos_a - dy * sin_a, dx * sin_a + dy * cos_a))
            out.append((t_pts[0], t_pts[1], t_pts[2]))
        return out

    def _build_unit_masks_cache(self, units, grid_res, pad_px, px_per_uv, allow_rotate):
        """Pré-calcule une seule fois les masques rastérisés et dilatés pour toutes les itérations."""
        allow_diagonal = getattr(bpy.context.scene.pulsar_uv, "pack_allow_diagonal", False)
        if not allow_rotate:
            angles = (0.0,)
        elif allow_diagonal:
            angles = (
                0.0,
                math.pi / 6.0,
                math.pi / 4.0,
                math.pi / 3.0,
                math.pi * 0.5,
                math.pi * 2.0 / 3.0,
                math.pi * 0.75,
                math.pi * 5.0 / 6.0,
                math.pi,
                math.pi * 1.5,
            )
        else:
            angles = (0.0, math.pi * 0.5, math.pi, math.pi * 1.5)

        cache = []
        for unit in units:
            unit_entries = []
            if self.pin and unit["is_pinned"]:
                test_angles = (0.0,)
            else:
                base_align = _compute_best_orthogonal_angle(unit["triangles"], unit["center"]) if allow_rotate else 0.0
                raw_angles = [base_align + a for a in angles]
                if allow_diagonal and abs(base_align) > 1e-4:
                    raw_angles.extend(angles)
                test_angles = []
                for a in raw_angles:
                    norm_a = a % (2.0 * math.pi)
                    if not any(abs(norm_a - (existing % (2.0 * math.pi))) < 1e-3 for existing in test_angles):
                        test_angles.append(a)

            for ang in test_angles:
                r_tris = self._transform_tris(unit["triangles"], unit["center"], ang, unit["scale_mult"])
                xs = [p[0] for t in r_tris for p in t]
                ys = [p[1] for t in r_tris for p in t]
                r_min_u, r_max_u = min(xs), max(xs)
                r_min_v, r_max_v = min(ys), max(ys)

                ru = max(2, int(math.ceil((r_max_u - r_min_u) * px_per_uv)))
                rv = max(2, int(math.ceil((r_max_v - r_min_v) * px_per_uv)))
                if ru + 2 * pad_px >= grid_res or rv + 2 * pad_px >= grid_res:
                    continue

                if self.shape_method == 'AABB':
                    raw_mask = np.ones((rv, ru), dtype=bool)
                else:
                    raw_mask = _rasterize_triangles(r_tris, ru, rv, r_min_u, r_min_v, px_per_uv)

                if pad_px > 0:
                    expanded = np.pad(raw_mask, pad_px, mode='constant', constant_values=False)
                    occ_mask = _dilate_mask_fast(expanded, pad_px)
                else:
                    occ_mask = raw_mask

                unit_entries.append((ang, r_min_u, r_min_v, ru, rv, raw_mask, occ_mask))

            cache.append(unit_entries)
        return cache

    def _pack_units_fft(self, units, masks_cache, grid_res, pad_px, px_per_uv, border_uv, rng, order_indices):
        """Place toutes les unités sur la grille NumPy à partir du cache pré-calculé."""
        span_uv = max(1.0 - 2.0 * border_uv, 1e-5)
        canvas = np.zeros((grid_res, grid_res), dtype=bool)
        placements = [None] * len(units)
        cur_max_x = 0
        cur_max_y = 0

        for idx in order_indices:
            unit = units[idx]
            entries = masks_cache[idx]
            if not entries:
                return None

            if self.pin and unit["is_pinned"]:
                ang, r_min_u, r_min_v, ru, rv, raw_mask, occ_mask = entries[0]
                min_u, min_v = unit["bbox"][0], unit["bbox"][1]
                gx = max(0, min(grid_res - ru - pad_px, int(round((min_u - border_uv) * px_per_uv))))
                gy = max(0, min(grid_res - rv - pad_px, int(round((min_v - border_uv) * px_per_uv))))
                canvas[gy:gy + rv, gx:gx + ru] |= raw_mask
                cur_max_x = max(cur_max_x, gx + ru + pad_px)
                cur_max_y = max(cur_max_y, gy + rv + pad_px)
                placements[idx] = {
                    "angle": 0.0,
                    "scale_mult": 1.0,
                    "rot_min_u": r_min_u,
                    "rot_min_v": r_min_v,
                    "gx": gx,
                    "gy": gy,
                    "px_per_uv": px_per_uv,
                }
                continue

            canvas_fft = np.fft.rfft2(canvas.astype(np.float64))
            best_choice = None
            best_score = (float("inf"), float("inf"), float("inf"))

            test_entries = list(entries)
            if rng is not None and len(test_entries) > 4:
                rng.shuffle(test_entries)

            for ang, r_min_u, r_min_v, ru, rv, raw_mask, occ_mask in test_entries:
                eff_ru = ru + 2 * pad_px
                eff_rv = rv + 2 * pad_px
                valid = _find_valid_positions_fft(canvas_fft, grid_res, grid_res, occ_mask)
                vy, vx = np.nonzero(valid)
                if vy.size == 0:
                    continue

                new_mx = np.maximum(cur_max_x, vx + eff_ru)
                new_my = np.maximum(cur_max_y, vy + eff_rv)
                sides = np.maximum(new_mx, new_my)
                areas = new_mx * new_my
                ties = vy + vx

                min_side = int(sides.min())
                cand_idx = np.nonzero(sides == min_side)[0]
                best_local = cand_idx[np.lexsort((ties[cand_idx], areas[cand_idx]))[0]]

                fx = int(vx[best_local])
                fy = int(vy[best_local])
                score = (int(sides[best_local]), int(areas[best_local]), int(ties[best_local]))

                if score < best_score:
                    best_score = score
                    best_choice = (fx, fy, ru, rv, raw_mask, ang, r_min_u, r_min_v)

            if best_choice is None:
                return None

            fx, fy, ru, rv, raw_mask, ang, r_min_u, r_min_v = best_choice
            canvas[fy + pad_px:fy + pad_px + rv, fx + pad_px:fx + pad_px + ru] |= raw_mask
            cur_max_x = max(cur_max_x, fx + ru + 2 * pad_px)
            cur_max_y = max(cur_max_y, fy + rv + 2 * pad_px)
            placements[idx] = {
                "angle": ang,
                "scale_mult": unit["scale_mult"],
                "rot_min_u": r_min_u,
                "rot_min_v": r_min_v,
                "gx": fx + pad_px,
                "gy": fy + pad_px,
                "px_per_uv": px_per_uv,
            }

        placed_bounds = []
        for idx, unit in enumerate(units):
            pl = placements[idx]
            r_tris = self._transform_tris(unit["triangles"], unit["center"], pl["angle"], pl["scale_mult"])
            off_u = pl["gx"] / pl["px_per_uv"] - pl["rot_min_u"]
            off_v = pl["gy"] / pl["px_per_uv"] - pl["rot_min_v"]
            xs = [p[0] + off_u for t in r_tris for p in t]
            ys = [p[1] + off_v for t in r_tris for p in t]
            placed_bounds.append((min(xs), min(ys), max(xs), max(ys)))

        all_min_u = min(b[0] for b in placed_bounds)
        all_min_v = min(b[1] for b in placed_bounds)
        all_max_u = max(b[2] for b in placed_bounds)
        all_max_v = max(b[3] for b in placed_bounds)
        tot_w = max(all_max_u - all_min_u, 1e-6)
        tot_h = max(all_max_v - all_min_v, 1e-6)

        fit_s = min(span_uv / tot_w, span_uv / tot_h) if self.scale else 1.0
        final_off_u = border_uv + (span_uv - tot_w * fit_s) * 0.5 - all_min_u * fit_s
        final_off_v = border_uv + (span_uv - tot_h * fit_s) * 0.5 - all_min_v * fit_s
        final_area = sum(u["uv_area"] * ((u["scale_mult"] * fit_s) ** 2) for u in units)

        return {
            "placements": placements,
            "fit_scale": fit_s,
            "final_off_u": final_off_u,
            "final_off_v": final_off_v,
            "coverage": final_area,
        }

    def _solve_and_apply_for_islands(self, context, islands, udim_u, udim_v):
        """Résout le packing FFT pour un sous-ensemble d'îles et l'applique sur la tile (udim_u, udim_v)."""
        props = context.scene.pulsar_uv
        units = self._build_pack_units(context, islands)
        if not units:
            return None

        lock_identical = getattr(props, "lock_stacked", False)
        lock_diff_overlap = getattr(props, "lock_overlapping_groups", False)
        lock_clusters = getattr(props, "pack_lock_uv_clusters", False) or getattr(props, "lock_uv_clusters", False)

        if (lock_identical or lock_diff_overlap) and not lock_clusters:
            if not any(u["is_locked_group"] for u in units):
                return "LOCK_ERROR"

        if getattr(props, "pack_allow_upscale", False) and len(units) >= 2:
            max_up = getattr(props, "pack_max_upscale", 2.5)
            largest_u = max(units, key=lambda u: u["area_3d"])
            ref_td = largest_u["td"]
            if ref_td > 1e-7:
                for u in units:
                    if u["is_locked_group"]:
                        continue
                    if 1e-7 < u["td"] < ref_td * 0.98:
                        u["scale_mult"] = min(ref_td / u["td"], max_up)

        res = int(props.pack_tex_size) if props.pack_use_pixels else 1024
        island_uv = (props.pack_island_padding / res) if props.pack_use_pixels else self.margin
        border_uv = (props.pack_border_padding / res) if props.pack_use_pixels else 0.0

        if border_uv >= 0.45:
            return "BORDER_ERROR"

        total_uv_area = sum(u["uv_area"] * (u["scale_mult"] ** 2) for u in units)
        if total_uv_area <= 1e-12:
            return None

        base_order = sorted(
            range(len(units)),
            key=lambda i: units[i]["uv_area"] * (units[i]["scale_mult"] ** 2),
            reverse=True,
        )

        span_uv = max(1.0 - 2.0 * border_uv, 1e-5)
        est_fit_scale = math.sqrt((span_uv * span_uv * 0.60) / total_uv_area) if self.scale else 1.0
        est_side = span_uv / max(est_fit_scale, 1e-6)

        grid_res = 224
        px_per_uv = (grid_res * 0.84) / max(est_side, 1e-6)
        pad_px = max(1, int(round((island_uv / span_uv) * (grid_res * 0.88)))) if island_uv > 1e-7 else 0

        masks_cache = self._build_unit_masks_cache(units, grid_res, pad_px, px_per_uv, self.rotate)

        num_iters = max(1, self.iterations) if self.rotate else 1
        rng = random.Random(self.seed if self.use_seed else 1337)

        best_sol = None
        best_cov = -1.0

        for it in range(num_iters):
            order = list(base_order)
            if it > 0 and len(order) > 2:
                tail = order[1:]
                rng.shuffle(tail)
                order = [order[0]] + tail

            sol = self._pack_units_fft(
                units=units,
                masks_cache=masks_cache,
                grid_res=grid_res,
                pad_px=pad_px,
                px_per_uv=px_per_uv,
                border_uv=border_uv,
                rng=None if it == 0 else rng,
                order_indices=order,
            )
            if sol is not None and sol["coverage"] > best_cov:
                best_cov = sol["coverage"]
                best_sol = sol

        if best_sol is None:
            grid_res = 320
            px_per_uv = (grid_res * 0.84) / max(est_side, 1e-6)
            pad_px = (int(math.ceil((island_uv / span_uv) * (grid_res * 0.84))) + 1) if island_uv > 1e-7 else 0
            masks_cache = self._build_unit_masks_cache(units, grid_res, pad_px, px_per_uv, self.rotate)
            best_sol = self._pack_units_fft(
                units=units,
                masks_cache=masks_cache,
                grid_res=grid_res,
                pad_px=pad_px,
                px_per_uv=px_per_uv,
                border_uv=border_uv,
                rng=None,
                order_indices=base_order,
            )

        if best_sol is None:
            return "FIT_ERROR"

        self._apply_solution(context, units, best_sol, udim_u, udim_v)
        return best_sol["coverage"]

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        space_data = context.space_data

        # Si lancé depuis l'Object Mode, prépare automatiquement la sélection en Edit Mode
        if context.mode == 'OBJECT':
            udim_groups_list = list(getattr(scene, "pulsar_udim_groups", []))
            use_udim_auto = bool(udim_groups_list) and getattr(props, "pack_by_udims", False)

            if use_udim_auto:
                group_names = {g.name for g in udim_groups_list}
                target_objs = [
                    o for o in scene.objects
                    if o.type == 'MESH' and o.pulsar_udim_group in group_names and o.data.uv_layers
                ]
            else:
                target_objs = [
                    o for o in context.selected_objects
                    if o.type == 'MESH' and o.data.uv_layers
                ]

            if not target_objs:
                self.report({'WARNING'}, "No valid mesh objects with UVs found to pack")
                return {'CANCELLED'}

            for o in list(context.selected_objects):
                o.select_set(False)
            for o in target_objs:
                o.select_set(True)
            context.view_layer.objects.active = target_objs[0]

            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')

        islands = self.get_selected_uv_islands_data(context)
        if not islands:
            self.report({'WARNING'}, "No UV islands selected")
            return {'CANCELLED'}

        cursor_pos = tuple(space_data.cursor_location) if space_data else (0.0, 0.0)
        default_u = floor(cursor_pos[0])
        default_v = floor(cursor_pos[1])

        udim_groups = list(getattr(scene, "pulsar_udim_groups", []))

        if context.window:
            context.window.cursor_set('WAIT')

        try:
            # Mode standard si aucun groupe UDIM n'est présent dans la scène
            if not udim_groups:
                res = self._solve_and_apply_for_islands(context, islands, default_u, default_v)
                if res == "LOCK_ERROR":
                    lock_identical = getattr(props, "lock_stacked", False)
                    msg = "No identical stacked UV islands found" if lock_identical else "No overlapping UV islands found"
                    self.report({'ERROR'}, msg)
                    return {'CANCELLED'}
                if res == "BORDER_ERROR":
                    self.report({'WARNING'}, "Border padding is too large for this texture resolution")
                    return {'CANCELLED'}
                if res == "FIT_ERROR" or res is None:
                    self.report({'ERROR'}, "Could not fit UV islands with current padding")
                    return {'CANCELLED'}

                self.report({'INFO'}, f"Packed UVs (coverage: {res * 100:.1f}%)")
                return {'FINISHED'}

            # Mode UDIM : regroupe les îles sélectionnées par groupe UDIM et packe chaque tile séparément
            group_tile_map = {g.name: g.target_tile for g in udim_groups}
            buckets = {}  # (u_offset, v_offset) -> list of islands

            for isl in islands:
                grp_name = getattr(isl["ob"], "pulsar_udim_group", "")
                if grp_name in group_tile_map:
                    tile_uv = _tile_to_offset(group_tile_map[grp_name])
                else:
                    tile_uv = (default_u, default_v)
                buckets.setdefault(tile_uv, []).append(isl)

            coverages = []
            for (tile_u, tile_v), bucket_islands in sorted(buckets.items()):
                res = self._solve_and_apply_for_islands(context, bucket_islands, tile_u, tile_v)
                if res == "BORDER_ERROR":
                    self.report({'WARNING'}, "Border padding is too large for this texture resolution")
                    return {'CANCELLED'}
                if res == "FIT_ERROR":
                    self.report({'ERROR'}, f"Could not fit UV islands on tile ({tile_u + 1}, {tile_v + 1})")
                    return {'CANCELLED'}
                if isinstance(res, float):
                    coverages.append(res)

            if not coverages:
                self.report({'WARNING'}, "No valid UDIM islands packed")
                return {'CANCELLED'}

            avg_cov = (sum(coverages) / len(coverages)) * 100.0
            self.report({'INFO'}, f"Packed {len(coverages)} UDIM tile(s) (avg coverage: {avg_cov:.1f}%)")
        finally:
            if context.window:
                context.window.cursor_set('DEFAULT')

        max_tile = max((g.target_tile for g in udim_groups), default=1)
        update_uv_editor_grid_tiles(context, max_tile)
        return {'FINISHED'}


    def _apply_solution(self, context, units, solution, udim_u, udim_v):
        placements = solution["placements"]
        fit_s = solution["fit_scale"]
        final_off_u = solution["final_off_u"]
        final_off_v = solution["final_off_v"]

        by_ob = {}
        for idx, unit in enumerate(units):
            pl = placements[idx]
            cx, cy = unit["center"]
            ang = pl["angle"]
            cos_a = math.cos(ang)
            sin_a = math.sin(ang)
            unit_s = pl["scale_mult"]
            off_u = pl["gx"] / pl["px_per_uv"] - pl["rot_min_u"]
            off_v = pl["gy"] / pl["px_per_uv"] - pl["rot_min_v"]

            for isl in unit["islands"]:
                by_ob.setdefault(isl["ob"], []).append((
                    isl["face_indices"],
                    cx, cy, cos_a, sin_a, unit_s, off_u, off_v
                ))

        for ob, tasks in by_ob.items():
            bm = bmesh.from_edit_mesh(ob.data)
            uv = bm.loops.layers.uv.verify()
            bm.faces.ensure_lookup_table()
            for face_indices, cx, cy, cos_a, sin_a, unit_s, off_u, off_v in tasks:
                for f_idx in face_indices:
                    for l in bm.faces[f_idx].loops:
                        dx = (l[uv].uv.x - cx) * unit_s
                        dy = (l[uv].uv.y - cy) * unit_s
                        rx = dx * cos_a - dy * sin_a + off_u
                        ry = dx * sin_a + dy * cos_a + off_v
                        l[uv].uv.x = final_off_u + rx * fit_s + udim_u
                        l[uv].uv.y = final_off_v + ry * fit_s + udim_v
            bmesh.update_edit_mesh(ob.data)

    def invoke(self, context, event):
        return self.execute(context)