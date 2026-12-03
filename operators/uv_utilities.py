import math
from collections import defaultdict
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import StringProperty

_STATS_DATA = {
    "total_islands": 0,
    "flipped_stacked_count": 0,
    "flipped_stacked_pct": 0.0,
    "unfold_count": 0,
    "unfold_pct": 0.0,
    "uv_coverage_pct": 0.0,
    "top_25_td": 0.0,
    "bottom_25_td": 0.0,
    "target_td_val": 2048.0,
    "target_td_pct": 0.0,
}

class PULSARUV_OT_uv_stats_report(Operator):
    bl_idname = "uv.pulsar_uv_stats_report"
    bl_label = "UV Stats Report"
    bl_description = "Analyze UV islands and display detailed coverage, stacking, and Texel Density statistics"
    bl_options = {'REGISTER'}

    # Valeurs internes stockées sur l'instance
    _total_islands = 0
    _flipped_stacked_count = 0
    _flipped_stacked_pct = 0.0
    _unfold_count = 0
    _unfold_pct = 0.0
    _uv_coverage_pct = 0.0
    _top_25_td = 0.0
    _bottom_25_td = 0.0
    _target_td_val = 2048.0
    _target_td_pct = 0.0

    # Propriétés en lecture seule (get sans set = non éditable, texte non grisé, tooltip actif)
    total_islands: bpy.props.IntProperty(
        name="Number of Islands",
        description="Total number of distinct UV islands across all selected/edited mesh objects",
        get=lambda self: _STATS_DATA["total_islands"],
    )
    flipped_stacked_count: bpy.props.IntProperty(
        name="Flipped + Stacked",
        description="Count of UV islands that are either stacked (overlapping duplicates) or flipped (inverted winding)",
        get=lambda self: _STATS_DATA["flipped_stacked_count"],
    )
    flipped_stacked_pct: bpy.props.FloatProperty(
        name="Flipped + Stacked (%)",
        description="Percentage of total UV islands that are stacked or flipped",
        precision=1,
        subtype='PERCENTAGE',
        get=lambda self: _STATS_DATA["flipped_stacked_pct"],
    )
    unfold_count: bpy.props.IntProperty(
        name="Unfold Islands",
        description="Count of unique, non-overlapping, properly oriented (unflipped) UV islands",
        get=lambda self: _STATS_DATA["unfold_count"],
    )
    unfold_pct: bpy.props.FloatProperty(
        name="Unfold (%)",
        description="Percentage of total UV islands that are unique and unflipped",
        precision=1,
        subtype='PERCENTAGE',
        get=lambda self: _STATS_DATA["unfold_pct"],
    )
    uv_coverage_pct: bpy.props.FloatProperty(
        name="UV Area Coverage",
        description="Actual percentage of the 0-1 UV tile covered by polygons (Red < 60%, Yellow 60-75%, Green > 75%)",
        precision=1,
        subtype='PERCENTAGE',
        get=lambda self: _STATS_DATA["uv_coverage_pct"],
    )
    top_25_td: bpy.props.FloatProperty(
        name="Top 25% Biggest TD",
        description="Average Texel Density (px/m) of the largest 25% UV islands by 3D surface area",
        precision=1,
        get=lambda self: _STATS_DATA["top_25_td"],
    )
    bottom_25_td: bpy.props.FloatProperty(
        name="Smallest 25% TD",
        description="Average Texel Density (px/m) of the smallest 25% UV islands by 3D surface area",
        precision=1,
        get=lambda self: _STATS_DATA["bottom_25_td"],
    )
    target_td_val: bpy.props.FloatProperty(
        name="Target TD",
        description="Reference Texel Density (px/m) taken from the Texel Density panel",
        precision=1,
        get=lambda self: _STATS_DATA["target_td_val"],
    )
    target_td_pct: bpy.props.FloatProperty(
        name="Matches Target TD (%)",
        description="Percentage of UV islands whose Texel Density meets or exceeds the Reference TD (with a 1% tolerance)",
        precision=1,
        subtype='PERCENTAGE',
        get=lambda self: _STATS_DATA["target_td_pct"],
    )

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'} and any(
            ob.type == 'MESH' for ob in context.selected_objects
        )

    def get_uv_islands_data(self, bm, uv, matrix_world, tex_res):
        """Extrait chaque îlot UV avec sa surface 3D, sa surface UV, son TD et son statut."""
        visited = set()
        islands_info = []

        # Échelle mondiale moyenne pour convertir les unités Blender (mètres) en surface 3D réelle
        scale_vec = matrix_world.to_scale()
        area_scale = abs(scale_vec.x * scale_vec.y * scale_vec.z) ** (2.0 / 3.0)

        for seed in bm.faces:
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
                        if other_f in island:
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
            signed_uv_area = 0.0
            area_3d = 0.0

            for f in island:
                area_3d += f.calc_area() * area_scale
                loops = f.loops
                n = len(loops)
                for i in range(n):
                    uv_a = loops[i][uv].uv
                    uv_b = loops[(i + 1) % n][uv].uv
                    u_vals.append(uv_a.x)
                    v_vals.append(uv_a.y)
                    signed_uv_area += (uv_a.x * uv_b.y) - (uv_b.x * uv_a.y)

            if not u_vals:
                continue

            abs_uv_area = abs(signed_uv_area) * 0.5
            is_flipped = signed_uv_area < 0.0

            min_u, max_u = min(u_vals), max(u_vals)
            min_v, max_v = min(v_vals), max(v_vals)
            stack_key = (
                round((min_u + max_u) * 0.5, 4),
                round((min_v + max_v) * 0.5, 4),
                round(max_u - min_u, 4),
                round(max_v - min_v, 4),
            )

            # Texel Density (px/m) = sqrt(uv_area * res^2 / area_3d)
            if area_3d > 1e-8:
                td = tex_res * math.sqrt(abs_uv_area / area_3d)
            else:
                td = 0.0

            islands_info.append({
                "faces": island,
                "uv": uv,
                "area_3d": area_3d,
                "uv_area": abs_uv_area,
                "is_flipped": is_flipped,
                "stack_key": stack_key,
                "td": td,
            })

        return islands_info

    def calc_0_to_1_coverage(self, all_bms_and_uvs, grid_res=128):
        """
        Calcule le pourcentage réel de la tuile 0 à 1 couverte par les triangles UV
        (en évitant de compter deux fois les îlots superposés).
        """
        covered_cells = set()
        step = 1.0 / grid_res

        for bm, uv in all_bms_and_uvs:
            for f in bm.faces:
                loops = f.loops
                if len(loops) < 3:
                    continue
                p0 = loops[0][uv].uv
                for i in range(1, len(loops) - 1):
                    p1 = loops[i][uv].uv
                    p2 = loops[i + 1][uv].uv

                    min_x = max(0, int(math.floor(min(p0.x, p1.x, p2.x) * grid_res)))
                    max_x = min(grid_res - 1, int(math.floor(max(p0.x, p1.x, p2.x) * grid_res)))
                    min_y = max(0, int(math.floor(min(p0.y, p1.y, p2.y) * grid_res)))
                    max_y = min(grid_res - 1, int(math.floor(max(p0.y, p1.y, p2.y) * grid_res)))

                    if min_x > max_x or min_y > max_y:
                        continue

                    denom = (p1.y - p2.y) * (p0.x - p2.x) + (p2.x - p1.x) * (p0.y - p2.y)
                    if abs(denom) < 1e-12:
                        continue
                    inv_denom = 1.0 / denom

                    for gx in range(min_x, max_x + 1):
                        cx = (gx + 0.5) * step
                        for gy in range(min_y, max_y + 1):
                            if (gx, gy) in covered_cells:
                                continue
                            cy = (gy + 0.5) * step
                            w0 = ((p1.y - p2.y) * (cx - p2.x) + (p2.x - p1.x) * (cy - p2.y)) * inv_denom
                            if w0 < 0.0:
                                continue
                            w1 = ((p2.y - p0.y) * (cx - p2.x) + (p0.x - p2.x) * (cy - p2.y)) * inv_denom
                            if w1 < 0.0:
                                continue
                            w2 = 1.0 - w0 - w1
                            if w2 >= 0.0:
                                covered_cells.add((gx, gy))

        return (len(covered_cells) / float(grid_res * grid_res)) * 100.0

    def invoke(self, context, event):
        scene = context.scene
        props = getattr(scene, "atom_uv", None)

        # Récupération de la résolution de texture et du Target TD depuis UV Toolkit
        tex_res = 1024
        target_td = 2048.0
        if props:
            tex_res = int(props.td_texture_size)
            # Utilise td_reference_value (Reference TD du panneau Texel Density)
            target_td = float(props.td_reference_value)

        _STATS_DATA["target_td_val"] = target_td

        temp_bms = []
        edit_bms = []
        all_islands = []
        stack_counts = defaultdict(int)

        if context.mode == 'EDIT_MESH':
            obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
            for ob in obs:
                bm = bmesh.from_edit_mesh(ob.data)
                uv = bm.loops.layers.uv.active
                if uv is None:
                    continue
                edit_bms.append((bm, uv))
                islands = self.get_uv_islands_data(bm, uv, ob.matrix_world, tex_res)
                for isl in islands:
                    stack_counts[isl["stack_key"]] += 1
                    all_islands.append(isl)
        else:
            obs = [ob for ob in context.selected_objects if ob.type == 'MESH']
            for ob in obs:
                bm = bmesh.new()
                bm.from_mesh(ob.data)
                uv = bm.loops.layers.uv.active
                if uv is None:
                    bm.free()
                    continue
                temp_bms.append((bm, uv))
                islands = self.get_uv_islands_data(bm, uv, ob.matrix_world, tex_res)
                for isl in islands:
                    stack_counts[isl["stack_key"]] += 1
                    all_islands.append(isl)

        total = len(all_islands)
        _STATS_DATA["total_islands"] = total

        if total > 0:
            flipped_or_stacked = 0
            unfold_normal = 0
            matching_td = 0

            for isl in all_islands:
                is_stacked = stack_counts[isl["stack_key"]] > 1
                if isl["is_flipped"] or is_stacked:
                    flipped_or_stacked += 1
                else:
                    unfold_normal += 1

                if isl["td"] >= (target_td * 0.99):
                    matching_td += 1

            _STATS_DATA["flipped_stacked_count"] = flipped_or_stacked
            _STATS_DATA["flipped_stacked_pct"] = (flipped_or_stacked / total) * 100.0
            _STATS_DATA["unfold_count"] = unfold_normal
            _STATS_DATA["unfold_pct"] = (unfold_normal / total) * 100.0
            _STATS_DATA["target_td_pct"] = (matching_td / total) * 100.0

            # Tri par taille (surface 3D) pour calculer le Top 25% et le Bottom 25%
            sorted_by_size = sorted(all_islands, key=lambda x: x["area_3d"], reverse=True)
            quarter_n = max(1, math.ceil(total * 0.25))

            biggest_25 = sorted_by_size[:quarter_n]
            smallest_25 = sorted_by_size[-quarter_n:]

            _STATS_DATA["top_25_td"] = sum(x["td"] for x in biggest_25) / len(biggest_25)
            _STATS_DATA["bottom_25_td"] = sum(x["td"] for x in smallest_25) / len(smallest_25)

            # Couverture réelle de l'espace 0 à 1
            _STATS_DATA["uv_coverage_pct"] = self.calc_0_to_1_coverage(edit_bms + temp_bms, grid_res=128)
        else:
            _STATS_DATA["flipped_stacked_count"] = 0
            _STATS_DATA["flipped_stacked_pct"] = 0.0
            _STATS_DATA["unfold_count"] = 0
            _STATS_DATA["unfold_pct"] = 0.0
            _STATS_DATA["uv_coverage_pct"] = 0.0
            _STATS_DATA["top_25_td"] = 0.0
            _STATS_DATA["bottom_25_td"] = 0.0
            _STATS_DATA["target_td_pct"] = 0.0

        for bm, _ in temp_bms:
            bm.free()

        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout

        col = layout.column(align=True)

        # 1. Nombre d'îles
        row = col.row(align=True)
        row.label(text="Number of islands:", icon='UV_ISLANDSEL')
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "total_islands", text="", emboss=False)

        # 2. Flipped + Stacked
        row = col.row(align=True)
        has_flipped = (self.flipped_stacked_count > 0)
        row.label(
            text="Flipped + Stacked islands:",
            icon='ERROR' if has_flipped else 'CHECKMARK',
        )
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "flipped_stacked_count", text="", emboss=False)
        sub.prop(self, "flipped_stacked_pct", text="", emboss=False)

        # 3. Unfold islands
        row = col.row(align=True)
        row.label(text="Unfold islands:", icon='MOD_UVPROJECT')
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "unfold_count", text="", emboss=False)
        sub.prop(self, "unfold_pct", text="", emboss=False)

        # 4. UV area coverage (0-1)
        row = col.row(align=True)
        if self.uv_coverage_pct < 60.0:
            cov_icon = 'ERROR'
        elif self.uv_coverage_pct <= 75.0:
            cov_icon = 'COLLECTION_COLOR_03'
        else:
            cov_icon = 'COLLECTION_COLOR_04'
        row.label(text="UV area coverage (0-1):", icon=cov_icon)
        val_row = row.row(align=True)
        val_row.alignment = 'RIGHT'
        val_row.prop(self, "uv_coverage_pct", text="", emboss=False)

        layout.separator()

        # 5. Statistiques de Texel Density
        col_td = layout.column(align=True)

        row = col_td.row(align=True)
        row.label(text="Top 25% biggest TD avg (px/m):", icon='TRIA_UP')
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "top_25_td", text="", emboss=False)

        row = col_td.row(align=True)
        row.label(text="Smallest 25% TD avg (px/m):", icon='TRIA_DOWN')
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "bottom_25_td", text="", emboss=False)

        row = col_td.row(align=True)
        row.label(
            text=f"Matches/surpasses Target TD ({self.target_td_val:.0f}):",
            icon='CONSTRAINT',
        )
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "target_td_pct", text="", emboss=False)


    def execute(self, context):
        return {'FINISHED'}


