import math
import colorsys
import bpy
import bmesh
from bpy.types import Operator

from ..properties import (
    ensure_default_hero_prop_preset,
    save_active_groups_to_preset,
    load_preset_into_active_groups,
    refresh_td_group_colors_in_viewport,
    export_td_presets_to_disk,
)

import gpu
from gpu_extras.batch import batch_for_shader

_td_gpu_draw_handler = None
_td_gpu_batch = None
_td_gpu_checker_tex = None
_td_custom_shader = None
_td_gpu_dirty = True

from bpy.app.handlers import persistent

_td_refresh_timer_pending = False

def _deferred_td_gpu_rebuild():
    global _td_refresh_timer_pending
    _td_refresh_timer_pending = False
    ctx = getattr(bpy, "context", None)
    scene = getattr(ctx, "scene", None) if ctx else None
    props = getattr(scene, "pulsar_uv", None)
    if props and getattr(props, "td_show_live", False):
        _rebuild_td_gpu_batch(ctx)
        if getattr(ctx, "screen", None):
            for area in ctx.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
    return None

def _get_td_checker_shader():
    global _td_custom_shader
    if _td_custom_shader is not None:
        return _td_custom_shader

    shader_info = gpu.types.GPUShaderCreateInfo()
    shader_info.vertex_in(0, 'VEC3', "pos")
    shader_info.vertex_in(1, 'VEC2', "texCoord")
    shader_info.vertex_in(2, 'VEC4', "color")

    vert_out = gpu.types.GPUStageInterfaceInfo("td_checker_iface")
    vert_out.smooth('VEC2', "uv_interp")
    vert_out.smooth('VEC4', "col_interp")
    shader_info.vertex_out(vert_out)

    shader_info.push_constant('MAT4', "ModelViewProjectionMatrix")
    shader_info.sampler(0, 'FLOAT_2D', "image")
    shader_info.fragment_out(0, 'VEC4', "fragColor")

    shader_info.vertex_source(
        """
        void main() {
            uv_interp = texCoord;
            col_interp = color;
            gl_Position = ModelViewProjectionMatrix * vec4(pos, 1.0);
        }
        """
    )
    shader_info.fragment_source(
        """
        void main() {
            vec4 tex_col = texture(image, uv_interp);
            fragColor = vec4(tex_col.rgb * col_interp.rgb, col_interp.a);
        }
        """
    )

    _td_custom_shader = gpu.shader.create_from_info(shader_info)
    return _td_custom_shader


