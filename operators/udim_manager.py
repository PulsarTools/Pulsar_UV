import re
import bpy
import bmesh
from bpy_extras.bmesh_utils import bmesh_linked_uv_islands

def count_uv_islands(obj):
    if obj.type != 'MESH' or not obj.data.uv_layers:
        return 0
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    uv_layer = bm.loops.layers.uv.active
    if not uv_layer:
        bm.free()
        return 0
    islands = bmesh_linked_uv_islands(bm, uv_layer)
    count = len(islands)
    bm.free()
    return count

def tile_to_offset(tile_num):
    idx = max(0, tile_num - 1)
    u_offset = idx % 10
    v_offset = idx // 10
    return u_offset, v_offset

def refresh_group_counts(scene):
    for grp in scene.pulsar_udim_groups:
        grp.object_count = 0
        grp.island_count = 0

    group_map = {grp.name: grp for grp in scene.pulsar_udim_groups}
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.pulsar_udim_group in group_map:
            grp = group_map[obj.pulsar_udim_group]
            grp.object_count += 1
            grp.island_count += count_uv_islands(obj)

def format_udim_group_name(raw_prefix):
    """Normalise la casse du nom de groupe (ex: SM_testPRop_asset -> SM_testProp_Asset)."""
    tech_prefixes = {'sm', 'sk', 'bp', 'mi', 'm', 't', 'fx', 'ui'}
    parts = raw_prefix.split('_')
    formatted_parts = []

    for idx, part in enumerate(parts):
        if not part:
            continue
        if idx == 0 and part.lower() in tech_prefixes:
            formatted_parts.append(part.upper())
        else:
            # Force la 1ère lettre en minuscule (ou .capitalize() si tu préfères PascalCase) et nettoie les doubles majuscules
            cleaned = part[0].upper() + part[1:]
            cleaned = re.sub(r'([A-Z])([A-Z]+)', lambda m: m.group(1) + m.group(2).lower(), cleaned)
            # Si le segment n'avait aucune majuscule interne (ex: "asset"), met la 1ère lettre en majuscule
            if cleaned.islower():
                cleaned = cleaned.capitalize()
            formatted_parts.append(cleaned)

    return "_".join(formatted_parts)

def detect_smart_prefixes(obj_names):
    """Détecte automatiquement les préfixes de regroupement pertinents en ignorant la casse."""
    if not obj_names:
        return {}

    cleaned_parts = {}
    for name in obj_names:
        base = re.sub(r'\.\d+$', '', name)
        parts = base.split('_')
        while (len(parts) > 1 and parts[-1].lower() in {'low', 'high', 'lp', 'hp', 'cage', 'geo', 'mesh'}) or (len(parts) > 1 and parts[-1].isdigit()):
            parts.pop()
        cleaned_parts[name] = parts

    # Compte les fréquences en minuscules pour ignorer la casse
    prefix_counts = {}
    for parts in cleaned_parts.values():
        for i in range(1, len(parts) + 1):
            pref_lower = "_".join(parts[:i]).lower()
            prefix_counts[pref_lower] = prefix_counts.get(pref_lower, 0) + 1

    total_objs = len(obj_names)
    canonical_names = {}  # Garde la première casse rencontrée pour un préfixe donné
    result = {}

    for name, parts in cleaned_parts.items():
        if len(parts) == 1:
            chosen = parts[0]
        else:
            chosen = None
            for i in range(len(parts) - 1, 0, -1):
                cand = "_".join(parts[:i])
                count = prefix_counts[cand.lower()]
                if 1 < count < total_objs:
                    chosen = cand
                    break

            if not chosen:
                chosen = "_".join(parts[:-1])

        key_lower = chosen.lower()
        if key_lower not in canonical_names:
            canonical_names[key_lower] = format_udim_group_name(chosen)

        result[name] = canonical_names[key_lower]

    return result
    
def is_highpoly_mesh(name):
    """Retourne True si le nom se termine par _high, _hi, High ou Hi (avec ou sans .001 / _01)."""
    base = re.sub(r'([._]\d+)+$', '', name)
    return bool(re.search(r'(_high|_hi|High|Hi)$', base, flags=re.IGNORECASE))

