from collections import defaultdict
import bpy
import bmesh
from bpy.types import Operator


_sf_prev_show_faces = {}

COLOR_STACKED_NORMAL = (0.15, 0.45, 1.0, 1.0)   # Bleu : Stacked non-flippée
COLOR_STACKED_FLIPPED = (1.0, 0.18, 0.18, 1.0)  # Rouge : Flippée
COLOR_REST = (0.92, 0.92, 0.92, 1.0)            # Blanc : Le reste


def get_all_uv_islands_and_stats(bm, uv):
    """Détecte tous les îlots UV du maillage et calcule leur centre, taille et orientation."""
    visited = set()
    islands_data = []

    for seed in bm.faces:
        if seed in visited:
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
                    if other_f in island:
                        continue
                    r_v1 = radial_l.vert
                    r_v2 = radial_l.link_loop_next.vert
                    r_uv1 = radial_l[uv].uv.to_tuple(5)
                    r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)

                    if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                        island.add(other_f)
                        stack.append(other_f)

        visited.update(island)

        u_vals = []
        v_vals = []
        signed_area = 0.0

        for f in island:
            loops = f.loops
            n = len(loops)
            for i in range(n):
                uv_a = loops[i][uv].uv
                uv_b = loops[(i + 1) % n][uv].uv
                u_vals.append(uv_a.x)
                v_vals.append(uv_a.y)
                signed_area += (uv_a.x * uv_b.y) - (uv_b.x * uv_a.y)

        if not u_vals:
            continue

        min_u, max_u = min(u_vals), max(u_vals)
        min_v, max_v = min(v_vals), max(v_vals)
        stack_key = (
            round((min_u + max_u) * 0.5, 4),
            round((min_v + max_v) * 0.5, 4),
            round(max_u - min_u, 4),
            round(max_v - min_v, 4),
        )
        is_flipped = signed_area < 0.0
        islands_data.append((island, stack_key, is_flipped))

    return islands_data


def refresh_stacked_flipped_colors(context, create_missing_layer=True):
    """Calcule et applique les couleurs Bleu / Rouge / Blanc de manière sûre lors d'un appel opérateur."""
    scene = context.scene
    props = getattr(scene, "atom_uv", None)
    if not props or not props.show_stacked_flipped_live:
        return

    if context.mode != 'EDIT_MESH':
        return

    objects_islands = []
    stack_groups = defaultdict(list)

    for ob in context.objects_in_mode_unique_data:
        if ob.type != 'MESH' or not ob.data.is_editmode:
            continue
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uv = bm.loops.layers.uv.active
        if uv is None:
            continue

        color_layer = bm.loops.layers.color.get("UVToolkit_Stacked_Flipped")
        if color_layer is None:
            if create_missing_layer:
                color_layer = bm.loops.layers.color.new("UVToolkit_Stacked_Flipped")
            else:
                continue

        islands_data = get_all_uv_islands_and_stats(bm, uv)
        objects_islands.append((me, bm, color_layer, islands_data))

        for island, stack_key, is_flipped in islands_data:
            stack_groups[stack_key].append(island)

    for me, bm, color_layer, islands_data in objects_islands:
        for island, stack_key, is_flipped in islands_data:
            is_stacked = len(stack_groups[stack_key]) > 1

            if is_flipped:
                rgba = COLOR_STACKED_FLIPPED
            elif is_stacked:
                rgba = COLOR_STACKED_NORMAL
            else:
                rgba = COLOR_REST

            for f in island:
                for l in f.loops:
                    l[color_layer] = rgba

        bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
        if "UVToolkit_Stacked_Flipped" in me.color_attributes:
            me.color_attributes.active_color = me.color_attributes["UVToolkit_Stacked_Flipped"]


class PULSARUV_OT_show_stacked_flipped(Operator):
    bl_idname = "uv.pulsar_show_stacked_flipped"
    bl_label = "Show Stacked/Flipped Islands"
    bl_description = "Highlight UV islands in Viewport (Red = Flipped, Blue = Stacked Normal, White = Unstacked)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        global _sf_prev_show_faces
        scene = context.scene
        props = scene.pulsar_uv

        if not props.show_stacked_flipped_live:
            if getattr(props, "td_show_live", False):
                bpy.ops.uv.pulsar_toggle_live_td_viewport()
            if getattr(props, "td_show_groups_live", False):
                bpy.ops.uv.pulsar_td_show_groups()

        props.show_stacked_flipped_live = not props.show_stacked_flipped_live

        if props.show_stacked_flipped_live:
            refresh_stacked_flipped_colors(context, create_missing_layer=True)

            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    for space in area.spaces:
                        if space.type == 'VIEW_3D':
                            if space.shading.type == 'SOLID':
                                space.shading.color_type = 'VERTEX'
                            if hasattr(space.overlay, "show_faces"):
                                _sf_prev_show_faces[space.as_pointer()] = space.overlay.show_faces
                                space.overlay.show_faces = False

            self.report({'INFO'}, "Show Stacked/Flipped ON (Red = Flipped, Blue = Stacked Normal, White = Single)")
        else:
            for ob in context.objects_in_mode_unique_data:
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                color_layer = bm.loops.layers.color.get("UVToolkit_Stacked_Flipped")
                if color_layer is not None:
                    bm.loops.layers.color.remove(color_layer)
                    bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    for space in area.spaces:
                        if space.type == 'VIEW_3D':
                            if space.shading.type == 'SOLID':
                                space.shading.color_type = 'MATERIAL'
                            if hasattr(space.overlay, "show_faces"):
                                prev = _sf_prev_show_faces.pop(space.as_pointer(), True)
                                space.overlay.show_faces = prev

            self.report({'INFO'}, "Show Stacked/Flipped OFF")

        return {'FINISHED'}