def _get_td_checker_gpu_texture():
    """Crée ou récupère une texture GPU UV Checker 512x512 en nuances de gris clairs pour multiplication."""
    global _td_gpu_checker_tex
    if _td_gpu_checker_tex is not None:
        return _td_gpu_checker_tex

    img_name = ".UVToolkit_TD_Checker"
    img = bpy.data.images.get(img_name)
    if img is None:
        size = 512
        img = bpy.data.images.new(img_name, width=size, height=size, alpha=True, float_buffer=False)
        img.colorspace_settings.name = 'Non-Color'
        img.pack()

        import numpy as np
        y, x = np.mgrid[0:size, 0:size]
        checker_macro = ((x // 32) + (y // 32)) % 2
        checker_micro = ((x // 8) + (y // 8)) % 2
        lum = np.where(checker_macro == 0, 1.0, 0.58)
        lum = np.where(checker_micro == 0, lum, lum * 0.86)

        grid_line = (x % 32 == 0) | (y % 32 == 0)
        lum = np.where(grid_line, 0.25, lum)

        rgba = np.ones((size, size, 4), dtype=np.float32)
        rgba[:, :, 0] = lum
        rgba[:, :, 1] = lum
        rgba[:, :, 2] = lum
        img.pixels.foreach_set(rgba.ravel())
        img.update()

    _td_gpu_checker_tex = gpu.texture.from_image(img)
    return _td_gpu_checker_tex


def _rebuild_td_gpu_batch(context):
    """Lit les UVs en lecture seule (Edit Mode ou Object Mode) et construit le batch avec UVs + couleurs TD."""
    global _td_gpu_batch, _td_gpu_dirty
    _td_gpu_dirty = False

    scene = getattr(context, "scene", None)
    props = getattr(scene, "pulsar_uv", None)
    if not props or not getattr(props, "td_show_live", False):
        _td_gpu_batch = None
        return

    tex_size = int(props.td_texture_size)
    target_td = max(props.td_reference_value, 0.1)
    uv_tile_scale = max(1.0, tex_size / 512.0)

    coords = []
    uvs = []
    colors = []

    if context.mode == 'EDIT_MESH':
        obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
    else:
        obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
        if not obs and context.active_object and context.active_object.type == 'MESH':
            obs = [context.active_object]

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

        try:
            if not bm or not bm.is_valid:
                continue
            uv = bm.loops.layers.uv.active
            if uv is None:
                continue

            mat_world = ob.matrix_world
            visited = set()

            for seed in bm.faces:
                if not seed.is_valid or seed in visited:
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
                            if other_f in island or not other_f.is_valid:
                                continue
                            r_v1 = radial_l.vert
                            r_v2 = radial_l.link_loop_next.vert
                            r_uv1 = radial_l[uv].uv.to_tuple(5)
                            r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                            if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                island.add(other_f)
                                stack.append(other_f)
                visited.update(island)

                island_td = calc_faces_td(ob, uv, island, tex_size)
                r, g, b, _ = td_ratio_to_heatmap_rgba(island_td / target_td)
                rgba = (r, g, b, 0.88)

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
        finally:
            if not is_edit:
                bm.free()

    if coords:
        shader = _get_td_checker_shader()
        _td_gpu_batch = batch_for_shader(
            shader,
            'TRIS',
            {"pos": coords, "texCoord": uvs, "color": colors},
        )
    else:
        _td_gpu_batch = None

def _draw_td_gpu_overlay():
    """Dessine la texture UV Checker multipliée par la couleur de Texel Density."""
    global _td_gpu_dirty

    if _td_gpu_batch is None:
        return

    tex = _get_td_checker_gpu_texture()
    shader = _get_td_checker_shader()
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')
    shader.bind()
    shader.uniform_sampler("image", tex)
    _td_gpu_batch.draw(shader)
    gpu.state.blend_set('NONE')
    gpu.state.depth_test_set('NONE')

_td_groups_gpu_draw_handler = None
_td_groups_gpu_batch = None
_td_groups_gpu_dirty = False


def _rebuild_td_groups_gpu_batch(context):
    """Lit les groupes TD en lecture seule (Edit Mode ou Object Mode) et construit le batch GPU."""
    global _td_groups_gpu_batch, _td_groups_gpu_dirty
    _td_groups_gpu_dirty = False

    scene = getattr(context, "scene", None)
    props = getattr(scene, "pulsar_uv", None)
    if not props or not getattr(props, "td_show_groups_live", False):
        _td_groups_gpu_batch = None
        return

    tex_size = int(props.td_texture_size)
    uv_tile_scale = max(1.0, tex_size / 512.0)

    # Dictionnaire des couleurs des groupes (alpha 0.88 comme la heatmap)
    group_colors = {}
    for g in props.td_groups:
        r, gr, b = g.color
        group_colors[g.group_id] = (r, gr, b, 0.88)
    unassigned_color = (0.18, 0.18, 0.18, 0.88)

    coords = []
    uvs = []
    colors = []

    if context.mode == 'EDIT_MESH':
        obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
    else:
        obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
        if not obs and context.active_object and context.active_object.type == 'MESH':
            obs = [context.active_object]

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

        try:
            if not bm or not bm.is_valid:
                continue
            uv = bm.loops.layers.uv.active
            if uv is None:
                continue

            # Récupérer le layer d'entiers des groupes (vérifie le nom exact si différent)
            group_layer = bm.faces.layers.int.get("pulsar_uv_td_group")
            mat_world = ob.matrix_world

            for f in bm.faces:
                if not f.is_valid or f.hide or len(f.loops) < 3:
                    continue

                gid = f[group_layer] if group_layer is not None else -1
                rgba = group_colors.get(gid, unassigned_color)

                f_verts = [mat_world @ (l.vert.co + l.vert.normal * 0.0005) for l in f.loops]
                f_uvs = [(l[uv].uv.x * uv_tile_scale, l[uv].uv.y * uv_tile_scale) for l in f.loops]
                p0 = f_verts[0]
                uv0 = f_uvs[0]
                for i in range(1, len(f_verts) - 1):
                    coords.extend((p0, f_verts[i], f_verts[i + 1]))
                    uvs.extend((uv0, f_uvs[i], f_uvs[i + 1]))
                    colors.extend((rgba, rgba, rgba))
        finally:
            if not is_edit:
                bm.free()

    if coords:
        shader = _get_td_checker_shader()
        _td_groups_gpu_batch = batch_for_shader(
            shader,
            'TRIS',
            {"pos": coords, "texCoord": uvs, "color": colors},
        )
    else:
        _td_groups_gpu_batch = None

def _draw_td_groups_gpu_overlay():
    """Dessine la texture UV Checker multipliée par la couleur du groupe TD."""
    if _td_groups_gpu_batch is None:
        return

    tex = _get_td_checker_gpu_texture()
    shader = _get_td_checker_shader()
    gpu.state.blend_set('ALPHA')
    gpu.state.depth_test_set('LESS_EQUAL')
    shader.bind()
    shader.uniform_sampler("image", tex)
    _td_groups_gpu_batch.draw(shader)
    gpu.state.blend_set('NONE')
    gpu.state.depth_test_set('NONE')

def get_selected_uv_islands_with_objects(context):
    scene = context.scene
    uv_mode = scene.tool_settings.uv_select_mode
    use_sync = scene.tool_settings.use_uv_select_sync
    results = []

    for ob in context.objects_in_mode_unique_data:
        me = ob.data
        bm = bmesh.from_edit_mesh(me)
        uv = bm.loops.layers.uv.verify()

        seed_faces = set()
        for f in bm.faces:
            if not f.select:
                continue
            if use_sync:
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
            visited.update(island)
            islands.append(island)

        if islands:
            results.append((ob, me, bm, uv, islands))

    return results


def calc_faces_td(ob, uv, faces, tex_size):
    total_uv_area = 0.0
    total_3d_area = 0.0
    mat_scale = ob.matrix_world.to_3x3()

    for f in faces:
        loops = list(f.loops)
        num_loops = len(loops)
        if num_loops < 3:
            continue

        uv_area = 0.0
        for i in range(num_loops):
            u1, v1 = loops[i][uv].uv
            u2, v2 = loops[(i + 1) % num_loops][uv].uv
            uv_area += (u1 * v2 - u2 * v1)
        total_uv_area += abs(uv_area) * 0.5

        verts_world = [mat_scale @ l.vert.co for l in loops]
        v0 = next(iter(verts_world))
        area_3d = 0.0
        for i in range(1, num_loops - 1):
            e1 = verts_world[i] - v0
            e2 = verts_world[i + 1] - v0
            area_3d += e1.cross(e2).length * 0.5
        total_3d_area += area_3d

    if total_3d_area <= 1e-8 or total_uv_area <= 1e-10:
        return 0.0

    return tex_size * math.sqrt(total_uv_area / total_3d_area)


def scale_island_to_td(ob, uv, island, target_td, tex_size):
    current_td = calc_faces_td(ob, uv, island, tex_size)
    if current_td <= 1e-6:
        return

    scale_factor = target_td / current_td

    u_vals = []
    v_vals = []
    for f in island:
        for l in f.loops:
            u, v = l[uv].uv
            u_vals.append(u)
            v_vals.append(v)

    center_u = (min(u_vals) + max(u_vals)) * 0.5
    center_v = (min(v_vals) + max(v_vals)) * 0.5

    for f in island:
        for l in f.loops:
            u, v = l[uv].uv
            l[uv].uv = (
                (u - center_u) * scale_factor + center_u,
                (v - center_v) * scale_factor + center_v,
            )


class PULSARUV_OT_get_texel_density(Operator):
    bl_idname = "uv.pulsar_get_texel_density"
    bl_label = "Get TD"
    bl_description = "Calculate average Texel Density (px/m) of selected UV islands"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        props = context.scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        data = get_selected_uv_islands_with_objects(context)

        if not data:
            self.report({'WARNING'}, "No UV islands selected")
            return {'CANCELLED'}

        td_values = []
        for ob, me, bm, uv, islands in data:
            for island in islands:
                td = calc_faces_td(ob, uv, island, tex_size)
                if td > 0:
                    td_values.append(td)

        if td_values:
            avg_td = sum(td_values) / len(td_values)
            props.td_value = round(avg_td, 1)
            self.report({'INFO'}, f"Texel Density: {props.td_value:.1f} px/m")

        return {'FINISHED'}


class PULSARUV_OT_set_texel_density(Operator):
    bl_idname = "uv.pulsar_set_texel_density"
    bl_label = "Set TD"
    bl_description = "Scale selected UV islands to match value in 'Current TD'"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        props = context.scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        target_td = props.td_value

        if target_td <= 0:
            self.report({'WARNING'}, "Target Texel Density must be greater than 0")
            return {'CANCELLED'}

        data = get_selected_uv_islands_with_objects(context)
        if not data:
            self.report({'WARNING'}, "No UV islands selected")
            return {'CANCELLED'}

        for ob, me, bm, uv, islands in data:
            for island in islands:
                scale_island_to_td(ob, uv, island, target_td, tex_size)
            bmesh.update_edit_mesh(me)
            
        if getattr(props, "td_show_live", False):
            _rebuild_td_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        return {'FINISHED'}


class PULSARUV_OT_adjust_td_to_unselected(Operator):
    bl_idname = "uv.pulsar_adjust_td_to_unselected"
    bl_label = "Adjust TD To Unselected"
    bl_description = "Apply current UV islands selection Texel Density to unselected visible islands"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        props = context.scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        selected_data = get_selected_uv_islands_with_objects(context)

        if not selected_data:
            self.report({'WARNING'}, "No UV islands selected")
            return {'CANCELLED'}

        selected_faces_by_ob = {
            ob: {f for island in islands for f in island}
            for ob, _, _, _, islands in selected_data
        }

        unselected_tds = []
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()
            sel_faces = selected_faces_by_ob.get(ob, set())

            unsel_faces = [f for f in bm.faces if f.select and f not in sel_faces]
            if unsel_faces:
                td = calc_faces_td(ob, uv, unsel_faces, tex_size)
                if td > 0:
                    unselected_tds.append(td)

        if not unselected_tds:
            self.report({'WARNING'}, "No unselected visible faces found to sample TD")
            return {'CANCELLED'}

        target_td = sum(unselected_tds) / len(unselected_tds)
        props.td_value = round(target_td, 1)

        for ob, me, bm, uv, islands in selected_data:
            for island in islands:
                scale_island_to_td(ob, uv, island, target_td, tex_size)
            bmesh.update_edit_mesh(me)
            
        if getattr(props, "td_show_live", False):
            _rebuild_td_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        self.report({'INFO'}, f"Adjusted TD to {target_td:.1f} px/m")
        return {'FINISHED'}


def get_or_create_td_group_layer(bm):
    layer = bm.faces.layers.int.get("pulsar_uv_td_group")
    if layer is None:
        layer = bm.faces.layers.int.new("pulsar_uv_td_group")
    return layer


class PULSARUV_OT_td_group_add(Operator):
    bl_idname = "uv.pulsar_td_group_add"
    bl_label = "Add TD Group"
    bl_description = "Create a new Texel Density island group"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.pulsar_uv
        new_group = props.td_groups.add()
        existing_ids = {g.group_id for g in props.td_groups}
        new_id = 1
        while new_id in existing_ids:
            new_id += 1
        new_group.group_id = new_id
        new_group.name = f"TD Group {new_id}"
        new_group.td_value = props.td_value
        new_group.texture_size = props.td_texture_size

        # Générer une couleur distincte automatique (nombre d'or HSV)
        hue = (new_id * 0.618033988749895) % 1.0
        new_group.color = colorsys.hsv_to_rgb(hue, 0.78, 0.95)

        props.td_groups_index = len(props.td_groups) - 1
        export_td_presets_to_disk(props)
        return {'FINISHED'}
  

class PULSARUV_OT_td_group_remove(Operator):
    bl_idname = "uv.pulsar_td_group_remove"
    bl_label = "Remove TD Group"
    bl_description = "Remove the active Texel Density group"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.pulsar_uv
        return len(props.td_groups) > 0 and 0 <= props.td_groups_index < len(props.td_groups)

    def execute(self, context):
        props = context.scene.pulsar_uv
        removed_id = props.td_groups[props.td_groups_index].group_id

        if context.mode == 'EDIT_MESH':
            for ob in context.objects_in_mode_unique_data:
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                layer = bm.faces.layers.int.get("pulsar_uv_td_group")
                if layer:
                    for f in bm.faces:
                        if f[layer] == removed_id:
                            f[layer] = 0
                    bmesh.update_edit_mesh(me)

        props.td_groups.remove(props.td_groups_index)
        props.td_groups_index = max(0, min(props.td_groups_index, len(props.td_groups) - 1))

        refresh_td_group_colors_in_viewport(context)
        export_td_presets_to_disk(props)        
        return {'FINISHED'}


class PULSARUV_OT_td_group_assign(Operator):
    bl_idname = "uv.pulsar_td_group_assign"
    bl_label = "Assign & Set TD"
    bl_description = "Assign selected UV islands to this group and apply its Texel Density"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.pulsar_uv
        return context.mode == 'EDIT_MESH' and len(props.td_groups) > 0

    def execute(self, context):
        props = context.scene.pulsar_uv
        group = props.td_groups[props.td_groups_index]
        # Utiliser toujours la Texture Size globale
        tex_size = int(props.td_texture_size)
        target_td = group.td_value

        # Créer le calque sur tous les objets sélectionnés AVANT de collecter les BMFace
        for ob in context.objects_in_mode_unique_data:
            if ob.type == 'MESH':
                bm_pre = bmesh.from_edit_mesh(ob.data)
                get_or_create_td_group_layer(bm_pre)

        data = get_selected_uv_islands_with_objects(context)
        if not data:
            self.report({'WARNING'}, "Select UV islands first")
            return {'CANCELLED'}

        count = 0
        auto_apply = getattr(props, "td_auto_apply_density", True)
        for ob, me, bm, uv, islands in data:
            layer = get_or_create_td_group_layer(bm)
            for island in islands:
                for f in island:
                    f[layer] = group.group_id
                if auto_apply:
                    scale_island_to_td(ob, uv, island, target_td, tex_size)
                count += 1
            bmesh.update_edit_mesh(me)

        refresh_td_group_colors_in_viewport(context)

        if getattr(props, "td_show_live", False):
            _rebuild_td_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        self.report({'INFO'}, f"Assigned {count} island(s) to '{group.name}' ({target_td:.0f} px/m)")
        from ..ui import panel; panel._TD_GROUP_COUNTS_STAMP = None
        return {'FINISHED'}
        

class PULSARUV_OT_td_group_apply(Operator):
    bl_idname = "uv.pulsar_td_group_apply"
    bl_label = "Apply Group TD"
    bl_description = "Select and scale all islands in the active group (or all groups) to their defined Texel Density"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.pulsar_uv
        return context.mode == 'EDIT_MESH' and len(props.td_groups) > 0

    def execute(self, context):
        props = context.scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        apply_all = getattr(props, "td_apply_all_groups", False)

        if apply_all:
            target_groups = list(props.td_groups)
        else:
            idx = props.td_groups_index
            if idx < 0 or idx >= len(props.td_groups):
                self.report({'WARNING'}, "No active TD group selected")
                return {'CANCELLED'}
            target_groups = [props.td_groups[idx]]

        group_td_map = {g.group_id: g.td_value for g in target_groups}
        use_sync = context.scene.tool_settings.use_uv_select_sync
        applied_islands = 0

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()
            layer = bm.faces.layers.int.get("pulsar_uv_td_group")
            if not layer:
                continue

            # Désélectionner tout avant de sélectionner uniquement les faces des groupes ciblés
            for v in bm.verts:
                v.select = False
            for e in bm.edges:
                e.select = False
            for f in bm.faces:
                f.select = False
                if not use_sync:
                    f.uv_select_set(False)
                    for l in f.loops:
                        l.uv_select_edge_set(False)
                        l.uv_select_vert_set(False)

            for gid, target_td in group_td_map.items():
                group_faces = {f for f in bm.faces if f[layer] == gid}
                if not group_faces:
                    continue

                for f in group_faces:
                    f.select = True
                    if not use_sync:
                        f.uv_select_set(True)
                        for l in f.loops:
                            l.uv_select_edge_set(True)
                            l.uv_select_vert_set(True)

                visited = set()
                for seed in group_faces:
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
                                if other_f in island or other_f not in group_faces:
                                    continue
                                r_v1 = radial_l.vert
                                r_v2 = radial_l.link_loop_next.vert
                                r_uv1 = radial_l[uv].uv.to_tuple(5)
                                r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                                if {r_v1: r_uv1, r_v2: r_uv2}.get(v1) == uv1 and {r_v1: r_uv1, r_v2: r_uv2}.get(v2) == uv2:
                                    island.add(other_f)
                                    stack.append(other_f)
                    visited.update(island)
                    scale_island_to_td(ob, uv, island, target_td, tex_size)
                    applied_islands += 1

            if use_sync:
                bm.select_flush_mode()
            else:
                bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        refresh_td_group_colors_in_viewport(context)

        if getattr(props, "td_show_live", False):
            _rebuild_td_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        scope_label = f"all {len(target_groups)} groups" if apply_all else f"'{target_groups[0].name}'"
        self.report({'INFO'}, f"Applied TD to {applied_islands} island(s) ({scope_label})")
        return {'FINISHED'}

_td_groups_gpu_draw_handler = None
_td_groups_gpu_batch = None


class PULSARUV_OT_td_show_groups(Operator):
    bl_idname = "uv.pulsar_td_show_groups"
    bl_label = "Show Groups"
    bl_description = "Toggle live TD Group color visualization in the 3D Viewport"
    bl_options = {'REGISTER'}

    _timer = None
    _last_stamp = None

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}

    def _compute_groups_stamp(self, context):
        """Signature légère des objets et des groupes TD."""
        mode = context.mode
        if mode == 'EDIT_MESH':
            obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
        else:
            obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
            if not obs and context.active_object and context.active_object.type == 'MESH':
                obs = [context.active_object]

        groups_sig = tuple(
            (g.group_id, round(g.color[0], 3), round(g.color[1], 3), round(g.color[2], 3))
            for g in context.scene.pulsar_uv.td_groups
        )
        return (
            mode,
            tuple((ob.name, ob.data.name, len(ob.data.vertices), tuple(ob.scale)) for ob in obs),
            int(context.scene.pulsar_uv.td_texture_size),
            groups_sig,
        )

    def _cleanup(self, context):
        global _td_groups_gpu_draw_handler, _td_groups_gpu_batch
        if self._timer is not None and context.window_manager:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if _td_groups_gpu_draw_handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_td_groups_gpu_draw_handler, 'WINDOW')
            _td_groups_gpu_draw_handler = None
        _td_groups_gpu_batch = None
        if context.screen:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

    def modal(self, context, event):
        if event.type == 'Z' and event.ctrl:
            from ..utils.uv_utils import set_operator_adjusting
            set_operator_adjusting(False)
    
        global _td_groups_gpu_dirty
        scene = getattr(context, "scene", None)
        props = getattr(scene, "pulsar_uv", None)
        if not props or not getattr(props, "td_show_groups_live", False):
            self._cleanup(context)
            return {'CANCELLED'}

        should_rebuild = _td_groups_gpu_dirty
        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'RELEASE':
            should_rebuild = True
        elif event.type == 'TIMER':
            stamp = self._compute_groups_stamp(context)
            if stamp != self._last_stamp:
                self._last_stamp = stamp
                should_rebuild = True

        if should_rebuild and context.mode in {'EDIT_MESH', 'OBJECT'}:
            _rebuild_td_groups_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        return {'PASS_THROUGH'}

    def execute(self, context):
        global _td_groups_gpu_draw_handler, _td_groups_gpu_batch
        scene = context.scene
        props = scene.pulsar_uv

        if props.td_show_groups_live:
            props.td_show_groups_live = False
            self._cleanup(context)
            self.report({'INFO'}, "TD Groups Display OFF")
            return {'FINISHED'}

        if getattr(props, "show_stacked_flipped_live", False):
            bpy.ops.uv.pulsar_show_stacked_flipped()
        if getattr(props, "td_show_live", False):
            bpy.ops.uv.pulsar_toggle_live_td_viewport()

        props.td_show_groups_live = True
        self._last_stamp = self._compute_groups_stamp(context)
        _rebuild_td_groups_gpu_batch(context)

        if _td_groups_gpu_draw_handler is None:
            _td_groups_gpu_draw_handler = bpy.types.SpaceView3D.draw_handler_add(
                _draw_td_groups_gpu_overlay, (), 'WINDOW', 'POST_VIEW'
            )

        if context.screen:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

        wm = context.window_manager
        self._timer = wm.event_timer_add(0.25, window=context.window)
        wm.modal_handler_add(self)
        self.report({'INFO'}, "TD Groups Display ON")
        return {'RUNNING_MODAL'}

@persistent
def _on_undo_redo_refresh_td_overlays(dummy):
    """Rafraîchit immédiatement les overlays GPU TD et Groupes après un Ctrl+Z / Ctrl+Shift+Z."""
    from ..utils.uv_utils import is_operator_adjusting
    if is_operator_adjusting():
        return
    
    ctx = getattr(bpy, "context", None)
    scene = getattr(ctx, "scene", None) if ctx else None
    props = getattr(scene, "pulsar_uv", None)
    if not props:
        return

    updated = False
    if getattr(props, "td_show_groups_live", False):
        _rebuild_td_groups_gpu_batch(ctx)
        updated = True
    if getattr(props, "td_show_live", False):
        _rebuild_td_gpu_batch(ctx)
        updated = True

    if updated and getattr(ctx, "screen", None):
        for area in ctx.screen.areas:
            if area.type == 'VIEW_3D':
                area.tag_redraw()

def register_td_undo_handlers():
    if _on_undo_redo_refresh_td_overlays not in bpy.app.handlers.undo_post:
        bpy.app.handlers.undo_post.append(_on_undo_redo_refresh_td_overlays)
    if _on_undo_redo_refresh_td_overlays not in bpy.app.handlers.redo_post:
        bpy.app.handlers.redo_post.append(_on_undo_redo_refresh_td_overlays)

def unregister_td_undo_handlers():
    if _on_undo_redo_refresh_td_overlays in bpy.app.handlers.undo_post:
        bpy.app.handlers.undo_post.remove(_on_undo_redo_refresh_td_overlays)
    if _on_undo_redo_refresh_td_overlays in bpy.app.handlers.redo_post:
        bpy.app.handlers.redo_post.remove(_on_undo_redo_refresh_td_overlays)


def unregister_td_groups_gpu_handler():
    global _td_groups_gpu_draw_handler, _td_groups_gpu_batch
    if _td_groups_gpu_draw_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_td_groups_gpu_draw_handler, 'WINDOW')
        _td_groups_gpu_draw_handler = None
    _td_groups_gpu_batch = None
       
        
class PULSARUV_OT_td_group_select(Operator):
    bl_idname = "uv.pulsar_td_group_select"
    bl_label = "Select"
    bl_description = "Select all UV islands belonging to this TD group across all edited objects"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.pulsar_uv
        return context.mode == 'EDIT_MESH' and len(props.td_groups) > 0

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        group = props.td_groups[props.td_groups_index]
        use_sync = scene.tool_settings.use_uv_select_sync

        selected_count = 0
        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            layer = bm.faces.layers.int.get("pulsar_uv_td_group")
            if not layer:
                continue

            for f in bm.faces:
                is_in_group = (f[layer] == group.group_id)
                if use_sync:
                    f.select = is_in_group
                    if is_in_group:
                        selected_count += 1
                else:
                    if f.select:
                        f.uv_select_set(is_in_group)
                        for l in f.loops:
                            l.uv_select_edge_set(is_in_group)
                            l.uv_select_vert_set(is_in_group)
                        if is_in_group:
                            selected_count += 1

            if use_sync:
                bm.select_flush_mode()
            else:
                bm.uv_select_flush_mode()
            bmesh.update_edit_mesh(me)

        self.report({'INFO'}, f"Selected {selected_count} face(s) in '{group.name}'")
        return {'FINISHED'}

# --- VISUALISATION DE LA TEXEL DENSITY (SANS CONFLIT MODAL NI TIMER) ---


def td_ratio_to_heatmap_rgba(ratio):
    """
    Convertit un ratio (td_actuelle / td_cible) en dégradé :
    ratio >= 2.0 -> Bleu pur (grande TD)
    ratio == 1.0 -> Vert pur (TD cible)
    ratio <= 0.25 -> Rouge pur (faible TD)
    """
    if ratio >= 1.0:
        t = 0.5 + 0.5 * min((ratio - 1.0) / 1.0, 1.0)
    else:
        t = 0.5 * max((ratio - 0.25) / 0.75, 0.0)

    hue = t * 0.6666667
    r, g, b = colorsys.hsv_to_rgb(hue, 0.92, 0.95)
    return (r, g, b, 1.0)

class PULSARUV_OT_toggle_live_td_viewport(Operator):
    bl_idname = "uv.pulsar_toggle_live_td_viewport"
    bl_label = "Show TD in Viewport"
    bl_description = "Toggle live Texel Density heatmap in the 3D Viewport (Blue = High, Green = Target, Red = Low)"
    bl_options = {'REGISTER'}

    _timer = None
    _last_stamp = None

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}

    def _compute_mesh_stamp(self, context):
        """Signature légère des objets/maillages actifs sans créer de BMesh."""
        mode = context.mode
        if mode == 'EDIT_MESH':
            obs = [ob for ob in context.objects_in_mode_unique_data if ob and ob.type == 'MESH']
        else:
            obs = [ob for ob in context.selected_objects if ob and ob.type == 'MESH']
        return (
            mode,
            tuple((ob.name, ob.data.name, len(ob.data.vertices), tuple(ob.scale)) for ob in obs),
            int(context.scene.pulsar_uv.td_texture_size),
            round(context.scene.pulsar_uv.td_reference_value, 2),
        )

    def _cleanup(self, context):
        global _td_gpu_draw_handler, _td_gpu_batch
        if self._timer is not None and context.window_manager:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        if _td_gpu_draw_handler is not None:
            bpy.types.SpaceView3D.draw_handler_remove(_td_gpu_draw_handler, 'WINDOW')
            _td_gpu_draw_handler = None
        _td_gpu_batch = None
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
        if not props or not getattr(props, "td_show_live", False):
            self._cleanup(context)
            return {'CANCELLED'}

        # Mettre à jour après un relâchement de souris/clavier (fin d'un scale, grab, rotate, pack)
        # ou lors d'un changement de sélection/paramètre détecté au tick du timer
        should_rebuild = False
        if event.type in {'LEFTMOUSE', 'RET', 'NUMPAD_ENTER'} and event.value == 'RELEASE':
            should_rebuild = True
        elif event.type == 'TIMER':
            stamp = self._compute_mesh_stamp(context)
            if stamp != self._last_stamp:
                self._last_stamp = stamp
                should_rebuild = True

        if should_rebuild and context.mode in {'EDIT_MESH', 'OBJECT'}:
            _rebuild_td_gpu_batch(context)
            if context.screen:
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        area.tag_redraw()

        return {'PASS_THROUGH'}

    def execute(self, context):
        global _td_gpu_draw_handler, _td_gpu_batch
        scene = context.scene
        props = scene.pulsar_uv

        # Si déjà actif : éteindre (le modal actif détectera td_show_live == False et se fermera)
        if props.td_show_live:
            props.td_show_live = False
            self._cleanup(context)
            self.report({'INFO'}, "TD Heatmap OFF")
            return {'FINISHED'}

        if getattr(props, "show_stacked_flipped_live", False):
            bpy.ops.uv.pulsar_show_stacked_flipped()
        if getattr(props, "td_show_groups_live", False):
            bpy.ops.uv.pulsar_td_show_groups()

        props.td_show_live = True
        self._last_stamp = self._compute_mesh_stamp(context)
        _rebuild_td_gpu_batch(context)

        if _td_gpu_draw_handler is None:
            _td_gpu_draw_handler = bpy.types.SpaceView3D.draw_handler_add(
                _draw_td_gpu_overlay, (), 'WINDOW', 'POST_VIEW'
            )

        if context.screen:
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()

        wm = context.window_manager
        self._timer = wm.event_timer_add(0.25, window=context.window)
        wm.modal_handler_add(self)
        self.report({'INFO'}, "TD Heatmap Live ON")
        return {'RUNNING_MODAL'}


