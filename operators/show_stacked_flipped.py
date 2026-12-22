from collections import defaultdict
import bpy
import bmesh
from bpy.types import Operator
from bpy.app.handlers import persistent
import gpu
from gpu_extras.batch import batch_for_shader

_sf_gpu_draw_handler = None
_sf_gpu_batch = None

from .texel_density import _get_td_checker_shader, _get_td_checker_gpu_texture

COLOR_STACKED_NORMAL = (0.15, 0.45, 1.0, 0.88)   # Bleu : Stacked non-flippée
COLOR_STACKED_FLIPPED = (1.0, 0.18, 0.18, 0.88)  # Rouge : Flippée
COLOR_REST = (0.85, 0.85, 0.85, 0.88)            # Gris clair/Blanc : Le reste


def get_all_uv_islands_and_stats(bm, uv):
    """Détecte tous les îlots UV du maillage et calcule leur centre, taille et orientation."""
    visited = set()
    islands_data = []

    for seed in bm.faces:
        if not seed.is_valid or seed.hide or seed in visited:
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
                    if other_f in island or not other_f.is_valid or other_f.hide:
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


def _rebuild_sf_gpu_batch(context):
    """Lit les UVs en lecture seule et construit le batch GPU avec le damier UV."""
    global _sf_gpu_batch

    scene = getattr(context, "scene", None)
    props = getattr(scene, "pulsar_uv", None)
    if not props or not getattr(props, "show_stacked_flipped_live", False):
        _sf_gpu_batch = None
        return

    tex_size = int(getattr(props, "td_texture_size", 1024))
    uv_tile_scale = max(1.0, tex_size / 512.0)

    if context.mode == 'EDIT_MESH':
        obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
    else:
        obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
        if not obs and context.active_object and context.active_object.type == 'MESH':
            obs = [context.active_object]

    objects_islands = []
    stack_groups = defaultdict(list)
    bms_to_free = []

    try:
        for ob in obs:
            me = ob.data
            if not me:
                continue

            is_edit = (context.mode == 'EDIT_MESH' and me.is_editmode)
            if is_edit:
                bm = bmesh.from_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)
                bms_to_free.append(bm)

            if not bm or not bm.is_valid:
                continue
            uv = bm.loops.layers.uv.active
            if uv is None:
                continue

            islands_data = get_all_uv_islands_and_stats(bm, uv)
            objects_islands.append((ob.matrix_world, uv, islands_data))

            for island, stack_key, is_flipped in islands_data:
                stack_groups[stack_key].append(island)

        coords = []
        uvs = []
        colors = []

        for mat_world, uv, islands_data in objects_islands:
            for island, stack_key, is_flipped in islands_data:
                is_stacked = len(stack_groups[stack_key]) > 1

                if is_flipped:
                    rgba = COLOR_STACKED_FLIPPED
                elif is_stacked:
                    rgba = COLOR_STACKED_NORMAL
                else:
                    rgba = COLOR_REST

                for f in island:
                    if not f.is_valid or f.hide or len(f.loops) < 3:
                        continue
                    f_verts = [mat_world @ (l.vert.co + l.vert.normal * 0.0005) for l in f.loops]
                    f_uvs = [(l[uv].uv.x * uv_tile_scale, l[uv].uv.y * uv_tile_scale) for l in f.loops]
                    p0 = f_verts[0]
                    uv0 = f_uvs[0]
                    for i in range(1, len(f_verts) - 1):
                        coords.extend((p0, f_verts[i], f_verts[i + 1]))
                        uvs.extend((uv0, f_uvs[i], f_uvs[i + 1]))
                        colors.extend((rgba, rgba, rgba))

        if coords:
            shader = _get_td_checker_shader()
            _sf_gpu_batch = batch_for_shader(
                shader,
                'TRIS',
                {"pos": coords, "texCoord": uvs, "color": colors},
            )
        else:
            _sf_gpu_batch = None
    finally:
        for bm in bms_to_free:
            bm.free()

def _draw_sf_gpu_overlay():
    """Dessine la texture UV Checker multipliée par la couleur Stacked/Flipped."""
    if _sf_gpu_batch is None:
        return

    tex = _get_td_checker_gpu_texture()
    shader = _get_td_checker_shader()
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')
    shader.bind()
    shader.uniform_sampler("image", tex)
    _sf_gpu_batch.draw(shader)
    gpu.state.blend_set('NONE')
    gpu.state.depth_test_set('NONE')


