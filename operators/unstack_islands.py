from collections import defaultdict
import math
import bmesh
from bpy.types import Operator
from bpy.props import FloatProperty, IntProperty, EnumProperty, BoolProperty

from ..utils.uv_utils import (
    get_bbox,
    calc_bbox_center,
    refresh_all_active_uv_overlays,
    get_island_backup_uvs,
    set_operator_adjusting,
)


class UntackIslands(Operator):
    bl_idname = "uv.pulsar_unstack_islands"
    bl_label = "Unstack"
    bl_description = "Separate stacked UV islands to a UDIM tile, spread them with a margin, or restore their original position"
    bl_options = {'REGISTER', 'UNDO'}

    unstack_mode: EnumProperty(
        name="Mode",
        description="Method used to separate stacked UV islands",
        items=[
            ('UDIM', "UDIM Tile", "Keep one island in 0-1 space and move duplicates to an adjacent UDIM tile"),
            ('SPREAD', "Spread", "Align stacked islands side by side with a UV margin"),
        ],
        default='UDIM',
    )

    axis: EnumProperty(
        items=[
            ("U", "X", "", 0),
            ("-U", "-X", "", 1),
            ("V", "Y", "", 2),
            ("-V", "-Y", "", 3),
        ],
        name="Axis",
        default="U",
    )

    distance: IntProperty(
        name="UDIM Distance",
        description="Number of UDIM tiles to offset stacked duplicates",
        default=1,
        min=1,
    )

    margin: FloatProperty(
        name="Margin",
        description="UV spacing between islands in Spread mode",
        default=0.005,
        min=0.0,
        max=1.0,
        step=0.01,
        precision=3,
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
        description="Return stacked islands to their exact original UV coordinates before stacking",
        default=False,
    )

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True

        layout.prop(self, "restore_position")
        layout.prop(self, "restore_scale")

        col = layout.column(align=True)
        col.enabled = not self.restore_position
        col.prop(self, "unstack_mode", expand=True)
        col.separator(factor=0.5)
        col.prop(self, "axis", expand=True)

        if self.unstack_mode == 'UDIM':
            col.prop(self, "distance")
            col.prop(self, "keep_non_flipped")
        else:
            col.prop(self, "margin")

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def is_island_flipped(self, uv, island):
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

    def _apply_scale_restoration(self, ob_name, uv, island, backup):
        if not self.restore_scale or backup is None:
            return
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

    def get_selected_uv_islands(self, bm, uv, uv_mode):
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

    def invoke(self, context, event):
        set_operator_adjusting(False)
        return self.execute(context)

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        stacked_groups = defaultdict(list)

        # 1. Regrouper les îlots sélectionnés qui partagent exactement le même centre
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                bbox = get_bbox(uv, island)
                cx, cy = calc_bbox_center(bbox)
                center_key = (round(cx, 5), round(cy, 5))
                flipped = self.is_island_flipped(uv, island)
                stacked_groups[center_key].append((flipped, ob, [f.index for f in island]))

        # Ne conserver que les groupes contenant au moins 2 îlots empilés
        active_groups = [grp for grp in stacked_groups.values() if len(grp) > 1]

        if not active_groups:
            self.report({'INFO'}, "No islands to unstack")
            return {'CANCELLED'}

        modified_meshes = set()
        restored_pos_count = 0

        # 2. Traiter chaque groupe empilé
        for group in active_groups:
            # En mode Original Position, on traite tous les îlots du groupe
            if self.restore_position:
                items_to_process = group
            else:
                # Conserver 1 îlot fixe (non-flippé en priorité)
                if self.keep_non_flipped:
                    keep_idx = next((i for i, item in enumerate(group) if not item[0]), len(group) - 1)
                else:
                    keep_idx = 0
                anchor_item = group[keep_idx]
                items_to_process = [item for i, item in enumerate(group) if i != keep_idx]

                # Calculer la borne de départ pour le mode Spread
                anchor_ob = anchor_item[1]
                anchor_bm = bmesh.from_edit_mesh(anchor_ob.data)
                anchor_uv = anchor_bm.loops.layers.uv.verify()
                anchor_bm.faces.ensure_lookup_table()
                anchor_island = [anchor_bm.faces[idx] for idx in anchor_item[2]]
                anchor_bbox = get_bbox(anchor_uv, anchor_island)

                if self.axis == 'U':
                    spread_bound = anchor_bbox[1][0]
                elif self.axis == '-U':
                    spread_bound = anchor_bbox[0][0]
                elif self.axis == 'V':
                    spread_bound = anchor_bbox[1][1]
                else:
                    spread_bound = anchor_bbox[0][1]

            for _, ob, face_indices in items_to_process:
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                uv = bm.loops.layers.uv.verify()
                bm.faces.ensure_lookup_table()
                island = [bm.faces[idx] for idx in face_indices]
                backup = get_island_backup_uvs(ob.name, island)

                # Cas A : Restauration de la position (et rotation) d'origine
                if self.restore_position and backup is not None:
                    if self.restore_scale:
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = backup[(f.index, l.vert.index)]
                    else:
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
                    modified_meshes.add(me)
                    continue

                # Restaurer l'échelle d'origine si demandé avant le déplacement
                self._apply_scale_restoration(ob.name, uv, island, backup)

                # Cas B : Décalage vers la tuile UDIM voisine
                if self.unstack_mode == 'UDIM':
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

                # Cas C : Étalement côte à côte avec marge (Spread)
                else:
                    bbox = get_bbox(uv, island)
                    if self.axis == 'U':
                        offset = (spread_bound - bbox[0][0]) + self.margin
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = (l[uv].uv[0] + offset, l[uv].uv[1])
                        spread_bound += self.margin + abs(bbox[0][0] - bbox[1][0])
                    elif self.axis == '-U':
                        offset = (spread_bound - bbox[1][0]) - self.margin
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = (l[uv].uv[0] + offset, l[uv].uv[1])
                        spread_bound -= self.margin + abs(bbox[0][0] - bbox[1][0])
                    elif self.axis == 'V':
                        offset = (spread_bound - bbox[0][1]) + self.margin
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = (l[uv].uv[0], l[uv].uv[1] + offset)
                        spread_bound += self.margin + abs(bbox[0][1] - bbox[1][1])
                    elif self.axis == '-V':
                        offset = (spread_bound - bbox[1][1]) - self.margin
                        for f in island:
                            for l in f.loops:
                                l[uv].uv = (l[uv].uv[0], l[uv].uv[1] + offset)
                        spread_bound -= self.margin + abs(bbox[0][1] - bbox[1][1])

                modified_meshes.add(me)

        for me in modified_meshes:
            bmesh.update_edit_mesh(me)

        if self.restore_position and restored_pos_count == 0:
            self.report({'WARNING'}, "No saved original position found; unstacked using selected mode instead")

        refresh_all_active_uv_overlays(context)
        set_operator_adjusting(True)
        return {'FINISHED'}