# Stockage temporaire des index de faces fautives par objet et par catégorie
# { ob_name: { "flipped": set(), "zero_area": set(), "udim_cross": set(), "sharp_no_seam": set(), "overlap": set() } }
_INTEGRITY_ISSUES = {}


def _segments_intersect(a1, a2, b1, b2):
    def ccw(p1, p2, p3):
        return (p3.y - p1.y) * (p2.x - p1.x) - (p2.y - p1.y) * (p3.x - p1.x)
    d1 = ccw(a1, a2, b1)
    d2 = ccw(a1, a2, b2)
    d3 = ccw(b1, b2, a1)
    d4 = ccw(b1, b2, a2)
    return ((d1 > 1e-9 and d2 < -1e-9) or (d1 < -1e-9 and d2 > 1e-9)) and (
        (d3 > 1e-9 and d4 < -1e-9) or (d3 < -1e-9 and d4 > 1e-9)
    )


def _point_in_tri(pt, t0, t1, t2):
    denom = (t1.y - t2.y) * (t0.x - t2.x) + (t2.x - t1.x) * (t0.y - t2.y)
    if abs(denom) < 1e-12:
        return False
    w0 = ((t1.y - t2.y) * (pt.x - t2.x) + (t2.x - t1.x) * (pt.y - t2.y)) / denom
    w1 = ((t2.y - t0.y) * (pt.x - t2.x) + (t0.x - t2.x) * (pt.y - t2.y)) / denom
    w2 = 1.0 - w0 - w1
    return (w0 > 1e-5) and (w1 > 1e-5) and (w2 > 1e-5)


