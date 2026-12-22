import bpy
import bmesh
from mathutils import Vector, Matrix
from bpy.types import Operator
from bpy.props import EnumProperty, BoolProperty, IntProperty, FloatProperty


def _poly_area_2d(pts):
    n = len(pts)
    if n < 3:
        return 0.0
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i].x * pts[j].y - pts[j].x * pts[i].y
    return abs(area) * 0.5


def _get_uv_islands_connected(bm, uv_layer):
    """Regroupe les faces visibles/sélectionnées en îlots UV connectés."""
    candidate_faces = {f for f in bm.faces if f.select and not f.hide}
    visited = set()
    islands = []

    # Map (vert.index, rounded_uv) -> set of faces
    uv_vert_to_faces = {}
    for f in candidate_faces:
        for l in f.loops:
            uv = l[uv_layer].uv
            key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
            uv_vert_to_faces.setdefault(key, set()).add(f)

    for f in candidate_faces:
        if f in visited:
            continue
        island = []
        stack = [f]
        visited.add(f)
        while stack:
            curr = stack.pop()
            island.append(curr)
            for l in curr.loops:
                uv = l[uv_layer].uv
                key = (l.vert.index, round(uv.x, 5), round(uv.y, 5))
                for linked_face in uv_vert_to_faces.get(key, ()):
                    if linked_face not in visited:
                        visited.add(linked_face)
                        stack.append(linked_face)
        islands.append(island)
    return islands


