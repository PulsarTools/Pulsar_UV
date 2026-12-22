# Format: [Keymap Name, Space Type, Operator ID, Key, Value, Shift, Ctrl, Alt, Pie Menu Name, Section]

keymap_items = [
    # --- Pie Menus ---
    ['UV Editor', 'EMPTY', 'wm.call_menu_pie', 'F', 'PRESS', True, False, False, 'PULSARUV_MT_pie_uv_editor', 'Pie Menus'],
    ['3D View', 'VIEW_3D', 'wm.call_menu_pie', 'F', 'PRESS', True, False, False, 'PULSARUV_MT_pie_3dview', 'Pie Menus'],

    # --- Tools ---
    ['UV Editor', 'EMPTY', 'uv.pulsar_unfold', 'E', 'PRESS', True, False, False, None, 'Tools'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_normalize', 'N', 'PRESS', True, False, True, None, 'Tools'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_seams_sharp_from_uv_islands', 'B', 'PRESS', True, True, False, None, 'Tools'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_clear_all_seams', 'X', 'PRESS', True, False, True, None, 'Tools'],

    # --- Tweak ---
    ['UV Editor', 'EMPTY', 'uv.pulsar_straighten', 'Q', 'PRESS', True, False, False, None, 'Tweak'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_straighten_island', 'Q', 'PRESS', False, True, True, None, 'Tweak'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_distribute', 'D', 'PRESS', False, False, False, None, 'Tweak'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_split_faces_move', 'Y', 'PRESS', True, False, False, None, 'Tweak'],

    # --- Transform ---
    ['UV Editor', 'EMPTY', 'uv.pulsar_move_island', 'F', 'PRESS', False, False, False, None, 'Transform'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_scale_individual_origins', 'S', 'PRESS', False, False, True, None, 'Transform'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_orient_islands', 'O', 'PRESS', True, False, False, None, 'Transform'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_orient_to_edge', 'O', 'PRESS', True, False, True, None, 'Transform'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_randomize_islands', 'R', 'PRESS', True, False, True, None, 'Transform'],

    # --- Stack ---
    ['UV Editor', 'EMPTY', 'uv.pulsar_stack_islands', 'S', 'PRESS', True, False, True, None, 'Stack'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_stack_similar_islands', 'S', 'PRESS', True, True, False, None, 'Stack'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_unstack_islands', 'U', 'PRESS', True, False, True, None, 'Stack'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_match_islands', 'M', 'PRESS', True, False, True, None, 'Stack'],

    # --- Select ---
    ['UV Editor', 'EMPTY', 'uv.pulsar_invert_selection', 'I', 'PRESS', True, True, False, None, 'Select'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_select_island_border', 'B', 'PRESS', True, False, True, None, 'Select'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_select_similar_islands', 'G', 'PRESS', True, False, False, None, 'Select'],
    ['UV Editor', 'EMPTY', 'uv.pulsar_select_flipped_islands', 'F', 'PRESS', True, True, False, None, 'Select'],
]
