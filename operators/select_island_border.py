import bmesh
from bpy.types import Operator


class SelectIslandBorder(Operator):
    bl_idname = "uv.pulsar_select_island_border"
    bl_label = "Select Island Border"
    bl_description = "Select Island Border"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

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

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        found_border = False

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            islands = self.get_selected_uv_islands(bm, uv, uv_mode)
            if not islands:
                continue

            for island in islands:
                border_loops = set()

                for f in island:
                    f.uv_select_set(False)
                    for l in f.loops:
                        l.uv_select_edge_set(False)
                        l.uv_select_vert_set(False)

                        v1 = l.vert
                        v2 = l.link_loop_next.vert
                        uv1 = l[uv].uv.to_tuple(5)
                        uv2 = l.link_loop_next[uv].uv.to_tuple(5)

                        is_border = True
                        for radial_l in l.edge.link_loops:
                            if radial_l == l or radial_l.face not in island:
                                continue
                            r_v1 = radial_l.vert
                            r_v2 = radial_l.link_loop_next.vert
                            r_uv1 = radial_l[uv].uv.to_tuple(5)
                            r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)

                            other_uv_map = {r_v1: r_uv1, r_v2: r_uv2}
                            if other_uv_map.get(v1) == uv1 and other_uv_map.get(v2) == uv2:
                                is_border = False
                                break

                        if is_border:
                            border_loops.add(l)

                for l in border_loops:
                    l.uv_select_edge_set(True)
                    l.uv_select_vert_set(True)
                    l.link_loop_next.uv_select_vert_set(True)
                    found_border = True

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        # Basculer en mode EDGE si on était en mode FACE pour afficher la bordure d'arêtes
        if found_border and uv_mode == 'FACE':
            scene.tool_settings.uv_select_mode = 'EDGE'

        return {'FINISHED'}
