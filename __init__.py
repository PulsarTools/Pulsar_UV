# Copyright (C) 2026 Antoine Morin-Prévost - Based on UV Toolkit by Alex Belyakov.

import bpy
from bpy.app.handlers import persistent
from .properties import ensure_td_groups_loaded

@persistent
def _on_load_init_td_groups(dummy):
    scene = getattr(bpy.context, "scene", None)
    props = getattr(scene, "pulsar_uv", None)
    if props:
        ensure_td_groups_loaded(props)

def _deferred_init_td_groups():
    _on_load_init_td_groups(None)
    return None

from .operators.align_uv import AlignUv
from .operators.get_edge_angle import GetEdgeAngle
from .operators.clear_all_seams import ClearAllSeams
from .operators.create_checker_material import CheckerMaterial
from .operators.create_new_uv_layer import CreateNewUvLayer
from .operators.delete_uv_layer import DeleteUvLayer
from .operators.distribute import Distribute
#from .operators.execute_custom_op import ExecuteCustomOp
from .operators.export_setting import ExportSettings
from .operators.import_settings import ImportSettings
from .operators.find_udim_crossing import FindUdimCrossing
from .operators.normalize import Normalize
from .operators.hotkeys import Hotkeys
from .operators.illegal_sharp_edge_finder import(
    IllegalSharpEdgeFinder, 
    ClearSharpEdges, 
    LegalizeSharpEdges,
    _on_depsgraph_check_illegal_sharp,
)
from .operators.invert_selection import InvertSelection
from .operators.match_islands import MatchIslands
from .operators.open_addon_settings import OpenAddonSettings
from .operators.orient_islands import OrientIslands
from .operators.orient_to_edge import OrientToEdge
from .operators.move_island import MoveIsland
from .operators.randomize_islands import RandomizeIslands
from .operators.restore_uvs import RestoreUvs
from .operators.remove_all_checker_materials import RemoveAllCheckerMaterials
from .operators.rename_uv_layers import RenameUvLayers
from .operators.batch_rename_uv_sets import (
    BatchRenameUvMap,
    BatchAddUvMap,
    BatchRemoveUvMap,
    CopyUvSet,
    PasteUvSet,
)
from .operators.udim_manager import (
    PULSAR_OT_AutoDetectUDIM,  
    PULSAR_OT_UDIMAllocate,
    PULSAR_OT_SelectUDIMGroupObjects,
    PULSAR_OT_AssignToUDIMGroup,
    PULSAR_OT_RemoveFromUDIMGroup,
    PULSAR_OT_AddUDIMGroup,
    PULSAR_OT_RemoveUDIMGroup,
    PULSAR_OT_ClearAllUDIMGroups,
    PULSAR_OT_ResetUDIMs,
    PULSAR_OT_RemoveObjectFromUDIMGroup,
    PULSAR_OT_SelectUDIMSubObject,
)

from .operators.rotate_islands import (
    RotateIslands,
    PULSARUV_OT_set_rotation_angle,
)
from .operators.scale_individual_origins import ScaleIndividualOrigins
from .operators.scale_islands import ScaleIslands
from .operators.select_similar_islands import SelectSimilarIslands
from .operators.set_active_uv_layer import SetActiveUvLayer
from .operators.select_flipped_islands import SelectFlippedIslands
from .operators.show_stacked_flipped import(
    PULSARUV_OT_show_stacked_flipped,
    register_sf_gpu_handlers,
    unregister_sf_gpu_handlers,
)
from .operators.sharp_edges_from_uv_islands import SharpEdgesFromUvIslands
from .operators.split_faces_move import SplitFacesMove
from .operators.stack_islands import StackIslands
from .operators.stack_similar_islands import StackSimilarIslands
from .operators.straighten_island import StraightenIsland
from .operators.straighten_uv import Straighten
from .operators.toggle_color_mode import ToggleColorMode
from .operators.toggle_material import ToggleMaterial
from .operators.udim_packing import UdimPacking
from .operators.unstack_islands import UntackIslands
from .operators.restack_islands import RestackIslands
#from .operators.unstack_overlapped_uvs import UnstackOverlappedUvs
from .operators.unfold import PULSARUV_OT_UvUnfold
#from .operators.center_cursor_and_view_all import CenterCursorFrameAll
from .operators.uv_clusters import (
    PULSARUV_UL_uv_clusters,
    PULSARUV_OT_uv_cluster_add,
    PULSARUV_OT_uv_cluster_remove,
    PULSARUV_OT_uv_cluster_assign,
    PULSARUV_OT_uv_cluster_select,
    PULSARUV_OT_uv_cluster_clear,
    register_cluster_handlers,
    unregister_cluster_handlers,
)
from .operators.uv_cutter import PULSARUV_OT_UvCutter
from .operators.uv_stitcher import PULSARUV_OT_UvStitcher

