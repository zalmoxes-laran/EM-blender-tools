"""Load an .em.json file (EM 1.6 native format) as an EM graph.

Mirrors the tail of ``importer_graphml.EM_import_GraphML`` (register in the
multigraph → connect paradata → populate the Blender lists → statistics), but
uses the em.json importer. NOTE: ``s3dgraphy.parse_emjson`` builds a ``Graph``
object but does NOT register it in the multigraph manager, so we register it
here explicitly (``multi_graph_manager.graphs[gid] = graph``).

em.json is the canonical live-sync format (ADR-002); GraphML stays a legacy
import path.
"""

from __future__ import annotations

import os

import bpy  # type: ignore
from bpy.props import StringProperty, IntProperty  # type: ignore
from bpy_extras.io_utils import ImportHelper  # type: ignore

from s3dgraphy import get_graph  # noqa: F401 (kept for symmetry / debugging)
from s3dgraphy.multigraph.multigraph import multi_graph_manager

from ..populate_lists import (
    clear_lists,
    populate_blender_lists_from_graph,
    update_graph_statistics,
)
from ..functions import ensure_valid_index, show_popup_message
from ..emjson_support import import_container_from_emjson


def _record_file_origin(row, path: str) -> None:
    """M1 · this row's graph comes from this file, and «Save» goes back there."""
    if hasattr(row, "origin_kind"):
        row.origin_kind = "FILE"
        row.origin_path = path
        row.origin_room = ""
        row.origin_node = ""