def unregister_td_gpu_handler():
    global _td_gpu_draw_handler, _td_gpu_batch
    if _td_gpu_draw_handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_td_gpu_draw_handler, 'WINDOW')
        _td_gpu_draw_handler = None
    _td_gpu_batch = None


class PULSARUV_OT_td_preset_add(Operator):
    bl_idname = "uv.pulsar_td_preset_add"
    bl_label = "Add TD Preset"
    bl_description = "Create a new preset from current TD groups"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.pulsar_uv
        ensure_default_hero_prop_preset(props)
        save_active_groups_to_preset(props, props.td_active_preset_index)

        new_idx = len(props.td_presets)
        new_preset = props.td_presets.add()
        new_preset.name = f"Preset {new_idx + 1}"

        for grp in props.td_groups:
            item = new_preset.groups.add()
            item.group_id = grp.group_id
            item.name = grp.name
            item.td_value = grp.td_value
            item.texture_size = grp.texture_size
            item.color = grp.color

        props.td_active_preset_index = new_idx
        export_td_presets_to_disk(props)
        return {'FINISHED'}


class PULSARUV_OT_td_preset_remove(Operator):
    bl_idname = "uv.pulsar_td_preset_remove"
    bl_label = "Remove TD Preset"
    bl_description = "Delete the active TD preset"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        props = context.scene.pulsar_uv
        return len(props.td_presets) > 1

    def execute(self, context):
        props = context.scene.pulsar_uv
        idx = props.td_active_preset_index
        props.td_presets.remove(idx)
        new_idx = max(0, min(idx, len(props.td_presets) - 1))
        props.td_active_preset_index = new_idx
        load_preset_into_active_groups(props, new_idx)
        if context.mode == 'EDIT_MESH':
            refresh_td_group_colors_in_viewport(context)
        export_td_presets_to_disk(props)
        return {'FINISHED'}
        