def _tris_overlap(ta, tb):
    ta0, ta1, ta2 = ta
    tb0, tb1, tb2 = tb
    if (
        max(ta0.x, ta1.x, ta2.x) <= min(tb0.x, tb1.x, tb2.x) + 1e-5
        or min(ta0.x, ta1.x, ta2.x) >= max(tb0.x, tb1.x, tb2.x) - 1e-5
        or max(ta0.y, ta1.y, ta2.y) <= min(tb0.y, tb1.y, tb2.y) + 1e-5
        or min(ta0.y, ta1.y, ta2.y) >= max(tb0.y, tb1.y, tb2.y) - 1e-5
    ):
        return False

    if (
        _point_in_tri(ta0, tb0, tb1, tb2)
        or _point_in_tri(ta1, tb0, tb1, tb2)
        or _point_in_tri(ta2, tb0, tb1, tb2)
        or _point_in_tri(tb0, ta0, ta1, ta2)
        or _point_in_tri(tb1, ta0, ta1, ta2)
        or _point_in_tri(tb2, ta0, ta1, ta2)
    ):
        return True

    for ea0, ea1 in ((ta0, ta1), (ta1, ta2), (ta2, ta0)):
        for eb0, eb1 in ((tb0, tb1), (tb1, tb2), (tb2, tb0)):
            if _segments_intersect(ea0, ea1, eb0, eb1):
                return True
    return False


