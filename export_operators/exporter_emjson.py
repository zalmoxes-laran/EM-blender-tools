"""Save the active EM graph to a file — "Save As…", always em.json.

em.json is the canonical, FULL, lossless graph serialization (EM 1.6 native;
the live-sync format, ADR-002). G1 · the GraphML choice is gone: a GraphML is
read once (`import.em_graphml` turns it into an em.json) and nothing writes one
again (decision of E.D., 4 Oct 2026).

Layout note: EMStudio owns the 2D swimlane layout; Blender has none, so it
exports with ``layout=None``. Re-opening in EMStudio re-lays-out.
"""

from __future__ import annotations

import bpy  # type: ignore
from bpy.props import StringProperty, EnumProperty  # type: ignore
from bpy_extras.io_utils import ExportHelper  # type: ignore

from ..functions import is_graph_available, show_popup_message
from ..emjson_support import export_container_to_emjson, export_graph_to_emjson
from ..georef_manager import on_save


class GeorefConflict(Exception):
    """MICRO georef al salvataggio · scene and graph differ and nobody chose."""


def _save_as_members(context) -> tuple:
    """What «Save As…» writes: `(graph_ids, is_room)`."""
    from .. import graph_origins

    em_tools = context.scene.em_tools
    rows = list(em_tools.graphml_files)
    index = em_tools.active_file_index
    if not (0 <= index < len(rows)):
        from s3dgraphy.multigraph.multigraph import multi_graph_manager
        return list(multi_graph_manager.graphs), False
    origin = graph_origins.origin_of(rows[index], abspath=bpy.path.abspath)
    if origin.is_emjson:
        return graph_origins.members_of(rows, origin, abspath=bpy.path.abspath), False
    return [rows[index].name], origin.is_room


def _save_as_origin(context, graph, out_path: str, georef: str = "ASK") -> tuple:
    """Write the active graph's origin group into `out_path` (a new file).
    → `(path, georef plan)`; raises `GeorefConflict` when scene and graph
    differ, the scene was never aligned to the graph and `georef` is ASK.

    MICRO georef al salvataggio · the scene's georeferencing goes into the
    scene's graph first; for a room's graph through the room, as operations
    (the node is the study's, not the copy's)."""
    from s3dgraphy import get_graph
    from .. import graph_origins

    from ..rm_manager.containers import project_containers_before_save

    em_tools = context.scene.em_tools
    rows = list(em_tools.graphml_files)
    index = em_tools.active_file_index
    gid = getattr(graph, "graph_id", None)
    members, room = _save_as_members(context)
    plan = on_save.before_write(context, members, georef, room=room)
    if plan and plan["outcome"] == "conflict":
        raise GeorefConflict(plan["sentence"])
    if not (0 <= index < len(rows)):
        project_containers_before_save(context, members)
        return export_container_to_emjson(out_path, active_graph_id=gid), plan
    origin = graph_origins.origin_of(rows[index], abspath=bpy.path.abspath)
    if origin.is_emjson:
        base = graph_origins.remembered(origin.path)
        project_containers_before_save(context, members)
        return graph_origins.save_file(out_path, members, get_graph,
                                       active_graph_id=gid, base=base).path, plan
    # a GraphML, a room's graph, a graph with no file: this graph alone. A
    # room's graph is not reconciled here: what changes in it goes to the room
    # as operations, and a Save As is a copy, not an edit of the room.
    if not origin.is_room:
        project_containers_before_save(context, [gid])
    return graph_origins.save_file(out_path, [gid], get_graph,
                                   active_graph_id=gid).path, plan


def _rebind_origin(context, out: str) -> None:
    """After Save As, the saved graphs' origin is the new file — except a
    room's graph: the file is a copy, the room stays where it lives."""
    from .. import graph_origins

    em_tools = context.scene.em_tools
    rows = list(em_tools.graphml_files)
    index = em_tools.active_file_index
    if not (0 <= index < len(rows)):
        return
    origin = graph_origins.origin_of(rows[index], abspath=bpy.path.abspath)
    if origin.is_room:
        return
    targets = ([r for r in rows if graph_origins.origin_of(
        r, abspath=bpy.path.abspath).key == origin.key]
        if origin.is_emjson else [rows[index]])
    for entry in targets:
        entry.graphml_path = out
        if hasattr(entry, "file_format"):
            entry.file_format = "EMJSON"
        if hasattr(entry, "origin_kind"):
            entry.origin_kind = "FILE"
            entry.origin_path = out