class PULSARUV_OT_select_by_td_percentile(bpy.types.Operator):
    bl_idname = "uv.pulsar_select_by_td_percentile"
    bl_label = "Select by Texel Density"
    bl_description = "Select UV islands falling within the specified Texel Density percentile (1% - 100%)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        use_sync = scene.tool_settings.use_uv_select_sync
        percentile = props.td_select_percentile
        select_highest = (props.td_select_mode == 'HIGHEST')

        islands_data = []
        objects_bms = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            bm.faces.ensure_lookup_table()
            objects_bms.append((ob, me, bm, uv))

            # Identifier toutes les îles UV de l'objet (en mode non-sync, uniquement sur les faces visibles/sélectionnées en 3D)
            eligible_faces = {f for f in bm.faces if not f.hide and (use_sync or f.select)}
            visited = set()

            for seed in eligible_faces:
                if seed in visited:
                    continue
                island = {seed}
                stack = [seed]
                while stack:
                    cf = stack.pop()
                    for l in cf.loops:
                        uv1 = l[uv].uv.to_tuple(5)
                        uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                        edge_uv = frozenset((uv1, uv2))
                        for rl in l.edge.link_loops:
                            of = rl.face
                            if of in island or of not in eligible_faces:
                                continue
                            r_uv1 = rl[uv].uv.to_tuple(5)
                            r_uv2 = rl.link_loop_next[uv].uv.to_tuple(5)
                            if frozenset((r_uv1, r_uv2)) == edge_uv:
                                island.add(of)
                                stack.append(of)
                visited.update(island)

                td = calc_faces_td(ob, uv, island, tex_size)
                islands_data.append({
                    "bm": bm,
                    "uv": uv,
                    "faces": island,
                    "td": td,
                })

        if not islands_data:
            self.report({'WARNING'}, "No UV islands found")
            return {'CANCELLED'}
        
        total_count = len(islands_data)
        selected_faces_by_bm = {}

        if props.td_select_mode == 'VALUE':
            target = props.td_select_target_value
            tol_ratio = props.td_select_tolerance / 100.0
            min_td = target * (1.0 - tol_ratio)
            max_td = target * (1.0 + tol_ratio)

            matched = [item for item in islands_data if min_td <= item["td"] <= max_td]
            for item in matched:
                selected_faces_by_bm.setdefault(item["bm"], set()).update(item["faces"])
            select_count = len(matched)
            report_msg = f"Selected {select_count}/{total_count} islands ({target:.1f} px/m ±{props.td_select_tolerance:.1f}%)"
        else:
            select_highest = (props.td_select_mode == 'HIGHEST')
            islands_data.sort(key=lambda item: item["td"], reverse=select_highest)
            select_count = max(1, math.ceil((percentile / 100.0) * total_count))
            for item in islands_data[:select_count]:
                selected_faces_by_bm.setdefault(item["bm"], set()).update(item["faces"])
            mode_lbl = "highest" if select_highest else "lowest"
            report_msg = f"Selected {select_count}/{total_count} islands ({percentile}% {mode_lbl} TD)"

        # Désélectionner tout puis sélectionner uniquement les îles cibles
        for ob, me, bm, uv in objects_bms:
            target_faces = selected_faces_by_bm.get(bm, set())
            if use_sync:
                for f in bm.faces:
                    f.select = (f in target_faces)
                bm.select_flush_mode()
            else:
                for f in bm.faces:
                    is_target = (f in target_faces)
                    f.uv_select = is_target
                    for l in f.loops:
                        l.uv_select_vert = is_target
                        l.uv_select_edge = is_target
            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        self.report({'INFO'}, report_msg)
        return {'FINISHED'}


