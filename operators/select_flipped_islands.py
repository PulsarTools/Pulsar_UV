import bmesh
from bpy.types import Operator


class SelectFlippedIslands(Operator):
    bl_idname = "uv.pulsar_select_flipped_islands"
    bl_label = "Select Flipped Islands"
    bl_description = "Select Flipped Islands"
    bl_options = {'UNDO', 'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_all_uv_islands(self, bm, uv):
        seed_faces = {f for f in bm.faces if f.select}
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

    def is_flipped_island(self, uv, island):
        for f in island:
            if len(f.loops) < 3:
                continue
            sum_c = 0.0
            for i in range(len(f.loops)):
                a = f.loops[i][uv].uv
                b = f.loops[(i + 1) % len(f.loops)][uv].uv
                sum_c += b.cross(a)
            if sum_c > 0.000001:
                return True
        return False

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        flipped_count = 0

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for f in bm.faces:
                f.uv_select_set(False)
                for l in f.loops:
                    l.uv_select_edge_set(False)
                    l.uv_select_vert_set(False)

            for island in self.get_all_uv_islands(bm, uv):
                if self.is_flipped_island(uv, island):
                    flipped_count += 1
                    for f in island:
                        f.uv_select_set(True)
                        for l in f.loops:
                            l.uv_select_edge_set(True)
                            l.uv_select_vert_set(True)

            bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        if flipped_count == 0:
            self.report({'INFO'}, "No flipped islands found")

        return {'FINISHED'}
