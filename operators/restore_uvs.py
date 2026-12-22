import bpy
import bmesh
from bpy.types import Operator
from bpy.props import EnumProperty, FloatProperty, BoolProperty
from mathutils import Vector
from mathutils.kdtree import KDTree


class RestoreUvs(Operator):
    bl_idname = "uv.pulsar_restore_uvs"
    bl_label = "Rebuild Mirrored UVs"
    bl_description = "Applies 'Mirror' modifier if active. Mirrors UVs across mirror axis."
    bl_options = {'REGISTER', 'UNDO'}

    apply_mirror: BoolProperty(
        name="Apply Mirror Modifier",
        description="Automatically apply active Mirror modifier before restoring UVs",
        default=True,
    )

    axis: EnumProperty(
        name="Mirror Axis",
        description="Axis used for the mirror symmetry",
        items=(
            ('AUTO', "Auto (Modifier)", "Detect axis from Mirror modifier, fallback to X"),
            ('X', "X", "Mirror along X axis"),
            ('Y', "Y", "Mirror along Y axis"),
            ('Z', "Z", "Mirror along Z axis"),
        ),
        default='AUTO',
    )

    source_side: EnumProperty(
        name="Source Side",
        description="Which 3D side holds the custom UVs to mirror",
        items=(
            ('AUTO', "Auto (Original Side)", "Automatically detect the original side before mirror"),
            ('POS', "Positive (+)", "Copy UVs from + side to - side"),
            ('NEG', "Negative (-)", "Copy UVs from - side to + side"),
        ),
        default='AUTO',
    )

    threshold: FloatProperty(
        name="Threshold",
        description="Distance tolerance for symmetry matching",
        default=0.0005,
        min=0.000001,
        max=0.1,
        precision=5,
    )

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}

    def get_mirror_info(self, ob, detected_info=None):
        """Retourne (axis_idx, original_is_positive)."""
        if detected_info is not None:
            axis_idx, orig_pos = detected_info
        else:
            axis_idx = 0
            orig_pos = True
            for mod in ob.modifiers:
                if mod.type == 'MIRROR':
                    if mod.use_axis[0]:
                        axis_idx = 0
                        orig_pos = not mod.use_bisect_flip_axis[0]
                    elif mod.use_axis[1]:
                        axis_idx = 1
                        orig_pos = not mod.use_bisect_flip_axis[1]
                    elif mod.use_axis[2]:
                        axis_idx = 2
                        orig_pos = not mod.use_bisect_flip_axis[2]
                    break

        if self.axis == 'X':
            axis_idx = 0
        elif self.axis == 'Y':
            axis_idx = 1
        elif self.axis == 'Z':
            axis_idx = 2

        if self.source_side == 'POS':
            orig_pos = True
        elif self.source_side == 'NEG':
            orig_pos = False

        return axis_idx, orig_pos

    def _get_uv_islands(self, bm, uv):
        """Regroupe les faces par vraie connectivité UV (sans jamais traverser une coupure UV)."""
        visited = set()
        islands = []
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
            islands.append(island)
        return islands

    def execute(self, context):
        initial_mode = context.mode
        detected_infos = {}

        # 1. Appliquer le modificateur Mirror si présent et activé
        if self.apply_mirror:
            objects_to_apply = {}
            for ob in context.selected_objects:
                if ob.type != 'MESH':
                    continue
                for mod in ob.modifiers:
                    if mod.type == 'MIRROR' and mod.show_viewport:
                        if mod.use_axis[0]:
                            detected_infos[ob] = (0, not mod.use_bisect_flip_axis[0])
                        elif mod.use_axis[1]:
                            detected_infos[ob] = (1, not mod.use_bisect_flip_axis[1])
                        elif mod.use_axis[2]:
                            detected_infos[ob] = (2, not mod.use_bisect_flip_axis[2])
                        objects_to_apply[ob] = mod.name
                        break

            if objects_to_apply:
                if context.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')

                active_backup = context.view_layer.objects.active
                for ob, mod_name in objects_to_apply.items():
                    context.view_layer.objects.active = ob
                    try:
                        bpy.ops.object.modifier_apply(modifier=mod_name)
                    except RuntimeError as e:
                        self.report({'WARNING'}, f"Could not apply Mirror on {ob.name}: {e}")

                context.view_layer.objects.active = active_backup

        if context.mode != 'EDIT_MESH':
            bpy.ops.object.mode_set(mode='EDIT')

        restored_any = False

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()

            axis_idx, orig_is_positive = self.get_mirror_info(ob, detected_infos.get(ob))

            # KDTree des sommets 3D pour retrouver les jumeaux symétriques
            kd_verts = KDTree(len(bm.verts))
            for i, v in enumerate(bm.verts):
                kd_verts.insert(v.co, i)
            kd_verts.balance()

            # KDTree des centres de faces 3D pour associer chaque face cible à sa face source exacte
            kd_faces = KDTree(len(bm.faces))
            for i, f in enumerate(bm.faces):
                kd_faces.insert(f.calc_center_median(), i)
            kd_faces.balance()

            center_verts = {v for v in bm.verts if abs(v.co[axis_idx]) <= self.threshold}
            if not center_verts:
                continue

            islands = self._get_uv_islands(bm, uv)

            for island in islands:
                island_verts = {v for f in island for v in f.verts}
                island_center_verts = island_verts.intersection(center_verts)

                # Traiter uniquement les îles UV réellement traversées par le plan de symétrie
                # ET possédant des sommets des deux côtés (+ et -)
                has_pos = any(v.co[axis_idx] > self.threshold for v in island_verts)
                has_neg = any(v.co[axis_idx] < -self.threshold for v in island_verts)
                if not island_center_verts or not (has_pos and has_neg):
                    continue

                # Extraire les segments UV posés sur la ligne centrale de symétrie pour cette île
                center_uv_by_vert = {}
                for f in island:
                    for l in f.loops:
                        if l.vert in island_center_verts:
                            center_uv_by_vert[l.vert.index] = l[uv].uv.copy()

                if len(center_uv_by_vert) < 2:
                    continue

                # Calculer l'axe 2D exact de la ligne centrale (même si l'île est tournée en diagonale !)
                pts = list(center_uv_by_vert.values())
                p_start = pts[0]
                p_end = max(pts, key=lambda p: (p - p_start).length_squared)
                p_start = max(pts, key=lambda p: (p - p_end).length_squared)
                axis_dir = (p_end - p_start)
                if axis_dir.length < 1e-7:
                    continue
                axis_dir.normalize()

                # Mapper les UVs sources par (index_face_source, index_sommet_source)
                source_uv_map = {}
                for f in island:
                    f_center = f.calc_center_median()[axis_idx]
                    is_source_face = (f_center >= -self.threshold) if orig_is_positive else (f_center <= self.threshold)
                    if is_source_face:
                        for l in f.loops:
                            source_uv_map[(f.index, l.vert.index)] = l[uv].uv.copy()

                # Refléter exactement autour de la droite 2D (p_start, axis_dir) pour chaque face cible
                for f in island:
                    f_center_co = f.calc_center_median()
                    is_target_face = (f_center_co[axis_idx] < -self.threshold) if orig_is_positive else (f_center_co[axis_idx] > self.threshold)
                    if not is_target_face:
                        continue

                    mirrored_f_co = f_center_co.copy()
                    mirrored_f_co[axis_idx] = -mirrored_f_co[axis_idx]
                    _, src_f_idx, f_dist = kd_faces.find(mirrored_f_co)
                    if src_f_idx is None or f_dist > self.threshold * 2.0:
                        continue

                    for l in f.loops:
                        v = l.vert
                        if v in island_center_verts:
                            continue
                        mirrored_v_co = v.co.copy()
                        mirrored_v_co[axis_idx] = -mirrored_v_co[axis_idx]
                        _, src_v_idx, v_dist = kd_verts.find(mirrored_v_co)

                        src_uv = source_uv_map.get((src_f_idx, src_v_idx))
                        if src_uv is not None and v_dist <= self.threshold:
                            # Réflexion 2D exacte par rapport à l'axe de symétrie de l'île (quelle que soit sa rotation)
                            rel = src_uv - p_start
                            proj = axis_dir * rel.dot(axis_dir)
                            perp = rel - proj
                            l[uv].uv = p_start + proj - perp
                            restored_any = True

            bmesh.update_edit_mesh(me)

        if initial_mode == 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        if not restored_any:
            self.report({'WARNING'}, "No crossed UV islands found to mirror on the symmetry axis. Use 'Mirror' modifier and try again.")
        else:
            self.report({'INFO'}, "Done. UVs mirrored across Mirror axis")

        return {'FINISHED'}