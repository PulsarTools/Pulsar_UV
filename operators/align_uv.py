import bmesh
from bpy.types import Operator
from bpy.props import EnumProperty

from ..utils.uv_utils import get_bbox


class AlignUv(Operator):
    bl_idname = "uv.pulsar_align_uv"
    bl_label = "Align UV"
    bl_description = "Align Verts or UV Islands"
    bl_options = {'REGISTER', 'UNDO'}

    align_uv: EnumProperty(
        name='Axis',
        items=[
            ('MAX_U', 'Max X', ''),
            ('MIN_U', 'Min X', ''),
            ('MAX_V', 'Max Y', ''),
            ('MIN_V', 'Min Y', ''),
        ],
    )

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

    def align_islands(self, context):
        uv_mode = context.scene.tool_settings.uv_select_mode
        bboxes = []
        objects_islands = []

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            islands = self.get_selected_uv_islands(bm, uv, uv_mode)
            if islands:
                objects_islands.append((me, bm, uv, islands))
                for island in islands:
                    bboxes.append(get_bbox(uv, island))

        if not bboxes:
            return {'CANCELLED'}

        if self.align_uv == 'MAX_U':
            target_val = max(max_pt[0] for _, max_pt in bboxes)
        elif self.align_uv == 'MIN_U':
            target_val = min(min_pt[0] for min_pt, _ in bboxes)
        elif self.align_uv == 'MAX_V':
            target_val = max(max_pt[1] for _, max_pt in bboxes)
        else:  # MIN_V
            target_val = min(min_pt[1] for min_pt, _ in bboxes)

        for me, bm, uv, islands in objects_islands:
            for island in islands:
                min_pt, max_pt = get_bbox(uv, island)
                if self.align_uv == 'MAX_U':
                    offset_u, offset_v = target_val - max_pt[0], 0.0
                elif self.align_uv == 'MIN_U':
                    offset_u, offset_v = target_val - min_pt[0], 0.0
                elif self.align_uv == 'MAX_V':
                    offset_u, offset_v = 0.0, target_val - max_pt[1]
                else:  # MIN_V
                    offset_u, offset_v = 0.0, target_val - min_pt[1]

                for f in island:
                    for l in f.loops:
                        l[uv].uv.x += offset_u
                        l[uv].uv.y += offset_v

            bmesh.update_edit_mesh(me)

        return {'FINISHED'}

    def align_vertices(self, context):
        uv_mode = context.scene.tool_settings.uv_select_mode
        coords = []
        objects_loops = []

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            selected_loops = []
            for f in bm.faces:
                if not f.select:
                    continue
                for l in f.loops:
                    if uv_mode == 'VERTEX':
                        is_sel = l.uv_select_vert
                    elif uv_mode == 'EDGE':
                        is_sel = l.uv_select_edge or l.link_loop_prev.uv_select_edge
                    elif uv_mode == 'FACE':
                        is_sel = f.uv_select
                    else:
                        is_sel = l.uv_select_vert or l.uv_select_edge

                    if is_sel:
                        selected_loops.append(l)
                        coords.append(l[uv].uv[:])

            if not selected_loops:
                continue

            loops_to_move = set()
            processed_keys = set()
            for l in selected_loops:
                orig_uv = l[uv].uv.to_tuple(5)
                key = (l.vert.index, orig_uv)
                if key in processed_keys:
                    continue
                processed_keys.add(key)

                for linked_l in l.vert.link_loops:
                    if linked_l.face.select and linked_l[uv].uv.to_tuple(5) == orig_uv:
                        loops_to_move.add(linked_l)

            objects_loops.append((me, bm, uv, loops_to_move))

        if not coords:
            return {'CANCELLED'}

        if self.align_uv == 'MAX_U':
            target_val = max(c[0] for c in coords)
        elif self.align_uv == 'MIN_U':
            target_val = min(c[0] for c in coords)
        elif self.align_uv == 'MAX_V':
            target_val = max(c[1] for c in coords)
        else:  # MIN_V
            target_val = min(c[1] for c in coords)

        for me, bm, uv, loops_to_move in objects_loops:
            for l in loops_to_move:
                if self.align_uv in ('MAX_U', 'MIN_U'):
                    l[uv].uv.x = target_val
                else:
                    l[uv].uv.y = target_val

            bmesh.update_edit_mesh(me)

        return {'FINISHED'}

    def execute(self, context):
        scene = context.scene
        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        if scene.pulsar_uv.align_mode == 'VERTICES':
            return self.align_vertices(context)
        return self.align_islands(context)

    def draw(self, context):
        scene = context.scene
        layout = self.layout
        row = layout.row()
        row.label(text="")
        row.prop(scene.pulsar_uv, "align_mode", expand=True)
        layout.use_property_split = True
        layout.prop(self, "align_uv", expand=True)
