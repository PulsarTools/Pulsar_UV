import bmesh
from bpy.types import Operator
from bpy.props import FloatProperty, EnumProperty

from ..utils.uv_utils import (
    get_bbox,
)


class UntackIslands(Operator):
    bl_idname = "uv.pulsar_unstack_islands"
    bl_label = "Unstack Islands"
    bl_description = "Places islands in an axis with a given indent"
    bl_options = {'REGISTER', 'UNDO'}

    margin: FloatProperty(
        name="Margin",
        default=0.005,
        min=0,
        max=1,
        step=0.01,
        precision=3,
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

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "margin")
        layout.prop(self, "axis", expand=True)

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def get_selected_uv_islands(self, bm, uv, uv_mode):
        """Sépare correctement les îlots UV même lorsqu'ils sont empilés exactement au même endroit."""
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
                    v1 = l.vert
                    v2 = l.link_loop_next.vert
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)

                    # Vérifier uniquement les faces adjacentes en 3D partageant cette arête
                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue

                        # Associer chaque sommet 3D de l'arête à sa coordonnée UV sur l'autre face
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
        is_initial_island = False
        island_bound = 0.0

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                bbox = get_bbox(uv, island)
                if self.axis == 'U':
                    if not is_initial_island:
                        is_initial_island = True
                        island_bound = bbox[1][0]
                    else:
                        margin = self.margin
                        offset = (island_bound - bbox[0][0]) + margin
                        for f in island:
                            for l in f.loops:
                                u = l[uv].uv[0] + offset
                                v = l[uv].uv[1]
                                l[uv].uv = (u, v)
                        island_width = abs(bbox[0][0] - bbox[1][0])
                        island_bound = island_bound + margin + island_width
                elif self.axis == '-U':
                    if not is_initial_island:
                        is_initial_island = True
                        island_bound = bbox[0][0]
                    else:
                        margin = self.margin
                        offset = (island_bound - bbox[1][0]) - margin
                        for f in island:
                            for l in f.loops:
                                u = l[uv].uv[0] + offset
                                v = l[uv].uv[1]
                                l[uv].uv = (u, v)
                        island_width = abs(bbox[0][0] - bbox[1][0])
                        island_bound = island_bound - margin - island_width
                elif self.axis == 'V':
                    if not is_initial_island:
                        is_initial_island = True
                        island_bound = bbox[1][1]
                    else:
                        margin = self.margin
                        offset = (island_bound - bbox[0][1]) + margin
                        for f in island:
                            for l in f.loops:
                                u = l[uv].uv[0]
                                v = l[uv].uv[1] + offset
                                l[uv].uv = (u, v)
                        island_height = abs(bbox[0][1] - bbox[1][1])
                        island_bound = island_bound + margin + island_height
                elif self.axis == '-V':
                    if not is_initial_island:
                        is_initial_island = True
                        island_bound = bbox[0][1]
                    else:
                        margin = self.margin
                        offset = (island_bound - bbox[1][1]) - margin
                        for f in island:
                            for l in f.loops:
                                u = l[uv].uv[0]
                                v = l[uv].uv[1] + offset
                                l[uv].uv = (u, v)
                        island_height = abs(bbox[0][1] - bbox[1][1])
                        island_bound = island_bound - margin - island_height

            bmesh.update_edit_mesh(me)
        return {'FINISHED'}