class PULSARUV_OT_show_stacked_flipped(Operator):
    bl_idname = "uv.pulsar_show_stacked_flipped"
    bl_label = "Show Stacked/Flipped Islands"
    bl_description = "Highlight UV islands in Viewport (Red = Flipped, Blue = Stacked Normal, White = Unstacked)"
    bl_options = {'REGISTER'}

    _timer = None
    _last_stamp = None

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}

    def _compute_mesh_stamp(self, context):
        """Signature légère des objets actifs sans créer de BMesh."""
        mode = context.mode
        if mode == 'EDIT_MESH':
            obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
        else:
            obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
            if not obs and context.active_object and context.active_object.type == 'MESH':
                obs = [context.active_object]
        return (
            mode,
            tuple((ob.name, ob.data.name, len(ob.data.vertices), tuple(ob.scale)) for ob in obs),
        )

    def _cleanup(self, context):
        global _sf_gpu_draw_handler, _sf_gpu_batch
        if self._timer is not None and context.window_manager:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if _sf_gpu_draw_handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_sf_gpu_draw_handler, 'WINDOW')
            _sf_gpu_draw_handler = None
        _sf_gpu_batch = None
        if context.screen:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

    def modal(self, context, event):
        if event.type == 'Z' and event.ctrl:
            from ..utils.uv_utils import set_operator_adjusting
            set_operator_adjusting(False)
        
        scene = getattr(context, "scene", None)
        props = getattr(scene, "pulsar_uv", None)
        if not props or not getattr(props, "show_stacked_flipped_live", False):
            self._cleanup(context)
            return {'CANCELLED'}

        should_rebuild = False
        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'RELEASE':
            should_rebuild = True
        elif event.type == 'TIMER':
            stamp = self._compute_mesh_stamp(context)
            if stamp != self._last_stamp:
                self._last_stamp = stamp
                should_rebuild = True

        if should_rebuild and context.mode in {'EDIT_MESH', 'OBJECT'}:
            _rebuild_sf_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        return {'PASS_THROUGH'}

    def execute(self, context):
        global _sf_gpu_draw_handler, _sf_gpu_batch
        scene = context.scene
        props = scene.pulsar_uv

        if props.show_stacked_flipped_live:
            props.show_stacked_flipped_live = False
            self._cleanup(context)
            self.report({'INFO'}, "Show Stacked/Flipped OFF")
            return {'FINISHED'}

        if getattr(props, "td_show_live", False):
            bpy.ops.uv.pulsar_toggle_live_td_viewport()
        if getattr(props, "td_show_groups_live", False):
            bpy.ops.uv.pulsar_td_show_groups()

        props.show_stacked_flipped_live = True
        self._last_stamp = self._compute_mesh_stamp(context)
        _rebuild_sf_gpu_batch(context)

        if _sf_gpu_draw_handler is None:
            _sf_gpu_draw_handler = bpy.types.SpaceView3D.draw_handler_add(
                _draw_sf_gpu_overlay, (), 'WINDOW', 'POST_VIEW'
            )

        if context.screen:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

        wm = context.window_manager
        self._timer = wm.event_timer_add(0.25, window=context.window)
        wm.modal_handler_add(self)
        self.report({'INFO'}, "Show Stacked/Flipped ON (Red = Flipped, Blue = Stacked Normal, White = Single)")
        return {'RUNNING_MODAL'}


@persistent
def _on_undo_redo_refresh_sf_overlay(dummy):
    """Rafraîchit immédiatement l'overlay Stacked/Flipped après un Ctrl+Z / Ctrl+Shift+Z."""
    from ..utils.uv_utils import is_operator_adjusting
    if is_operator_adjusting():
        return

    ctx = getattr(bpy, "context", None)
    scene = getattr(ctx, "scene", None) if ctx else None
    props = getattr(scene, "pulsar_uv", None)
    if props and getattr(props, "show_stacked_flipped_live", False):
        _rebuild_sf_gpu_batch(ctx)
        if getattr(ctx, "screen", None):
            for area in ctx.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()


def register_sf_gpu_handlers():
    if _on_undo_redo_refresh_sf_overlay not in bpy.app.handlers.undo_post:
        bpy.app.handlers.undo_post.append(_on_undo_redo_refresh_sf_overlay)
    if _on_undo_redo_refresh_sf_overlay not in bpy.app.handlers.redo_post:
        bpy.app.handlers.redo_post.append(_on_undo_redo_refresh_sf_overlay)


def unregister_sf_gpu_handlers():
    global _sf_gpu_draw_handler, _sf_gpu_batch
    if _sf_gpu_draw_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_sf_gpu_draw_handler, 'WINDOW')
        _sf_gpu_draw_handler = None
    _sf_gpu_batch = None
    if _on_undo_redo_refresh_sf_overlay in bpy.app.handlers.undo_post:
        bpy.app.handlers.undo_post.remove(_on_undo_redo_refresh_sf_overlay)
    if _on_undo_redo_refresh_sf_overlay in bpy.app.handlers.redo_post:
        bpy.app.handlers.redo_post.remove(_on_undo_redo_refresh_sf_overlay)