class EM_export_saveas(bpy.types.Operator, ExportHelper):
    bl_idname = "export.em_saveas"
    bl_label = "Save em.json As…"
    bl_description = ("Save the active EM graph as an em.json (full, lossless), "
                      "its RM containers included")

    # Single-dot filename_ext: Blender's ensure_ext splits on the last dot, so
    # ".em.json" would double to ".em.em.json". We normalise in execute.
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.em.json;*.json", options={"HIDDEN"})  # type: ignore

    #: kept so scripts that pass `fmt="EMJSON"` keep working; em.json is the
    #: only format (G1)
    fmt: EnumProperty(
        name="Format",
        description="Output format",
        items=[
            ("EMJSON", "em.json (full graph)", "Canonical EM 1.6 JSON — full, lossless"),
        ],
        default="EMJSON",
    )  # type: ignore

    #: MICRO georef al salvataggio · what to do when scene and graph differ
    georef: EnumProperty(name="Georeferencing", items=on_save.GEOREF_ITEMS,
                         default="ASK", options={"SKIP_SAVE"})  # type: ignore

    @classmethod
    def poll(cls, context):
        ok, _ = is_graph_available(context)
        if not ok:
            # UX3/B · vedi `EM_export_save.poll`: spento con la ragione.
            cls.poll_message_set(
                "No graph loaded — add a graph, set its Path, then Load")
        return ok

    @staticmethod
    def _normalize_ext(path: str, fmt: str) -> str:
        """Force exactly one correct extension for the chosen format."""
        root = path
        while True:
            low = root.lower()
            if low.endswith(".em.json"):
                root = root[:-8]
            elif low.endswith(".graphml"):
                root = root[:-8]
            elif low.endswith(".json"):
                root = root[:-5]
            elif low.endswith(".em"):
                root = root[:-3]
            else:
                break
        return root + ".em.json"

    def draw(self, context):
        self.layout.label(text="em.json — the full graph", icon="FILE")
        plan = on_save.conflict(context, _save_as_members(context)[0])
        if plan:
            on_save.draw_choice(self.layout, self, plan)

    def invoke(self, context, event):
        if on_save.conflict(context, _save_as_members(context)[0]):
            self.georef = "KEEP"
        em_tools = context.scene.em_tools
        if not self.filepath and em_tools.graphml_files and em_tools.active_file_index >= 0:
            base = em_tools.graphml_files[em_tools.active_file_index].name or "graph"
            self.filepath = f"{base}.em.json"
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        ok, graph = is_graph_available(context)
        if not ok or graph is None:
            self.report({"ERROR"}, "No active EM graph to export")
            return {"CANCELLED"}

        out_path = self._normalize_ext(self.filepath, self.fmt)
        try:
            # M1 · the file gets the graphs of the active graph's ORIGIN —
            # its file's graphs (with that file's shelf, corpus, header and
            # the graphs not open here), not every graph of the scene: a
            # scene holding two files must not fuse them into one. A graph
            # with no file, or from a room, is written alone.
            out, plan = _save_as_origin(context, graph, out_path, self.georef)
        except GeorefConflict as exc:
            self.report({"WARNING"}, f"Not saved: {exc}")
            return {"CANCELLED"}
        except Exception as exc:  # noqa: BLE001 — surface any exporter error to the UI
            self.report({"ERROR"}, f"Save failed: {exc}")
            show_popup_message(context, "Export Error", str(exc), "ERROR")
            return {"CANCELLED"}

        # Remember the em.json path on the active entry so a later "Save" writes
        # in place (em.json is the canonical file).
        _rebind_origin(context, out)
        # MICRO salva · the file written is the one the scene now matches
        try:
            em_tools = context.scene.em_tools
            rows = list(em_tools.graphml_files)
            index = em_tools.active_file_index
            from .. import graph_origins
            if 0 <= index < len(rows) and not graph_origins.origin_of(
                    rows[index], abspath=bpy.path.abspath).is_room:
                from ..em_setup.unsaved import mark
                mark(context, out)
        except Exception as exc:  # noqa: BLE001 — the file is written anyway
            print(f"[em.json save] unsaved mark skipped: {exc}")

        extra = on_save.tail(plan)
        self.report({"INFO"}, f"Saved em.json → {out}" + (f" · {extra}" if extra else ""))
        return {"FINISHED"}


