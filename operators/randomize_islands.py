import random
import numpy as np
from math import radians

import bmesh
from bpy.types import Operator
from bpy.props import (
    BoolProperty,
    FloatProperty,
    IntProperty,
)

from ..utils.uv_utils import (
    universal_rotation_matrix,
    scale_matrix,
    translate_matrix,
    get_bbox,
    calc_bbox_center,
)


class RandomizeIslands(Operator):
    bl_idname = "uv.pulsar_randomize_islands"
    bl_label = "Randomize Islands"
    bl_description = "Randomize selected UV islands position, rotation, or scale"
    bl_options = {'REGISTER', 'UNDO'}

    seed: IntProperty(
        name="Random Seed",
        default=0,
        min=0,
    )
    translate_limit: FloatProperty(
        name="Distance Limit",
        description="Maximum random translation distance in UV space",
        default=0.1,
        step=0.1,
        precision=3,
        min=0.0,
        max=30.0,
    )
    translate_u: BoolProperty(
        name="X",
        default=True,
    )
    translate_v: BoolProperty(
        name="Y",
        default=True,
    )
    angle_limit: FloatProperty(
        name="Angle Limit",
        description="Maximum random rotation angle in degrees",
        default=45.0,
        step=1.0,
        precision=1,
        min=0.0,
        max=360.0,
    )
    cw: BoolProperty(
        name="CW",
        default=True,
    )
    ccw: BoolProperty(
        name="CCW",
        default=True,
    )
    scale_limit: FloatProperty(
        name="Scale Limit",
        description="Maximum random scale variation (e.g. 0.2 = ±20%)",
        default=0.0,
        step=0.05,
        precision=3,
        min=0.0,
        max=0.95,
    )
    scale_uniform: BoolProperty(
        name="Uniform",
        default=True,
    )
    scale_u: BoolProperty(
        name="X",
        default=False,
    )
    scale_v: BoolProperty(
        name="Y",
        default=False,
    )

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
                if f.uv_select:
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
                    uv1 = l[uv].uv.to_tuple(5)
                    uv2 = l.link_loop_next[uv].uv.to_tuple(5)
                    edge_uv = frozenset((uv1, uv2))
                    for radial_l in l.edge.link_loops:
                        other_f = radial_l.face
                        if other_f in island or not other_f.select:
                            continue
                        r_uv1 = radial_l[uv].uv.to_tuple(5)
                        r_uv2 = radial_l.link_loop_next[uv].uv.to_tuple(5)
                        if frozenset((r_uv1, r_uv2)) == edge_uv:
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

        random.seed(self.seed)
        uv_mode = scene.tool_settings.uv_select_mode
        translate_limit = self.translate_limit
        angle_limit = self.angle_limit
        scale_limit = self.scale_limit
        randomized_count = 0

        for ob in context.objects_in_mode_unique_data:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.verify()

            for island in self.get_selected_uv_islands(bm, uv, uv_mode):
                bbox = get_bbox(uv, island)
                bbox_center = calc_bbox_center(bbox)

                distance_u = random.uniform(-translate_limit, translate_limit) if self.translate_u else 0.0
                distance_v = random.uniform(-translate_limit, translate_limit) if self.translate_v else 0.0
                translate = translate_matrix(distance_u, distance_v)

                if self.cw and self.ccw:
                    angle = random.uniform(-angle_limit, angle_limit)
                elif self.cw:
                    angle = random.uniform(-angle_limit, 0.0)
                elif self.ccw:
                    angle = random.uniform(0.0, angle_limit)
                else:
                    angle = 0.0
                rotate = universal_rotation_matrix(context, radians(angle), bbox_center)

                if scale_limit > 0.0:
                    if self.scale_uniform:
                        s = max(0.05, 1.0 + random.uniform(-scale_limit, scale_limit))
                        su, sv = s, s
                    else:
                        su = max(0.05, 1.0 + random.uniform(-scale_limit, scale_limit)) if self.scale_u else 1.0
                        sv = max(0.05, 1.0 + random.uniform(-scale_limit, scale_limit)) if self.scale_v else 1.0
                else:
                    su, sv = 1.0, 1.0
                scale = scale_matrix((su, sv), bbox_center)

                rotate_scale = np.dot(rotate, scale)
                convolution = np.dot(translate, rotate_scale)

                for f in island:
                    for l in f.loops:
                        u, v = l[uv].uv
                        l[uv].uv = convolution.dot(np.array([u, v, 1.0]))[:2]
                randomized_count += 1

            bmesh.update_edit_mesh(me)

        if randomized_count == 0:
            self.report({'WARNING'}, "Select UV island(s) first")
            return {'CANCELLED'}

        return {'FINISHED'}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, "seed")
        layout.separator()
        layout.label(text="Translate")
        layout.prop(self, "translate_limit")
        layout.prop(self, "translate_u")
        layout.prop(self, "translate_v")
        layout.separator()
        layout.label(text="Rotate")
        layout.prop(self, "angle_limit")
        layout.prop(self, "cw")
        layout.prop(self, "ccw")
        layout.separator()
        layout.label(text="Scale")
        layout.prop(self, "scale_limit")
        layout.prop(self, "scale_uniform")
        sub = layout.column(align=True)
        sub.enabled = not self.scale_uniform
        sub.prop(self, "scale_u")
        sub.prop(self, "scale_v")