class PULSAR_OT_AssignToUDIMGroup(bpy.types.Operator):
    bl_idname = "pulsar.assign_to_udim_group"
    bl_label = "Assign Selected Objects"
    bl_description = "Assign selection to UDIM group"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def execute(self, context):
        scene = context.scene
        selected_meshes = [o for o in context.selected_objects if o.type == 'MESH']
        if not selected_meshes:
            self.report({'WARNING'}, "No mesh objects selected.")
            return {'CANCELLED'}

        active_grp = scene.pulsar_udim_groups[scene.pulsar_udim_index]
        for obj in selected_meshes:
            obj.pulsar_udim_group = active_grp.name

        refresh_group_counts(scene)
        return {'FINISHED'}


class PULSAR_OT_RemoveFromUDIMGroup(bpy.types.Operator):
    bl_idname = "pulsar.remove_from_udim_group"
    bl_label = "Remove Selected"
    bl_description = "Remove selected objects from the active UDIM group (or any UDIM group)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        scene = context.scene
        return (
            len(scene.pulsar_udim_groups) > 0
            and any(obj.type == 'MESH' for obj in context.selected_objects)
        )

    def execute(self, context):
        scene = context.scene
        groups = scene.pulsar_udim_groups
        idx = scene.pulsar_udim_index

        if idx < 0 or idx >= len(groups):
            return {'CANCELLED'}

        active_group = groups[idx]
        if active_group.is_locked:
            self.report({'WARNING'}, f"Group '{active_group.name}' is locked.")
            return {'CANCELLED'}

        removed_count = 0
        for obj in context.selected_objects:
            if obj.type == 'MESH' and obj.pulsar_udim_group == active_group.name:
                obj.pulsar_udim_group = ""
                removed_count += 1

        refresh_group_counts(scene)
        self.report({'INFO'}, f"Removed {removed_count} object(s) from '{active_group.name}'.")
        return {'FINISHED'}

    
class PULSAR_OT_SelectUDIMGroupObjects(bpy.types.Operator):
    bl_idname = "pulsar.select_udim_group_objects"
    bl_label = "Select Group Objects"
    bl_description = "Selects objects from selected UDIM group"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def execute(self, context):
        scene = context.scene
        if not scene.pulsar_udim_groups:
            return {'CANCELLED'}

        active_grp = scene.pulsar_udim_groups[scene.pulsar_udim_index]
        # Si on est en Edit Mode, repasse en Object Mode pour changer les objets sélectionnés proprement
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        for o in list(context.selected_objects):
            o.select_set(False)

        found = 0
        for obj in scene.objects:
            if obj.type == 'MESH' and obj.pulsar_udim_group == active_grp.name:
                obj.select_set(True)
                context.view_layer.objects.active = obj
                found += 1

        if found > 0:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')

        self.report({'INFO'}, f"Selected {found} objects in '{active_grp.name}'.")
        return {'FINISHED'}


def apply_uv_offset_to_object(obj, target_u, target_v):
    """Ramène les UVs en [0..1] puis applique le décalage (target_u, target_v), en Edit ou Object Mode."""
    if obj.mode == 'EDIT':
        bm = bmesh.from_edit_mesh(obj.data)
        uv_layer = bm.loops.layers.uv.active
        if not uv_layer:
            return False
        for face in bm.faces:
            for loop in face.loops:
                uv = loop[uv_layer].uv
                local_u = uv.x % 1.0 if uv.x != 1.0 else 1.0
                local_v = uv.y % 1.0 if uv.y != 1.0 else 1.0
                loop[uv_layer].uv = (local_u + target_u, local_v + target_v)
        bmesh.update_edit_mesh(obj.data)
        return True
    else:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        uv_layer = bm.loops.layers.uv.active
        if not uv_layer:
            bm.free()
            return False
        for face in bm.faces:
            for loop in face.loops:
                uv = loop[uv_layer].uv
                local_u = uv.x % 1.0 if uv.x != 1.0 else 1.0
                local_v = uv.y % 1.0 if uv.y != 1.0 else 1.0
                loop[uv_layer].uv = (local_u + target_u, local_v + target_v)
        bm.to_mesh(obj.data)
        obj.data.update()
        bm.free()
        return True


