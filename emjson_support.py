"""
.em.json support for EM tools (Blender add-on) — wiring entry point.

Added 2026-07-11 as the propagation hook of the .em.json v1 freeze
(s3Dgraphy: exporter/emjson_exporter.py, importer/emjson_importer.py;
format decision record in the EMStudio repository, docs/emjson-v1-draft.md).

Migration plan (EM tools 1.6):
  * import: offer .em.json alongside GraphML in the import operator;
    GraphML remains the legacy one-way path until EMStudio replaces yEd;
  * export: the Heriverse export switches to .em.json (flat graph
    section); the bucketed JSON payload remains available as legacy
    during the Heriverse 1.5.x transition;
  * the UI operators should call the two functions below — no other
    part of the add-on needs to know the format.

This module deliberately contains no Blender/bpy imports so it can be
unit-tested outside Blender.
"""

from __future__ import annotations

from typing import List, Tuple


def export_graph_to_emjson(graph, output_path: str, layout: dict | None = None) -> str:
    """Serialize an s3dgraphy Graph to .em.json v1. Returns the written path."""
    from s3dgraphy.exporter.emjson_exporter import export_emjson
    return export_emjson(graph, output_path, layout=layout)


def graph_to_emjson_dict(graph, layout: dict | None = None) -> dict:
    """Serialize an s3dgraphy Graph to an in-memory .em.json v1 doc (dict).

    Same content as ``export_graph_to_emjson`` but returned instead of written
    — used by the live-sync snapshot channel (ADR-002) to send the host's
    graph to a connecting client without touching disk."""
    from s3dgraphy.exporter.emjson_exporter import build_emjson
    return build_emjson(graph, layout=layout)


# ── the em.json CONTAINER (2026-08-13) ──────────────────────────────────────
#
# An em.json is always a CONTAINER: `{"graphs": {...}}`, 1..N study graphs plus
# the project shelf. A single graph is a container-of-one, and every file written
# before today is the legacy single-graph shape — both are read.
#
# For EM tools this changes two gestures:
#   * OPENING loads every graph of the project into the one Blender scene (which
#     is what the .blend already did with several files — now they arrive from
#     ONE file);
#   * SAVING writes every registered graph into that one file, instead of one
#     graph per file.
#
# Importing a GraphML keeps its meaning and gains one: it ADDS a graph-member to
# the open project rather than replacing it — the same semantics as EMStudio, so
# the two tools do not disagree about what an import is.


def import_container_from_emjson(filepath: str, *, replace: bool = False):
    """Load a whole project into the multigraph manager.

    Returns ``(container, warnings)``. `replace=True` is "open this project"
    (the manager is cleared first); the default ADDS, which is the offline
    "integrate later" and the less expensive mistake — losing what is already
    loaded costs more than having one graph too many.
    """
    from s3dgraphy.multigraph.multigraph import multi_graph_manager
    container, warnings = multi_graph_manager.load_container(filepath, replace=replace)
    warnings = list(warnings or []) + repair_prepared_versions(container, filepath)
    return container, warnings


def repair_prepared_versions(container, filepath: str) -> List[str]:
    """MICRO-VERSIONE-CONTENITORE (E.D. 30 Oct 2026) · the versions «Prepare
    for a use» wrote before: a container's version gets the container's hat
    (``has_linked_resource``), an absolute url inside the project becomes
    relative to the em.json's folder — in memory; the file changes when it is
    saved. → one line per graph mended (said, never silent)."""
    import os
    try:
        from s3dgraphy.project_tree import find_project_root
        from .sync_manager.prepare_diagnosis import repair_container_versions
    except ImportError:
        return []
    emjson_dir = os.path.dirname(os.path.abspath(filepath))
    root = find_project_root(filepath) or emjson_dir
    out: List[str] = []
    for gid, graph in (getattr(container, "graphs", None) or {}).items():
        try:
            r = repair_container_versions(graph, emjson_dir, root)
        except Exception as exc:  # noqa: BLE001 — a repair never stops an opening
            out.append(f"{gid}: the prepared versions could not be checked ({exc})")
            continue
        if r["linked"] or r["relative"]:
            out.append(f"{gid}: {len(r['linked'])} container version(s) linked to their container, "
                       f"{len(r['relative'])} url(s) made relative to the em.json — save to keep it")
    return out