def _apply_selection_from_issues(context):
    """Sélectionne uniquement les faces encore présentes dans _INTEGRITY_ISSUES."""
    use_sync = context.scene.tool_settings.use_uv_select_sync

    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH':
            continue
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        issues = _INTEGRITY_ISSUES.get(ob.name, {})
        faulty_indices = set()
        for idx_set in issues.values():
            faulty_indices.update(idx_set)

        for f in bm.faces:
            is_faulty = f.index in faulty_indices
            if use_sync:
                f.select = is_faulty
            else:
                f.select = True
                f.uv_select_set(is_faulty)
                for l in f.loops:
                    l.uv_select_edge_set(is_faulty)
                    l.uv_select_vert_set(is_faulty)

        if use_sync:
            bm.select_flush_mode()
        else:
            bm.uv_select_flush_mode()
        bmesh.update_edit_mesh(me)


def _apply_selection_from_issues(context):
    """Sélectionne les faces des catégories actuellement actives dans _INTEGRITY_ACTIVE."""
    use_sync = context.scene.tool_settings.use_uv_select_sync

    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH':
            continue
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        issues = _INTEGRITY_ISSUES.get(ob.name, {})
        faulty_indices = set()
        for cat, idx_set in issues.items():
            if _INTEGRITY_ACTIVE.get(cat, False):
                faulty_indices.update(idx_set)

        for f in bm.faces:
            is_faulty = f.index in faulty_indices
            if use_sync:
                f.select = is_faulty
            else:
                f.select = True
                f.uv_select_set(is_faulty)
                for l in f.loops:
                    l.uv_select_edge_set(is_faulty)
                    l.uv_select_vert_set(is_faulty)

        if use_sync:
            bm.select_flush_mode()
        else:
            bm.uv_select_flush_mode()
        bmesh.update_edit_mesh(me)


_INTEGRITY_ISSUES = {}
_INTEGRITY_ACTIVE = {
    "flipped": True,
    "zero_area": True,
    "udim_cross": True,
    "sharp_no_seam": True,
    "overlap": True,
}


