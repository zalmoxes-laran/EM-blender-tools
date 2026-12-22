"""MICRO EMT-B (22 Dec 2026) · «Point from the graph»
(``empkg.proxybox_point_from_graph``), taken out of
``community_packages/operators.py``: it drove ``proxybox.record_point`` and
left with the Proxy Box (``_dead_code/proxy_box_creator/``). The box is made in
EMStudio (Space ▸ Seven-point box). As it was; its imports were those of
``community_packages/operators.py``.
"""

import bpy  # type: ignore
from bpy.props import EnumProperty, IntProperty  # type: ignore
from bpy.types import Operator  # type: ignore


# ── the chain, read: Proxy Box ──────────────────────────────────────────────

def _point_items(self, context):
    graph = active_graph(context)
    if graph is None:
        return [("", "—", "")]
    overlay = active_state(context)[0]
    items = []
    for p in core.measured_points(graph, overlay, lang()):
        src = tr("chain") if p.source == "chain" else tr("attributes")
        items.append((p.extractor_id, p.label[:60], f"{p.name} · {src}"))
    return items or [("", "—", "")]


class EMPKG_OT_proxybox_point_from_graph(Operator):
    bl_idname = "empkg.proxybox_point_from_graph"
    bl_label = "Point from the graph"
    bl_description = "Take the position of a point measured in the graph (EMStudio's chain or EM Tools' x/y/z)"
    bl_options = {'REGISTER', 'UNDO'}
    bl_property = "extractor"

    point_index: IntProperty(min=0, max=6, default=0, options={'HIDDEN'})  # type: ignore
    extractor: EnumProperty(name="Point", items=_point_items)  # type: ignore

    def invoke(self, context, event):
        graph = active_graph(context)
        if graph is None or not core.measured_points(graph):
            self.report({'WARNING'}, tr("No measured point in the active graph"))
            return {'CANCELLED'}
        context.window_manager.invoke_search_popup(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        graph = active_graph(context)
        overlay = active_state(context)[0]
        place = next((p for p in core.measured_points(graph, overlay, lang())
                      if p.extractor_id == self.extractor), None) if graph is not None else None
        if place is None:
            self.report({'WARNING'}, tr("No measured point in the active graph"))
            return {'CANCELLED'}
        settings = context.scene.em_tools.proxy_box
        while len(settings.points) <= self.point_index:
            settings.points.add()
        # the 3D cursor goes to the point, then Record does everything Record does
        # (point type, document, extractor id): the reading stays one gesture
        context.scene.cursor.location = place.blender[0]
        bpy.ops.proxybox.record_point(point_index=self.point_index)
        point = settings.points[self.point_index]
        if hasattr(point, "graph_extractor_id"):
            point.graph_extractor_id = place.extractor_id
        src = tr("chain") if place.source == "chain" else tr("attributes")
        self.report({'INFO'}, tr("{label}: read from the graph ({source})").format(label=place.label, source=src))
        return {'FINISHED'}
