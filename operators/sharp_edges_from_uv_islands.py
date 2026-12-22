import math
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty, FloatProperty


class SharpEdgesFromUvIslands(Operator):
    bl_idname = "uv.pulsar_seams_sharp_from_uv_islands"
    bl_label = "Seams/Sharp from UV Islands"
    bl_description = "Clear existing seams/sharp and mark UV seams and/or sharp edges along UV island borders"
    bl_options = {'REGISTER', 'UNDO'}

    mark_seams: BoolProperty(
        name="Mark Seams",
        description="Mark UV seams on island borders",
        default=True,
    )
    mark_sharp: BoolProperty(
        name="Mark Sharp",
        description="Mark sharp edges on island borders",
        default=True,
    )
    apply_smart_sharp: BoolProperty(
        name="Smart Sharp",
        description="Mark seams as sharp only where polygon angles are smaller or equal to the threshold",
        default=False,
    )
    smart_sharp_angle: FloatProperty(
        name="Angle Threshold",
        description="Smooths every seam shared by two polygons whose dihedral angles match or exceed this value",
        default=math.radians(120.0),
        min=0.0,
        max=math.pi,
        subtype='ANGLE',
        precision=0,
    )

    def invoke(self, context, event):
        if hasattr(context.scene, "pulsar_uv"):
            self.smart_sharp_angle = context.scene.pulsar_uv.smart_sharp_angle
        return self.execute(context)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        layout.prop(self, "mark_seams")
        layout.prop(self, "mark_sharp")
        layout.separator()
        layout.prop(self, "apply_smart_sharp")
        if self.apply_smart_sharp:
            layout.prop(self, "smart_sharp_angle")

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return True
        if context.mode == 'OBJECT':
            return any(ob.type == 'MESH' for ob in context.selected_objects)
        return False

    def execute(self, context):
        if not self.mark_seams and not self.mark_sharp and not self.apply_smart_sharp:
            self.report({'WARNING'}, "Enable at least 'Mark Seams', 'Mark Sharp', or 'Smart Sharp'")
            return {'CANCELLED'}

        is_edit = (context.mode == 'EDIT_MESH')
        use_sync = context.scene.tool_settings.use_uv_select_sync
        marked_count = 0
        threshold_rad = self.smart_sharp_angle

        if is_edit:
            obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']
        else:
            obs = [ob for ob in context.selected_objects if ob.type == 'MESH']

        if not obs:
            self.report({'WARNING'}, "No mesh objects selected.")
            return {'CANCELLED'}

        processed_meshes = set()
        for ob in obs:
            me = ob.data
            if me in processed_meshes:
                continue
            processed_meshes.add(me)

            normal_mat = ob.matrix_world.inverted_safe().transposed().to_3x3()

            if is_edit:
                bm = bmesh.from_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)

            uv = bm.loops.layers.uv.active
            if uv is None:
                if not is_edit:
                    bm.free()
                continue

            # Toujours nettoyer les seams et sharp existants avant de recalculer
            for e in bm.edges:
                e.seam = False
                e.smooth = True

            for e in bm.edges:
                link_loops = e.link_loops
                if not link_loops:
                    continue

                is_uv_border = False
                if len(link_loops) == 1:
                    is_uv_border = True
                elif len(link_loops) >= 2:
                    ref_l = link_loops[0]
                    ref_v1 = ref_l.vert
                    ref_v2 = ref_l.link_loop_next.vert
                    ref_uv1 = ref_l[uv].uv.to_tuple(5)
                    ref_uv2 = ref_l.link_loop_next[uv].uv.to_tuple(5)

                    for other_l in link_loops[1:]:
                        o_map = {
                            other_l.vert: other_l[uv].uv.to_tuple(5),
                            other_l.link_loop_next.vert: other_l.link_loop_next[uv].uv.to_tuple(5),
                        }
                        if o_map.get(ref_v1) != ref_uv1 or o_map.get(ref_v2) != ref_uv2:
                            is_uv_border = True
                            break

                if is_uv_border:
                    if is_edit and not use_sync and not any(f.select for f in e.link_faces):
                        continue
                    if self.mark_seams:
                        e.seam = True
                    if self.mark_sharp and not self.apply_smart_sharp:
                        e.smooth = False
                    marked_count += 1

            # Passe Smart Sharp (World Space + Shade Smooth)
            if self.apply_smart_sharp:
                for f in bm.faces:
                    f.smooth = True

                for e in bm.edges:
                    if not e.seam:
                        continue
                    if is_edit and not use_sync and not any(f.select for f in e.link_faces):
                        continue

                    if len(e.link_faces) == 1:
                        e.smooth = (threshold_rad <= 1e-5)
                        continue

                    if len(e.link_faces) == 2:
                        n1 = (normal_mat @ e.link_faces[0].normal).normalized()
                        n2 = (normal_mat @ e.link_faces[1].normal).normalized()
                        real_angle = math.pi - n1.angle(n2, 0.0)

                        make_sharp = (
                            threshold_rad >= math.pi - 1e-5
                            or (threshold_rad > 1e-5 and real_angle <= threshold_rad + math.radians(0.01))
                        )
                        e.smooth = not make_sharp

            if is_edit:
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
            else:
                bm.to_mesh(me)
                bm.free()
                me.update()

        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        if self.mark_seams:
                            space.overlay.show_edge_seams = True
                        if self.mark_sharp or self.apply_smart_sharp:
                            space.overlay.show_edge_sharp = True

        self.report({'INFO'}, f"Marked {marked_count} UV island border edge(s)")
        return {'FINISHED'}
