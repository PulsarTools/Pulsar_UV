import bpy
import bmesh
import math
from mathutils import Vector, Matrix
from collections import deque

def align_islands_to_dominant_edges(bm, uv_layer, only_selected=True):
    """Aligne chaque îlot UV à 0°/90° selon l'orientation dominante de ses arêtes (pondérée par la longueur)."""
    islands = get_uv_islands(bm, uv_layer, only_selected=only_selected)
    if not islands:
        return

    for isl in islands:
        # 1. Calcule l'angle dominant modulo 90° (pi/2) via le doublement/quadruplement d'angle (4 * theta)
        sum_cos = 0.0
        sum_sin = 0.0
        min_u, min_v = float('inf'), float('inf')
        max_u, max_v = float('-inf'), float('-inf')

        for f in isl:
            for l in f.loops:
                uv1 = l[uv_layer].uv
                uv2 = l.link_loop_next[uv_layer].uv

                if uv1.x < min_u: min_u = uv1.x
                if uv1.y < min_v: min_v = uv1.y
                if uv1.x > max_u: max_u = uv1.x
                if uv1.y > max_v: max_v = uv1.y

                dx = uv2.x - uv1.x
                dy = uv2.y - uv1.y
                length = math.hypot(dx, dy)
                if length > 1e-7:
                    # Multiplier l'angle par 4 rend les orientations 0°, 90°, 180°, 270° équivalentes
                    angle4 = 4.0 * math.atan2(dy, dx)
                    sum_cos += length * math.cos(angle4)
                    sum_sin += length * math.sin(angle4)

        if abs(sum_cos) < 1e-8 and abs(sum_sin) < 1e-8:
            continue

        # Angle moyen modulo 90° dans [-pi/4, +pi/4]
        dominant_angle = math.atan2(sum_sin, sum_cos) / 4.0

        # Si l'îlot est déjà droit à moins de 0.05°, on ne touche à rien
        if abs(dominant_angle) < 1e-4:
            continue

        center = Vector(((min_u + max_u) * 0.5, (min_v + max_v) * 0.5))
        rot_mat = Matrix.Rotation(-dominant_angle, 2)

        for f in isl:
            for l in f.loops:
                l[uv_layer].uv = (rot_mat @ (l[uv_layer].uv - center)) + center

def get_uv_islands(bm, uv_layer, only_selected=True):
    """Regroupe les faces visibles en îlots connectés dans l'espace UV (API Blender 5)."""
    valid_faces = set()
    for f in bm.faces:
        if not f.select:
            continue
        if only_selected and not (f.uv_select or all(l.uv_select_vert for l in f.loops)):
            continue
        valid_faces.add(f)

    # Associe chaque sommet UV (arrondi à 5 décimales) aux faces qui le partagent
    uv_vert_to_faces = {}
    for f in valid_faces:
        for l in f.loops:
            uv = l[uv_layer].uv
            key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
            uv_vert_to_faces.setdefault(key, set()).add(f)

    visited = set()
    islands = []

    for f in valid_faces:
        if f in visited:
            continue
        island = set()
        queue = deque([f])
        visited.add(f)

        while queue:
            curr = queue.popleft()
            island.add(curr)
            for l in curr.loops:
                uv = l[uv_layer].uv
                key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
                for neighbor in uv_vert_to_faces.get(key, ()):
                    if neighbor not in visited:
                        visited.add(neighbor)
                        queue.append(neighbor)

        islands.append(island)

    return islands

