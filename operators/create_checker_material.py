import os
from collections import defaultdict

import bpy
import bmesh
from bpy.props import IntProperty, StringProperty
from ..functions import get_addon_preferences
from ..properties import apply_checker_tiling



class CheckerMaterial(bpy.types.Operator):
    bl_idname = "uv.pulsar_create_checker_material"
    bl_label = "Create Checker Material"
    bl_description = "Create and assign checker material for the selected objects"
    bl_options = {'REGISTER', 'INTERNAL', 'UNDO'}

    width: IntProperty(options={'HIDDEN'})
    height: IntProperty(options={'HIDDEN'})
    checker_image_path: StringProperty(options={'HIDDEN'})
    checker_style: StringProperty(default="A", options={'HIDDEN'})
    checker_resolution: StringProperty(default="2K", options={'HIDDEN'})

    def _find_checker_image(self):
        # Dossier checker_maps embarqué dans l'extension
        addon_root = os.path.dirname(os.path.dirname(__file__))
        folder = os.path.join(addon_root, "checker_maps")
        if not os.path.isdir(folder):
            return None

        valid_exts = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".bmp")
        files = sorted(f for f in os.listdir(folder) if f.lower().endswith(valid_exts))
        if not files:
            return None

        res_tokens = {
            "1K": ("1k", "1024"),
            "2K": ("2k", "2048"),
            "4K": ("4k", "4096"),
        }.get(self.checker_resolution.upper(), ("2k", "2048"))

        style_tag = self.checker_style.lower()

        # 1. Chercher une correspondance exacte Style (A/B) + Résolution (1k/2k/4k)
        for fname in files:
            low = fname.lower()
            has_res = any(tok in low for tok in res_tokens)
            has_style = (
                f"style_{style_tag}" in low
                or f"style{style_tag}" in low
                or f"_{style_tag}_" in low
                or f"_{style_tag}." in low
                or low.startswith(f"{style_tag}_")
            )
            if has_res and has_style:
                return os.path.join(folder, fname)

        # 2. Repli : filtrer par résolution et prendre la 1re image pour Style A, la 2e pour Style B
        res_matches = [f for f in files if any(tok in f.lower() for tok in res_tokens)]
        if res_matches:
            idx = 0 if self.checker_style.upper() == "A" else min(1, len(res_matches) - 1)
            return os.path.join(folder, res_matches[idx])

        # 3. Dernier repli : 1re image pour Style A, 2e pour Style B
        idx = 0 if self.checker_style.upper() == "A" else min(1, len(files) - 1)
        return os.path.join(folder, files[idx])

    def get_uv_checker_map(self, context):
        if self.checker_style.upper() == "CUSTOM":
            custom_img = context.scene.pulsar_uv.checker_custom_image
            if custom_img is None:
                self.report({'WARNING'}, "Select or open a custom checker image first.")
                return None
            return custom_img

        img_path = self._find_checker_image()
        if not img_path or not os.path.isfile(img_path):
            self.report({'WARNING'}, f"Checker image not found for Style {self.checker_style} ({self.checker_resolution})")
            return None

        img_name = os.path.basename(img_path)
        checker_name = f"uv_checker_map_{img_name}"
        if len(checker_name) > 63:
            checker_name = checker_name[0:63]

        if bpy.data.images.get(checker_name) is None:
            img = bpy.data.images.load(img_path)
            img.name = checker_name
        return bpy.data.images[checker_name]
    
    def get_uv_checker_material(self, _context, uv_checker_map):
        checker_name = uv_checker_map.name
        if checker_name.startswith("uv_checker_map"):
            material_name = checker_name.replace("uv_checker_map", "uv_checker_material", 1)
        else:
            material_name = f"uv_checker_material_{checker_name}"

        if len(material_name) > 63:
            material_name = material_name[0:63]

        mat = bpy.data.materials.get(material_name)
        if mat is None:
            mat = bpy.data.materials.new(material_name)
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            nodes.remove(nodes["Principled BSDF"])
            node_texture = nodes.new(type="ShaderNodeTexImage")
            node_texture.image = uv_checker_map
            node_texture.location = -20, 300
            links = mat.node_tree.links
            links.new(node_texture.outputs[0],
                      nodes.get("Material Output").inputs[0])

        mat["_pulsar_src_image_name"] = uv_checker_map.name
        return mat

    def backup_active_material(self, context, ob, bm, multiple_materials):
        if multiple_materials:
            materials_faces = defaultdict(list)
            material_idx_layer = bm.faces.layers.int.get("material_idx_layer")
            if not material_idx_layer:
                material_idx_layer = bm.faces.layers.int.new("material_idx_layer")

            for f in bm.faces:
                materials_faces[f.material_index].append(f)

            for material_index in materials_faces:
                for f in materials_faces[material_index]:
                    f[material_idx_layer] = material_index
        else:
            if ob.material_slots:
                if ob.data.polygons:
                    material_index = ob.data.polygons[0].material_index
                    ob.active_material_index = material_index
                    material = ob.active_material
                    if material and not material.name.startswith("uv_checker_material"):
                        context.object.active_material.use_fake_user = True
                        ob["uv_toolkit_init_material"] = material.name


    def assign_image_in_uv_editor(self, context, uv_checker_map, addon_prefs):
        screen = context.screen
        for area in screen.areas:
            if area.type == 'IMAGE_EDITOR':
                area.spaces.active.image = uv_checker_map
                if addon_prefs.assign_image_in_uv_editor == 'DISABLE':
                    area.spaces.active.image = None

    def get_multiple_materials(self, _context, bm):
        if bm.faces:
            current_material_index = bm.faces[0].material_index
            for f in bm.faces:
                if f.material_index != current_material_index:
                    return True

    def assign_checker_material(self, context, ob, bm, uv_checker_map, multiple_materials):
        material = self.get_uv_checker_material(context, uv_checker_map)
        if "uv_toolkit_multiple_materials" in ob:
            for index, slot in enumerate(ob.material_slots):
                if slot.material:
                    if slot.material.name.startswith("uv_checker_material"):
                        break
            ob.active_material_index = index
            for f in bm.faces:
                f.material_index = index
            ob.active_material = material
            context.object.active_material.use_fake_user = True
            ob["uv_toolkit_multiple_materials"] = 1
            return

        if multiple_materials:
            # print("Multiple mats")
            bpy.ops.object.material_slot_add()
            index = ob.active_material_index
            for f in bm.faces:
                f.material_index = index
            ob["uv_toolkit_multiple_materials"] = 1
        else:
            # print("Single mat")
            if bm.faces:
                material_index = bm.faces[0].material_index
                ob.active_material_index = material_index
                ob["uv_toolkit_checker_material"] = material.name
        ob.active_material = material
        context.object.active_material.use_fake_user = True

    def execute(self, context):
        selected_meshes = [ob for ob in context.selected_objects if ob.type == 'MESH']
        # Si aucun objet mesh n'est sélectionné, cibler tous les objets mesh visibles dans le viewport
        if not selected_meshes:
            selected_meshes = [ob for ob in context.visible_objects if ob.type == 'MESH']

        if not selected_meshes:
            self.report({'WARNING'}, 'No visible mesh objects in viewport')
            return {'CANCELLED'}

        addon_prefs = get_addon_preferences()
        uv_checker_map = self.get_uv_checker_map(context)
        if uv_checker_map is None:
            return {'CANCELLED'}

        view_layer = context.view_layer
        act_ob = view_layer.objects.active
        selected_objects = selected_meshes

        if selected_objects:
            initial_selected = list(context.selected_objects)
            initial_mode = act_ob.mode if act_ob else 'OBJECT'

            # Sélectionner temporairement tous les objets cibles pour que mode_set(mode='EDIT') les ouvre tous
            if initial_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in bpy.data.objects:
                ob.select_set(ob in selected_objects)

            view_layer.objects.active = selected_objects[0]
            bpy.ops.object.mode_set(mode='EDIT')

            for ob in selected_objects:
                view_layer.objects.active = ob
                me = ob.data
                bm = bmesh.from_edit_mesh(me)
                bm.faces.ensure_lookup_table()
                multiple_materials = self.get_multiple_materials(context, bm)

                self.backup_active_material(context, ob, bm, multiple_materials)
                self.assign_checker_material(context, ob, bm, uv_checker_map, multiple_materials)

            bpy.ops.object.mode_set(mode='OBJECT')
            for ob in bpy.data.objects:
                ob.select_set(ob in initial_selected)
            view_layer.objects.active = act_ob
            if act_ob and initial_mode != 'OBJECT':
                bpy.ops.object.mode_set(mode=initial_mode)
            
        space = context.space_data
        region = next((r for r in context.area.regions if r.type == 'WINDOW'), None) if context.area else None
        if space and space.type == 'IMAGE_EDITOR' and region and bpy.ops.image.view_zoom_border.poll():
            v2d = region.view2d
            x1, y1 = v2d.region_to_view(0, 0)
            x2, y2 = v2d.region_to_view(region.width, region.height)
            self.assign_image_in_uv_editor(context, uv_checker_map, addon_prefs)
            bpy.ops.image.view_zoom_border(
                xmin=0,
                xmax=region.width,
                ymin=0,
                ymax=region.height,
                wait_for_input=False,
                zoom_out=False,
            )
            cur_x1, cur_y1 = v2d.region_to_view(0, 0)
            cur_x2, cur_y2 = v2d.region_to_view(region.width, region.height)
            if (cur_x2 - cur_x1) > 1e-6 and (cur_y2 - cur_y1) > 1e-6:
                dx = ((x1 + x2) * 0.5) - ((cur_x1 + cur_x2) * 0.5)
                dy = ((y1 + y2) * 0.5) - ((cur_y1 + cur_y2) * 0.5)
                bpy.ops.image.view_pan(offset=(
                    int(-dx * region.width / (cur_x2 - cur_x1)),
                    int(-dy * region.height / (cur_y2 - cur_y1)),
                ))
        else:
            self.assign_image_in_uv_editor(context, uv_checker_map, addon_prefs)
        
        # Activer l'affichage Texture en mode Solid (sans basculer en Material Preview)
        for area in context.screen.areas:
            if area.type == 'VIEW_3D':
                for space in area.spaces:
                    if space.type == 'VIEW_3D':
                        if "_pulsar_prev_shading_type" not in context.scene:
                            context.scene["_pulsar_prev_shading_type"] = space.shading.type
                            context.scene["_pulsar_prev_color_type"] = space.shading.color_type
                        if space.shading.type != 'SOLID':
                            space.shading.type = 'SOLID'
                        space.shading.color_type = 'TEXTURE'

        return {'FINISHED'}