class PULSAR_OT_UDIMAllocate(bpy.types.Operator):
    bl_idname = "pulsar.udim_allocate"
    bl_label = "UDIM Allocate"
    bl_description = "Distributes UDIM groups on their corresponding UDIM tile"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def execute(self, context):
        scene = context.scene
        groups = list(scene.pulsar_udim_groups)

        refresh_group_counts(scene)

        locked_tiles = {g.target_tile for g in groups if g.is_locked}
        unlocked = [g for g in groups if not g.is_locked]

        current_tile = 1
        for grp in unlocked:
            while current_tile in locked_tiles:
                current_tile += 1
            grp.target_tile = current_tile
            current_tile += 1

        group_tile_map = {g.name: g.target_tile for g in groups}
        moved_objects = 0

        for obj in scene.objects:
            if obj.type != 'MESH' or obj.pulsar_udim_group not in group_tile_map:
                continue
            if not obj.data.uv_layers:
                continue

            target_u, target_v = tile_to_offset(group_tile_map[obj.pulsar_udim_group])
            if apply_uv_offset_to_object(obj, target_u, target_v):
                moved_objects += 1

        # Sélectionne tous les objets de tous les groupes et passe en Edit Mode pour visualiser le résultat
        allocated_objs = [
            obj for obj in scene.objects
            if obj.type == 'MESH' and obj.pulsar_udim_group in group_tile_map
        ]
        if allocated_objs:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for o in list(context.selected_objects):
                o.select_set(False)
            for obj in allocated_objs:
                obj.select_set(True)
            context.view_layer.objects.active = allocated_objs[0]
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')

        max_tile = max((g.target_tile for g in groups), default=1)
        update_uv_editor_grid_tiles(context, max_tile)
        self.report({'INFO'}, f"Allocated {len(groups)} UDIM groups across {moved_objects} objects.")
        return {'FINISHED'}


class PULSAR_OT_AddUDIMGroup(bpy.types.Operator):
    bl_idname = "pulsar.add_udim_group"
    bl_label = "Add UDIM Group"
    bl_description = "Create a new empty UDIM group"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        settings = scene.pulsar_udim_settings

        existing_names = {g.name for g in scene.pulsar_udim_groups}
        idx = 1
        while f"UDIM_Group_{idx:02d}" in existing_names:
            idx += 1

        grp = scene.pulsar_udim_groups.add()
        grp.name = f"UDIM_Group_{idx:02d}"
        grp.prev_name = grp.name

        used_tiles = {g.target_tile for g in scene.pulsar_udim_groups}
        tile = 1
        while tile in used_tiles:
            tile += 1
        grp.target_tile = tile

        scene.pulsar_udim_index = len(scene.pulsar_udim_groups) - 1
        return {'FINISHED'}


class PULSAR_OT_RemoveUDIMGroup(bpy.types.Operator):
    bl_idname = "pulsar.remove_udim_group"
    bl_label = "Remove UDIM Group"
    bl_description = "Remove the active UDIM group and unassign its objects"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def execute(self, context):
        scene = context.scene
        if not scene.pulsar_udim_groups:
            return {'CANCELLED'}

        idx = scene.pulsar_udim_index
        grp_name = scene.pulsar_udim_groups[idx].name

        for obj in scene.objects:
            if obj.type == 'MESH' and obj.pulsar_udim_group == grp_name:
                obj.pulsar_udim_group = ""

        scene.pulsar_udim_groups.remove(idx)
        scene.pulsar_udim_index = max(0, min(idx, len(scene.pulsar_udim_groups) - 1))
        return {'FINISHED'}


class PULSAR_OT_ClearAllUDIMGroups(bpy.types.Operator):
    bl_idname = "pulsar.clear_all_udim_groups"
    bl_label = "Clear All Groups"
    bl_description = "Delete all UDIM groups and unassign all objects"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        scene = context.scene
        for obj in scene.objects:
            if obj.type == 'MESH' and obj.pulsar_udim_group:
                obj.pulsar_udim_group = ""

        scene.pulsar_udim_groups.clear()
        scene.pulsar_udim_index = 0
        self.report({'INFO'}, "All UDIM groups cleared.")
        return {'FINISHED'}


