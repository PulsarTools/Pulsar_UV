# Copyright (C) 2026 Antoine Morin-Prévost - Based on UV Toolkit by Alex Belyakov.

import bpy

from .operators.find_shattered_islands import FindShatteredIslands
from .operators.align_uv import AlignUv
from .operators.border_seam import BorderSeam
from .operators.toggle_grid_type import ToggleGridType
from .operators.clear_all_pins import ClearAllPins
from .operators.clear_all_seams import ClearAllSeams
from .operators.create_checker_material import CheckerMaterial
from .operators.create_new_uv_layer import CreateNewUvLayer
from .operators.delete_uv_layer import DeleteUvLayer
from .operators.distribute import Distribute
from .operators.execute_custom_op import ExecuteCustomOp
from .operators.export_setting import ExportSettings
from .operators.import_settings import ImportSettings
from .operators.find_udim_crossing import FindUdimCrossing
from .operators.fit_to_bounds import FitToBounds
from .operators.hotkeys import Hotkeys
from .operators.invert_selection import InvertSelection
from .operators.match_islands import MatchIslands
from .operators.mirror_seam import MirrorSeam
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
from .operators.rotate_islands import (
    RotateIslands,
    PULSARUV_OT_set_rotation_angle,
)
from .operators.merge_islands import MergeUVIslands
from .operators.scale_individual_origins import ScaleIndividualOrigins
from .operators.scale_islands import ScaleIslands
from .operators.select_island_border import SelectIslandBorder
from .operators.select_similar_islands import SelectSimilarIslands
from .operators.set_active_uv_layer import SetActiveUvLayer
from .operators.select_flipped_islands import SelectFlippedIslands
from .operators.show_stacked_flipped import PULSARUV_OT_show_stacked_flipped
from .operators.sharp_edges_from_uv_islands import SharpEdgesFromUvIslands
from .operators.split_faces_move import SplitFacesMove
from .operators.stack_islands import StackIslands
from .operators.stack_similar_islands import StackSimilarIslands
from .operators.straighten_island import StraightenIsland
from .operators.straighten_uv import Straighten
from .operators.test_op import TestOp
from .operators.toggle_color_mode import ToggleColorMode
from .operators.toggle_material import ToggleMaterial
from .operators.udim_packing import UdimPacking
from .operators.unstack_islands import UntackIslands
from .operators.restack_islands import RestackIslands
from .operators.unstack_overlapped_uvs import UnstackOverlappedUvs
from .operators.unwrap_selected import UnwrapSelected
from .operators.uv_sync_mode import UvSyncMode
from .operators.center_cursor_and_view_all import CenterCursorFrameAll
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
    PULSARUV_OT_refresh_live_td_viewport,
    PULSARUV_OT_sample_td_for_select,
    unregister_td_gpu_handler,
)
from .operators.smart_sharp import (
    SmartSharp,
    GetEdgeAngle,
)
    
from .operators.uv_utilities import (
    PULSARUV_OT_uv_stats_report,
    CheckUvIntegrity,
    ToggleIntegrityCategory,
    CheckUvMargins,
    IllegalSharpEdgeFinder,
    ClearSharpEdges,
    LegalizeSharpEdges,
)

from .addon_preferences import PulsarUVPreferences

from .properties import PulsarUVTdGroup, PulsarUVProperties, PulsarUVTdPreset 
from .functions import get_addon_preferences

from .ui.pie_3dview import Pie3dView
from .ui.pie_uv_editor import PieUvEditor

