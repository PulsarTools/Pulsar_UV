import bpy
import bmesh
from bpy.types import Operator


from ..utils.uv_utils import (
    get_bbox,
    calc_bbox_center,
    refresh_all_active_uv_overlays,
    backup_island_uvs,
)

class StackIslands(Operator):
    bl_idname = "uv.pulsar_stack_islands"
    bl_label = "Stack Islands"
    bl_description = "Stacks the selected islands on top of each other"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_selected_uv_islands(self, bm, uv, uv_mode):
        """Trouve uniquement les îlots UV contenant une sélection réelle dans Blender 5."""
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
            else:  # ISLAND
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
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                    edge_uv = frozenset((uv1, uv2))
                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                        if frozenset((r_uv1, r_uv2)) == edge_uv:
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
        all_selected_islands = []

        # 1. Collecter uniquement les îlots sélectionnés et leurs centres
        centers = []
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            islands = self.get_selected_uv_islands(bm, uv, uv_mode)
            if islands:
                all_selected_islands.append((ob, me, bm, uv, islands))
                for island in islands:
                    bbox = get_bbox(uv, island)
                    centers.append(calc_bbox_center(bbox))

        if not centers:
            return {'CANCELLED'}

        # 2. Calculer le point médian exact des îlots sélectionnés (sans bpy.ops.uv.snap_cursor)
        median_point_u = sum(c[0] for c in centers) / len(centers)
        median_point_v = sum(c[1] for c in centers) / len(centers)

        # 3. Empiler uniquement les îlots sélectionnés sur ce point médian
        for ob, me, bm, uv, islands in all_selected_islands:
            for island in islands:
                bbox = get_bbox(uv, island)
                bbox_center = calc_bbox_center(bbox)
                offset_u = median_point_u - bbox_center[0]
                offset_v = median_point_v - bbox_center[1]

                backup_island_uvs(ob.name, bm, uv, island)

                for f in island:
                    f.uv_select_set(True)
                    for l in f.loops:
                        l[uv].uv = (l[uv].uv[0] + offset_u, l[uv].uv[1] + offset_v)
                        l.uv_select_edge_set(True)
                        l.uv_select_vert_set(True)

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        refresh_all_active_uv_overlays(context)
        return {'FINISHED'}
