from collections import defaultdict
import math

import bmesh
from bpy.types import Operator
from bpy.props import IntProperty, EnumProperty, BoolProperty

from ..functions import get_addon_preferences
from ..utils.uv_utils import (
    get_bbox,
    calc_bbox_center,
    refresh_all_active_uv_overlays,
    get_island_backup_uvs,
)


class UnstackOverlappedUvs(Operator):
    bl_idname = "uv.pulsar_unstack_overlapped_uvs"
    bl_label = "Unstack Similar"
    bl_description = "Transfer overlapped UVs to another UDIM, or restore their pre-stack scale and position"
    bl_options = {'REGISTER', 'UNDO'}

    distance: IntProperty(
        name="Distance",
        default=1,
        min=1,
    )
    axis: EnumProperty(
        items=[
            ("U", "X", "", 0),
            ("-U", "-X", "", 1),
            ("V", "Y", "", 2),
            ("-V", "-Y", "", 3),
        ],
        name="Axis",
    )
    keep_non_flipped: BoolProperty(
        name="Keep Non-Flipped",
        description="Prioritize keeping an unflipped island in the original 0-1 tile",
        default=True,
    )
    restore_scale: BoolProperty(
        name="Original Scale",
        description="Restore each moved island's original UV scale before Stack Similar resized it",
        default=True,
    )
    restore_position: BoolProperty(
        name="Original Position",
        description="Return overlapped islands to their exact original UV coordinates before stacking",
        default=False,
    )

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "restore_position")
        layout.prop(self, "restore_scale")

        col = layout.column(align=True)
        col.enabled = not self.restore_position
        col.prop(self, "distance")
        col.prop(self, "axis", expand=True)
        col.prop(self, "keep_non_flipped")

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def is_island_flipped(self, uv, island):
        """Retourne True si l'aire UV signée de l'île est négative (flippée)."""
        signed_area = 0.0
        for f in island:
            loops = f.loops
            n = len(loops)
            for i in range(n):
                uv1 = loops[i][uv].uv
                uv2 = loops[(i + 1) % n][uv].uv
                signed_area += (uv1.x * uv2.y) - (uv2.x * uv1.y)
        return signed_area < 0.0

    def _compute_uv_area(self, uv_getter, island):
        area = 0.0
        for f in island:
            loops = f.loops
            n = len(loops)
            for i in range(n):
                u1, v1 = uv_getter(f, loops[i])
                u2, v2 = uv_getter(f, loops[(i + 1) % n])
                area += (u1 * v2) - (u2 * v1)
        return abs(area) * 0.5

    def get_selected_uv_islands(self, bm, uv, uv_mode):
        """Sépare correctement les îlots UV sélectionnés même lorsqu'ils sont empilés."""
        seed_faces = set()
        for f in bm.faces:
            if not f.select:
                continue
            if uv_mode == 'VERTEX':
                if any(l.uv_select_vert for l in f.loops):
                    seed_faces.add(f)
            elif uv_mode == 'EDGE':
                if any(l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)
            elif uv_mode == 'FACE':
                if f.uv_select:
                    seed_faces.add(f)
            else:
                if f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)

        visited_all = set()
        islands = []

        for seed in seed_faces:
            if seed in visited_all:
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

                        other_uv_map = {r_v1: r_uv1, r_v2: r_uv2}
                        if other_uv_map.get(v1) == uv1 and other_uv_map.get(v2) == uv2:
                            island.add(other_f)
                            stack.append(other_f)

            visited_all.update(island)
            islands.append(island)

        return islands

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        all_islands = defaultdict(list)

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                bbox = get_bbox(uv, island)
                bbox_center_u, bbox_center_v = calc_bbox_center(bbox)
                bbox_center = (round(bbox_center_u, 5), round(bbox_center_v, 5))
                flipped = self.is_island_flipped(uv, island)
                all_islands[bbox_center].append((flipped, ob, [f.index for f in island]))

        overlapped_islands = defaultdict(list)
        for bbox_center, group in all_islands.items():
            if len(group) > 1:
                if self.restore_position:
                    # En mode Restore Position, on traite tous les îlots du groupe empilé
                    for _, ob, face_indices in group:
                        overlapped_islands[ob].append(face_indices)
                else:
                    if self.keep_non_flipped:
                        keep_idx = next((i for i, item in enumerate(group) if not item[0]), len(group) - 1)
                        group.pop(keep_idx)
                    else:
                        group.pop()

                    for _, ob, face_indices in group:
                        overlapped_islands[ob].append(face_indices)

        if not overlapped_islands:
            return {'FINISHED'}

        restored_pos_count = 0

        for ob in context.objects_in_mode_unique_data:
            island_groups = overlapped_islands.get(ob)
            if not island_groups:
                continue

            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()
            bm.faces.ensure_lookup_table()

            for face_indices in island_groups:
                island = [bm.faces[idx] for idx in face_indices]
                backup = get_island_backup_uvs(ob.name, island)

                # Mode 1 : Restauration de la position (et rotation) d'origine, avec ou sans l'échelle d'origine
                if self.restore_position and backup is not None:
                    if self.restore_scale:
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = backup[(f.index, l.vert.index)]
                    else:
                        # Partir des UVs d'origine (bonne position + bonne rotation) et appliquer la taille actuelle
                        orig_area = self._compute_uv_area(lambda f, l: backup[(f.index, l.vert.index)], island)
                        curr_area = self._compute_uv_area(lambda f, l: (l[uv].uv.x, l[uv].uv.y), island)
                        scale_factor = math.sqrt(curr_area / orig_area) if (orig_area > 1e-10 and curr_area > 1e-10) else 1.0

                        orig_us = [backup[(f.index, l.vert.index)][0] for f in island for l in f.loops]
                        orig_vs = [backup[(f.index, l.vert.index)][1] for f in island for l in f.loops]
                        orig_cx = (min(orig_us) + max(orig_us)) * 0.5
                        orig_cy = (min(orig_vs) + max(orig_vs)) * 0.5

                        for f in island:
                            for l in f.loops:
                                bu, bv = backup[(f.index, l.vert.index)]
                                l[uv].uv = (
                                    orig_cx + (bu - orig_cx) * scale_factor,
                                    orig_cy + (bv - orig_cy) * scale_factor,
                                )
                    restored_pos_count += 1
                    continue

                # Option : Restaurer l'échelle d'origine avant de déplacer vers l'autre UDIM
                if self.restore_scale and backup is not None:
                    orig_area = self._compute_uv_area(lambda f, l: backup[(f.index, l.vert.index)], island)
                    curr_area = self._compute_uv_area(lambda f, l: (l[uv].uv.x, l[uv].uv.y), island)
                    if curr_area > 1e-10 and orig_area > 1e-10:
                        scale_factor = math.sqrt(orig_area / curr_area)
                        if abs(scale_factor - 1.0) > 1e-4:
                            cx, cy = calc_bbox_center(get_bbox(uv, island))
                            for f in island:
                                for l in f.loops:
                                    du = (l[uv].uv.x - cx) * scale_factor
                                    dv = (l[uv].uv.y - cy) * scale_factor
                                    l[uv].uv = (cx + du, cy + dv)

                # Décalage vers la tuile UDIM voisine
                for f in island:
                    for l in f.loops:
                        u, v = l[uv].uv
                        if self.axis == "U":
                            l[uv].uv = (u + self.distance, v)
                        elif self.axis == "-U":
                            l[uv].uv = (u - self.distance, v)
                        elif self.axis == "V":
                            l[uv].uv = (u, v + self.distance)
                        elif self.axis == "-V":
                            l[uv].uv = (u, v - self.distance)

            bmesh.update_edit_mesh(me)

        if self.restore_position and restored_pos_count == 0:
            self.report({'WARNING'}, "No saved original position found for overlapped islands; moved to UDIM instead")

        refresh_all_active_uv_overlays(context)
        return {'FINISHED'}