class EM_import_emjson(bpy.types.Operator, ImportHelper):
    bl_idname = "import.em_emjson"
    bl_label = "Load em.json"
    bl_description = "Load an .em.json file as an EM graph and set it active"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".em.json"
    filter_glob: StringProperty(default="*.em.json;*.json", options={"HIDDEN"})  # type: ignore
    # >=0 → reload the existing entry's stored path without a file dialog
    # (per-row 🔄). <0 → open the dialog (Load graph).
    file_index: IntProperty(default=-1, options={"HIDDEN"})  # type: ignore

    def invoke(self, context, event):
        if self.file_index >= 0:
            # reloading replaces the in-memory graph with the file on disk →
            # confirm first so live-sync / unsaved edits are not lost silently.
            # Q4 · and the versions added here, counted and named
            lost = ""
            what = "this graph"
            if self.file_index < len(context.scene.em_tools.graphml_files):
                row = context.scene.em_tools.graphml_files[self.file_index]
                from ..sync_manager.asset_versions import reload_warning
                lost = reload_warning(row.name)
                # MICRO EMT-D · D4: the dialog names what it reloads — this
                # row's graph only; the file's other graphs stay as they are
                what = (f"graph {row.graph_code or row.name} from "
                        f"{os.path.basename(bpy.path.abspath(row.graphml_path)) or 'its file'}")
            return context.window_manager.invoke_confirm(
                self, event,
                title=f"Reload {what}?",
                message=(f"Reloads only {what}: its unsaved changes (including "
                         f"live-sync edits) will be lost. The other graphs of "
                         f"the file stay as they are in memory. "
                         + (lost or "Save first if you want to keep them.")),
                confirm_text="Reload")
        return ImportHelper.invoke(self, context, event)

    def execute(self, context):
        scene = context.scene
        em_tools = scene.em_tools

        if self.file_index >= 0:
            if self.file_index >= len(em_tools.graphml_files):
                self.report({"ERROR"}, "Invalid graph index")
                return {"CANCELLED"}
            path = em_tools.graphml_files[self.file_index].graphml_path
        else:
            path = self.filepath

        # a slot may hold a path relative to the .blend (`//../EM/x.em.json`, the
        # way a dataset folder carries its graph beside its models): the
        # existence is asked of the absolute path, as everything below reads it
        if not path or not os.path.exists(bpy.path.abspath(path)):
            self.report({"ERROR"}, f"em.json file not found: {path}")
            if not bpy.app.background:      # a popup has no window to open in -b
                show_popup_message(context, "File not found",
                                   f"em.json file not found: {path}", "ERROR")
            return {"CANCELLED"}

        # --- import + register in the multigraph -----------------------------
        #
        # CONTAINER (2026-08-13): an em.json holds 1..N graphs plus the project
        # shelf, and a legacy single-graph file is a container-of-one. Every
        # member is registered, so opening a project puts ALL of its graphs in
        # this one Blender scene — which is what a .blend has always been able to
        # hold, arriving now from one file instead of several.
        #
        # The ACTIVE member is the one the panels populate from, because the
        # lists (units, epochs) show one graph at a time; the others are loaded
        # and reachable, exactly as they were when they came from separate files.
        #
        # M1 · the same graph cannot come from two files: the scene keeps one
        # graph per id, and the second file would replace the first one's
        # graph in memory — then «Save» writes it into the wrong file. Refused
        # before anything is loaded, naming the file it is already open from.
        from .. import graph_origins
        target_origin = graph_origins.file_origin(path, abspath=bpy.path.abspath)
        try:
            # the slot being reloaded is not «another file»: its recorded origin
            # may be where the project was before it was moved or copied (a
            # dataset folder handed on), and its own path is the one it names now
            others = [e for i, e in enumerate(em_tools.graphml_files)
                      if i != self.file_index]
            clash = graph_origins.conflicts(
                graph_origins.peek_graph_ids(bpy.path.abspath(path)),
                others, target_origin, abspath=bpy.path.abspath)
        except Exception:  # noqa: BLE001 — unreadable here, the importer says why
            clash = []
        if clash:
            gid0, where = clash[0]
            msg = (f"graph {gid0} is already open from {where.label}: the same "
                   f"graph cannot come from two files (give the copy its own "
                   f"graph id, or close the other one first)")
            self.report({"ERROR"}, msg)
            if not bpy.app.background:      # a popup has no window to open in -b
                show_popup_message(context, "Graph already open", msg, "ERROR")
            return {"CANCELLED"}

        # MICRO EMT-D · D4: a row's 🔄 replaces THAT member only. The file is
        # read whole (the container is one document), and every other graph
        # already in memory — the file's other members and its shelf — is put
        # back as it was, unsaved edits included.
        kept_in_memory = {}
        if self.file_index >= 0:
            _row_gid = em_tools.graphml_files[self.file_index].name
            kept_in_memory = {g: obj for g, obj in multi_graph_manager.graphs.items()
                              if g != _row_gid}
        try:
            container, warnings = import_container_from_emjson(bpy.path.abspath(path))
        except Exception as exc:  # noqa: BLE001
            self.report({"ERROR"}, f"em.json import failed: {exc}")
            if not bpy.app.background:      # a popup has no window to open in -b
                show_popup_message(context, "Import Error", str(exc), "ERROR")
            return {"CANCELLED"}
        if kept_in_memory:
            for g in list(container.graphs):
                if g in kept_in_memory:
                    container.graphs[g] = kept_in_memory[g]
                    multi_graph_manager.graphs[g] = kept_in_memory[g]
            shelf = getattr(container, "shelf", None)
            if shelf is not None and shelf.graph_id in kept_in_memory:
                container.shelf = kept_in_memory[shelf.graph_id]
                multi_graph_manager.graphs[shelf.graph_id] = container.shelf
            print(f"[em.json import] reloaded {_row_gid} only; "
                  f"{sum(1 for g in container.graphs if g != _row_gid)} other "
                  f"graph(s) of the file kept as they are in memory")
        graph_origins.remember(target_origin.path, container)
        # MICRO-PL12 (W9) · the community packages: what the file declares plus
        # what this computer has installed (EMStudio's rule, W6) becomes the
        # container's overlay, so saving declares a package whose types the
        # content uses (profiles.declare); a declared package missing here is
        # said once, and the file opens all the same (SPEC-pacchetto §11.3)
        try:
            from ..community_packages import core as _pk
            _ov, _missing, _probs, _ = _pk.active_overlay(_pk.declared_of(container))
            if _ov is not None:
                container.profiles = _ov
            if _missing:
                self.report({"WARNING"}, "This file uses packages not installed here: "
                            + _pk.missing_line(_missing))
            for _p in _probs:
                print(f"[em.json import] packages: {_p}")
        except Exception as exc:  # noqa: BLE001 — the load goes on without packages
            print(f"[em.json import] WARN community packages: {exc}")

        graph = container.active()
        # the row 🔄 reloads THAT row's graph, not the file's active one
        if self.file_index >= 0:
            row_gid = em_tools.graphml_files[self.file_index].name
            if row_gid in container.graphs:
                graph = container.graphs[row_gid]
        if graph is None and container.shelf is not None:
            # a shelf-only project: readable, and there is nothing to populate
            self.report({"INFO"}, "em.json holds only a shelf — loaded, nothing to draw")
            return {"FINISHED"}
        gid = getattr(graph, "graph_id", None)
        if not gid:
            self.report({"ERROR"}, "Imported graph has no graph_id")
            return {"CANCELLED"}

        # One file entry per member, so the panel lists the project's graphs the
        # way it used to list the files. (The active one is selected below.)
        #
        # MICRO EMT-D · D9: the rows come out in the order of the graphs in the
        # file, the active one included — before, it was added last and the
        # rows read B before A. D2: every row takes ITS graph's code, not only
        # the active one; «Align graphs», the qualified proxy names and «Change
        # the graph's code» read `row.graph_code`, and an empty one made them
        # look for bare names.
        from ..graph_code import adopt_graph_code
        for member_id in container.graph_ids():
            existing = next((f for f in em_tools.graphml_files if f.name == member_id), None)
            if existing is None:
                extra = em_tools.graphml_files.add()
                extra.name = member_id
                extra.graphml_path = path
                if hasattr(extra, "file_format"):
                    extra.file_format = "EMJSON"
                existing = extra
            _record_file_origin(existing, target_origin.path)
            member_code = adopt_graph_code(container.graphs.get(member_id))
            if member_code:
                existing.graph_code = member_code

        # --- find/create the file entry for this graph -----------------------
        entry = None
        for i, f in enumerate(em_tools.graphml_files):
            if f.name == gid:
                entry = f
                em_tools.active_file_index = i
                break
        if entry is None:
            entry = em_tools.graphml_files.add()
            em_tools.active_file_index = len(em_tools.graphml_files) - 1
        entry.name = gid
        entry.graphml_path = path  # the generic "Path" field holds the em.json path
        _record_file_origin(entry, target_origin.path)
        # M2 · a graph from a file: its edits go to no room
        try:
            from ..sync_manager import room_session as _rs
            _rs.activate(gid)
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] room activation skipped: {exc}")
        # G1 · the scene's reference system is the FIRST graph loaded's
        georef = getattr(scene, "em_georef", None)
        if georef is not None and hasattr(georef, "reference_graph") \
                and not georef.reference_graph:
            georef.reference_graph = gid
        if hasattr(entry, "file_format"):
            entry.file_format = "EMJSON"
        # the code the proxies are named by: the STUDY's (E.D., 11 Oct 2026),
        # else the GraphML header's, else the retired em_id — graph_code.py;
        # U4's graph.data['graph_code'] (a graph made from a table) included
        code = adopt_graph_code(graph)
        if code:
            entry.graph_code = code
        # MICRO-PX10 · a space at the end of a name is a typo: it goes (log only)
        try:
            from ..sync_manager.project_files import trim_names_here
            trim_names_here(context, graph, when="load")
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] names not trimmed: {exc}")
        if hasattr(entry, "import_warnings"):
            entry.import_warnings = "\n".join(warnings) if warnings else ""
        # Structured counterpart: the panel groups by `kind` instead of matching
        # message text, and each record names the element it points at. Only the
        # state families have records; the free-form warnings stay strings and
        # the panel falls back to matching for those.
        if hasattr(entry, "import_warning_records"):
            try:
                import json as _json
                from s3dgraphy.api import graph_warnings
                entry.import_warning_records = _json.dumps(graph_warnings(graph))
            except Exception as exc:  # noqa: BLE001
                entry.import_warning_records = ""
                print(f"[em.json import] WARN warning records: {exc}")

        # S6 — version banner: what the document declares (em.json
        # schema_version, S2a) next to what is reading it (EM datamodel).
        try:
            from ..em_setup.version_banner import read_graph_versions
            _v = read_graph_versions(graph)
            entry.emjson_schema_version = _v["emjson_schema"]
            entry.em_datamodel_version = _v["em_datamodel"]
            entry.stratigraph_version = _v["stratigraph"]
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] WARN version banner: {exc}")

        # --- common populate tail (mirrors importer_graphml) -----------------
        clear_lists(context)
        try:
            graph.connect_paradatagroup_propertynode_to_stratigraphic(verbose=False)
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] WARN connect paradata: {exc}")

        strat = em_tools.stratigraphy
        strat.units_index = 0
        em_tools.epochs.list_index = 0

        populate_blender_lists_from_graph(context, graph)
        try:
            update_graph_statistics(context, graph, entry)
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] WARN statistics: {exc}")

        ensure_valid_index(strat.units, "units_index", context, data_object=strat)
        ensure_valid_index(em_tools.epochs.list, "list_index", context,
                           show_popup=False, data_object=em_tools.epochs)

        # The Document Manager reads `scene.doc_list`, synced from
        # em_sources_list — the GraphML import ends the same way. Without it a
        # project opened from an em.json showed an empty Document Manager
        # (measured, MICRO-EMTOOLS-DEV26).
        try:
            from ..document_manager.data import sync_doc_list
            sync_doc_list(context.scene)
        except Exception as exc:  # noqa: BLE001
            print(f"[em.json import] WARN doc_list sync: {exc}")

        # MICRO-EMTOOLS-CONTENITORI · the RM groups the file carries against the
        # scene's containers: rebuilt when the scene has none, compared when it
        # has some — a difference is a line in the Log, never a correction.
        try:
            from ..rm_manager.containers import check_containers_on_open
            check_containers_on_open(context, list(container.graphs.values()))
        except Exception as exc:  # noqa: BLE001 — the load succeeded anyway
            print(f"[em.json import] WARN RM containers check: {exc}")

        # MICRO georiferimento dal grafo · the graph's GeoPositionNode into
        # the scene when the scene is not georeferenced; a difference is shown,
        # never overwritten (georef_manager/graph_sync.on_graph_opened)
        try:
            from ..georef_manager.graph_sync import on_graph_opened
            from ..functions import em_log as _em_log
            on_graph_opened(scene, graph, log=_em_log)
        except Exception as exc:  # noqa: BLE001 — the load succeeded anyway
            print(f"[em.json import] WARN georeferencing from the graph: {exc}")

        # B1 · chi aspettava un grafo dal ponte (EMStudio in Sidecar) lo riceve
        # adesso, senza doversi riconnettere.
        try:
            from ..sync_manager.operators import grafo_caricato
            grafo_caricato(context)
        except Exception as exc:  # noqa: BLE001 — il caricamento è riuscito comunque
            print(f"[em.json import] snapshot push skipped: {exc}")

        # MICRO salva · what the file holds now, to say later when the scene
        # moved away from it (the unsaved mark on the file's name)
        try:
            from ..em_setup.unsaved import mark as _mark_loaded
            _mark_loaded(context, target_origin.path, saved=False)
        except Exception as exc:  # noqa: BLE001 — the load succeeded anyway
            print(f"[em.json import] WARN unsaved mark: {exc}")

        # MICRO-T · the colour schemes the em.json carries: listed in the
        # Visual Manager, and the one the active graph uses applied
        try:
            import json as _json
            from ..visual_manager.file_schemes import read_file, active_for
            section, scheme_warnings = read_file(bpy.path.abspath(path))
            scene.em_file_colour_schemes = _json.dumps(
                {"path": bpy.path.abspath(path), **section}) if section["schemes"] else ""
            for w in scheme_warnings:
                print(f"[em.json import] colour schemes: {w}")
            active_scheme = active_for(section, gid)
            if active_scheme:
                bpy.ops.visual.apply_file_scheme(scheme_name=active_scheme)
        except Exception as exc:  # noqa: BLE001 — the load succeeded anyway
            print(f"[em.json import] WARN colour schemes of the file: {exc}")

        n_warn = len(warnings) if warnings else 0
        n_graphs = len(container.graph_ids())
        project = f"{n_graphs} graphs" if n_graphs > 1 else "1 graph"
        shelf_note = " + shelf" if container.shelf is not None else ""
        self.report({"INFO"},
                    f"Loaded em.json project ({project}{shelf_note}); active "
                    f"'{gid}' — {len(graph.nodes)} nodes, "
                    f"{len(graph.edges)} edges, {n_warn} warning(s)")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(EM_import_emjson)


def unregister():
    bpy.utils.unregister_class(EM_import_emjson)
