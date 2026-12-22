import bpy
import bmesh
from bpy.props import BoolProperty
from bpy.types import Operator


class InvertSelection(Operator):
    bl_idname = "uv.pulsar_invert_selection"
    bl_label = "Invert Selection"
    bl_description = "Invert selection locally within active UV islands or globally"
    bl_options = {'REGISTER', 'UNDO'}

    local: BoolProperty(
        name="Local",
        description="Invert selection only within the islands containing selected elements",
        default=True,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_touched_islands(self, bm, uv, uv_mode):
        """Trouve les îlots UV contenant au moins un élément sélectionné."""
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

        visited = set()
        islands = []

        for seed in seed_faces:
            if seed in visited:
                continue
            island = {seed}
            stack = [seed]
            while stack:
                curr_f = stack.pop()
                for l in curr_f.loops:
                    v1, v2 = l.vert, l.link_loop_next.vert
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)

                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue
                        other_map = {
                            radial_l.vert: radial_l[uv].uv.to_tuple(5),
                            radial_l.link_loop_next.vert: radial_l.link_loop_next[uv].uv.to_tuple(5),
                        }
                        if other_map.get(v1) == uv1 and other_map.get(v2) == uv2:
                            island.add(other_f)
                            stack.append(other_f)

            visited.update(island)
            islands.append(island)

        return islands

    def execute(self, context):
        scene = context.scene

        if not self.local:
            bpy.ops.uv.select_all(action='INVERT')
            return {'FINISHED'}

        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_mode = scene.tool_settings.uv_select_mode
        modified = False

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            islands = self.get_touched_islands(bm, uv, uv_mode)
            if not islands:
                continue

            for island in islands:
                if uv_mode == 'VERTEX':
                    # Regrouper les boucles par sommet UV soudé pour une inversion cohérente
                    uv_vert_groups = {}
                    for f in island:
                        for l in f.loops:
                            key = (l.vert.index, l[uv].uv.to_tuple(5))
                            uv_vert_groups.setdefault(key, []).append(l)

                    for group in uv_vert_groups.values():
                        new_state = not any(l.uv_select_vert for l in group)
                        for l in group:
                            l.uv_select_vert = new_state

                    for f in island:
                        for l in f.loops:
                            l.uv_select_edge = l.uv_select_vert and l.link_loop_next.uv_select_vert
                        f.uv_select = all(l.uv_select_vert for l in f.loops)

                elif uv_mode == 'EDGE':
                    # Regrouper les demi-arêtes UV partagées
                    edge_groups = {}
                    for f in island:
                        for l in f.loops:
                            p1 = (l.vert.index, l[uv].uv.to_tuple(5))
                            p2 = (l.link_loop_next.vert.index, l.link_loop_next[uv].uv.to_tuple(5))
                            edge_key = tuple(sorted((p1, p2)))
                            edge_groups.setdefault(edge_key, []).append(l)

                    for group in edge_groups.values():
                        new_state = not any(l.uv_select_edge for l in group)
                        for l in group:
                            l.uv_select_edge = new_state

                    for f in island:
                        for l in f.loops:
                            l.uv_select_vert = l.uv_select_edge or l.link_loop_prev.uv_select_edge
                        f.uv_select = all(l.uv_select_edge for l in f.loops)

                else:  # FACE ou ISLAND
                    for f in island:
                        new_state = not f.uv_select
                        f.uv_select = new_state
                        for l in f.loops:
                            l.uv_select_vert = new_state
                            l.uv_select_edge = new_state

            bmesh.update_edit_mesh(me)
            modified = True

        if not modified:
            return {'CANCELLED'}

        return {'FINISHED'}
