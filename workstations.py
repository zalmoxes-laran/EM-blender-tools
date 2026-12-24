"""The four workstations of the tab EM (MICRO EMT-B, E.D. 22 Dec 2026).

One tab, «EM», four panels of the first level, in the order of the work:

1. **Graph & Time** — open the graph and choose the time, then model: the Data
   Tree (with where you work, Import and the conflict warning), Stratigraphy,
   Epochs, CronoFilter, Activities, Paradata, the Visual Manager (with the 3D
   readings), The graph. Open when Blender starts.
2. **Model Workshop** — the source-based representation model, to produce:
   RM, Asset versions (LOD, tileset), Proxy to RM Projection (experimental),
   Georeferencing.
3. **Refinement** — what only Blender does well: Offset proxy, RMDoc,
   Anastylosis, Document Manager (as it is: simplified in a second round).
4. **Exchange** («Lo scambio», MICRO EMT-E, E.D. 22 Dec 2026; was Delivery) —
   the boundary of Blender, in and out: the link with EMStudio (Write proxy
   files…, Send to EMStudio), the room (enter, leave, Bring into the room),
   Files (with the cache on disk), the Shelf beside them, Project storage, the
   Publication Deck, the exports (also in EM ▸ Export). «Delivery» said one
   direction only; Files and Project storage are input/output and left the
   workshop for here.

Today's panels are their children (``bl_parent_id``): no operator changed name
or behaviour. The tab «EM Scene» (its heads Contents and Space,
``_dead_code/scene_spaces.py``) is gone: everything it held is here.

The workstations are registered FIRST, before ``em_setup`` (the Data Tree is a
child of Graph & Time, and a parent must exist first).

The Italian names come through Blender's translations (the mechanism of
``georef_manager/i18n.py``), in the context of panel labels (``*``).
"""

import bpy  # type: ignore

GRAPH_TIME = "EM_PT_ws_graph_time"
MODEL_WORKSHOP = "EM_PT_ws_model_workshop"
REFINEMENT = "EM_PT_ws_refinement"
#: EMT-E (E.D. 22 Dec 2026): the fourth workstation was «Delivery»
EXCHANGE = "EM_PT_ws_exchange"

#: the four, in order: (idname, label, Italian, icon, subtitle)
WORKSTATIONS = (
    (GRAPH_TIME, "Graph & Time", "Il grafo e il tempo", "NODETREE",
     "Look at the graph while you model"),
    (MODEL_WORKSHOP, "Model Workshop", "L'officina del modello", "MESH_DATA",
     "The source-based representation model"),
    (REFINEMENT, "Refinement", "La rifinitura", "MODIFIER",
     "What only Blender does well"),
    (EXCHANGE, "Exchange", "Lo scambio", "ARROW_LEFTRIGHT",
     "In and out: EMStudio, the room, the files"),
)

#: the sentences of the panels (labels translate in context «*»)
MESSAGES = {label: {"it_IT": it} for _i, label, it, _ic, _s in WORKSTATIONS}
MESSAGES.update({
    "Look at the graph while you model": {"it_IT": "Guardare il grafo mentre si modella"},
    "The source-based representation model": {"it_IT": "Il modello di rappresentazione fondato sulle fonti"},
    "What only Blender does well": {"it_IT": "Ciò che solo Blender fa bene"},
    "In and out: EMStudio, the room, the files": {"it_IT": "Dentro e fuori: EMStudio, la stanza, i file"},
    "Proxies to EMStudio": {"it_IT": "I proxy a EMStudio"},
    "EMStudio (sidecar)": {"it_IT": "EMStudio (sidecar)"},
    "Room": {"it_IT": "La stanza"},
    "Exports": {"it_IT": "Gli export"},
    "Also in EM ▸ Export (the header menu)": {"it_IT": "Anche in EM ▸ Export (il menu di testata)"},
    "Send to EMStudio needs EMStudio connected (Where you work)": {
        "it_IT": "«Send to EMStudio» vuole EMStudio collegato (Where you work)"},
    "experimental": {"it_IT": "sperimentale"},
    "Now in EMStudio": {"it_IT": "Ora in EMStudio"},
    "On the model": {"it_IT": "Sul modello"},
})


def blender_dict() -> dict:
    out = {}
    for msgid, by_locale in MESSAGES.items():
        for locale, msgstr in by_locale.items():
            out.setdefault(locale, {})[("*", msgid)] = msgstr
    return out


def _subtitle(layout, text):
    row = layout.row()
    row.scale_y = 0.7
    row.label(text=text)


class EM_PT_ws_graph_time(bpy.types.Panel):
    """Look at the graph while you model"""
    bl_idname = "EM_PT_ws_graph_time"
    bl_label = "Graph & Time"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_order = 1
    #: the only workstation open at start

    def draw_header(self, context):
        self.layout.label(text="", icon="NODETREE")

    def draw(self, context):
        _subtitle(self.layout, "Look at the graph while you model")


class EM_PT_ws_model_workshop(bpy.types.Panel):
    """The source-based representation model"""
    bl_idname = "EM_PT_ws_model_workshop"
    bl_label = "Model Workshop"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="MESH_DATA")

    def draw(self, context):
        _subtitle(self.layout, "The source-based representation model")
        # EMT-F · the models of the open study (one EMStudio sent, or any):
        # those on this disk come into the scene; nothing is downloaded
        try:
            from .sync_manager.study_offer import draw_models
            draw_models(self.layout, context)
        except Exception as exc:  # noqa: BLE001 — a box never breaks the panel
            self.layout.label(text=f"Models unavailable: {exc}"[:80], icon="ERROR")