class PULSAR_OT_ResetUDIMs(bpy.types.Operator):
    bl_idname = "pulsar.reset_udims"
    bl_label = "Reset UDIMs"
    bl_description = "Move all UV islands of grouped objects back into the 0-1 space (Tile 1001)"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return len(context.scene.pulsar_udim_groups) > 0

    def execute(self, context):
        scene = context.scene
        group_names = {g.name for g in scene.pulsar_udim_groups}

        if not group_names:
            self.report({'WARNING'}, "No UDIM groups found.")
            return {'CANCELLED'}

        reset_count = 0
        for obj in scene.objects:
            if obj.type != 'MESH' or obj.pulsar_udim_group not in group_names:
                continue
            if not obj.data.uv_layers:
                continue

            if apply_uv_offset_to_object(obj, 0, 0):
                reset_count += 1

        # Sélectionne tous les objets de tous les groupes et passe en Edit Mode pour visualiser le résultat
        reset_objs = [
            obj for obj in scene.objects
            if obj.type == 'MESH' and obj.pulsar_udim_group in group_names
        ]
        if reset_objs:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            for o in list(context.selected_objects):
                o.select_set(False)
            for obj in reset_objs:
                obj.select_set(True)
            context.view_layer.objects.active = reset_objs[0]
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.uv.select_all(action='SELECT')

        update_uv_editor_grid_tiles(context, 1)
        self.report({'INFO'}, f"Reset UVs to 0-1 space for {reset_count} objects.")
        return {'FINISHED'}


class PULSAR_OT_RemoveObjectFromUDIMGroup(bpy.types.Operator):
    bl_idname = "pulsar.remove_object_from_udim_group"
    bl_label = "Remove Object from Group"
    bl_description = "Remove this object from the active UDIM group"
    bl_options = {'REGISTER', 'UNDO'}

    object_name: bpy.props.StringProperty()

    def execute(self, context):
        scene = context.scene
        obj = scene.objects.get(self.object_name)
        if obj and obj.type == 'MESH':
            obj.pulsar_udim_group = ""
            refresh_group_counts(scene)
        return {'FINISHED'}


