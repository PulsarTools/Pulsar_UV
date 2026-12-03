import math
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import FloatProperty, BoolProperty, EnumProperty


class FitToBounds(Operator):
    bl_idname = "uv.pulsar_fit_to_bounds"
    bl_label = "Normalize"
    bl_description = "Normalize selected UV islands to fit the active UV tile (0-1 or UDIM)"
    bl_options = {'REGISTER', 'UNDO'}

    mode: EnumProperty(
        name="Mode",
        description="Normalize each island individually or the whole selection as a group",
        items=[
            ("INDIVIDUAL", "Individual", "Normalize each island independently"),
            ("GROUP", "Group", "Normalize all selected islands together as one bounding box"),
        ],
        default="INDIVIDUAL",
    )
    keep_aspect_ratio: BoolProperty(
        name="Keep Aspect Ratio",
        description="Maintain original UV proportions (disable to stretch full 0-1)",
        default=True,
    )
    margin: FloatProperty(
        name="Margin",
        description="Padding margin around the normalized UVs",
        default=0.0,
        step=0.1,
        precision=3,
        min=0.0,
        max=0.49,
    )
    use_cursor_tile: BoolProperty(
        name="Use 2D Cursor Tile",
        description="Normalize into the UDIM tile under the 2D cursor (otherwise keep each island's current tile)",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def _is_face_uv_selected(self, f, use_sync, uv_mode):
        if not f.select:
            return False
        if use_sync:
            return f.select
        if uv_mode == 'VERTEX':
            return any(l.uv_select_vert for l in f.loops)
        if uv_mode == 'EDGE':
            return any(l.uv_select_edge for l in f.loops)
        if uv_mode == 'FACE':
            return f.uv_select or all(l.uv_select_vert for l in f.loops)
        return f.uv_select or any(l.uv_select_vert or l.uv_select_edge for l in f.loops)

    def _get_island_face_indices(self, bm, uv, use_sync, uv_mode):
        seed_faces = {f for f in bm.faces if self._is_face_uv_selected(f, use_sync, uv_mode)}
        visited = set()
        islands_indices = []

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
                        if of in island or of not in seed_faces:
                            continue
                        r_map = {
                            rl.vert: rl[uv].uv.to_tuple(5),
                            rl.link_loop_next.vert: rl.link_loop_next[uv].uv.to_tuple(5),
                        }
                        if r_map.get(v1) == uv1 and r_map.get(v2) == uv2:
                            island.add(of)
                            stack.append(of)
            visited.update(island)
            islands_indices.append([f.index for f in island])

        return islands_indices

    def _normalize_loop_set(self, loops, uv, target_tile_u, target_tile_v):
        u_vals = [l[uv].uv.x for l in loops]
        v_vals = [l[uv].uv.y for l in loops]
        if not u_vals:
            return

        min_u, max_u = min(u_vals), max(u_vals)
        min_v, max_v = min(v_vals), max(v_vals)
        width = max_u - min_u
        height = max_v - min_v

        if width <= 1e-8 and height <= 1e-8:
            return

        span = max(1e-5, 1.0 - (self.margin * 2.0))
        cx = (min_u + max_u) * 0.5
        cy = (min_v + max_v) * 0.5

        if self.keep_aspect_ratio:
            max_dim = max(width, height)
            scale_u = scale_v = span / max_dim
        else:
            scale_u = (span / width) if width > 1e-8 else 1.0
            scale_v = (span / height) if height > 1e-8 else 1.0

        pivot_u = target_tile_u + 0.5
        pivot_v = target_tile_v + 0.5

        for l in loops:
            u, v = l[uv].uv
            l[uv].uv = (
                pivot_u + (u - cx) * scale_u,
                pivot_v + (v - cy) * scale_v,
            )

    def execute(self, context):
        use_sync = context.scene.tool_settings.use_uv_select_sync
        uv_mode = context.scene.tool_settings.uv_select_mode
        space = context.space_data
        cursor_u = math.floor(space.cursor_location[0]) if (space and space.type == 'IMAGE_EDITOR') else 0
        cursor_v = math.floor(space.cursor_location[1]) if (space and space.type == 'IMAGE_EDITOR') else 0

        if self.mode == 'INDIVIDUAL':
            any_island = False
            for ob in context.objects_in_mode_unique_data:
                if ob.type != 'MESH':
                    continue
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                uv = bm.loops.layers.uv.active
                if uv is None:
                    continue
                bm.faces.ensure_lookup_table()
                islands_indices = self._get_island_face_indices(bm, uv, use_sync, uv_mode)
                if not islands_indices:
                    continue
                any_island = True

                for face_indices in islands_indices:
                    loops = [l for idx in face_indices for l in bm.faces[idx].loops]
                    if self.use_cursor_tile:
                        tile_u, tile_v = cursor_u, cursor_v
                    else:
                        avg_u = sum(l[uv].uv.x for l in loops) / len(loops)
                        avg_v = sum(l[uv].uv.y for l in loops) / len(loops)
                        tile_u, tile_v = math.floor(avg_u), math.floor(avg_v)
                    self._normalize_loop_set(loops, uv, tile_u, tile_v)

                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

            if not any_island:
                self.report({'WARNING'}, "No UV islands selected")
                return {'CANCELLED'}
        else:
            # Mode GROUP : calculer la bounding box globale de toutes les îles sélectionnées
            ob_data = []
            all_u = []
            all_v = []

            for ob in context.objects_in_mode_unique_data:
                if ob.type != 'MESH':
                    continue
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                uv = bm.loops.layers.uv.active
                if uv is None:
                    continue
                bm.faces.ensure_lookup_table()
                islands_indices = self._get_island_face_indices(bm, uv, use_sync, uv_mode)
                if not islands_indices:
                    continue
                ob_data.append((me, islands_indices))
                for face_indices in islands_indices:
                    for idx in face_indices:
                        for l in bm.faces[idx].loops:
                            all_u.append(l[uv].uv.x)
                            all_v.append(l[uv].uv.y)

            if not ob_data or not all_u:
                self.report({'WARNING'}, "No UV islands selected")
                return {'CANCELLED'}

            min_u, max_u = min(all_u), max(all_u)
            min_v, max_v = min(all_v), max(all_v)
            width = max_u - min_u
            height = max_v - min_v
            if width <= 1e-8 and height <= 1e-8:
                return {'CANCELLED'}

            if self.use_cursor_tile:
                tile_u, tile_v = cursor_u, cursor_v
            else:
                tile_u = math.floor((min_u + max_u) * 0.5)
                tile_v = math.floor((min_v + max_v) * 0.5)

            span = max(1e-5, 1.0 - (self.margin * 2.0))
            cx = (min_u + max_u) * 0.5
            cy = (min_v + max_v) * 0.5

            if self.keep_aspect_ratio:
                scale_u = scale_v = span / max(width, height)
            else:
                scale_u = (span / width) if width > 1e-8 else 1.0
                scale_v = (span / height) if height > 1e-8 else 1.0

            pivot_u = tile_u + 0.5
            pivot_v = tile_v + 0.5

            for me, islands_indices in ob_data:
                bm = bmesh.from_edit_mesh(me)
                uv = bm.loops.layers.uv.active
                bm.faces.ensure_lookup_table()
                for face_indices in islands_indices:
                    for idx in face_indices:
                        for l in bm.faces[idx].loops:
                            u, v = l[uv].uv
                            l[uv].uv = (
                                pivot_u + (u - cx) * scale_u,
                                pivot_v + (v - cy) * scale_v,
                            )
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        return {'FINISHED'}
