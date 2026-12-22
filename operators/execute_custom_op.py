import bpy
from bpy.types import Operator
from bpy.props import StringProperty


class ExecuteCustomOp(Operator):
    bl_idname = "uv.pulsar_execute_custom_op"
    bl_label = "Execute Custom Operator"
    bl_description = "Run a custom Python command defined in add-on preferences"
    bl_options = {'INTERNAL', 'REGISTER', 'UNDO'}

    exec_op: StringProperty(options={'HIDDEN'})

    def execute(self, context):
        cmd = self.exec_op.strip()
        if not cmd:
            self.report({'WARNING'}, "No custom command specified in preferences")
            return {'CANCELLED'}

        try:
            exec(cmd, {"bpy": bpy, "context": context})
        except Exception as e:
            self.report({'ERROR'}, f"Custom operator error: {e}")
            return {'CANCELLED'}

        return {'FINISHED'}