class PULSAR_OT_SelectUDIMSubObject(bpy.types.Operator):
    bl_idname = "pulsar.select_udim_sub_object"
    bl_label = "Select Object"
    bl_description = "Select this object in the viewport (Shift+Click to extend selection)"
    bl_options = {'REGISTER', 'UNDO'}

    object_name: bpy.props.StringProperty()
    extend: bpy.props.BoolProperty(default=False)

    def invoke(self, context, event):
        self.extend = event.shift
        return self.execute(context)

    def execute(self, context):
        scene = context.scene
        obj = scene.objects.get(self.object_name)
        if not obj:
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        if not self.extend:
            for o in list(context.selected_objects):
                o.select_set(False)

        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class PULSAR_OT_AutoDetectUDIM(bpy.types.Operator):
    bl_idname = "pulsar.auto_detect_udim"
    bl_label = "Auto Detect UDIM Groups"
    bl_description = " "
    bl_options = {'REGISTER', 'UNDO'}

    use_filter: bpy.props.BoolProperty(default=False)

    @classmethod
    def description(cls, context, properties):
        if properties.use_filter:
            return "Search scene for meshes matching the entered prefix"
        col_name = context.collection.name if context.collection else "active collection"
        return f"Auto-search UDIM groups from meshes in '{col_name}'"

    def execute(self, context):
        scene = context.scene
        settings = scene.pulsar_udim_settings
        filter_str = settings.filter_text.strip().lower() if self.use_filter else ""

        if self.use_filter and not filter_str:
            self.report({'WARNING'}, "Enter a prefix to search.")
            return {'CANCELLED'}

        # 1. Source : toute la scène pour Search, sinon uniquement la collection active
        if self.use_filter:
            source_objs = list(scene.objects)
        else:
            if not context.collection:
                self.report({'WARNING'}, "No active collection.")
                return {'CANCELLED'}
            source_objs = list(context.collection.objects)

        is_replace = (settings.udim_detect_mode == 'REPLACE')

        # 2. Sauvegarde des groupes à conserver
        if is_replace:
            # En mode REPLACE, on ne garde que les groupes verrouillés
            preserved_groups = {g.name: (g.target_tile, g.is_locked) for g in scene.pulsar_udim_groups if g.is_locked}
            
            # Efface les anciens tags sur TOUTE la scène (sauf groupes verrouillés)
            for obj in scene.objects:
                if obj.type == 'MESH' and obj.pulsar_udim_group not in preserved_groups:
                    obj.pulsar_udim_group = ""
        else:
            # En mode ADD, on garde TOUS les groupes déjà dans la liste
            preserved_groups = {g.name: (g.target_tile, g.is_locked) for g in scene.pulsar_udim_groups}

        scene.pulsar_udim_groups.clear()

        # 3. Filtre uniquement les objets de source_objs
        matching_objs = []
        for obj in source_objs:
            if obj.type != 'MESH':
                continue
            if settings.udim_detect_ignore_hidden and not obj.visible_get():
                continue
            if is_highpoly_mesh(obj.name):
                continue
            if filter_str and not obj.name.lower().startswith(filter_str):
                continue
            matching_objs.append(obj)

        prefix_map = detect_smart_prefixes([o.name for o in matching_objs])

        # 4. Attribution des groupes
        detected = {}
        new_groups_count = 0

        for obj in matching_objs:
            prefix = prefix_map.get(obj.name, obj.name)
            
            if is_replace:
                if obj.pulsar_udim_group not in preserved_groups:
                    obj.pulsar_udim_group = prefix
                detected.setdefault(obj.pulsar_udim_group, []).append(obj)
            else:
                # En mode ADD : on ne touche pas à l'objet s'il appartient déjà à un groupe existant
                if obj.pulsar_udim_group in preserved_groups:
                    continue
                
                # On assigne le groupe détecté (qu'il soit nouveau ou déjà dans la liste)
                obj.pulsar_udim_group = prefix
                if prefix not in preserved_groups and prefix not in detected:
                    new_groups_count += 1
                detected.setdefault(prefix, []).append(obj)

        # Réintégration des groupes conservés (verrouillés en REPLACE, ou tous les existants en ADD)
        for grp_name in preserved_groups:
            if grp_name not in detected:
                detected[grp_name] = []

        # 5. Reconstruction de la liste UI et assignation des tiles libres
        used_tiles = {tile for tile, _ in preserved_groups.values()}
        next_tile = 1

        for grp_name in sorted(detected.keys()):
            grp = scene.pulsar_udim_groups.add()
            grp.name = grp_name
            grp.prev_name = grp.name
            if grp_name in preserved_groups:
                grp.target_tile, grp.is_locked = preserved_groups[grp_name]
            else:
                while next_tile in used_tiles:
                    next_tile += 1
                grp.target_tile = next_tile
                used_tiles.add(next_tile)

        refresh_group_counts(scene)
        scene.pulsar_udim_index = 0
        source_label = "Scene" if self.use_filter else f"'{context.collection.name}'"
        
        if is_replace:
            self.report({'INFO'}, f"{len(detected)} UDIM groups detected in {source_label} ({len(matching_objs)} meshes).")
        else:
            self.report({'INFO'}, f"{new_groups_count} new UDIM groups added from {source_label}.")
            
        return {'FINISHED'}
    
def update_uv_editor_grid_tiles(context, max_tile=1):
    """Ajuste automatiquement Tiles X et Tiles Y dans l'UV Editor selon le numéro de tile max."""
    max_tile = max(1, int(max_tile))
    tiles_x = min(10, max_tile)
    tiles_y = ((max_tile - 1) // 10) + 1

    # Si l'opérateur est lancé depuis l'UV Editor
    if context.space_data and context.space_data.type == 'IMAGE_EDITOR':
        context.space_data.uv_editor.tile_grid_shape = (tiles_x, tiles_y)
        return

    # Sinon, cherche l'UV Editor ouvert dans l'écran actif
    if context.screen:
        for area in context.screen.areas:
            if area.type == 'IMAGE_EDITOR':
                for space in area.spaces:
                    if space.type == 'IMAGE_EDITOR':
                        space.uv_editor.tile_grid_shape = (tiles_x, tiles_y)

