"""The settings of the retired Proxy Box (MICRO EMT-B, E.D. 22 Dec 2026).

The Proxy Box left EM Tools for EMStudio's «Seven-point box»
(``_dead_code/proxy_box_creator/``; the registry ``retired_tools``). Its two
PropertyGroups, ``ProxyBoxSettings`` and ``ProxyBoxPointSettings``
(``scene.em_tools.proxy_box``), stay registered by :mod:`em_props` for this
version, so a .blend that carries them opens without losing anything; they go
in 1.7. This was ``proxy_box_creator/data.py``, moved unchanged but for two
imports (the RM test now from ``areale_engine.postprocess``; the extractor
numbering, which lived in the retired operators, is gone).

What follows is its original description.

Data structures for the Proxy Box Creator (DP-47 / DP-07 flow).

The ProxyBox Creator is anchored on a DocumentNode (Step 1); the seven
measurement points (Step 2) then inherit that document by default, so
the extractors end up chained to a single source. The proxy name is
derived from the active Stratigraphic Unit at Create time — it is not
stored on the settings.
"""

import bpy  # type: ignore
from bpy.props import (  # type: ignore
    StringProperty,
    BoolProperty,
    FloatVectorProperty,
    CollectionProperty,
    EnumProperty,
    PointerProperty,
)
from bpy.types import PropertyGroup  # type: ignore


def _on_target_mesh_update(self, context):
    """Resolve the linked Document automatically when the user picks a
    target mesh. Walks ``scene.rm_list`` → ``scene.rm_containers`` (or
    the graph's ``has_representation_model`` edges) using the same
    fallback chain as Surface Areas, so the Document badge in the UI
    fills itself without an extra click.

    Silently no-ops when the mesh isn't an RM or no Document is
    linked — the user can still fall back to ``pick_from_selected`` /
    ``search_document`` to set the anchor manually.
    """
    obj = self.target_mesh
    scene = context.scene
    if obj is None:
        return
    try:
        from .areale_engine.postprocess import (
            is_mesh_an_rm, find_rm_document)
        from s3dgraphy import get_graph
    except Exception:
        return

    is_rm, _rm_item = is_mesh_an_rm(obj, scene)
    if not is_rm:
        return

    em_tools = scene.em_tools
    if em_tools.active_file_index < 0 or not em_tools.graphml_files:
        return
    graph_info = em_tools.graphml_files[em_tools.active_file_index]
    graph = get_graph(graph_info.name)
    if graph is None:
        return

    doc_node = find_rm_document(scene, graph, obj)
    if doc_node is None:
        return
    self.document_node_id = doc_node.node_id
    self.document_node_name = doc_node.name
    _retro_propagate_anchor_to_points(self, context)


def _retro_propagate_anchor_to_points(self, context):
    """Fill ``source_document`` / ``source_document_id`` on every
    already-recorded point that still has them empty, using the
    Step-1 anchor. Also computes the per-point ``extractor_id`` for
    those points so the user does not have to re-Record them after
    the anchor is set.

    No-ops when ``propagate_doc_to_points`` is off or no anchor is
    set yet — both are user-controlled and we honour those choices.
    """
    if not getattr(self, "propagate_doc_to_points", False):
        return
    doc_id = (self.document_node_id or "").strip()
    doc_name = (self.document_node_name or "").strip()
    if not doc_id or not doc_name:
        return
    # EMT-B · the Proxy Box is retired (``_dead_code/proxy_box_creator/``):
    # its operators, which computed the extractor ids, are gone. The settings
    # stay registered for the .blend files; nothing edits them any more.
    return


def _on_propagate_toggle(self, context):
    """When the user enables ``propagate_doc_to_points`` mid-flow,
    backfill recorded points that are missing the document/extractor
    paradata. Turning it off does *not* clear existing values — the
    user might want to keep them for a partial run.
    """
    if self.propagate_doc_to_points:
        _retro_propagate_anchor_to_points(self, context)


def _on_anchor_doc_id_update(self, context):
    """Update callback bound to ``document_node_id``. Retro-propagates
    the new anchor onto recorded points missing it (subject to the
    propagate toggle), so the Create gating doesn't refuse a run with
    points that were recorded before the user set the anchor.
    """
    _retro_propagate_anchor_to_points(self, context)