from .ui.panel import (
    PULSARUV_PT_uv_audit,
    PULSARUV_PT_uv_sync,
    PULSARUV_PT_uv_sync_settings,
    PULSARUV_PT_tools,
    PULSARUV_PT_angle_helper,
    PULSARUV_PT_pack,
    PULSARUV_PT_pack_custom_padding,
    PULSARUV_PT_pack_locks,
    PULSARUV_PT_pins,
    PULSARUV_PT_transform,
    PULSARUV_PT_tweak,
    PULSARUV_PT_align,
    PULSARUV_PT_stack,
    PULSARUV_PT_select,
    PULSARUV_PT_display,
    PULSARUV_PT_uv_sets,
    PULSARUV_PT_checker_map,
    PULSARUV_UL_texel_density_td_groups,
    PULSARUV_UL_uv_sets,
    PULSARUV_PT_texel_density,
    PULSARUV_PT_texel_density_texture_settings,
    PULSARUV_PT_texel_density_td_groups,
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
    FindShatteredIslands,
    AlignUv,
    BorderSeam,
    ToggleGridType,
    ClearAllPins,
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
    ExecuteCustomOp,
    ExportSettings,
    ImportSettings,
    FindUdimCrossing,
    FitToBounds,
    Hotkeys,
    IllegalSharpEdgeFinder,
    InvertSelection,
    MatchIslands,
    MirrorSeam,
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
    SelectIslandBorder,
    SelectSimilarIslands,
    SetActiveUvLayer,
    SelectFlippedIslands,
    SharpEdgesFromUvIslands,
    SmartSharp,
    GetEdgeAngle,
    StraightenIsland,
    SplitFacesMove,
    MergeUVIslands,
    StackIslands,
    Straighten,
    StackSimilarIslands,
    ToggleColorMode,
    ToggleMaterial,
    UdimPacking,
    UnwrapSelected,
    UvSyncMode,
    UntackIslands,
    RestackIslands,
    UnstackOverlappedUvs,
    CenterCursorFrameAll,
    TestOp,
    PULSARUV_OT_get_texel_density,
    PULSARUV_OT_set_texel_density,
    PULSARUV_OT_adjust_td_to_unselected,
    PULSARUV_OT_show_stacked_flipped,
    PULSARUV_OT_refresh_live_td_viewport,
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
    PULSARUV_OT_select_by_td_percentile,
    PULSARUV_OT_sample_td_for_select,
    PULSARUV_PT_uv_audit,
    PULSARUV_PT_tools,
    PULSARUV_PT_angle_helper,
    PULSARUV_PT_texel_density,
    PULSARUV_PT_texel_density_texture_settings,
    PULSARUV_PT_pack,
    PULSARUV_PT_pack_custom_padding,
    PULSARUV_PT_pack_locks,
    PULSARUV_PT_transform,
    PULSARUV_PT_tweak,
    PULSARUV_PT_stack,
    PULSARUV_PT_select,
    PULSARUV_UL_uv_sets,
    PULSARUV_PT_uv_sets,
    PULSARUV_PT_checker_map,
    PULSARUV_UL_texel_density_td_groups,
    PULSARUV_PT_texel_density_td_groups,
    PULSARUV_PT_help_settings,
    Pie3dView,
    PieUvEditor,
    PulsarUVPreferences,
    PulsarUVTdGroup,
    PulsarUVTdPreset,
    PulsarUVProperties,
    #PULSARUV_PT_uv_sync,
    #PULSARUV_PT_uv_sync_settings
    #PULSARUV_PT_quick_presets,
    #PULSARUV_PT_checker_map_square,
    #PULSARUV_PT_checker_map_horizontal_rectangle,
    #PULSARUV_PT_checker_map_vertical_rectangle,
    #PULSARUV_PT_display,
    #PULSARUV_PT_align,
    #PULSARUV_PT_pins,
)


def register():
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
        bpy.utils.register_class(cls)

    bpy.types.Scene.pulsar_uv = bpy.props.PointerProperty(type=PulsarUVProperties)

    wm = bpy.context.window_manager

    if wm.keyconfigs.addon:
        keymap_register(wm)

    icons_register()

    update_addon_category(get_addon_preferences(), bpy.context)


def unregister():
    unregister_td_gpu_handler()
    for cls in classes:
        bpy.utils.unregister_class(cls)
        
    del bpy.types.Scene.pulsar_uv

    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    if kc:
        for km, kmi in addon_keymaps:
            km.keymap_items.remove(kmi)
    addon_keymaps.clear()

    icons_unregister()
    

if __name__ == "__main__":
    register()