def weld_island_to_neighbor(island, neighbor_island, shared_edge, uv_layer):
    """Aligne, met à l'échelle et soude un micro-îlot à son îlot voisin le long de l'arête partagée."""
    # Trouve les loops de l'arête partagée sur chaque îlot
    island_loops = [l for f in island for l in f.loops if l.edge == shared_edge]
    neighbor_loops = [l for f in neighbor_island for l in f.loops if l.edge == shared_edge]

    if not island_loops or not neighbor_loops:
        return

    # Associe les paires de sommets 3D correspondants sur l'arête
    l_src_a = island_loops[0]
    v_a = l_src_a.vert
    v_b = l_src_a.link_loop_next.vert

    # Trouve les loops correspondants sur l'îlot cible
    l_dst_a = None
    l_dst_b = None
    for nl in neighbor_loops:
        if nl.vert == v_a:
            l_dst_a = nl
        if nl.vert == v_b:
            l_dst_b = nl
        if nl.link_loop_next.vert == v_a:
            l_dst_a = nl.link_loop_next
        if nl.link_loop_next.vert == v_b:
            l_dst_b = nl.link_loop_next

    if not l_dst_a or not l_dst_b:
        return

    # Trouve le loop source pour v_b
    l_src_b = next(
        (l for l in island_loops if l.vert == v_b or l.link_loop_next.vert == v_b),
        None
    )
    if not l_src_b:
        return
    if l_src_b.vert != v_b:
        l_src_b = l_src_b.link_loop_next

    src_p1 = l_src_a[uv_layer].uv.copy()
    src_p2 = l_src_b[uv_layer].uv.copy()
    dst_p1 = l_dst_a[uv_layer].uv.copy()
    dst_p2 = l_dst_b[uv_layer].uv.copy()

    vec_src = src_p2 - src_p1
    vec_dst = dst_p2 - dst_p1

    len_src = vec_src.length
    len_dst = vec_dst.length
    if len_src < 1e-7 or len_dst < 1e-7:
        return

    # Calcule l'angle et le ratio d'échelle pour superposer parfaitement l'arête
    angle = vec_src.angle_signed(vec_dst)
    
    # Applique la transformation rigide (rotation + translation, SANS étirement déformant)
    rot_mat = Matrix.Rotation(angle, 2)

    for f in island:
        for l in f.loops:
            uv = l[uv_layer].uv - src_p1
            uv = (rot_mat @ uv) + dst_p1
            l[uv_layer].uv = uv

    # Snap exact des sommets partagés le long de l'arête commune pour une soudure parfaite (0 décalage)
    vert_to_target_uv = {}
    for nl in neighbor_loops:
        vert_to_target_uv[nl.vert] = nl[uv_layer].uv.copy()
        vert_to_target_uv[nl.link_loop_next.vert] = nl.link_loop_next[uv_layer].uv.copy()

    for f in island:
        for l in f.loops:
            if l.vert in vert_to_target_uv:
                l[uv_layer].uv = vert_to_target_uv[l.vert].copy()


def merge_micro_islands(bm, uv_layer, threshold_ratio=0.005, only_selected=True):
    """Version haute vitesse de la fusion des micro-îlots."""
    islands = get_uv_islands(bm, uv_layer, only_selected=only_selected)
    if len(islands) <= 1:
        return 0

    # Précalcule l'aire de chaque face une seule fois
    face_areas = {f: f.calc_area() for isl in islands for f in isl}
    island_areas = [sum(face_areas[f] for f in isl) for isl in islands]
    total_area = sum(island_areas)

    if total_area <= 1e-8:
        return 0

    min_area = total_area * threshold_ratio
    face_to_island = {}
    for idx, isl in enumerate(islands):
        for f in isl:
            face_to_island[f] = idx

    merged_count = 0
    sorted_indices = sorted(range(len(islands)), key=lambda i: island_areas[i])

    for idx in sorted_indices:
        if island_areas[idx] >= min_area:
            # Puisque la liste est triée par aire croissante, on peut stopper dès qu'on dépasse le seuil !
            break

        isl = islands[idx]
        if not isl:
            continue

        best_edge = None
        best_neighbor_idx = None
        best_len_sq = -1.0  # Utilise la longueur au carré (évite la racine carrée sqrt)

        for f in isl:
            for edge in f.edges:
                if len(edge.link_faces) != 2:
                    continue
                other_face = edge.link_faces[0] if edge.link_faces[1] == f else edge.link_faces[1]
                other_idx = face_to_island.get(other_face)
                if other_idx is not None and other_idx != idx:
                    v1, v2 = edge.verts
                    elen_sq = (v1.co - v2.co).length_squared
                    if elen_sq > best_len_sq:
                        best_len_sq = elen_sq
                        best_edge = edge
                        best_neighbor_idx = other_idx

        if best_edge is not None and best_neighbor_idx is not None:
            neighbor_isl = islands[best_neighbor_idx]
            weld_island_to_neighbor(isl, neighbor_isl, best_edge, uv_layer)

            for f in isl:
                neighbor_isl.add(f)
                face_to_island[f] = best_neighbor_idx
            island_areas[best_neighbor_idx] += island_areas[idx]
            island_areas[idx] = 0.0
            islands[idx].clear()
            merged_count += 1

    return merged_count

