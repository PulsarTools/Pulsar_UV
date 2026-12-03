import bpy
import bmesh
from bpy.types import Operator
from bpy.props import BoolProperty


class SharpEdgesFromUvIslands(Operator):
    bl_idname = "uv.pulsar_seams_sharp_from_uv_islands"
    bl_label = "Seams/Sharp from UV Islands"
    bl_description = "Mark UV seams and/or sharp edges along UV island borders"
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
    clear_existing: BoolProperty(
        name="Clear Existing",
        description="Clear existing seams/sharp flags on selected objects before marking",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        if not self.mark_seams and not self.mark_sharp:
            self.report({'WARNING'}, "Enable at least 'Mark Seams' or 'Mark Sharp'")
            return {'CANCELLED'}

        use_sync = context.scene.tool_settings.use_uv_select_sync
        marked_count = 0

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            uv = bm.loops.layers.uv.active
            if uv is None:
                continue

            if self.clear_existing:
                for e in bm.edges:
                    if self.mark_seams:
                        e.seam = False
                    if self.mark_sharp:
                        e.smooth = True

            for e in bm.edges:
                link_loops = e.link_loops
                if not link_loops:
                    continue

                is_uv_border = False
                if len(link_loops) == 1:
                    is_uv_border = True
                elif len(link_loops) >= 2:
                    # Vérifier si les UVs des boucles adjacentes divergent (couture UV)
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
                    # En mode non-sync, ne traiter que les faces visibles/sélectionnées
                    if not use_sync and not any(f.select for f in e.link_faces):
                        continue
                    if self.mark_seams:
                        e.seam = True
                    if self.mark_sharp:
                        e.smooth = False
                    marked_count += 1

            bmesh.update_edit_mesh(me, loop_triangles=False, destructive=False)

        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        if self.mark_seams:
                            space.overlay.show_edge_seams = True
                        if self.mark_sharp:
                            space.overlay.show_edge_sharp = True

        self.report({'INFO'}, f"Marked {marked_count} UV island border edge(s)")
        return {'FINISHED'}