class PULSARUV_OT_sample_td_for_select(bpy.types.Operator):
    bl_idname = "uv.pulsar_sample_td_for_select"
    bl_label = "Sample TD"
    bl_description = "Sample Texel Density from current UV selection and select matching islands"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        scene = context.scene
        props = scene.pulsar_uv
        tex_size = int(props.td_texture_size)
        use_sync = scene.tool_settings.use_uv_select_sync
        uv_mode = scene.tool_settings.uv_select_mode

        td_values = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            uv = bm.loops.layers.uv.active
            if not uv:
                continue

            selected_faces = []
            for f in bm.faces:
                if f.hide or not f.select:
                    continue
                if use_sync:
                    is_sel = f.select
                else:
                    if uv_mode == 'VERTEX':
                        is_sel = all(l.uv_select_vert for l in f.loops)
                    elif uv_mode == 'EDGE':
                        is_sel = all(l.uv_select_edge for l in f.loops)
                    else:
                        is_sel = f.uv_select

                if is_sel:
                    selected_faces.append(f)

            if selected_faces:
                td = calc_faces_td(ob, uv, selected_faces, tex_size)
                if td > 0.0:
                    td_values.append(td)

        if not td_values:
            self.report({'WARNING'}, "Select at least one UV face/island to sample TD")
            return {'CANCELLED'}

        sampled_td = sum(td_values) / len(td_values)
        props.td_select_target_value = round(sampled_td, 1)
        return {'FINISHED'}