class CheckUvIntegrity(Operator):
    bl_idname = "uv.pulsar_check_uv_integrity"
    bl_label = "Check UV Integrity"
    bl_description = "Audit UVs (Flipped in 0-1, Zero-Area, UDIM Crossing, Sharp without Seam, Overlaps) and select faulty faces"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}

    def invoke(self, context, event):
        global _INTEGRITY_ISSUES, _INTEGRITY_ACTIVE
        _INTEGRITY_ISSUES = {}
        for k in _INTEGRITY_ACTIVE:
            _INTEGRITY_ACTIVE[k] = True

        if context.mode == 'OBJECT':
            if not any(ob.type == 'MESH' for ob in context.selected_objects):
                self.report({'WARNING'}, "Select at least one mesh object")
                return {'CANCELLED'}
            bpy.ops.object.mode_set(mode='EDIT')

        all_islands_tris = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active

            ob_issues = {
                "flipped": set(),
                "zero_area": set(),
                "udim_cross": set(),
                "sharp_no_seam": set(),
                "overlap": set(),
            }
            _INTEGRITY_ISSUES[ob.name] = ob_issues

            if uv is None:
                for f in bm.faces:
                    ob_issues["zero_area"].add(f.index)
                continue

            # 1. Flipped UVs (uniquement dans l'espace 0..1) & Zero-Area UVs
            for f in bm.faces:
                loops = f.loops
                n = len(loops)
                if n < 3:
                    ob_issues["zero_area"].add(f.index)
                    continue

                signed_area = 0.0
                sum_u = 0.0
                sum_v = 0.0
                for i in range(n):
                    uv_a = loops[i][uv].uv
                    uv_b = loops[(i + 1) % n][uv].uv
                    signed_area += (uv_a.x * uv_b.y) - (uv_b.x * uv_a.y)
                    sum_u += uv_a.x
                    sum_v += uv_a.y

                area = abs(signed_area) * 0.5
                if area <= 1e-7:
                    ob_issues["zero_area"].add(f.index)
                elif signed_area < 0.0:
                    cx = sum_u / n
                    cy = sum_v / n
                    if 0.0 <= cx <= 1.0 and 0.0 <= cy <= 1.0:
                        ob_issues["flipped"].add(f.index)

            # 2. Sharp Edges sans UV Seam
            for e in bm.edges:
                if not e.smooth and not e.seam and len(e.link_faces) == 2:
                    for f in e.link_faces:
                        ob_issues["sharp_no_seam"].add(f.index)

            # 3. Détection des îles UV pour UDIM Crossing et Overlaps
            visited = set()
            for seed in bm.faces:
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
                            if other_f in island:
                                continue
                            r_v1 = radial_l.vert
                            r_v2 = radial_l.link_loop_next.vert
                            r_uv1 = radial_l[uv].uv.to_tuple(5)
                            r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                            if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                island.add(other_f)
                                stack.append(other_f)
                visited.update(island)

                u_vals = [l[uv].uv.x for f in island for l in f.loops]
                v_vals = [l[uv].uv.y for f in island for l in f.loops]
                if u_vals and v_vals:
                    min_u, max_u = min(u_vals), max(u_vals)
                    min_v, max_v = min(v_vals), max(v_vals)
                    if math.floor(min_u + 1e-4) != math.floor(max_u - 1e-4) or math.floor(min_v + 1e-4) != math.floor(max_v - 1e-4):
                        for f in island:
                            ob_issues["udim_cross"].add(f.index)

                    tris = []
                    for f in island:
                        loops = f.loops
                        if len(loops) >= 3:
                            p0 = loops[0][uv].uv.copy()
                            for i in range(1, len(loops) - 1):
                                p1 = loops[i][uv].uv.copy()
                                p2 = loops[i + 1][uv].uv.copy()
                                tris.append((p0, p1, p2))

                    all_islands_tris.append({
                        "ob_name": ob.name,
                        "face_indices": [f.index for f in island],
                        "bbox": (min_u, min_v, max_u, max_v),
                        "tris": tris,
                    })

        # 4. Chevauchements entre îles distinctes
        n_isl = len(all_islands_tris)
        for i in range(n_isl):
            ia = all_islands_tris[i]
            ba = ia["bbox"]
            for j in range(i + 1, n_isl):
                ib = all_islands_tris[j]
                bb = ib["bbox"]
                if ba[2] <= bb[0] + 1e-5 or ba[0] >= bb[2] - 1e-5 or ba[3] <= bb[1] + 1e-5 or ba[1] >= bb[3] - 1e-5:
                    continue
                if any(_tris_overlap(ta, tb) for ta in ia["tris"] for tb in ib["tris"]):
                    for idx in ia["face_indices"]:
                        _INTEGRITY_ISSUES[ia["ob_name"]]["overlap"].add(idx)
                    for idx in ib["face_indices"]:
                        _INTEGRITY_ISSUES[ib["ob_name"]]["overlap"].add(idx)

        _apply_selection_from_issues(context)

        total_issues = sum(
            len(idx_set)
            for ob_issues in _INTEGRITY_ISSUES.values()
            for idx_set in ob_issues.values()
        )
        if total_issues == 0:
            self.report({'INFO'}, "UV Integrity Check passed: 0 issues found!")

        return context.window_manager.invoke_popup(self, width=380)

    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        total_issues = sum(
            len(idx_set)
            for ob_issues in _INTEGRITY_ISSUES.values()
            for idx_set in ob_issues.values()
        )

        if total_issues > 0:
            layout.label(text="UV Integrity Report (Faulty Faces Selected)", icon='ERROR')
        else:
            layout.label(text="UV Integrity Report", icon='CHECKMARK')

        layout.separator()

        categories = [
            ("flipped", "Flipped UVs (in 0–1 space)"),
            ("zero_area", "Zero-Area / Degenerate UVs"),
            ("udim_cross", "UDIM Crossing detected"),
            ("sharp_no_seam", "Sharp Edges without Seam"),
            ("overlap", "Overlapping UV Islands"),
        ]

        col = layout.column(align=True)
        for key, label in categories:
            count = sum(len(ob_issues.get(key, ())) for ob_issues in _INTEGRITY_ISSUES.values())
            row = col.row(align=True)
            if count > 0:
                is_active = _INTEGRITY_ACTIVE.get(key, True)
                row.label(text=f"{label}: {count} face(s)", icon='ERROR')
                btn_text = "Deselect" if is_active else "Select"
                btn_icon = 'RESTRICT_SELECT_ON' if is_active else 'RESTRICT_SELECT_OFF'
                op = row.operator("uv.pulsar_toggle_integrity_category", text=btn_text, icon=btn_icon, depress=is_active)
                op.category = key
            else:
                sub = row.row(align=True)
                sub.enabled = False
                sub.label(text=f"{label}: 0", icon='CHECKMARK')
                
        if total_issues == 0:
            layout.separator()
            box = layout.box()
            row = box.row(align=True)
            row.label(text="All Good! No UV integrity issues found.", icon='COLLECTION_COLOR_04')




