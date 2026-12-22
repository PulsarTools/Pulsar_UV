import math
import bpy
import bmesh
from mathutils import Vector, Matrix


def _poly_area_2d(pts):
    n = len(pts)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i].x * pts[j].y - pts[j].x * pts[i].y
    return abs(area) * 0.5


def get_connected_uv_islands(bm, uv_layer):
    """Regroupe les faces visibles et sélectionnées en îlots UV connectés (séparés par les seams)."""
    candidate_faces = {f for f in bm.faces if f.select and not f.hide}
    visited = set()
    islands = []

    uv_vert_to_faces = {}
    for f in candidate_faces:
        for l in f.loops:
            uv = l[uv_layer].uv
            key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
            uv_vert_to_faces.setdefault(key, set()).add(f)

    for f in candidate_faces:
        if f in visited:
            continue
        island = []
        stack = [f]
        visited.add(f)
        while stack:
            curr = stack.pop()
            island.append(curr)
            for l in curr.loops:
                if l.edge.seam:
                    continue
                uv = l[uv_layer].uv
                key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
                for linked_face in uv_vert_to_faces.get(key, ()):
                    if linked_face not in visited:
                        visited.add(linked_face)
                        stack.append(linked_face)
        islands.append(island)
    return islands

def unfold_around_edges(
    context,
    objs_target_edges,
    radius=0.1,
    method='ANGLE_BASED',
    iterations=15,
    auto_fix_overlaps=True,
    hinge_verts_by_obj=None,
    island_offsets_by_obj=None,
):
    """
    Exécute un Unfold local autour d'un ensemble d'arêtes tout en préservant
    la position, l'échelle et la rotation d'origine des îlots (alignement Procrustes 2D).

    :param context: Contexte Blender
    :param objs_target_edges: dict {obj_name: set_of_edge_indices}
    :param radius: Rayon UV autour des arêtes (0.0 = ne fait rien, >= 1.0 = îlot entier)
    :param method: 'ANGLE_BASED', 'CONFORMAL' ou 'MINIMUM_STRETCH'
    :param iterations: Nombre d'itérations si method == 'MINIMUM_STRETCH'
    :param hinge_verts_by_obj: dict optionnel {obj_name: set_of_vert_indices} à garder épinglés
    :param island_offsets_by_obj: dict optionnel {obj_name: dict {face_idx: Vector_offset}}
    """
    if radius <= 0.0 or not objs_target_edges:
        return

    hinge_verts_by_obj = hinge_verts_by_obj or {}
    island_offsets_by_obj = island_offsets_by_obj or {}
    use_sync = context.scene.tool_settings.use_uv_select_sync
    saved_states = {}
    has_active_work = False

    for ob_name, edge_indices in objs_target_edges.items():
        ob = bpy.data.objects.get(ob_name)
        if not ob or not edge_indices:
            continue

        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        bm.verts.ensure_lookup_table()

        uv_layer = bm.loops.layers.uv.verify()
        pin_layer = (
            bm.loops.layers.bool.get("pin_uv")
            or bm.loops.layers.bool.get(".uv_pin")
            or bm.loops.layers.bool.new("pin_uv")
        )
        first_face = next(iter(bm.faces), None)
        has_loop_uv_pin = hasattr(first_face.loops[0][uv_layer], "pin_uv") if first_face and first_face.loops else False

        target_edges = {bm.edges[idx] for idx in edge_indices if idx < len(bm.edges)}
        if not target_edges:
            continue

        # 1. Segments de référence pour le calcul de distance
        cut_segments = []
        cut_vert_indices = set()
        for e in target_edges:
            for v in e.verts:
                cut_vert_indices.add(v.index)
            for loop in e.link_loops:
                if loop.face.select and not loop.face.hide:
                    cut_segments.append((loop[uv_layer].uv.copy(), loop.link_loop_next[uv_layer].uv.copy()))

        if not cut_segments:
            continue

        def dist_to_edges(pt):
            min_d = float('inf')
            for a, b in cut_segments:
                ab = b - a
                len_sq = ab.length_squared
                if len_sq < 1e-12:
                    d = (pt - a).length
                else:
                    t = max(0.0, min(1.0, (pt - a).dot(ab) / len_sq))
                    d = (pt - (a + t * ab)).length
                if d < min_d:
                    min_d = d
            return min_d

        # 2. Enregistrer la transformation initiale (Procrustes 2D) de chaque îlot
        islands = get_connected_uv_islands(bm, uv_layer)
        offsets_map = island_offsets_by_obj.get(ob_name, {})
        island_transforms = []

        for isl_faces in islands:
            total_area = 0.0
            weighted_center = Vector((0.0, 0.0))
            orig_loops = []
            isl_offset = Vector((0.0, 0.0))
            touches_target = False

            for f in isl_faces:
                if f.index in offsets_map and isl_offset.length == 0.0:
                    isl_offset = offsets_map[f.index].copy()
                pts = [l[uv_layer].uv.copy() for l in f.loops]
                a = _poly_area_2d(pts)
                c = sum(pts, Vector((0.0, 0.0))) / len(pts)
                total_area += a
                weighted_center += c * a
                for l_idx, l in enumerate(f.loops):
                    if l.edge in target_edges:
                        touches_target = True
                    orig_loops.append((f.index, l_idx, l[uv_layer].uv.copy()))

            if touches_target and total_area > 1e-12:
                island_transforms.append({
                    "face_indices": [f.index for f in isl_faces],
                    "area": total_area,
                    "centroid": (weighted_center / total_area) + isl_offset,
                    "orig_loops": orig_loops,
                    "offset": isl_offset,
                })

        # 3. Nettoyage temporaire des seams non coupées qui ne séparent pas d'UV
        saved_seams = {e.index: e.seam for e in bm.edges}
        for e in bm.edges:
            if e.seam and e not in target_edges:
                is_uv_split = (len(e.link_loops) < 2)
                if not is_uv_split and len(e.link_loops) == 2:
                    l1, l2 = e.link_loops[0], e.link_loops[1]
                    uv_a1, uv_a2 = l1[uv_layer].uv, l1.link_loop_next[uv_layer].uv
                    uv_b1, uv_b2 = l2[uv_layer].uv, l2.link_loop_next[uv_layer].uv
                    same_dir = (uv_a1 - uv_b1).length < 1e-5 and (uv_a2 - uv_b2).length < 1e-5
                    opp_dir = (uv_a1 - uv_b2).length < 1e-5 and (uv_a2 - uv_b1).length < 1e-5
                    is_uv_split = not (same_dir or opp_dir)
                if not is_uv_split:
                    e.seam = False

        # 4. Déterminer les sommets libres dans le rayon (en excluant les charnières)
        hinge_indices = hinge_verts_by_obj.get(ob_name, set())
        active_vert_indices = cut_vert_indices - hinge_indices

        for f in bm.faces:
            if not f.select or f.hide:
                continue
            for loop in f.loops:
                v_idx = loop.vert.index
                if v_idx not in hinge_indices and dist_to_edges(loop[uv_layer].uv) <= radius:
                    active_vert_indices.add(v_idx)

        # Garantie d'ancrage : pour chaque îlot, toujours garder épinglés les 2 sommets
        # les plus éloignés de la coupe afin que le corps principal de l'îlot ne pivote jamais
        for isl_faces in islands:
            isl_verts = {}
            for f in isl_faces:
                for l in f.loops:
                    v_idx = l.vert.index
                    if v_idx not in cut_vert_indices:
                        d = dist_to_edges(l[uv_layer].uv)
                        if v_idx not in isl_verts or d > isl_verts[v_idx]:
                            isl_verts[v_idx] = d
            if len(isl_verts) >= 2:
                sorted_v = sorted(isl_verts.items(), key=lambda item: item[1], reverse=True)
                active_vert_indices.discard(sorted_v[0][0])
                active_vert_indices.discard(sorted_v[1][0])

        # 5. Sauvegarde des pins et sélections + épinglage hors rayon
        saved_pins = {}
        saved_uv_vert_sel = {}
        saved_uv_edge_sel = {}
        saved_3d_edge_sel = {e.index: e.select for e in bm.edges}

        for f in bm.faces:
            for l_idx, loop in enumerate(f.loops):
                key = (f.index, l_idx)
                saved_pins[key] = loop[uv_layer].pin_uv if has_loop_uv_pin else loop[pin_layer]
                is_pinned = (loop.vert.index not in active_vert_indices)

                if has_loop_uv_pin:
                    loop[uv_layer].pin_uv = is_pinned
                else:
                    loop[pin_layer] = is_pinned

                if hasattr(loop, "uv_select_vert"):
                    saved_uv_vert_sel[key] = loop.uv_select_vert
                    if not use_sync and f.select and not f.hide:
                        loop.uv_select_vert = True
                if hasattr(loop, "uv_select_edge"):
                    saved_uv_edge_sel[key] = loop.uv_select_edge
                    if not use_sync and f.select and not f.hide:
                        loop.uv_select_edge = True

        saved_states[ob_name] = {
            "pins": saved_pins,
            "sel_vert": saved_uv_vert_sel,
            "sel_edge": saved_uv_edge_sel,
            "sel_3d_edge": saved_3d_edge_sel,
            "seams": saved_seams,
            "has_loop_uv_pin": has_loop_uv_pin,
            "island_transforms": island_transforms,
        }

    # 6. Exécution de l'Unfold
    if method == 'MINIMUM_STRETCH':
        bpy.ops.uv.minimize_stretch(fill_holes=False, blend=0.0, iterations=iterations)
    else:
        bpy.ops.uv.unwrap(method=method, fill_holes=False, margin_method='FRACTION', margin=0.0)

    # 6b. Détection et résolution automatique uniquement des vraies faces retournées
    if auto_fix_overlaps:
        has_flipped_face = False
        for ob_name in saved_states:
            ob = bpy.data.objects.get(ob_name)
            if not ob:
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            uv_layer = bm.loops.layers.uv.verify()

            for f in bm.faces:
                if not f.select or f.hide:
                    continue
                pts = [l[uv_layer].uv for l in f.loops]
                signed_area = 0.0
                for i in range(len(pts)):
                    j = (i + 1) % len(pts)
                    signed_area += pts[i].x * pts[j].y - pts[j].x * pts[i].y
                if signed_area <= 1e-9:
                    has_flipped_face = True
                    break
            if has_flipped_face:
                break

        if has_flipped_face:
            bpy.ops.uv.minimize_stretch(
                fill_holes=False,
                blend=0.0,
                iterations=max(20, iterations),
            )

    # 7. Recalage exact (Procrustes 2D) et restauration
    for ob_name, st in saved_states.items():
        ob = bpy.data.objects.get(ob_name)
        if not ob:
            continue
        edge_indices = objs_target_edges.get(ob_name, set())
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        bm.edges.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        uv_layer = bm.loops.layers.uv.verify()
        pin_layer = bm.loops.layers.bool.get("pin_uv") or bm.loops.layers.bool.get(".uv_pin")
        has_loop_uv_pin = st["has_loop_uv_pin"]

        for tr in st["island_transforms"]:
            isl_faces = [bm.faces[idx] for idx in tr["face_indices"]]

            # Compter combien de sommets sont restés épinglés pendant l'unfold
            pinned_verts = set()
            for f in isl_faces:
                for l in f.loops:
                    is_p = l[uv_layer].pin_uv if has_loop_uv_pin else (l[pin_layer] if pin_layer else False)
                    if is_p:
                        pinned_verts.add(l.vert.index)

            # Si l'îlot a déjà >= 2 sommets épinglés, il est ancré : on ne le recalcule pas
            if len(pinned_verts) >= 2 and tr["offset"].length == 0.0:
                continue

            new_area = 0.0
            new_weighted_center = Vector((0.0, 0.0))
            for f in isl_faces:
                pts = [l[uv_layer].uv.copy() for l in f.loops]
                a = _poly_area_2d(pts)
                c = sum(pts, Vector((0.0, 0.0))) / len(pts)
                new_area += a
                new_weighted_center += c * a

            if new_area > 1e-12:
                new_centroid = new_weighted_center / new_area
                target_centroid = tr["centroid"]
                scale_factor = (tr["area"] / new_area) ** 0.5

                # Vérifier si l'îlot est complètement détaché (aucun sommet épinglé dans cet îlot)
                is_free_island = (len(pinned_verts) == 0)

                if is_free_island:
                    # Aucun angle imposé par l'unwrap sur un îlot détaché : on aligne sur les arêtes opposées à la coupe
                    num = 0.0
                    den = 0.0
                    for f_idx, l_idx, orig_uv in tr["orig_loops"]:
                        l = bm.faces[f_idx].loops[l_idx]
                        if l.edge.index in edge_indices:
                            continue
                        curr_uv = l[uv_layer].uv
                        p = curr_uv - new_centroid
                        q = (orig_uv + tr["offset"]) - target_centroid
                        num += p.x * q.y - p.y * q.x
                        den += p.x * q.x + p.y * q.y
                else:
                    num = 0.0
                    den = 0.0
                    for f_idx, l_idx, orig_uv in tr["orig_loops"]:
                        curr_uv = bm.faces[f_idx].loops[l_idx][uv_layer].uv
                        p = curr_uv - new_centroid
                        q = (orig_uv + tr["offset"]) - target_centroid
                        num += p.x * q.y - p.y * q.x
                        den += p.x * q.x + p.y * q.y

                angle = math.atan2(num, den) if (abs(num) > 1e-12 or abs(den) > 1e-12) else 0.0
                rot_mat = Matrix.Rotation(angle, 2)

                for f in isl_faces:
                    for l in f.loops:
                        rel = l[uv_layer].uv - new_centroid
                        l[uv_layer].uv = target_centroid + (rot_mat @ rel) * scale_factor

        for f in bm.faces:
            for l_idx, loop in enumerate(f.loops):
                key = (f.index, l_idx)
                if key in st["pins"]:
                    if has_loop_uv_pin:
                        loop[uv_layer].pin_uv = st["pins"][key]
                    elif pin_layer:
                        loop[pin_layer] = st["pins"][key]
                if key in st["sel_vert"] and hasattr(loop, "uv_select_vert"):
                    loop.uv_select_vert = st["sel_vert"][key]
                if key in st["sel_edge"] and hasattr(loop, "uv_select_edge"):
                    loop.uv_select_edge = st["sel_edge"][key]

        for e in bm.edges:
            if e.index in st["seams"]:
                e.seam = st["seams"][e.index]
            if use_sync and e.index in st["sel_3d_edge"]:
                e.select = st["sel_3d_edge"][e.index]

        bmesh.update_edit_mesh(me)