import math
from collections import defaultdict
import bpy
import bmesh
from bpy.types import Operator
from bpy.props import StringProperty
from bpy.app.handlers import persistent

_ILLEGAL_SHARP_DETECTED = False
_LAST_ILLEGAL_SIGNATURE = None
_STARTED_FROM_OBJECT_MODE = False

def _compute_selection_signature(context):
    """Capture une empreinte légère du mode, de l'objet actif et de la sélection courante."""
    mode = getattr(context, "mode", "")
    act_name = context.active_object.name if getattr(context, "active_object", None) else ""
    if mode == 'EDIT_MESH':
        sel_counts = tuple(
            (ob.name, ob.data.total_vert_sel, ob.data.total_edge_sel, ob.data.total_face_sel)
            for ob in context.objects_in_mode_unique_data
            if ob.type == 'MESH'
        )
        return (mode, act_name, sel_counts)
    sel_obs = tuple(sorted(ob.name for ob in getattr(context, "selected_objects", []) if ob.type == 'MESH'))
    return (mode, act_name, sel_obs)


@persistent
def _on_depsgraph_check_illegal_sharp(scene, depsgraph):
    global _ILLEGAL_SHARP_DETECTED, _LAST_ILLEGAL_SIGNATURE
    props = getattr(scene, "pulsar_uv", None)
    if not props or not getattr(props, "show_illegal_sharp_actions", False):
        return

    ctx = bpy.context
    current_sig = _compute_selection_signature(ctx)
    if _LAST_ILLEGAL_SIGNATURE is not None and current_sig != _LAST_ILLEGAL_SIGNATURE:
        _ILLEGAL_SHARP_DETECTED = False
        _LAST_ILLEGAL_SIGNATURE = None
        props.show_illegal_sharp_actions = False
        for window in ctx.window_manager.windows:
            for area in window.screen.areas:
                if area.type in {'IMAGE_EDITOR', 'VIEW_3D'}:
                    area.tag_redraw()

class IllegalSharpEdgeFinder(Operator):
    bl_idname = "uv.pulsar_illegal_sharp_edge_finder"
    bl_label = "Illegal Sharp Edge Finder"
    bl_description = "Detects and selects sharp edges that are not marked as UV seams"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode == 'EDIT_MESH':
            return any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        return context.mode == 'OBJECT' and any(ob.type == 'MESH' for ob in context.selected_objects)

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED, _LAST_ILLEGAL_SIGNATURE, _STARTED_FROM_OBJECT_MODE
        props = getattr(context.scene, "pulsar_uv", None)

        # Si le bouton était déjà enfoncé, un second clic le déclique et referme le panneau
        if props and props.show_illegal_sharp_actions:
            props.show_illegal_sharp_actions = False
            _ILLEGAL_SHARP_DETECTED = False
            _LAST_ILLEGAL_SIGNATURE = None
            _STARTED_FROM_OBJECT_MODE = False
            return {'FINISHED'}

        initial_mode = context.mode        
        _STARTED_FROM_OBJECT_MODE = (initial_mode == 'OBJECT')

        if initial_mode == 'OBJECT':
            bpy.ops.object.mode_set(mode='EDIT')

        illegal_indices_by_ob = {}
        illegal_count = 0

        for ob in bpy.context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            bad_indices = {
                e.index for e in bm.edges
                if not e.smooth and not e.seam and len(e.link_faces) >= 2
            }
            if bad_indices:
                illegal_indices_by_ob[ob] = bad_indices
                illegal_count += len(bad_indices)

        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        space.overlay.show_edge_sharp = True
                        space.overlay.show_edge_seams = True

        if illegal_count > 0:
            _ILLEGAL_SHARP_DETECTED = True
            context.tool_settings.mesh_select_mode = (False, True, False)

            for ob in context.objects_in_mode_unique_data:
                if ob.type != 'MESH':
                    continue
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                bad_set = illegal_indices_by_ob.get(ob, set())

                for f in bm.faces:
                    f.select = False
                for e in bm.edges:
                    e.select = False
                for v in bm.verts:
                    v.select = False

                for e in bm.edges:
                    if e.index in bad_set:
                        e.select = True
                        for v in e.verts:
                            v.select = True

                bm.select_flush_mode()
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

            if props:
                props.show_illegal_sharp_actions = True
            _LAST_ILLEGAL_SIGNATURE = _compute_selection_signature(context)
            self.report({'WARNING'}, f"Found {illegal_count} illegal sharp edge(s) without UV seam!")
        else:
            _ILLEGAL_SHARP_DETECTED = False
            if initial_mode == 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            if props:
                props.show_illegal_sharp_actions = True
            _LAST_ILLEGAL_SIGNATURE = _compute_selection_signature(context)
            self.report({'INFO'}, "No illegal sharp edges found (all sharp edges have UV seams).")

        return {'FINISHED'}

