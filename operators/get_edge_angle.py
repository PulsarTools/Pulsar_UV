import math
import bmesh
from bpy.types import Operator


class GetEdgeAngle(Operator):
    bl_idname = "uv.pulsar_get_edge_angle"
    bl_label = "Get Angle"
    bl_description = "Measure the dihedral angle (in degrees) of a single selected edge loop in Edit Mode"
    bl_options = {'REGISTER'}

    @classmethod
    def poll(cls, context):
        if context.mode != 'EDIT_MESH':
            return False
        # Exige que le mode de sélection Edge soit actif (et pas Face)
        sel_mode = context.tool_settings.mesh_select_mode
        return sel_mode[1] and not sel_mode[2]

    def _is_single_edge_loop(self, selected_edges):
        """Autorise une boucle fermée (ex: bord d'un cylindre/N-gon) ou une chaîne continue, mais rejette les virages brusques en L sur un quad."""
        if not selected_edges:
            return False
        if len(selected_edges) == 1:
            return True

        edge_set = set(selected_edges)

        # 1. Vérifier que les arêtes forment une seule chaîne ou boucle connexe sans embranchement
        vert_degree = {}
        for e in edge_set:
            for v in e.verts:
                vert_degree[v] = vert_degree.get(v, 0) + 1
                if vert_degree[v] > 2:
                    return False

        start_edge = next(iter(edge_set))
        visited = {start_edge}
        stack = [start_edge]

        while stack:
            curr = stack.pop()
            for v in curr.verts:
                for linked_e in v.link_edges:
                    if linked_e in edge_set and linked_e not in visited:
                        visited.add(linked_e)
                        stack.append(linked_e)

        if len(visited) != len(edge_set):
            return False

        # 2. Si la chaîne n'est PAS une boucle fermée (il y a des extrémités de degré 1),
        # interdire les virages à angle vif (> 55°) entre deux arêtes consécutives (coin en L)
        is_closed_loop = all(deg == 2 for deg in vert_degree.values())
        if not is_closed_loop:
            for v, deg in vert_degree.items():
                if deg == 2:
                    e1, e2 = [e for e in v.link_edges if e in edge_set]
                    v1 = (e1.other_vert(v).co - v.co).normalized()
                    v2 = (v.co - e2.other_vert(v).co).normalized()
                    if v1.length > 1e-6 and v2.length > 1e-6:
                        turn_angle = math.degrees(v1.angle(v2, 0.0))
                        if turn_angle > 55.0:
                            return False

        return True

    def execute(self, context):
        angles = []
        active_objects_with_sel = []

        for ob in context.objects_in_mode_unique_data:
            if ob.type != 'MESH':
                continue
            bm = bmesh.from_edit_mesh(ob.data)
            sel_edges = [e for e in bm.edges if e.select]
            if sel_edges:
                active_objects_with_sel.append((ob, bm, sel_edges))

        if not active_objects_with_sel:
            self.report({'WARNING'}, "Select at least one edge shared by two faces")
            return {'CANCELLED'}

        # Refuser si plusieurs objets ont des arêtes sélectionnées ou si elles ne sont pas sur la même loop
        if len(active_objects_with_sel) > 1 or not self._is_single_edge_loop(active_objects_with_sel[0][2]):
            self.report({'WARNING'}, "Selected edges must belong to a single continuous edge loop")
            return {'CANCELLED'}

        ob, bm, sel_edges = active_objects_with_sel[0]
        normal_mat = ob.matrix_world.inverted_safe().transposed().to_3x3()

        for e in sel_edges:
            if len(e.link_faces) == 2:
                n1 = (normal_mat @ e.link_faces[0].normal).normalized()
                n2 = (normal_mat @ e.link_faces[1].normal).normalized()
                real_angle_deg = math.degrees(math.pi - n1.angle(n2, 0.0))
                angles.append(real_angle_deg)

        if not angles:
            self.report({'WARNING'}, "Select at least one edge shared by two faces")
            return {'CANCELLED'}

        avg_angle = sum(angles) / len(angles)
        if hasattr(context.scene, "pulsar_uv"):
            context.scene.pulsar_uv.angle_helper_measured_angle = math.radians(round(avg_angle))

        self.report({'INFO'}, f"Measured angle: {round(avg_angle)}°")
        return {'FINISHED'}
