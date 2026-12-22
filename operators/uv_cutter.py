import bpy
import bmesh
from mathutils import Vector

from ..utils.unfold_utils import unfold_around_edges


def _poly_area_2d(pts):
    n = len(pts)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i].x * pts[j].y - pts[j].x * pts[i].y
    return abs(area) * 0.5


def _get_uv_islands_by_seams(bm):
    """Regroupe les faces sélectionnées en sous-îlots séparés par les seams."""
    selected_faces = {f for f in bm.faces if f.select and not f.hide}
    visited = set()
    islands = []

    for f in selected_faces:
        if f in visited:
            continue
        island = []
        stack = [f]
        visited.add(f)
        while stack:
            curr = stack.pop()
            island.append(curr)
            for loop in curr.loops:
                e = loop.edge
                if e.seam:
                    continue
                for linked_face in e.link_faces:
                    if linked_face in selected_faces and linked_face not in visited:
                        visited.add(linked_face)
                        stack.append(linked_face)
        islands.append(island)
    return islands


class PULSARUV_OT_UvCutter(bpy.types.Operator):
    bl_idname = "pulsar.uv_cutter"
    bl_label = "Cuts & Unfold UVs"
    bl_description = "Rip UV edges open in a V-shape and unfold nearby UVs without moving or rescaling islands"
    bl_options = {'REGISTER', 'UNDO'}

    relax_method: bpy.props.EnumProperty(
        name="Unfold Method",
        description="Algorithm used to unfold UVs around the cut",
        items=[
            ('ANGLE_BASED', "Angle Based", "Standard angular unfold around the cut (best for hard-surface)"),
            ('CONFORMAL', "Conformal", "Conformal LSCM unfold around the cut"),
            ('MINIMUM_STRETCH', "Minimize Stretch", "Organic relaxation that reduces UV stretching"),
        ],
        default='ANGLE_BASED'
    )
    relax_iterations: bpy.props.IntProperty(
        name="Iterations",
        description="Number of relaxation steps when using Minimize Stretch",
        default=15,
        min=1,
        max=100
    )
    relax_radius: bpy.props.FloatProperty(
        name="Unfold Radius",
        description="Radius in UV space around the cut to unfold (0 = rip only, >= 1 = whole island)",
        default=1.0,
        min=0.0,
        soft_max=1.0,
        max=10.0,
        precision=3
    )
    spread: bpy.props.FloatProperty(
        name="Rip Spread",
        description="Initial V-opening width relative to local edge size before unfolding",
        default=0.15,
        min=0.0,
        max=0.45,
        precision=2
    )
    split_offset: bpy.props.FloatProperty(
        name="Split Island Offset",
        description="Distance to shift newly separated smaller islands away from the cut",
        default=0.02,
        min=0.0,
        max=0.2,
        precision=3
    )
    auto_fix_overlaps: bpy.props.BoolProperty(
        name="Auto-Fix Overlaps",
        description="Automatically detect and resolve flipped or overlapping UVs after unfolding",
        default=True
    )

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        layout.prop(self, "relax_method")
        if self.relax_method == 'MINIMUM_STRETCH':
            layout.prop(self, "relax_iterations")
        layout.prop(self, "relax_radius")
        layout.prop(self, "spread")
        layout.prop(self, "split_offset")
        if self.relax_radius > 0.0:
            layout.prop(self, "auto_fix_overlaps")

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj and obj.type == 'MESH' and obj.mode == 'EDIT'

    def execute(self, context):
        obj = context.active_object
        me = obj.data
        bm = bmesh.from_edit_mesh(me)
        uv_layer = bm.loops.layers.uv.verify()

        # 1. Récupérer les arêtes sélectionnées
        target_edges = set()
        for f in bm.faces:
            if not f.select or f.hide:
                continue
            for loop in f.loops:
                if getattr(loop, "uv_select_edge", False):
                    target_edges.add(loop.edge)

        if not target_edges and context.scene.tool_settings.use_uv_select_sync:
            for e in bm.edges:
                if e.select and not e.hide:
                    target_edges.add(e)

        if not target_edges:
            self.report({'WARNING'}, "Select at least one UV edge to cut.")
            return {'CANCELLED'}

        bm.edges.ensure_lookup_table()
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        cut_edge_indices = {e.index for e in target_edges}
        for e in target_edges:
            e.seam = True

        # 2. Détecter les sommets charnières (extrémités STRICTEMENT intérieures à l'îlot)
        cut_verts = {v for e in target_edges for v in e.verts}
        cut_vert_counts = {}
        for e in target_edges:
            for v in e.verts:
                cut_vert_counts[v] = cut_vert_counts.get(v, 0) + 1

        hinge_verts = set()
        for v, count in cut_vert_counts.items():
            if count == 1:
                # Vérifier que le sommet n'est pas sur un bord d'îlot UV ou de maillage
                is_boundary = any(e.is_boundary or e.seam for e in v.link_edges if e not in target_edges)
                if not is_boundary:
                    uv_coords = [
                        l[uv_layer].uv for l in v.link_loops
                        if l.face.select and not l.face.hide
                    ]
                    if len(uv_coords) > 1 and all((uv - uv_coords[0]).length < 1e-5 for uv in uv_coords[1:]):
                        hinge_verts.add(v)

        # 3. Vérifier d'abord si la coupe détache complètement un sous-îlot
        islands = _get_uv_islands_by_seams(bm)
        face_offsets_map = {}
        is_detached_split = (len(islands) > 1)

        if is_detached_split and self.split_offset > 0.0:
            island_stats = []
            for isl_faces in islands:
                area = sum(_poly_area_2d([l[uv_layer].uv for l in f.loops]) for f in isl_faces)
                push_dir = Vector((0.0, 0.0))
                touches_cut = False
                for f in isl_faces:
                    f_center = sum((l[uv_layer].uv for l in f.loops), Vector((0.0, 0.0))) / len(f.loops)
                    for l in f.loops:
                        if l.edge in target_edges:
                            touches_cut = True
                            uv1 = l[uv_layer].uv
                            uv2 = l.link_loop_next[uv_layer].uv
                            edge_vec = uv2 - uv1
                            if edge_vec.length > 1e-6:
                                perp = Vector((-edge_vec.y, edge_vec.x)).normalized()
                                if perp.dot(f_center - uv1) < 0:
                                    perp = -perp
                                push_dir += perp
                if push_dir.length > 1e-6:
                    push_dir.normalize()
                island_stats.append((isl_faces, area, push_dir, touches_cut))

            main_isl = max(island_stats, key=lambda item: (len(item[0]), item[1]))[0]
            for isl_faces, _, push_dir, touches_cut in island_stats:
                if isl_faces is not main_isl and touches_cut and push_dir.length > 0.0:
                    off = push_dir * self.split_offset
                    for f in isl_faces:
                        face_offsets_map[f.index] = off
                        # Si relax_radius == 0, on applique la translation directement
                        if self.relax_radius <= 0.0:
                            for l in f.loops:
                                l[uv_layer].uv += off

        # 4. Pré-ouverture en V (Rip) uniquement si la coupe ne détache pas complètement l'îlot
        if not is_detached_split and self.spread > 0.0:
            for v in cut_verts:
                if v in hinge_verts:
                    continue
                valid_loops = [l for l in v.link_loops if l.face.select and not l.face.hide]
                if not valid_loops:
                    continue

                visited_loops = set()
                for start_loop in valid_loops:
                    if start_loop in visited_loops:
                        continue
                    group = []
                    stack = [start_loop]
                    visited_loops.add(start_loop)
                    while stack:
                        curr = stack.pop()
                        group.append(curr)
                        for e_inc in (curr.edge, curr.link_loop_prev.edge):
                            if e_inc not in target_edges:
                                for l_adj in e_inc.link_loops:
                                    cand = l_adj if l_adj.vert == v else l_adj.link_loop_next
                                    if cand in valid_loops and cand not in visited_loops:
                                        visited_loops.add(cand)
                                        stack.append(cand)

                    push = Vector((0.0, 0.0))
                    avg_len = 0.0
                    count_len = 0
                    for l in group:
                        f_center = sum((fl[uv_layer].uv for fl in l.face.loops), Vector((0.0, 0.0))) / len(l.face.loops)
                        to_center = f_center - l[uv_layer].uv
                        if to_center.length > 1e-6:
                            push += to_center.normalized()
                            avg_len += to_center.length
                            count_len += 1

                    if push.length > 1e-6 and count_len > 0:
                        local_step = (avg_len / count_len) * self.spread
                        offset = push.normalized() * local_step
                        for l in group:
                            l[uv_layer].uv += offset

        bmesh.update_edit_mesh(me)

        # 5. Unfold local via la fonction commune (avec préservation Procrustes 2D)
        if self.relax_radius > 0.0:
            unfold_around_edges(
                context=context,
                objs_target_edges={obj.name: cut_edge_indices},
                radius=self.relax_radius,
                method=self.relax_method,
                iterations=self.relax_iterations,
                auto_fix_overlaps=self.auto_fix_overlaps,
                hinge_verts_by_obj={obj.name: {v.index for v in hinge_verts}},
                island_offsets_by_obj={obj.name: face_offsets_map},
            )

        self.report({'INFO'}, f"Cut & unfolded {len(target_edges)} edge(s).")
        return {'FINISHED'}