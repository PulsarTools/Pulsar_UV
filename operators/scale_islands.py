import bpy
import bmesh
from bpy.types import Operator


class ScaleIslands(Operator):
    bl_idname = "uv.pulsar_scale_islands"
    bl_label = "Scale"
    bl_description = "Scale selected UV islands globally or around individual island centers"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        sx = props.island_scale_x
        sy = props.island_scale_y
        mode = props.island_scale_mode  # 'GLOBAL' ou 'LOCAL' / 'INDIVIDUAL'
        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode

        all_islands = []
        global_u = []
        global_v = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            seed_faces = set()
            for f in bm.faces:
                if not f.select:
                    continue
                if use_sync:
                    seed_faces.add(f)
                elif uv_mode == 'VERTEX' and any(l.uv_select_vert for l in f.loops):
                    seed_faces.add(f)
                elif uv_mode == 'EDGE' and any(l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)
                elif uv_mode == 'FACE' and (f.uv_select or all(l.uv_select_vert for l in f.loops)):
                    seed_faces.add(f)
                elif f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops):
                    seed_faces.add(f)

            visited = set()
            ob_islands = []
            for seed in seed_faces:
                if seed in visited:
                    continue
                island = {seed}
                stack = [seed]
                while stack:
                    cf = stack.pop()
                    for l in cf.loops:
                        v1, v2 = l.vert, l.link_loop_next.vert
                        uv1, uv2 = l[uv].uv.to_tuple(5), l.link_loop_next[uv].uv.to_tuple(5)
                        for rl in l.edge.link_loops:
                            of = rl.face
                            if of in island or not of.select:
                                continue
                            if {rl.vert: rl[uv].uv.to_tuple(5), rl.link_loop_next.vert: rl.link_loop_next[uv].uv.to_tuple(5)}.get(v1) == uv1:
                                island.add(of)
                                stack.append(of)
                visited.update(island)

                u_vals = [l[uv].uv.x for f in island for l in f.loops]
                v_vals = [l[uv].uv.y for f in island for l in f.loops]
                if u_vals:
                    global_u.extend(u_vals)
                    global_v.extend(v_vals)
                    ob_islands.append((island, (min(u_vals) + max(u_vals)) * 0.5, (min(v_vals) + max(v_vals)) * 0.5))

            if ob_islands:
                all_islands.append((me, uv, ob_islands))

        if not all_islands:
            self.report({'WARNING'}, "No UV islands selected")
            return {'CANCELLED'}

        glob_cu = (min(global_u) + max(global_u)) * 0.5
        glob_cv = (min(global_v) + max(global_v)) * 0.5

        for me, uv, ob_islands in all_islands:
            for island, loc_cu, loc_cv in ob_islands:
                cu, cv = (glob_cu, glob_cv) if mode == 'GLOBAL' else (loc_cu, loc_cv)
                for f in island:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = (cu + (u - cu) * sx, cv + (v - cv) * sy)
            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        return {'FINISHED'}