class PULSARUV_OT_UvUnfold(Operator):
    bl_idname = "uv.pulsar_unfold"
    bl_label = "Unfold"
    bl_description = "Unfolds UV elements without moving, rotating, or rescaling islands"
    bl_options = {'REGISTER', 'UNDO'}

    method: EnumProperty(
        name="Method",
        description="Unwrapping method",
        items=[
            ("ANGLE_BASED", "Angle Based", ""),
            ("CONFORMAL", "Conformal", ""),
            ("MINIMUM_STRETCH", "Minimum Stretch", ""),
        ],
        default="ANGLE_BASED",
    )
    fill_holes: BoolProperty(
        name="Fill Holes",
        description="Virtually fill holes in mesh before unwrapping, to better avoid overlaps and preserve symmetry",
        default=True,
    )
    iterations: IntProperty(
        name="Iterations",
        description="Number of iterations when using Minimum Stretch",
        default=10,
        min=1,
        max=1000,
    )
    no_flip: BoolProperty(
        name="No Flip",
        description="Prevent faces from flipping during Minimum Stretch",
        default=False,
    )
    use_weights: BoolProperty(
        name="Importance Weights",
        description="Use vertex group weights to control influence",
        default=False,
    )
    weight_group: bpy.props.StringProperty(
        name="Weight Group",
        description="Vertex group name for importance weights",
        default="uv_importance",
    )
    weight_factor: FloatProperty(
        name="Weight Factor",
        description="Influence factor for importance weights",
        default=1.0,
        min=0.0,
        max=1.0,
    )
    correct_aspect: BoolProperty(
        name="Correct Aspect",
        description="Map UVs taking image aspect ratio into account",
        default=True,
    )
    use_subsurf_data: BoolProperty(
        name="Use Subdivision Surface",
        description="Map UVs taking vertex position after Subdivision Surface modifier into account",
        default=False,
    )
    preserve_transform: BoolProperty(
        name="Preserve Island Transform",
        description="Keep each unwrapped island at its original position, rotation, and scale",
        default=True,
    )

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False

        layout.prop(self, "method")

        if self.method == "MINIMUM_STRETCH":
            layout.prop(self, "iterations")
            layout.prop(self, "no_flip")
            layout.prop(self, "use_weights")
            if self.use_weights:
                layout.prop(self, "weight_group")
                layout.prop(self, "weight_factor")
        else:
            layout.prop(self, "fill_holes")

        layout.prop(self, "use_subsurf_data")
        layout.prop(self, "preserve_transform")
        layout.prop(self, "correct_aspect")

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_MESH'

    def execute(self, context):
        use_sync = context.scene.tool_settings.use_uv_select_sync
        objs = [ob for ob in context.objects_in_mode_unique_data if ob.type == 'MESH']

        if not objs:
            return {'CANCELLED'}

        saved_state = {}
        has_any_selection = False

        for ob in objs:
            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            bm.edges.ensure_lookup_table()
            bm.faces.ensure_lookup_table()

            uv_layer = bm.loops.layers.uv.verify()
            pin_layer = (
                bm.loops.layers.bool.get("pin_uv")
                or bm.loops.layers.bool.get(".uv_pin")
                or bm.loops.layers.bool.new("pin_uv")
            )
            first_face = next(iter(bm.faces), None)
            has_loop_uv_pin = hasattr(first_face.loops[0][uv_layer], "pin_uv") if first_face and first_face.loops else False

            initial_seams = {e.index for e in bm.edges if e.seam}
            initial_pins = set()
            initial_sel_verts = set()
            initial_sel_edges = set()
            initial_sel_faces = {f.index for f in bm.faces if f.select}

            selected_3d_verts = set()

            if use_sync:
                for f in bm.faces:
                    if f.select and not f.hide:
                        has_any_selection = True
                        for v in f.verts:
                            selected_3d_verts.add(v.index)
            else:
                for f in bm.faces:
                    if not f.select or f.hide:
                        continue
                    for l_idx, l in enumerate(f.loops):
                        key = (f.index, l_idx)
                        is_v_sel = getattr(l, "uv_select_vert", False)
                        is_e_sel = getattr(l, "uv_select_edge", False)
                        if is_v_sel:
                            initial_sel_verts.add(key)
                            selected_3d_verts.add(l.vert.index)
                            has_any_selection = True
                        if is_e_sel:
                            initial_sel_edges.add(key)
                            selected_3d_verts.add(l.vert.index)
                            selected_3d_verts.add(l.link_loop_next.vert.index)
                            has_any_selection = True

            # 1. Enregistrer les statistiques (aire, centroïde, vecteur moyen d'orientation) de chaque îlot AVANT unwrap
            islands = _get_uv_islands_connected(bm, uv_layer)
            island_transforms = []
            for isl_faces in islands:
                total_area = 0.0
                weighted_center = Vector((0.0, 0.0))
                # Sauvegarde toutes les positions d'origine des boucles pour alignement optimal (Procrustes 2D)
                orig_loops = []
                has_selected = False

                for f in isl_faces:
                    pts = [l[uv_layer].uv.copy() for l in f.loops]
                    a = _poly_area_2d(pts)
                    c = sum(pts, Vector((0.0, 0.0))) / len(pts)
                    total_area += a
                    weighted_center += c * a
                    for l_idx, l in enumerate(f.loops):
                        if l.vert.index in selected_3d_verts:
                            has_selected = True
                        orig_loops.append((f.index, l_idx, l[uv_layer].uv.copy()))

                if has_selected and total_area > 1e-12:
                    island_transforms.append({
                        "face_indices": [f.index for f in isl_faces],
                        "area": total_area,
                        "centroid": weighted_center / total_area,
                        "orig_loops": orig_loops,
                    })

            # 2. Sauvegarde des pins et épinglage de tout ce qui n'est pas sélectionné
            for f in bm.faces:
                for l_idx, l in enumerate(f.loops):
                    key = (f.index, l_idx)
                    is_pinned = l[uv_layer].pin_uv if has_loop_uv_pin else l[pin_layer]
                    if is_pinned:
                        initial_pins.add(key)

                    should_pin = (l.vert.index not in selected_3d_verts)
                    if has_loop_uv_pin:
                        l[uv_layer].pin_uv = should_pin
                    else:
                        l[pin_layer] = should_pin

                    if not use_sync and f.select and not f.hide:
                        if hasattr(l, "uv_select_vert"):
                            l.uv_select_vert = True
                        if hasattr(l, "uv_select_edge"):
                            l.uv_select_edge = True

            saved_state[ob.name] = {
                "seams": initial_seams,
                "pins": initial_pins,
                "sel_verts": initial_sel_verts,
                "sel_edges": initial_sel_edges,
                "sel_faces": initial_sel_faces,
                "has_loop_uv_pin": has_loop_uv_pin,
                "island_transforms": island_transforms,
            }
            bmesh.update_edit_mesh(me)

        if not has_any_selection:
            self.report({'WARNING'}, "No UVs or faces selected to unwrap.")
            return {'CANCELLED'}

        bpy.ops.uv.seams_from_islands(mark_seams=True)

        # Appel unwrap avec margin=0 pour ne pas décaler les îlots
        options = {
            "method": self.method,
            "correct_aspect": self.correct_aspect,
            "use_subsurf_data": self.use_subsurf_data,
            "margin_method": 'FRACTION',
            "margin": 0.0,
        }
        if self.method == "MINIMUM_STRETCH":
            options["iterations"] = self.iterations
            options["no_flip"] = self.no_flip
            options["use_weights"] = self.use_weights
            if self.use_weights:
                options["weight_group"] = self.weight_group
                options["weight_factor"] = self.weight_factor
        else:
            options["fill_holes"] = self.fill_holes

        bpy.ops.uv.unwrap(**options)

        # 3. Recalage exact (position + échelle + rotation par moindres carrés / Procrustes 2D) et restauration
        for ob in objs:
            state = saved_state.get(ob.name)
            if not state:
                continue

            me = ob.data
            bm = bmesh.from_edit_mesh(me)
            bm.edges.ensure_lookup_table()
            bm.faces.ensure_lookup_table()

            uv_layer = bm.loops.layers.uv.verify()
            pin_layer = bm.loops.layers.bool.get("pin_uv") or bm.loops.layers.bool.get(".uv_pin")
            has_loop_uv_pin = state["has_loop_uv_pin"]

            if self.preserve_transform:
                import math
                for tr in state["island_transforms"]:
                    isl_faces = [bm.faces[idx] for idx in tr["face_indices"]]
                    new_area = 0.0
                    new_weighted_center = Vector((0.0, 0.0))
                    for f in isl_faces:
                        pts = [l[uv_layer].uv.copy() for l in f.loops]
                        a = _poly_area_2d(pts)
                        c = sum(pts, Vector((0.0, 0.0))) / len(pts)
                        new_area += a
                        new_weighted_center += c * a

                    if new_area > 1e-12:
                        new_centroid = new_weighted_center / new_area
                        orig_centroid = tr["centroid"]
                        scale_factor = (tr["area"] / new_area) ** 0.5

                        # Calcul de l'angle optimal entre l'ancien et le nouvel îlot (alignement Procrustes 2D)
                        num = 0.0
                        den = 0.0
                        for f_idx, l_idx, orig_uv in tr["orig_loops"]:
                            curr_uv = bm.faces[f_idx].loops[l_idx][uv_layer].uv
                            p = curr_uv - new_centroid
                            q = orig_uv - orig_centroid
                            num += p.x * q.y - p.y * q.x
                            den += p.x * q.x + p.y * q.y

                        angle = math.atan2(num, den) if (abs(num) > 1e-12 or abs(den) > 1e-12) else 0.0
                        rot_mat = Matrix.Rotation(angle, 2)

                        for f in isl_faces:
                            for l in f.loops:
                                rel = l[uv_layer].uv - new_centroid
                                l[uv_layer].uv = orig_centroid + (rot_mat @ rel) * scale_factor

            for e in bm.edges:
                e.seam = (e.index in state["seams"])

            for f in bm.faces:
                if use_sync:
                    f.select = (f.index in state["sel_faces"])
                for l_idx, l in enumerate(f.loops):
                    key = (f.index, l_idx)
                    restore_pin = (key in state["pins"])
                    if has_loop_uv_pin:
                        l[uv_layer].pin_uv = restore_pin
                    elif pin_layer:
                        l[pin_layer] = restore_pin

                    if not use_sync:
                        if hasattr(l, "uv_select_vert"):
                            l.uv_select_vert = (key in state["sel_verts"])
                        if hasattr(l, "uv_select_edge"):
                            l.uv_select_edge = (key in state["sel_edges"])

            bmesh.update_edit_mesh(me)

        return {'FINISHED'}