# ══════════════════════════════════════════════════════════════════════
# ``target_us_name`` is computed: it always reflects the Stratigraphy
# Manager's currently-active unit, and writing to it updates
# ``strat.units_index``. This gives us bidirectional sync between the
# ProxyBox panel's ``prop_search`` and the Stratigraphy Manager UI
# without any update callbacks or sentinels — prop_search reads via
# the getter and writes via the setter, and changes made elsewhere
# (Stratigraphy Manager UIList click, auto-selection on import, etc.)
# are picked up on the next draw.
# ══════════════════════════════════════════════════════════════════════


def _get_target_us_name(self):
    scene = self.id_data
    try:
        strat = scene.em_tools.stratigraphy
        if strat.units and 0 <= strat.units_index < len(strat.units):
            return strat.units[strat.units_index].name or ""
    except Exception:
        pass
    return ""


def _set_target_us_name(self, value):
    scene = self.id_data
    if not value:
        return
    try:
        strat = scene.em_tools.stratigraphy
        for i, u in enumerate(strat.units):
            if u.name == value:
                if strat.units_index != i:
                    strat.units_index = i
                return
    except Exception:
        pass


class ProxyBoxPointSettings(PropertyGroup):
    """Per-point state for one of the seven measurement points."""

    position: FloatVectorProperty(
        name="Position",
        description="3D coordinates of this point",
        subtype='XYZ',
        default=(0.0, 0.0, 0.0),
        precision=4,
    )  # type: ignore

    is_recorded: BoolProperty(
        name="Is Recorded",
        description="Whether this point has been recorded",
        default=False,
    )  # type: ignore

    point_type: StringProperty(
        name="Point Type",
        description="Semantic type of this point",
        default="",
    )  # type: ignore

    # Document and extractor bookkeeping (per-point override; populated
    # automatically from ``ProxyBoxSettings.document_node_{id,name}``
    # on Record when ``propagate_doc_to_points`` is True).
    #
    # ``source_document_id`` is the authoritative UUID: Create uses it
    # to resolve the exact anchor DocumentNode in the graph, avoiding
    # name collisions when multiple documents share the same display
    # name (e.g. a legacy "D.01" + a freshly-created "D.01" elsewhere
    # in the paradata chain).
    source_document: StringProperty(
        name="Source Document",
        description="Document display name (e.g. D.10) — used for UI. "
                    "The Create flow resolves the actual node via "
                    "``source_document_id`` (UUID) instead to dodge "
                    "name collisions.",
        default="",
    )  # type: ignore

    source_document_id: StringProperty(
        name="Source Document Node ID",
        description="UUID of the DocumentNode this point was extracted "
                    "from — authoritative for graph lookups.",
        default="",
    )  # type: ignore

    source_document_name: StringProperty(
        name="Source Document Name",
        description="Display name of the source document",
        default="",
    )  # type: ignore

    # MICRO-PL12 (G14) · the extractor of the graph this point was READ from
    # («Point from the graph»): EMStudio's chain or another EM Tools point.
    # Create still writes EM Tools' own extractor (writing the chain is 1.7)
    # and names this one in its ``read_from``.
    graph_extractor_id: StringProperty(
        name="Read from",
        description="The extractor of the graph this point's position was read from",
        default="",
    )  # type: ignore

    extractor_id: StringProperty(
        name="Extractor Node ID",
        description="Display name of the extractor node created for "
                    "this point (e.g., D.10.11).",
        default="",
    )  # type: ignore