class ToggleIntegrityCategory(Operator):
    bl_idname = "uv.pulsar_toggle_integrity_category"
    bl_label = "Toggle Integrity Category Selection"
    bl_description = "Toggle selection of faulty faces belonging to this category"
    bl_options = {'REGISTER', 'UNDO'}

    category: StringProperty()

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        if self.category in _INTEGRITY_ACTIVE:
            _INTEGRITY_ACTIVE[self.category] = not _INTEGRITY_ACTIVE[self.category]
            _apply_selection_from_issues(context)
            state_str = "Selected" if _INTEGRITY_ACTIVE[self.category] else "Deselected"
            self.report({'INFO'}, f"{state_str} category: {self.category}")
        return {'FINISHED'}
        

_MARGINS_DATA = {
    "tex_res": 2048,
    "island_count": 0,
    "avg_island_px": 0.0,
    "min_island_px": 0.0,
    "avg_island_uv": 0.0,
    "avg_border_px": 0.0,
    "min_border_px": 0.0,
    "avg_border_uv": 0.0,
}


def _seg_to_seg_dist_sq(a1, a2, b1, b2):
    """Distance au carré minimale entre deux segments 2D [a1, a2] et [b1, b2]."""
    ux, uy = a2.x - a1.x, a2.y - a1.y
    vx, vy = b2.x - b1.x, b2.y - b1.y
    wx, wy = a1.x - b1.x, a1.y - b1.y

    a = ux * ux + uy * uy
    b = ux * vx + uy * vy
    c = vx * vx + vy * vy
    d = ux * wx + uy * wy
    e = vx * wx + vy * wy
    D = a * c - b * b

    sc, sN, sD = D, D, D
    tc, tN, tD = D, D, D

    if D < 1e-12:
        sN = 0.0
        sD = 1.0
        tN = e
        tD = c
    else:
        sN = (b * e - c * d)
        tN = (a * e - b * d)
        if sN < 0.0:
            sN = 0.0
            tN = e
            tD = c
        elif sN > sD:
            sN = sD
            tN = e + b
            tD = c

    if tN < 0.0:
        tN = 0.0
        if -d < 0.0:
            sN = 0.0
        elif -d > a:
            sN = sD
        else:
            sN = -d
            sD = a
    elif tN > tD:
        tN = tD
        if (-d + b) < 0.0:
            sN = 0.0
        elif (-d + b) > a:
            sN = sD
        else:
            sN = (-d + b)
            sD = a

    sc = 0.0 if abs(sN) < 1e-12 else sN / sD
    tc = 0.0 if abs(tN) < 1e-12 else tN / tD

    dPx = wx + (sc * ux) - (tc * vx)
    dPy = wy + (sc * uy) - (tc * vy)
    return dPx * dPx + dPy * dPy


_MARGINS_DATA = {
    "island_count": 0,
    "avg_island_uv": 0.0,
    "min_island_uv": 0.0,
    "avg_border_uv": 0.0,
    "min_border_uv": 0.0,
}


