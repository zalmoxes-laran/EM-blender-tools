"""MICRO EMT-B (22 Dec 2026) · `proxy_projection.update_proxy_colors`, taken out of
`proxy_to_rm_projection/operators.py`: registered and called by nothing
(PX4 § B.3, the 11 safe ones)."""

import bpy  # type: ignore
from bpy.types import Operator  # type: ignore
from bpy.props import StringProperty  # type: ignore


class PROXY_PROJECTION_OT_update_proxy_colors(Operator):
    """Update projection when proxy colors change"""
    bl_idname = "proxy_projection.update_proxy_colors"
    bl_label = "Update Proxy Colors"
    bl_description = "Update projection when proxy colors change in Visual Manager"
    bl_options = {'REGISTER', 'UNDO'}

    proxy_name: StringProperty(
        name="Proxy Name",
        description="Name of the proxy whose color changed"
    )

    def execute(self, context):
        scene = context.scene
        settings = scene.proxy_projection_settings
        
        if not settings.projection_active or not settings.auto_update_enabled:
            return {'CANCELLED'}
        
        # For specific proxy updates, we could optimize by only updating
        # the areas affected by that proxy. For now, do full update.
        return bpy.ops.proxy_projection.update()