class EM_export_save(bpy.types.Operator):
    bl_idname = "export.em_save"
    bl_label = "Save em.json"
    bl_description = ("Save the active graph to its .em.json file in place, its "
                      "RM containers included; the first save of the session "
                      "keeps the previous file beside it (.bak-<date-time>). "
                      "Falls back to Save As… when there is no em.json target. "
                      "The scene's georeferencing goes into the graph's "
                      "GeoPositionNode; when the two differ and the scene was "
                      "never aligned to the graph, it asks first")

    #: MICRO georef al salvataggio · what to do when scene and graph differ
    georef: EnumProperty(name="Georeferencing", items=on_save.GEOREF_ITEMS,
                         default="ASK", options={"SKIP_SAVE"})  # type: ignore

    @classmethod
    def poll(cls, context):
        ok, _ = is_graph_available(context)
        if not ok:
            # UX3/B · il bottone era già spento (il poll lo spegneva), ma non
            # diceva PERCHÉ. `poll_message_set` è il modo di Blender per farlo
            # comparire nel tooltip del bottone spento, e in casa è già usato
            # (`stratigraphy_manager/operators.py:1386`). Spento con la
            # ragione insegna; spento muto fa sembrare l'add-on rotto.
            cls.poll_message_set(
                "No graph loaded — add a graph, set its Path, then Load")
        return ok

    def invoke(self, context, event):
        from ..em_setup.graph_tree import georef_conflict
        self._conflict = georef_conflict(context, context.scene.em_tools.active_file_index)
        if self._conflict is None:
            return self.execute(context)
        self.georef = "KEEP"
        return context.window_manager.invoke_props_dialog(self, width=460)

    def draw(self, context):
        from ..em_setup.graph_tree import georef_conflict
        plan = getattr(self, "_conflict", None) or georef_conflict(
            context, context.scene.em_tools.active_file_index)
        if plan:
            on_save.draw_choice(self.layout, self, plan)

    def execute(self, context):
        ok, graph = is_graph_available(context)
        if not ok or graph is None:
            self.report({"ERROR"}, "No active EM graph to save")
            return {"CANCELLED"}

        # M1 · «Save» writes the ACTIVE graph's origin and nothing else: its
        # em.json with that file's own graphs; a room receives edits live and
        # has no file; a GraphML or a graph with no file goes to Save As.
        from ..em_setup.graph_tree import save_origin
        em_tools = context.scene.em_tools
        # MICRO-PX10 · a space at the end of a name is a typo: it goes (log only)
        try:
            from ..sync_manager.project_files import trim_names_here
            trim_names_here(context, graph, when="save")
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json save] names not trimmed: {exc}")
        try:
            ok, message, save_as = save_origin(context, em_tools.active_file_index,
                                               self.georef)
        except Exception as exc:  # noqa: BLE001
            self.report({"ERROR"}, f"Save failed: {exc}")
            show_popup_message(context, "Save Error", str(exc), "ERROR")
            return {"CANCELLED"}
        if save_as:
            return bpy.ops.export.em_saveas("INVOKE_DEFAULT", georef=self.georef)
        self.report({"INFO"} if ok else {"WARNING"}, message)
        return {"FINISHED"} if ok else {"CANCELLED"}


def menu_func_export(self, context):
    """MICRO salva · File › Export › Extended Matrix (.em.json), like Blender's
    other exporters: the Save As… of the active graph (greyed, with the
    reason, when no graph is loaded)."""
    self.layout.operator(EM_export_saveas.bl_idname,
                         text="Extended Matrix (.em.json)")


def register():
    bpy.utils.register_class(EM_export_saveas)
    bpy.utils.register_class(EM_export_save)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)


def unregister():
    try:
        bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    except Exception:  # noqa: BLE001
        pass
    bpy.utils.unregister_class(EM_export_save)
    bpy.utils.unregister_class(EM_export_saveas)