class CheckUvMargins(Operator):
    bl_idname = "uv.pulsar_check_uv_margins"
    bl_label = "Margins Check"
    bl_description = "Measure average and minimum UV island padding and border margins in pixels"
    bl_options = {'REGISTER'}

    tex_res_enum: bpy.props.EnumProperty(
        name="Reference Texture Size",
        description="Texture resolution used to calculate pixel margins",
        items=[
            ('256', "256 px", ""),
            ('512', "512 px", ""),
            ('1024', "1024 px", ""),
            ('2048', "2048 px", ""),
            ('4096', "4096 px", ""),
            ('8192', "8192 px", ""),
        ],
        default='2048',
    )

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        return context.mode == 'OBJECT' and any(ob.type == 'MESH' for ob in context.selected_objects)

    def invoke(self, context, event):
        props = getattr(context.scene, "atom_uv", None)
        if props and hasattr(props, "td_texture_size"):
            td_size_str = str(props.td_texture_size)
            if td_size_str in {'256', '512', '1024', '2048', '4096', '8192'}:
                self.tex_res_enum = td_size_str

        temp_bms = []
        islands_geom = []

        if context.mode == 'EDIT_MESH':
            obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
        else:
            obs = [ob for ob in context.selected_objects if ob.type == 'MESH']

        for ob in obs:
            is_edit = (context.mode == 'EDIT_MESH' and ob.data.is_editmode)
            if is_edit:
                bm = bmesh.from_edit_mesh(ob.data)
            else:
                bm = bmesh.new()
                bm.from_mesh(ob.data)
                temp_bms.append(bm)

            uv = bm.loops.layers.uv.active
            if uv is None:
                continue

            visited = set()
            for seed in bm.faces:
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
                            if other_f in island:
                                continue
                            r_v1 = radial_l.vert
                            r_v2 = radial_l.link_loop_next.vert
                            r_uv1 = radial_l[uv].uv.to_tuple(5)
                            r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                            if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                island.add(other_f)
                                stack.append(other_f)
                visited.update(island)

                boundary_edges = []
                u_vals = []
                v_vals = []
                for f in island:
                    for l in f.loops:
                        p1 = l[uv].uv.copy()
                        p2 = l.link_loop_next[uv].uv.copy()
                        u_vals.append(p1.x)
                        v_vals.append(p1.y)

                        is_internal = False
                        v1 = l.vert
                        v2 = l.link_loop_next.vert
                        uv1 = p1.to_tuple(5)
                        uv2 = p2.to_tuple(5)
                        for radial_l in l.edge.link_loops:
                            if radial_l == l or radial_l.face not in island:
                                continue
                            r_v1 = radial_l.vert
                            r_v2 = radial_l.link_loop_next.vert
                            r_uv1 = radial_l[uv].uv.to_tuple(5)
                            r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                            if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                is_internal = True
                                break

                        if not is_internal:
                            boundary_edges.append((p1, p2))

                if u_vals and v_vals:
                    islands_geom.append({
                        "bbox": (min(u_vals), min(v_vals), max(u_vals), max(v_vals)),
                        "edges": boundary_edges,
                    })

        for bm in temp_bms:
            bm.free()

        n_isl = len(islands_geom)
        _MARGINS_DATA["island_count"] = n_isl

        if n_isl > 0:
            border_dists = []
            for isl in islands_geom:
                min_u, min_v, max_u, max_v = isl["bbox"]
                tile_u = math.floor((min_u + max_u) * 0.5)
                tile_v = math.floor((min_v + max_v) * 0.5)

                d_left = min_u - tile_u
                d_right = (tile_u + 1.0) - max_u
                d_bottom = min_v - tile_v
                d_top = (tile_v + 1.0) - max_v
                border_dists.append(min(d_left, d_right, d_bottom, d_top))

            _MARGINS_DATA["avg_border_uv"] = sum(border_dists) / len(border_dists)
            _MARGINS_DATA["min_border_uv"] = min(border_dists)

            if n_isl >= 2:
                nearest_dists = []
                for i in range(n_isl):
                    ia = islands_geom[i]
                    ba = ia["bbox"]
                    best_dist_sq = float("inf")

                    for j in range(n_isl):
                        if i == j:
                            continue
                        ib = islands_geom[j]
                        bb = ib["bbox"]

                        dx = max(0.0, ba[0] - bb[2], bb[0] - ba[2])
                        dy = max(0.0, ba[1] - bb[3], bb[1] - ba[3])
                        bbox_dist_sq = dx * dx + dy * dy
                        if bbox_dist_sq >= best_dist_sq:
                            continue

                        for a1, a2 in ia["edges"]:
                            for b1, b2 in ib["edges"]:
                                d_sq = _seg_to_seg_dist_sq(a1, a2, b1, b2)
                                if d_sq < best_dist_sq:
                                    best_dist_sq = d_sq
                                    if best_dist_sq <= 1e-12:
                                        break
                            if best_dist_sq <= 1e-12:
                                break

                    if best_dist_sq < float("inf"):
                        nearest_dists.append(math.sqrt(best_dist_sq))

                if nearest_dists:
                    _MARGINS_DATA["avg_island_uv"] = sum(nearest_dists) / len(nearest_dists)
                    _MARGINS_DATA["min_island_uv"] = min(nearest_dists)
                else:
                    _MARGINS_DATA["avg_island_uv"] = 0.0
                    _MARGINS_DATA["min_island_uv"] = 0.0
            else:
                _MARGINS_DATA["avg_island_uv"] = 0.0
                _MARGINS_DATA["min_island_uv"] = 0.0
        else:
            for k in ("avg_island_uv", "min_island_uv", "avg_border_uv", "min_border_uv"):
                _MARGINS_DATA[k] = 0.0
        
        res = int(self.tex_res_enum)
        min_island_px = round(_MARGINS_DATA["min_island_uv"] * res)
        min_border_px = round(_MARGINS_DATA["min_border_uv"] * res)
        if (_MARGINS_DATA["island_count"] >= 2 and min_island_px < 16) or min_border_px < 8:
            self.report(
                {'WARNING'},
                "Detected pixel margin lower than the optimal value for this texture size. Consider increasing margin values in your packing operator"
            )
        return context.window_manager.invoke_popup(self, width=320)
        
    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        res = int(self.tex_res_enum)

        avg_island_px = _MARGINS_DATA["avg_island_uv"] * res
        min_island_px = _MARGINS_DATA["min_island_uv"] * res
        avg_border_px = _MARGINS_DATA["avg_border_uv"] * res
        min_border_px = _MARGINS_DATA["min_border_uv"] * res

        # 1. En-tête : Taille de texture de référence
        box_head = layout.box()
        row = box_head.row(align=True)
        row.label(text="Reference Texture Size:")
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        sub.prop(self, "tex_res_enum", text="")

        # 2. Bloc Island Margin + son avertissement dédié juste en dessous
        box_isl = layout.box()
        col_i = box_isl.column(align=True)
        row = col_i.row()
        row.label(text="Avg Island Margin:")
        sub = row.row()
        sub.alignment = 'RIGHT'
        sub.label(text=f"{round(avg_island_px)} px")

        row = col_i.row()
        row.label(text="Min Island Margin:")
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        has_island_warn = (_MARGINS_DATA["island_count"] >= 2 and round(min_island_px) < 16)
        if has_island_warn:
            sub.alert = True
            sub.label(text=f"{round(min_island_px)} px", icon='ERROR')
        else:
            sub.label(text=f"{round(min_island_px)} px")

        if has_island_warn:
            col_i.separator()
            warn_i = box_isl.box().column(align=True)
            warn_i.alert = True
            warn_i.label(text="Island margin lower than optimal for this size.", icon='ERROR')
            warn_i.label(text="Consider increasing island margin in packing operator.")

        # 3. Bloc Border Margin + son avertissement dédié juste en dessous
        box_brd = layout.box()
        col_b = box_brd.column(align=True)
        row = col_b.row()
        row.label(text="Avg Border Margin:")
        sub = row.row()
        sub.alignment = 'RIGHT'
        if round(avg_border_px) < 0:
            sub.alert = True
            sub.label(text="UDIM Crossing detected", icon='ERROR')
        else:
            sub.label(text=f"{round(avg_border_px)} px")

        row = col_b.row()
        row.label(text="Min Border Margin:")
        sub = row.row(align=True)
        sub.alignment = 'RIGHT'
        has_udim_cross = (round(min_border_px) < 0)
        has_border_warn = (0 <= round(min_border_px) < 8)
        if has_udim_cross:
            sub.alert = True
            sub.label(text="UDIM Crossing detected", icon='ERROR')
        elif has_border_warn:
            sub.alert = True
            sub.label(text=f"{round(min_border_px)} px", icon='ERROR')
        else:
            sub.label(text=f"{round(min_border_px)} px")

        if has_udim_cross:
            col_b.separator()
            warn_u = box_brd.box().column(align=True)
            warn_u.alert = True
            warn_u.label(text="UDIM Crossing detected", icon='ERROR')
            warn_u.label(text="One or more islands cross a UDIM tile edge.")
        elif has_border_warn:
            col_b.separator()
            warn_b = col_b.column(align=True)
            warn_b.alert = True
            warn_b.label(text="Border margin lower than optimal for this size.", icon='ERROR')
            warn_b.label(text="Consider increasing border margin in packing operator.")