from .operators.texel_density import (
    PULSARUV_OT_get_texel_density,
    PULSARUV_OT_set_texel_density,
    PULSARUV_OT_adjust_td_to_unselected,
    PULSARUV_OT_select_by_td_percentile,
    PULSARUV_OT_td_group_add,
    PULSARUV_OT_td_group_remove,
    PULSARUV_OT_td_group_assign,
    PULSARUV_OT_td_group_select,
    PULSARUV_OT_td_group_apply,
    PULSARUV_OT_td_show_groups,
    PULSARUV_OT_toggle_live_td_viewport,
    PULSARUV_OT_td_preset_add,
    PULSARUV_OT_td_preset_remove,
    PULSARUV_OT_sample_td_for_select,
    unregister_td_gpu_handler,
    unregister_td_groups_gpu_handler,
    register_td_undo_handlers,
    unregister_td_undo_handlers,
)
from .operators.smart_uv_plus import (
    PULSAR_OT_smart_uv_plus,
)

from .operators.smart_sharp import (
    SmartSharp,
)
    
from .operators.uv_utilities import (
    PULSARUV_OT_uv_stats_report,
    CheckUvIntegrity,
    ToggleIntegrityCategory,
    CheckUvMargins,
)

from .addon_preferences import PulsarUVPreferences

from .properties import (
    PulsarUVTdGroup, 
    PulsarUVProperties, 
    PulsarUVObjectProperties,
    PulsarUVTdPreset,
    PulsarUVClusterItem,
    PulsarSmartUVSettings,
    PULSAR_OT_watch_td_select_deselect,
    register_udim_props,
    unregister_udim_props,
)

from .functions import get_addon_preferences

from .ui.pie_3dview import Pie3dView
from .ui.pie_uv_editor import PieUvEditor

from .ui.panel import (
    #PULSARUV_PT_dummy,
    PULSARUV_PT_uv_audit,
    PULSARUV_PT_uv_sync,
    PULSARUV_PT_uv_sync_settings,
    PULSARUV_PT_tools,
    PULSARUV_PT_pack,
    PULSARUV_PT_transform,
    PULSARUV_PT_tweak,
    PULSARUV_PT_align,
    PULSARUV_PT_stack,
    PULSARUV_PT_select,
    PULSARUV_PT_uv_sets,
    PULSARUV_PT_uv_clusters,
    PULSARUV_PT_checker_map,
    PULSARUV_UL_texel_density_td_groups,
    PULSARUV_UL_uv_sets,
    PULSAR_UL_UDIMGroups,
    PULSARUV_PT_texel_density,
    #PULSARUV_PT_texel_density_texture_settings,
    #PULSARUV_PT_texel_density_td_groups,
    PULSARUV_PT_help_settings,
    load_panel_states,
    #PULSARUV_PT_quick_presets,
    #PULSARUV_PT_checker_map_square,
    #PULSARUV_PT_checker_map_horizontal_rectangle,
    #PULSARUV_PT_checker_map_vertical_rectangle,
)

from .register import (
    keymap_register,
    addon_keymaps,
    icons_register,
    icons_unregister,
)

from .addon_preferences import update_addon_category