class ClearSharpEdges(Operator):
    bl_idname = "uv.pulsar_clear_sharp_edges"
    bl_label = "Clear Sharp"
    bl_description = "Clear sharp on illegal sharp edges."
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (
            _ILLEGAL_SHARP_DETECTED
            and context.mode == 'EDIT_MESH'
            and any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        )

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED
        cleared_count = 0
        has_selection = False

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            selected_edges = [e for e in bm.edges if e.select]

            if selected_edges:
                has_selection = True
                for e in selected_edges:
                    if not e.smooth and not e.seam:
                        e.smooth = True
                        cleared_count += 1
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        if not has_selection:
            self.report({'WARNING'}, "No edges selected to clear sharp")
            return {'CANCELLED'}

        global _LAST_ILLEGAL_SIGNATURE, _STARTED_FROM_OBJECT_MODE
        _ILLEGAL_SHARP_DETECTED = False
        _LAST_ILLEGAL_SIGNATURE = None
        
        if hasattr(context.scene, "pulsar_uv"):
            context.scene.pulsar_uv.show_illegal_sharp_actions = False
        if _STARTED_FROM_OBJECT_MODE:
            _STARTED_FROM_OBJECT_MODE = False
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

        self.report({'INFO'}, f"Cleared {cleared_count} illegal sharp edge(s)")
        return {'FINISHED'}


class LegalizeSharpEdges(Operator):
    bl_idname = "uv.pulsar_legalize_sharp_edges"
    bl_label = "Legalize sharp edge"
    bl_description = "Mark UV seams on detected illegal sharp edges."
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return (
            _ILLEGAL_SHARP_DETECTED
            and context.mode == 'EDIT_MESH'
            and any(ob.type == 'MESH' for ob in context.objects_in_mode_unique_data)
        )

    def execute(self, context):
        global _ILLEGAL_SHARP_DETECTED
        marked_count = 0
        has_selection = False

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            selected_edges = [e for e in bm.edges if e.select]

            if selected_edges:
                has_selection = True
                for e in selected_edges:
                    if not e.smooth and not e.seam:
                        e.seam = True
                        marked_count += 1
                bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        if not has_selection:
            self.report({'WARNING'}, "No edges selected to mark as UV seams")
            return {'CANCELLED'}

        global _LAST_ILLEGAL_SIGNATURE, _STARTED_FROM_OBJECT_MODE
        _ILLEGAL_SHARP_DETECTED = False
        _LAST_ILLEGAL_SIGNATURE = None

        if hasattr(context.scene, "pulsar_uv"):
            context.scene.pulsar_uv.show_illegal_sharp_actions = False
        if _STARTED_FROM_OBJECT_MODE:
            _STARTED_FROM_OBJECT_MODE = False
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')

        self.report({'INFO'}, f"Marked {marked_count} UV seam(s) on illegal sharp edges")
        return {'FINISHED'}