def export_container_to_emjson(output_path: str, *, active_graph_id=None) -> str:
    """Write EVERY registered graph (plus the shelf) into ONE container file.

    This is the change of substance for EM tools: a .blend that holds four
    graphs used to export four files, and the project was only in somebody's
    head. Now the project is a file.
    """
    from s3dgraphy.multigraph.multigraph import multi_graph_manager
    written = multi_graph_manager.save_container(output_path,
                                                 active_graph_id=active_graph_id)
    try:            # Q4 · every graph is in the file now: no version is unsaved
        from .sync_manager.asset_versions import mark_saved
        mark_saved()
    except ImportError:
        pass
    return written


def merge_container_from_emjson(filepath: str, *, move_data: bool = True):
    """Take another project's graphs into the loaded one — add + merge-by-UUID.

    ``move_data=False`` reads the document AS IT IS (MICRO EMT-L): a room's
    document is what the room holds, and what goes back to it is a delta on
    its nodes. The room converts its own older data, not each who enters. A
    file (the default) is converted, as every file opened from the disk.

    Returns ``(report, warnings)``. DECLARED LIMIT: additive, not conflict
    resolution; `report.merged_nodes` is exactly the set where a divergent edit
    could have been overwritten, and it is the number to look at before trusting
    the result.
    """
    import json
    import os

    from s3dgraphy.api import merge_containers
    from s3dgraphy.container import Container, is_shelf_member, parse_container
    from s3dgraphy.multigraph.multigraph import multi_graph_manager

    with open(filepath, encoding="utf-8") as fh:
        doc = json.load(fh)
    incoming, warnings = parse_container(
        doc, project_root=os.path.dirname(os.path.abspath(filepath)), move_data=move_data)
    graphs, shelf = {}, None
    for graph_id, graph in multi_graph_manager.graphs.items():
        if is_shelf_member(graph):
            shelf = graph
        else:
            graphs[graph_id] = graph
    current = Container(graphs=graphs, shelf=shelf)
    report = merge_containers(current, incoming)
    # the manager is the scene's registry: whatever the merge produced is what
    # the scene must now hold
    for graph_id, graph in current.graphs.items():
        multi_graph_manager.graphs[graph_id] = graph
    if current.shelf is not None:
        multi_graph_manager.graphs[current.shelf.graph_id] = current.shelf
    # the arrangement they came with: not drawn here, kept for a copy on disk
    from .graph_origins import remember_layout
    for graph_id in incoming.graphs:
        remember_layout(graph_id, incoming.layouts.get(graph_id))
    return report, warnings


def is_container_file(filepath: str) -> bool:
    """Does this file carry several graphs? Read the marker, not the extension."""
    import json

    from s3dgraphy.container import is_container
    try:
        with open(filepath, encoding="utf-8") as fh:
            return is_container(json.load(fh))
    except Exception:
        return False


def import_graph_from_emjson(filepath: str) -> Tuple[object, List[str]]:
    """Load a .em.json file into ONE s3dgraphy Graph — the ACTIVE one.

    Returns (graph, warnings). Unknown node types degrade to base nodes with a
    warning instead of failing (forward compatibility).

    For a CONTAINER this returns the active member and says so in the warnings;
    the whole project comes from :func:`import_container_from_emjson`. Keeping
    the two apart is deliberate — handing back one graph out of four to a caller
    who does not know there are four is how data goes missing.
    """
    from s3dgraphy.importer.emjson_importer import import_emjson
    return import_emjson(filepath)
