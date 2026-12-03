import math
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import FloatProperty


class SmartSharp(Operator):
    bl_idname = "uv.pulsar_smart_sharp"
    bl_label = "Smart Sharp"
    bl_description = "Mark seams as sharp only where polygon angles is smaller or equal to this value. Leaves all other seams smooth."
    bl_options = {'REGISTER', 'UNDO'}

    angle_threshold: FloatProperty(
        name="Angle Threshold",
        description="Smooths every seam shared by any two polygons whose dihedral angles match or exceed this value. Leaves all other seams as sharp",
        default=math.radians(120.0),
        min=0.0,
        max=math.pi,
        subtype='ANGLE',
        precision=0,
        update=lambda self, context: setattr(context.scene.pulsar_uv, "smart_sharp_angle", self.angle_threshold)
        if hasattr(context.scene, "atom_uv") else None,
    )

    @classmethod
    def poll(cls, context):
        return context.mode in {'EDIT_MESH', 'OBJECT'}
        
    def invoke(self, context, event):
        if hasattr(context.scene, "atom_uv"):
            self.angle_threshold = context.scene.pulsar_uv.smart_sharp_angle
        return self.execute(context)

    def execute(self, context):
        initial_mode = context.mode
        sharp_marked = 0
        sharp_smoothed = 0
        threshold_rad = self.angle_threshold

        if initial_mode == 'OBJECT':
            obs = [ob for ob in context.selected_objects if ob.type == 'MESH']
        else:
            obs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']

        if not obs:
            self.report({'WARNING'}, "No mesh objects selected")
            return {'CANCELLED'}

        processed_meshes = set()
        for ob in obs:
            me = ob.data
            if me in processed_meshes:
                continue
            processed_meshes.add(me)

            normal_mat = ob.matrix_world.inverted_safe().transposed().to_3x3()

            if initial_mode == 'EDIT_MESH':
                bm = bmesh.from_edit_mesh(me)
            else:
                bm = bmesh.new()
                bm.from_mesh(me)

            # Passer toutes les faces en Shade Smooth pour que seuls les Sharp Edges cassent l'ombrage
            for f in bm.faces:
                f.smooth = True

            for e in bm.edges:
                if not e.seam:
                    continue

                # Bordure ouverte (1 seule face) -> sharp sauf si seuil = 0°
                if len(e.link_faces) == 1:
                    if threshold_rad <= 1e-5:
                        e.smooth = True
                        sharp_smoothed += 1
                    else:
                        e.smooth = False
                        sharp_marked += 1
                    continue

                if len(e.link_faces) == 2:
                    n1 = (normal_mat @ e.link_faces[0].normal).normalized()
                    n2 = (normal_mat @ e.link_faces[1].normal).normalized()
                    real_angle = math.pi - n1.angle(n2, 0.0)

                    if threshold_rad <= 1e-5:
                        e.smooth = True
                        sharp_smoothed += 1
                    elif threshold_rad >= math.pi - 1e-5:
                        e.smooth = False
                        sharp_marked += 1
                    elif real_angle <= threshold_rad + math.radians(0.01):
                        e.smooth = False
                        sharp_marked += 1
                    else:
                        e.smooth = True
                        sharp_smoothed += 1

            if initial_mode == 'EDIT_MESH':
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)
                # Forcer l'affichage de l'overlay Sharp Edges dans le viewport 3D
                for area in context.screen.areas:
                    if area.type == 'VIEW_3D':
                        for space in area.spaces:
                            if space.type == 'VIEW_3D':
                                space.overlay.show_edge_sharp = True
            else:
                bm.to_mesh(me)
                bm.free()
                me.update()

        self.report({'INFO'}, f"Smart Sharp: {sharp_marked} sharp, {sharp_smoothed} smoothed")
        return {'FINISHED'}

class GetEdgeAngle(Operator):
    bl_idname = "uv.pulsar_get_edge_angle"
    bl_label = "Get Angle"
    bl_description = "Measure the dihedral angle (in degrees) of selected edges in Edit Mode"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        angles = []
        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            normal_mat = ob.matrix_world.inverted_safe().transposed().to_3x3()

            for e in bm.edges:
                if e.select and len(e.link_faces) == 2:
                    n1 = (normal_mat @ e.link_faces[0].normal).normalized()
                    n2 = (normal_mat @ e.link_faces[1].normal).normalized()
                    real_angle_deg = math.degrees(math.pi - n1.angle(n2, 0.0))
                    angles.append(real_angle_deg)

        if not angles:
            self.report({'WARNING'}, "Select at least one edge shared by two faces")
            return {'CANCELLED'}

        avg_angle = sum(angles) / len(angles)
        if hasattr(context.scene, "atom_uv"):
            context.scene.pulsar_uv.smart_sharp_measured_angle = math.radians(round(avg_angle))

        self.report({'INFO'}, f"Measured angle: {round(avg_angle)}°")
        return {'FINISHED'}
