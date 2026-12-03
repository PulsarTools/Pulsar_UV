from collections import defaultdict

import bmesh
from bpy.types import Operator
from bpy.props import IntProperty


class SelectSimilarIslands(Operator):
    bl_idname = "uv.pulsar_select_similar_islands"
    bl_label = "Select Similar Islands"
    bl_description = "Select Similar Islands"
    bl_options = {'REGISTER', 'UNDO'}

    threshold: IntProperty(
        name="Threshold",
        default=10,
        min=0,
        max=1000,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_uv_islands(self, bm, uv, uv_mode, only_selected=True):
        seed_faces = set()
        for f in bm.faces:
            if not f.select:
                continue
            if not only_selected:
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

    def get_island_signature_and_size(self, uv, island):
        """Calcule la signature topologique et les dimensions (largeur, hauteur) d'un îlot UV."""
        min_u = float('inf')
        max_u = float('-inf')
        min_v = float('inf')
        max_v = float('-inf')

        unique_uv_verts = set()
        total_loops = 0

        for f in island:
            total_loops += len(f.loops)
            for l in f.loops:
                u, v = l[uv].uv
                unique_uv_verts.add((round(u, 5), round(v, 5)))
                if u < min_u:
                    min_u = u
                if u > max_u:
                    max_u = u
                if v < min_v:
                    min_v = v
                if v > max_v:
                    max_v = v

        # Signature : (nombre de faces, nombre total de coins, nombre de sommets UV)
        signature = (len(island), total_loops, len(unique_uv_verts))
        # Dimensions triées pour détecter même si l'îlot est pivoté à 90°
        dims = tuple(sorted((max_u - min_u, max_v - min_v)))
        return signature, dims

    def is_same_size(self, target_dims, current_dims):
        delta = 0.0001 * self.threshold
        w_target, h_target = target_dims
        w_curr, h_curr = current_dims
        return (
            abs(w_target - w_curr) <= delta
            and abs(h_target - h_curr) <= delta
        )

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        reference_islands = defaultdict(list)

        # 1. Enregistrer les signatures et dimensions des îlots sélectionnés
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_uv_islands(bm, uv, uv_mode, only_selected=True):
                sig, dims = self.get_island_signature_and_size(uv, island)
                reference_islands[sig].append(dims)

        if not reference_islands:
            self.report({'INFO'}, "Select at least one island first")
            return {'CANCELLED'}

        # 2. Sélectionner tous les îlots ayant la même topologie et les mêmes dimensions
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_uv_islands(bm, uv, uv_mode, only_selected=False):
                sig, dims = self.get_island_signature_and_size(uv, island)
                target_dims_list = reference_islands.get(sig)
                if not target_dims_list:
                    continue

                if any(self.is_same_size(t_dims, dims) for t_dims in target_dims_list):
                    for f in island:
                        f.uv_select_set(True)
                        for l in f.loops:
                            l.uv_select_edge_set(True)
                            l.uv_select_vert_set(True)

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        return {'FINISHED'}