class ProxyBoxSettings(PropertyGroup):
    """Top-level Proxy Box Creator state.

    Organised around the two-step flow:

    - Step 1 anchor Document → ``document_node_id`` / ``document_node_name``,
      optionally propagated to each point via ``propagate_doc_to_points``.
    - Step 2 measurement points → :class:`ProxyBoxPointSettings` collection.
    """

    # ── Step 2: 7 measurement points ─────────────────────────────────
    points: CollectionProperty(
        type=ProxyBoxPointSettings,
        name="Measurement Points",
    )  # type: ignore

    # ── Step 1: Mesh → RM → Document chain ───────────────────────────
    # Mirrors the Surface Areas flow: the user picks a target mesh
    # and the linked Document is auto-resolved via the
    # ``mesh → RM container → DocumentNode`` chain. The pick_from_selected
    # / search_document operators remain available as fallbacks.
    target_mesh: PointerProperty(
        type=bpy.types.Object,
        name="Target Mesh",
        description="Mesh used to seed the extraction chain — the linked "
                    "Document and RM are resolved automatically",
        update=lambda self, context: _on_target_mesh_update(self, context),
    )  # type: ignore

    document_node_id: StringProperty(
        name="Document node id",
        description="UUID of the DocumentNode chosen as the Step-1 anchor",
        default="",
        update=lambda self, context: _on_anchor_doc_id_update(self, context),
    )  # type: ignore

    document_node_name: StringProperty(
        name="Document name",
        description="Display name (e.g. D.10) of the Step-1 anchor document",
        default="",
    )  # type: ignore

    propagate_doc_to_points: BoolProperty(
        name="Propagate to all 7 points",
        description="Automatically inherit the Step-1 document on every "
                    "recorded point (Record fills source_document and "
                    "extractor_id). When off, each point keeps its own "
                    "document picker.",
        default=True,
        update=lambda self, context: _on_propagate_toggle(self, context),
    )  # type: ignore

    # Transient state for the Step 1 document picker dialog.
    pending_doc_search: StringProperty(
        name="Document",
        description="Document chosen in the Step-1 picker dialog",
        default="",
    )  # type: ignore

    # ── Parameters ───────────────────────────────────────────────────
    pivot_location: EnumProperty(
        name="Pivot Location",
        description="Location of the proxy mesh's pivot point",
        items=[
            ('BOTTOM', "Bottom", "Pivot at the bottom face (min Z)"),
            ('CENTER', "Center", "Pivot at geometric center"),
            ('TOP', "Top", "Pivot at the top face (max Z)"),
        ],
        default='BOTTOM',
    )  # type: ignore

    use_proxy_collection: BoolProperty(
        name="Use Proxy Collection",
        description="Place the created proxy in the 'Proxy' collection. "
                    "If disabled, uses the active collection.",
        default=True,
    )  # type: ignore

    # Persist the paradata chain to the graph's em.json immediately after
    # Create. Default True because the Create operator produces a
    # non-trivial chain (US + PropertyNode + up to 7 Extractors +
    # Combiner + has_representation_model edge) and losing it to a
    # Blender crash is expensive. G1: never a GraphML.
    persist_after_create: BoolProperty(
        name="Save the graph immediately",
        description="Persist the paradata chain to the graph's em.json "
                    "right after Create (in a room it is already there). "
                    "Recommended: the proxy creates a lot of new "
                    "nodes/edges and keeping them only in memory means a "
                    "crash throws them away.",
        default=True,
    )  # type: ignore

    show_chain_summary: BoolProperty(
        name="Show Chain Summary",
        description="Toggle the narrative summary of the paradata "
                    "chain that will be created on Create.",
        default=False,
    )  # type: ignore

    # Active US — bound bidirectionally to
    # ``em_tools.stratigraphy.units_index`` via the module-level
    # get/set callbacks. Reading always yields the currently-active
    # unit's name (kept fresh whenever the Stratigraphy Manager
    # changes selection); writing via ``prop_search`` picks the unit
    # with the matching name and updates ``units_index`` in place. No
    # drift: there is no backing storage here, so the panel is always
    # showing the single authoritative value.
    target_us_name: StringProperty(
        name="Active US",
        description="Stratigraphic Unit this proxy belongs to; also "
                    "used as the proxy mesh name. Bidirectionally "
                    "linked to the Stratigraphy Manager's active US.",
        get=_get_target_us_name,
        set=_set_target_us_name,
    )  # type: ignore

    # ── Combiner bookkeeping (auto-populated on Create) ──────────────
    # The inline "Create new US" branch used to live here (``create_new_us``
    # toggle + new_us_type / new_us_name / new_us_epoch / new_us_activity
    # / share_numbering_across_types). It has been removed — the "+"
    # button in the Active US row of ``proxy_box_creator/ui.py`` now
    # launches the shared ``strat.add_us`` dialog instead, and the
    # newly-created US becomes the active one automatically (via
    # ``target_us_name``'s computed property).
    combiner_id: StringProperty(
        name="Combiner ID",
        description="ID of the combiner node that will be created "
                    "(e.g., C.10)",
        default="",
    )  # type: ignore


# PropertyGroup registration is handled centrally in :mod:`em_props`.
classes: list = []


def register() -> None:
    for cls in classes:
        try:
            bpy.utils.register_class(cls)
        except ValueError as e:
            print(f"[proxy_box/data] Warning: Could not register "
                  f"{cls.__name__}: {e}")


def unregister() -> None:
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass


if __name__ == "__main__":
    register()
