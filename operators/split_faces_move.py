import bpy
import bmesh


class SplitFacesMove(bpy.types.Operator):
    bl_idname = "uv.pulsar_split_faces_move"
    bl_label = "Split Faces"
    bl_description = "Separates the selected faces, marks boundary seams, and activates the move tool"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        scene = context.scene

        if scene.tool_settings.use_uv_select_sync:
            self.report({'INFO'}, "Need to disable UV Sync")
            return {'CANCELLED'}

        uv_area = context.area if context.area.type == 'IMAGE_EDITOR' else next(
            (a for a in context.screen.areas if a.type == 'IMAGE_EDITOR'),
            None
        )
        if not uv_area:
            return {'CANCELLED'}

        window_region = next(
            (r for r in uv_area.regions if r.type == 'WINDOW'),
            None
        )

        # 1. On pose les seams uniquement sur le contour de la sélection actuelle
        for obj in context.objects_in_mode:
            if obj.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(obj.data)
            if not bm.loops.layers.uv.active:
                continue

            sel_faces = {
                f for f in bm.faces
                if f.select and (f.uv_select or all(l.uv_select_vert for l in f.loops))
            }
            if not sel_faces:
                continue

            for f in sel_faces:
                for edge in f.edges:
                    if sum(1 for lf in edge.link_faces if lf in sel_faces) == 1:
                        edge.seam = True

            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

        # 2. On sépare les faces UV dans la région WINDOW
        with context.temp_override(area=uv_area, region=window_region):
            bpy.ops.uv.select_split()

        # 3. On diffère le lancement de translate() de 0.01s via un timer
        # pour laisser Blender 5 reconstruire son cache de sélection UV après le BMesh update
        def start_translate():
            with context.temp_override(area=uv_area, region=window_region):
                bpy.ops.transform.translate('INVOKE_DEFAULT')
            return None

        bpy.app.timers.register(start_translate, first_interval=0.01)
        return {'FINISHED'}