_ILLEGAL_SHARP_DETECTED = False


class IllegalSharpEdgeFinder(Operator):
    bl_idname = "uv.pulsar_illegal_sharp_edge_finder"
    bl_label = "Illegal Sharp Edge Finder"
    bl_description = "Detects and selects sharp edges that are not marked as UV seams"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        return context.mode == 'OBJECT' and any(ob.type == 'MESH' for ob in context.selected_objects)

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED
        initial_mode = context.mode

        if initial_mode == 'OBJECT':
            bpy.ops.object.mode_set(mode='EDIT')

        context.tool_settings.mesh_select_mode = (False, True, False)

        illegal_count = 0

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)

            for v in bm.verts:
                v.select = False
            for e in bm.edges:
                e.select = False
            for f in bm.faces:
                f.select = False

            for e in bm.edges:
                if not e.smooth and not e.seam and len(e.link_faces) >= 2:
                    e.select = True
                    illegal_count += 1

            bm.select_flush(False)
            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.overlay.show_edge_sharp = True
                        space.overlay.show_edge_seams = True

        if illegal_count > 0:
            _ILLEGAL_SHARP_DETECTED = True
            self.report({'WARNING'}, f"Found {illegal_count} illegal sharp edge(s) without UV seam!")
        else:
            _ILLEGAL_SHARP_DETECTED = False
            if initial_mode == 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            self.report({'INFO'}, "No illegal sharp edges found (all sharp edges have UV seams).")

        return {'FINISHED'}


class ClearSharpEdges(Operator):
    bl_idname = "uv.pulsar_clear_sharp_edges"
    bl_label = "Clear Sharp"
    bl_description = "Clear sharp edges on detected illegal edges (requires running Illegal Sharp Edge Finder first)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (
            _ILLEGAL_SHARP_DETECTED
            and context.mode == 'EDIT_MESH'
            and any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        )

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED
        cleared_count = 0
        has_selection = False

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            selected_edges = [e for e in bm.edges if e.select]

            if selected_edges:
                has_selection = True
                for e in selected_edges:
                    if not e.smooth and not e.seam:
                        e.smooth = True
                        cleared_count += 1
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        if not has_selection:
            self.report({'WARNING'}, "No edges selected to clear sharp")
            return {'CANCELLED'}

        _ILLEGAL_SHARP_DETECTED = False
        self.report({'INFO'}, f"Cleared {cleared_count} illegal sharp edge(s)")
        return {'FINISHED'}


class LegalizeSharpEdges(Operator):
    bl_idname = "uv.pulsar_legalize_sharp_edges"
    bl_label = "Legalize sharp edge"
    bl_description = "Mark UV seams on detected illegal sharp edges (requires running Illegal Sharp Edge Finder first)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (
            _ILLEGAL_SHARP_DETECTED
            and context.mode == 'EDIT_MESH'
            and any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        )

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED
        marked_count = 0
        has_selection = False

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            selected_edges = [e for e in bm.edges if e.select]

            if selected_edges:
                has_selection = True
                for e in selected_edges:
                    if not e.smooth and not e.seam:
                        e.seam = True
                        marked_count += 1
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        if not has_selection:
            self.report({'WARNING'}, "No edges selected to mark seams")
            return {'CANCELLED'}

        _ILLEGAL_SHARP_DETECTED = False
        self.report({'INFO'}, f"Marked UV seams on {marked_count} sharp edge(s)")
        return {'FINISHED'}
