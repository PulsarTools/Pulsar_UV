import bpy


class Hotkeys(bpy.types.Operator):
    bl_idname = "uv.pulsar_hotkeys"
    bl_label = "Hotkeys"
    bl_description = "List of active Pulsar UV hotkeys"
    bl_options = {'REGISTER'}

    def execute(self, context):
        return {'FINISHED'}

    def invoke(self, context, event):
        return context.window_manager.invoke_popup(self, width=360)

    def _format_kmi(self, kmi):
        parts = []
        if kmi.ctrl:
            parts.append("Ctrl")
        if kmi.shift:
            parts.append("Shift")
        if kmi.alt:
            parts.append("Alt")
        if kmi.oskey:
            parts.append("Cmd")
        if kmi.key_modifier and kmi.key_modifier != 'NONE':
            parts.append(kmi.key_modifier)
        parts.append(kmi.type)
        return "+".join(parts)

    def _get_pulsar_hotkeys(self, context):
        kc = context.window_manager.keyconfigs.user
        if not kc:
            return []

        entries = []
        seen = set()

        for km in kc.keymaps:
            for kmi in km.keymap_items:
                if not kmi.active:
                    continue

                is_pulsar_op = "pulsar" in kmi.idname.lower()
                is_pulsar_pie = (
                    kmi.idname == "wm.call_menu_pie"
                    and hasattr(kmi.properties, "name")
                    and "pulsar" in kmi.properties.name.lower()
                )

                if not (is_pulsar_op or is_pulsar_pie):
                    continue

                # Nom lisible de l'action
                if is_pulsar_pie:
                    pie_name = kmi.properties.name
                    if "3d" in pie_name.lower() or "view" in pie_name.lower():
                        label = "3D View Pie Menu"
                    elif "uv" in pie_name.lower() or "image" in pie_name.lower():
                        label = "UV Editor Pie Menu"
                    else:
                        label = kmi.name or pie_name
                else:
                    label = kmi.name or kmi.idname

                shortcut = self._format_kmi(kmi)
                unique_key = (km.name, label, shortcut)
                if unique_key in seen:
                    continue
                seen.add(unique_key)

                entries.append((km.name, label, shortcut))

        return entries

    def draw(self, context):
        layout = self.layout
        box = layout.box()
        col = box.column(align=True)

        header = col.row()
        header.label(text="Pulsar UV — Active Hotkeys", icon='KEYINGSET')
        col.separator()

        entries = self._get_pulsar_hotkeys(context)
        if not entries:
            col.label(text="No active Pulsar UV hotkeys found.", icon='INFO')
            return

        current_km = None
        for km_name, label, shortcut in entries:
            if km_name != current_km:
                if current_km is not None:
                    col.separator()
                sub_header = col.row()
                sub_header.label(text=km_name, icon='DOT')
                current_km = km_name

            row = col.row(align=True)
            split = row.split(factor=0.68, align=True)
            split.label(text=f"   {label}")
            split.label(text=shortcut)