class EM_PT_ws_refinement(bpy.types.Panel):
    """What only Blender does well"""
    bl_idname = "EM_PT_ws_refinement"
    bl_label = "Refinement"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_order = 3
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="MODIFIER")

    def draw(self, context):
        _subtitle(self.layout, "What only Blender does well")


def _draw_areale_bridge(layout, context):
    """Under the box of Surface Areas: the way an areal made in EMStudio
    comes back (``empkg.areale_from_graph``, MICRO-PL12): the target model
    and the command. Its only button was in the Surface Areas panel, now in
    ``_dead_code``; without this row the bridge would be reachable from F3
    only, and its poll wants a target RM nobody could set."""
    settings = getattr(context.scene.em_tools, "surface_areale", None)
    if settings is None:
        return
    box = layout.box()
    row = box.row(align=True)
    row.prop(settings, "target_rm", text="On the model")
    sub = box.row(align=True)
    sub.prop(settings, "linked_us_name", text="Unit")
    box.operator("empkg.areale_from_graph", icon="NODETREE")


class EM_PT_retired_in_refinement(bpy.types.Panel):
    """Proxy Box and Surface Areas left for EMStudio: the boxes that say so,
    for one release (the registry ``retired_tools``)"""
    bl_idname = "EM_PT_retired_in_refinement"
    bl_label = "Now in EMStudio"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_refinement"
    bl_order = 9

    def draw_header(self, context):
        self.layout.label(text="", icon="INFO")

    def draw(self, context):
        from . import retired_tools as rt
        for r in rt.REGISTRY:
            if r.box_in != REFINEMENT or r.state != rt.REMOVED:
                continue
            rt.draw_box(self.layout, r)
            if r.key == "surface_areas":
                _draw_areale_bridge(self.layout, context)


def _draw_proxies(layout, context):
    """The proxies Blender holds, to EMStudio: the two commands that were on
    the Stratigraphy toolbar (E.D. 23 Oct 2026, MICRO-PX8), same operators."""
    box = layout.box()
    box.label(text="EMStudio (sidecar)", icon="LINKED")
    row = box.row(align=True)
    row.enabled = context.scene.em_tools.active_file_index >= 0
    row.operator("em.proxies_write_files", text="Write proxy files…", icon="EXPORT")
    running = False
    try:
        from .sync_manager.operators import is_running
        running = is_running()
    except Exception:  # noqa: BLE001
        pass
    send = row.row(align=True)
    send.enabled = running
    send.operator("em.proxies_send_to_emstudio", text="Send to EMStudio", icon="LINKED")
    if not running:
        _subtitle(box, "Send to EMStudio needs EMStudio connected (Where you work)")


def _draw_room(layout, context):
    """The room: where you work (the chip of the Data Tree, the same
    operator) and the commands of the place you are in — `draw_place_commands`,
    the same source as EM ▸ Mode (Create a collaborative room…, Sync the
    scene…, Open in EMStudio, Log…)."""
    box = layout.box()
    box.label(text="Room", icon="COMMUNITY")
    try:
        from .sync_manager import panel as where_panel
        where_panel.draw_mode_row(box, context)
        where_panel.draw_place_commands(box.column(align=True), context)
    except Exception as exc:  # noqa: BLE001 — a box never breaks the panel
        box.label(text=f"Room unavailable: {exc}"[:80], icon="ERROR")


class EM_PT_ws_exchange(bpy.types.Panel):
    """In and out: EMStudio, the room, the files (MICRO EMT-E: was Delivery).

    Its own body draws the link with EMStudio and the room; its children
    follow, in order: Files (1), Shelf (2), Project storage (3), Publication
    Deck (4), Exports (9, the last)."""
    bl_idname = "EM_PT_ws_exchange"
    bl_label = "Exchange"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_order = 4
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="ARROW_LEFTRIGHT")

    def draw(self, context):
        layout = self.layout
        _subtitle(layout, "In and out: EMStudio, the room, the files")
        _draw_proxies(layout, context)
        _draw_room(layout, context)


def _draw_exports(layout, context):
    """The exports: the dialogs of EM ▸ Export (CSV, RDF, PyArchInit,
    statistics), the same menu, reachable here too."""
    if hasattr(bpy.types, "EM_MT_export"):
        layout.menu_contents("EM_MT_export")
    _subtitle(layout, "Also in EM ▸ Export (the header menu)")


class EM_PT_exchange_exports(bpy.types.Panel):
    """The exports, the last of Exchange (after the Publication Deck): a
    child panel, so that they come after Files, Project storage and the deck
    (a workstation's own body is drawn before its children)."""
    bl_idname = "EM_PT_exchange_exports"
    bl_label = "Exports"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_exchange"
    bl_order = 9
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="EXPORT")

    def draw(self, context):
        _draw_exports(self.layout, context)


CLASSES = (EM_PT_ws_graph_time, EM_PT_ws_model_workshop,
           EM_PT_ws_refinement, EM_PT_ws_exchange,
           EM_PT_retired_in_refinement, EM_PT_exchange_exports)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    try:
        bpy.app.translations.unregister(__name__)
    except Exception:  # noqa: BLE001 — not registered yet
        pass
    bpy.app.translations.register(__name__, blender_dict())


def unregister():
    try:
        bpy.app.translations.unregister(__name__)
    except Exception:  # noqa: BLE001
        pass
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:  # noqa: BLE001
            pass