class PULSAR_OT_smart_uv_plus(bpy.types.Operator):
    bl_idname = "uv.pulsar_smart_uv_plus"
    bl_label = "Smart UV+"
    bl_description = "Smart UV Project with micro-island welding, auto-seams, alignment, and pixel margin"
    bl_options = {'REGISTER','UNDO'}

    angle_limit: bpy.props.FloatProperty(
        name="Angle Limit",
        description="Angle threshold for Smart UV projection",
        default=math.radians(66.0),
        min=math.radians(1.0),
        max=math.radians(89.0),
        subtype='ANGLE',
    )
    unfold: bpy.props.BoolProperty(
        name="Unfold Islands",
        description="Unwrap islands after projection and micro-island merging",
        default=False,
    )
    merge_micro: bpy.props.BoolProperty(
        name="Merge Micro-Islands",
        description="Weld tiny islands to their largest adjacent neighbor",
        default=True,
    )
    micro_threshold: bpy.props.FloatProperty(
        name="Micro-Island Threshold (%)",
        description="Relative surface area threshold below which islands are welded",
        default=0.5,
        min=0.01,
        max=10.0,
        subtype='PERCENTAGE',
    )
    clear_seams: bpy.props.BoolProperty(
        name="Clear Previous Seams",
        description="Clear existing seams on selected faces before projecting",
        default=True,
    )
    mark_seams: bpy.props.BoolProperty(
        name="Create Seams",
        description="Automatically mark seams from final UV islands",
        default=True,
    )
    auto_align: bpy.props.BoolProperty(
        name="Auto-Align Islands",
        description="Align islands along horizontal/vertical axes",
        default=True,
    )
    texture_size: bpy.props.EnumProperty(
        name="Texture Size",
        description="Target texture resolution used to calculate exact pixel margin",
        items=[
            ('256', "256", "256 x 256 px"),
            ('512', "512", "512 x 512 px"),
            ('1024', "1024", "1024 x 1024 px"),
            ('2048', "2048", "2048 x 2048 px"),
            ('4096', "4096", "4096 x 4096 px"),
            ('8192', "8192", "8192 x 8192 px"),
        ],
        default='2048',
    )
    pixel_margin: bpy.props.IntProperty(
        name="Pixel Margin",
        description="Spacing between UV islands in pixels",
        default=8,
        min=0,
        max=256,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        scene = context.scene
        sync = scene.tool_settings.use_uv_select_sync
        tex_res = int(self.texture_size)
        uv_margin = self.pixel_margin / max(1, tex_res)

        # 0. Efface uniquement si "Clear Seams" est activé
        if self.clear_seams:
            for obj in context.objects_in_mode:
                if obj.type != 'MESH':
                    continue
                bm = bmesh.from_edit_mesh(obj.data)
                for f in bm.faces:
                    if f.select:
                        for edge in f.edges:
                            edge.seam = False
                bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

        # 1. Trouve une zone VIEW_3D pour exécuter smart_project() de façon fiable
        view3d_area = next((a for a in context.screen.areas if a.type == 'VIEW_3D'), None)
        view3d_region = next((r for r in view3d_area.regions if r.type == 'WINDOW'), None) if view3d_area else None

        if view3d_area and view3d_region:
            with context.temp_override(area=view3d_area, region=view3d_region):
                bpy.ops.uv.smart_project(
                    angle_limit=self.angle_limit,
                    island_margin=uv_margin,
                    correct_aspect=True,
                    scale_to_bounds=False,
                )
        else:
            bpy.ops.uv.smart_project(
                angle_limit=self.angle_limit,
                island_margin=uv_margin,
                correct_aspect=True,
                scale_to_bounds=False,
            )

        # 2. Fusion des micro-îlots sur chaque objet édité
        total_merged = 0
        if self.merge_micro:
            for obj in context.objects_in_mode:
                if obj.type != 'MESH':
                    continue
                bm = bmesh.from_edit_mesh(obj.data)
                uv_layer = bm.loops.layers.uv.active
                if not uv_layer:
                    continue

                total_merged += merge_micro_islands(
                    bm,
                    uv_layer,
                    threshold_ratio=self.micro_threshold / 100.0,
                    only_selected=False,
                )
                bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

        # 3. Post-traitement allégé et conditionnel
        def run_post_process():
            # --- ÉTAPE UNFOLD (dépliage propre à partir des frontières d'îlots) ---
            if self.unfold:
                saved_seams_per_obj = []
                for obj in context.objects_in_mode:
                    if obj.type != 'MESH':
                        continue
                    bm = bmesh.from_edit_mesh(obj.data)
                    uv_layer = bm.loops.layers.uv.active
                    if not uv_layer:
                        continue

                    # Sauvegarde l'état actuel des seams pour les restaurer si "Create Seams" est décoché
                    initial_seams = {e for e in bm.edges if e.seam}
                    saved_seams_per_obj.append((obj, bm, initial_seams))

                    # Pose temporairement des seams sur toutes les frontières d'îlots actuels
                    islands = get_uv_islands(bm, uv_layer, only_selected=False)
                    face_to_island = {f: idx for idx, isl in enumerate(islands) for f in isl}
                    for idx, isl in enumerate(islands):
                        for f in isl:
                            for edge in f.edges:
                                if len(edge.link_faces) == 1:
                                    edge.seam = True
                                elif len(edge.link_faces) == 2:
                                    other_f = edge.link_faces[0] if edge.link_faces[1] == f else edge.link_faces[1]
                                    other_idx = face_to_island.get(other_f)
                                    if other_idx is not None and other_idx != idx:
                                        edge.seam = True

                    # S'assure que les UVs de la sélection sont bien actifs pour unwrap()
                    if not sync:
                        for f in bm.faces:
                            if f.select:
                                f.uv_select_set(True)
                                for l in f.loops:
                                    l.uv_select_vert_set(True)
                                    l.uv_select_edge_set(True)
                        bm.uv_select_flush_mode()

                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

                # Exécute le dépliage (Unfold)
                bpy.ops.uv.unwrap(method='CONFORMAL', margin=0.0)

                # Restaure les seams initiaux si "Create Seams" n'était pas activé
                if not self.mark_seams:
                    for obj, bm, initial_seams in saved_seams_per_obj:
                        for e in bm.edges:
                            e.seam = (e in initial_seams)
                        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

            if self.auto_align:
                for obj in context.objects_in_mode:
                    if obj.type != 'MESH':
                        continue
                    bm = bmesh.from_edit_mesh(obj.data)
                    uv_layer = bm.loops.layers.uv.active
                    if not uv_layer:
                        continue
                    align_islands_to_dominant_edges(bm, uv_layer, only_selected=False)
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

            # S'assure que tous les UVs des faces sélectionnées en 3D sont bien sélectionnés dans l'UV Editor
            if not sync:
                for obj in context.objects_in_mode:
                    if obj.type != 'MESH':
                        continue
                    bm = bmesh.from_edit_mesh(obj.data)
                    for f in bm.faces:
                        if f.select:
                            f.uv_select_set(True)
                            for l in f.loops:
                                l.uv_select_vert_set(True)
                                l.uv_select_edge_set(True)
                    bm.uv_select_flush_mode()
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

            if len(context.objects_in_mode) > 1:
                bpy.ops.uv.average_islands_scale()

            if self.mark_seams:
                for obj in context.objects_in_mode:
                    if obj.type != 'MESH':
                        continue
                    bm = bmesh.from_edit_mesh(obj.data)
                    uv_layer = bm.loops.layers.uv.active
                    if not uv_layer:
                        continue
                    islands = get_uv_islands(bm, uv_layer, only_selected=False)
                    face_to_island = {f: idx for idx, isl in enumerate(islands) for f in isl}
                    for idx, isl in enumerate(islands):
                        for f in isl:
                            for edge in f.edges:
                                if len(edge.link_faces) == 1:
                                    edge.seam = True
                                elif len(edge.link_faces) == 2:
                                    other_f = edge.link_faces[0] if edge.link_faces[1] == f else edge.link_faces[1]
                                    other_idx = face_to_island.get(other_f)
                                    if other_idx is not None and other_idx != idx:
                                        edge.seam = True
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

            # Toujours repacker pour garantir l'exactitude de la marge en pixels (même sans Auto-Align)
            bpy.ops.uv.pack_islands(margin=uv_margin, rotate=False)

        if context.area and context.area.type == 'IMAGE_EDITOR':
            run_post_process()
        else:
            uv_area = next((a for a in context.screen.areas if a.type == 'IMAGE_EDITOR'), None)
            window_region = next((r for r in uv_area.regions if r.type == 'WINDOW'), None) if uv_area else None
            if uv_area and window_region:
                with context.temp_override(area=uv_area, region=window_region):
                    run_post_process()
            else:
                run_post_process()

        # Synchronise les réglages de l'opérateur (F9) vers le panneau UI
        if hasattr(scene, "pulsar_smart_uv"):
            settings = scene.pulsar_smart_uv
            settings.angle_limit = self.angle_limit
            if settings.unfold != self.unfold:
                settings.unfold = self.unfold
            if settings.pixel_margin != self.pixel_margin:
                settings.pixel_margin = self.pixel_margin
            if settings.clear_seams != self.clear_seams:
                settings.clear_seams = self.clear_seams
            if settings.mark_seams != self.mark_seams:
                settings.mark_seams = self.mark_seams
            if settings.auto_align != self.auto_align:
                settings.auto_align = self.auto_align
            if settings.merge_micro != self.merge_micro:
                settings.merge_micro = self.merge_micro
            if settings.micro_threshold != self.micro_threshold:
                settings.micro_threshold = self.micro_threshold
            if settings.texture_size != self.texture_size:
                settings.texture_size = self.texture_size   

        return {'FINISHED'}