classes = (
    PulsarUVPreferences,
    AlignUv,
    ClearAllSeams,
    ClearSharpEdges,
    LegalizeSharpEdges,
    CheckerMaterial,
    CheckUvIntegrity,
    CheckUvMargins,
    ToggleIntegrityCategory,
    CreateNewUvLayer,
    DeleteUvLayer,
    Distribute,
    #ExecuteCustomOp,
    ExportSettings,
    ImportSettings,
    FindUdimCrossing,
    Normalize,
    Hotkeys,
    IllegalSharpEdgeFinder,
    InvertSelection,
    MatchIslands,
    OpenAddonSettings,
    OrientIslands,
    OrientToEdge,
    MoveIsland,
    RandomizeIslands,
    RestoreUvs,
    BatchRenameUvMap,
    BatchAddUvMap,
    BatchRemoveUvMap,
    CopyUvSet,
    PasteUvSet,
    RotateIslands,
    RemoveAllCheckerMaterials,
    RenameUvLayers,
    ScaleIndividualOrigins,
    ScaleIslands,
    SelectSimilarIslands,
    SetActiveUvLayer,
    SelectFlippedIslands,
    SharpEdgesFromUvIslands,
    SmartSharp,
    GetEdgeAngle,
    StraightenIsland,
    SplitFacesMove,
    StackIslands,
    Straighten,
    StackSimilarIslands,
    ToggleColorMode,
    ToggleMaterial,
    UdimPacking,
    UntackIslands,
    RestackIslands,
    #CenterCursorFrameAll,
    #TestOp,
    PULSARUV_OT_get_texel_density,
    PULSARUV_OT_set_texel_density,
    PULSARUV_OT_adjust_td_to_unselected,
    PULSARUV_OT_show_stacked_flipped,
    PULSARUV_OT_set_rotation_angle,
    PULSARUV_OT_td_preset_add,
    PULSARUV_OT_td_preset_remove,
    PULSARUV_OT_td_group_add,
    PULSARUV_OT_td_group_remove,
    PULSARUV_OT_td_group_assign,
    PULSARUV_OT_td_group_select,
    PULSARUV_OT_td_group_apply,
    PULSARUV_OT_td_show_groups,
    PULSARUV_OT_toggle_live_td_viewport,
    PULSARUV_OT_uv_stats_report,
    PULSARUV_OT_UvCutter,
    PULSARUV_OT_UvStitcher,
    PULSARUV_OT_select_by_td_percentile,
    PULSAR_OT_watch_td_select_deselect,
    PULSARUV_OT_sample_td_for_select,
    PULSAR_OT_AddUDIMGroup,
    PULSAR_OT_RemoveUDIMGroup,
    PULSAR_OT_ClearAllUDIMGroups,
    PULSAR_OT_ResetUDIMs,
    PULSAR_OT_RemoveObjectFromUDIMGroup,
    PULSAR_OT_SelectUDIMSubObject,
    PULSARUV_PT_uv_audit,
    PULSARUV_OT_UvUnfold,
    PULSARUV_PT_tools,
    PULSARUV_PT_texel_density,
    PULSARUV_PT_pack,
    PULSARUV_PT_transform,
    #PULSARUV_PT_dummy,
    PULSARUV_PT_tweak,
    PULSARUV_PT_stack,
    PULSARUV_PT_select,
    PULSARUV_UL_uv_sets,
    PULSARUV_PT_uv_sets,
    PULSARUV_PT_checker_map,
    PULSARUV_UL_texel_density_td_groups,
    #PULSARUV_PT_texel_density_td_groups,
    #PULSARUV_PT_texel_density_texture_settings,
    PULSARUV_PT_help_settings,
    Pie3dView,
    PieUvEditor,
    PulsarUVTdGroup,
    PulsarUVTdPreset,
    PulsarUVClusterItem,
    PulsarUVProperties,
    PulsarUVObjectProperties,
    PULSARUV_PT_uv_clusters,
    PULSARUV_UL_uv_clusters,
    PULSARUV_OT_uv_cluster_add,
    PULSARUV_OT_uv_cluster_remove,
    PULSARUV_OT_uv_cluster_assign,
    PULSARUV_OT_uv_cluster_select,
    PULSARUV_OT_uv_cluster_clear,
    PULSAR_OT_AutoDetectUDIM,
    PULSAR_OT_UDIMAllocate,
    PULSAR_OT_SelectUDIMGroupObjects,
    PULSAR_OT_AssignToUDIMGroup,
    PULSAR_OT_RemoveFromUDIMGroup,
    PULSAR_UL_UDIMGroups,
    PulsarSmartUVSettings,
    PULSAR_OT_smart_uv_plus,
    #PULSARUV_PT_uv_sync,
    #PULSARUV_PT_uv_sync_settings
    #PULSARUV_PT_quick_presets,
    #PULSARUV_PT_checker_map_square,
    #PULSARUV_PT_checker_map_horizontal_rectangle,
    #PULSARUV_PT_checker_map_vertical_rectangle,
    #PULSARUV_PT_align,
)

def _on_depsgraph_update(scene, depsgraph):
    for update in depsgraph.updates:
        if isinstance(update.id, bpy.types.Scene):
            for window in bpy.context.window_manager.windows:
                for area in window.screen.areas:
                    if area.type in {'VIEW_3D', 'IMAGE_EDITOR'}:
                        area.tag_redraw()
            break

addon_keymaps = []

def register_keymaps():
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if not kc:
        return

    from .keymap import keymap_items

    for item in keymap_items:
        km_name, space_type, operator, key, value, shift, ctrl, alt, pie_name = item[:9]

        km = kc.keymaps.new(name=km_name, space_type=space_type)
        kmi = km.keymap_items.new(
            operator,
            type=key,
            value=value,
            shift=shift,
            ctrl=ctrl,
            alt=alt,
        )
        if operator == 'wm.call_menu_pie' and pie_name:
            kmi.properties.name = pie_name

        addon_keymaps.append((km, kmi))

def unregister_keymaps():
    for km, kmi in addon_keymaps:
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()

def register():
    icons_register()
    from .properties import _on_load_post_apply_defaults
    if _on_load_post_apply_defaults not in bpy.app.handlers.load_post:
            bpy.app.handlers.load_post.append(_on_load_post_apply_defaults)
    saved_states = load_panel_states()
    for cls in classes:
        if hasattr(cls, "bl_space_type") and cls.bl_idname.startswith("PULSARUV_PT_"):
            # Par défaut fermé (True) si jamais enregistré, ou utiliser saved_states.get(cls.bl_idname, True)
            should_close = saved_states.get(cls.bl_idname, True)
            opts = set(getattr(cls, "bl_options", set()))
            if should_close:
                opts.add('DEFAULT_CLOSED')
            else:
                opts.discard('DEFAULT_CLOSED')
            cls.bl_options = opts
            
    for cls in classes:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            bpy.utils.unregister_class(cls)
            bpy.utils.register_class(cls)

    bpy.types.Scene.pulsar_smart_uv = bpy.props.PointerProperty(type=PulsarSmartUVSettings)
    bpy.types.Scene.pulsar_uv = bpy.props.PointerProperty(type=PulsarUVProperties)
    bpy.types.Object.pulsar_uv_obj = bpy.props.PointerProperty(type=PulsarUVObjectProperties)

    wm = bpy.context.window_manager

    if wm.keyconfigs.addon:
        keymap_register(wm)

    update_addon_category(get_addon_preferences(), bpy.context)

    if _on_depsgraph_check_illegal_sharp not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_check_illegal_sharp)

    if _on_load_init_td_groups not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_init_td_groups)
        bpy.app.timers.register(_deferred_init_td_groups, first_interval=0.05)

    if _on_depsgraph_update not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph_update)

    register_udim_props()  # 1. Propriétés en premier    
    register_cluster_handlers()
    register_td_undo_handlers()
    register_sf_gpu_handlers()
    register_keymaps()


def unregister():
    from .properties import _on_load_post_apply_defaults
    if _on_load_post_apply_defaults in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_post_apply_defaults)
    del bpy.types.Scene.pulsar_smart_uv
    unregister_td_gpu_handler()
    for cls in classes:
        bpy.utils.unregister_class(cls)
        
    del bpy.types.Scene.pulsar_uv
    del bpy.types.Object.pulsar_uv_obj

    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        for km, kmi in addon_keymaps:
            km.keymap_items.remove(kmi)
    addon_keymaps.clear()

    if _on_load_init_td_groups in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(_on_load_init_td_groups)

    if _on_depsgraph_check_illegal_sharp in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_check_illegal_sharp)

    if _on_depsgraph_update in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(_on_depsgraph_update)

    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass

    unregister_udim_props()
    
    unregister_cluster_handlers()
    unregister_td_groups_gpu_handler()
    unregister_td_undo_handlers()
    register_sf_gpu_handlers()
    unregister_keymaps()
    icons_unregister()

if __name__ == "__main__":
    register()
