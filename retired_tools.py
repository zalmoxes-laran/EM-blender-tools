"""The retired tools: what left EM Tools, where it went, and what a person reads
in its place (MICRO EMT-B, 22 Dec 2026; the mechanism of PX4 § C.0).

The registry IS the living table of the slimming down (brain:
``sistema/handoff/emtools-alleggerimento.md``), in code. Each entry says:

* **state** — ``disabled``: the panel draws only the box below, the operators'
  ``poll`` says no with the same sentence (F3 and scripts read where to go),
  the PropertyGroups stay registered; ``removed``: the code is in
  ``_dead_code/``, out of the registration, and the box stays one release
  more, in the workstation named by ``box_in``;
* **two texts**, English (the source, as the rest of the interface) and
  Italian (through ``bpy.app.translations``, the mechanism of
  ``georef_manager/i18n.py``: whoever asked Blender for Italian reads it);
* **the EMStudio tool** that does the job now, and the **page of the EMStudio
  manual** that says how.

The box has two buttons: «Open in EMStudio» (``em.open_in_emstudio``, which
exists, ``sync_manager/open_in_emstudio.py``) and «How to» (the manual page).

No ``bpy`` at module level: the registry is read by the tests outside Blender
(``tests/test_retired_tools.py``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

#: the EMStudio manual, branch 1.6 (EMStudio-doc, ``docs/how-to/…``)
EMSTUDIO_DOC = "https://docs.extendedmatrix.org/projects/emstudio-doc/en/1.6/"

DISABLED = "disabled"
REMOVED = "removed"


@dataclass(frozen=True)
class RetiredTool:
    key: str
    title: str
    state: str
    since: str
    #: the release in which the box (and, for a disabled tool, the code) goes
    gone_in: str
    text_en: str
    text_it: str
    emstudio_tool: str
    emstudio_doc: str
    panels: Tuple[str, ...]
    operators: Tuple[str, ...]
    #: the workstation whose box says it (MICRO EMT-B: Graph & Time, Model
    #: Workshop, Refinement; EMT-E: Exchange, which was Delivery)
    box_in: str


REGISTRY: Tuple[RetiredTool, ...] = (
    RetiredTool(
        key="proxy_box",
        title="Proxy Box",
        state=REMOVED,
        since="1.6.0",
        gone_in="1.7",
        text_en=("Now in EMStudio: Space ▸ Seven-point box (also Wall from plan, "
                 "From elevation). Every point keeps its document; the paradata "
                 "chain is the same. Alignment will become an extractor of its own "
                 "(coming). To refine here a proxy born in EMStudio just open it: "
                 "it is an object like the others."),
        text_it=("Ora si fa in EMStudio: Spazio 3D ▸ Scatola a sette punti (anche "
                 "Muro da pianta, Dal prospetto). Ogni punto ricorda il suo "
                 "documento, la catena dei paradati è la stessa. L'allineamento "
                 "diventerà un estrattore a sé (in arrivo). Per rifinire qui un "
                 "proxy nato in EMStudio basta aprirlo: è un oggetto come gli altri."),
        emstudio_tool="Space ▸ Seven-point box",
        emstudio_doc=EMSTUDIO_DOC + "how-to/space/seven-point-box.html",
        panels=("PROXYBOX_PT_main_panel",),
        operators=(
            "proxybox.pick_from_selected", "proxybox.link_selected_to_doc",
            "proxybox.search_document", "proxybox.search_point_document",
            "proxybox.clear_document", "proxybox.record_point",
            "proxybox.clear_point", "proxybox.clear_all_points",
            "proxybox.create_proxy_enhanced",
            # the bridge «Point from the graph» drove proxybox.record_point
            "empkg.proxybox_point_from_graph",
        ),
        box_in="EM_PT_ws_refinement",
    ),
    RetiredTool(
        key="surface_areas",
        title="Surface Areas",
        state=REMOVED,
        since="1.6.0",
        gone_in="1.7",
        text_en=("Now in EMStudio: Space ▸ Annotate surface. It cuts the model's "
                 "real triangles, tilesets too. An areal made in EMStudio comes "
                 "back here with «Areale from a graph surface» (below). Contours "
                 "with intended holes are not there yet: draw two areals."),
        text_it=("Ora si fa in EMStudio: Spazio 3D ▸ Annota superficie. Ritaglia i "
                 "triangoli veri del modello, anche sui tileset. Un areale fatto in "
                 "EMStudio torna qui con «Areale da una superficie del grafo» (qui "
                 "sotto). I contorni con buchi voluti non ci sono ancora: disegna "
                 "due areali."),
        emstudio_tool="Space ▸ Annotate surface",
        emstudio_doc=EMSTUDIO_DOC + "how-to/space/annotate-surface.html",
        panels=("VIEW3D_PT_SurfaceAreale", "VIEW3D_PT_SurfaceAreale_Settings"),
        operators=(
            "emtools.draw_surface_areale", "emtools.confirm_areale",
            "emtools.calibrate_benchmark", "emtools.detect_rm_document",
            "emtools.surface_areale_create_doc",
            "emtools.surface_areale_promote_to_rm",
        ),
        box_in="EM_PT_ws_refinement",
    ),
    RetiredTool(
        key="shelf",
        title="Shelf",
        state=DISABLED,
        since="1.6.0",
        gone_in="1.7",
        text_en=("Now in EMStudio: Contents ▸ Shelf. The shelf belongs to the "
                 "project, in its em.json: open the study in EMStudio to keep, "
                 "find and hat its resources. Nothing is lost here: the shelf "
                 "saved in this file stays in it."),
        text_it=("Ora si fa in EMStudio: Contenuti ▸ Scaffale. Lo scaffale è del "
                 "progetto, nel suo em.json: apri lo studio in EMStudio per "
                 "tenere, ritrovare e incappellare le sue risorse. Qui non si "
                 "perde niente: lo scaffale salvato in questo file resta nel file."),
        emstudio_tool="Contents ▸ Shelf",
        emstudio_doc=EMSTUDIO_DOC + "how-to/archive/the-shelf.html",
        panels=("EM_PT_shelf",),
        operators=(
            "em.shelf_set_folder", "em.shelf_scan", "em.shelf_new",
            "em.shelf_save", "em.shelf_load", "em.shelf_remove",
            "em.shelf_adopt_project", "em.shelf_hat",
        ),
        box_in="EM_PT_ws_exchange",
    ),
)


def entry(key: str) -> RetiredTool:
    return next(r for r in REGISTRY if r.key == key)


def for_operator(idname: str) -> Optional[RetiredTool]:
    return next((r for r in REGISTRY if idname in r.operators), None)


def retired_operators() -> Tuple[str, ...]:
    return tuple(op for r in REGISTRY for op in r.operators)


def short_line(r: RetiredTool) -> str:
    """The one line of a disabled operator's ``poll`` (a tooltip is short)."""
    return f"{r.title} is retired: now in EMStudio ({r.emstudio_tool})"


# ── the Italian, through Blender's translations ─────────────────────────────

#: our own context, so a sentence never meets one Blender translates elsewhere
CONTEXT = "EMRetired"

#: the box's fixed words
WORDS = {
    "Now in EMStudio": "Ora in EMStudio",
    "Open in EMStudio": "Apri in EMStudio",
    "How to": "Come si fa",
    "Retired in {since}; this box goes in {gone}": "Ritirato nella {since}; questo riquadro se ne va nella {gone}",
    "Disabled in {since}; removed in {gone}": "Disabilitato nella {since}; tolto nella {gone}",
}


def messages() -> dict:
    """msgid (English) → {locale: text}."""
    out = {en: {"it_IT": it} for en, it in WORDS.items()}
    for r in REGISTRY:
        out[r.text_en] = {"it_IT": r.text_it}
        out[short_line(r)] = {"it_IT": f"{r.title} è ritirato: ora in EMStudio ({r.emstudio_tool})"}
    return out


def blender_dict() -> dict:
    out = {}
    for msgid, by_locale in messages().items():
        for locale, msgstr in by_locale.items():
            out.setdefault(locale, {})[(CONTEXT, msgid)] = msgstr
    return out


def tr(text: str) -> str:
    """``text`` in the interface language (English if translation is off)."""
    try:
        from bpy.app.translations import pgettext_iface  # type: ignore
    except Exception:  # noqa: BLE001 — outside Blender
        return text
    out = pgettext_iface(text, CONTEXT)
    return out or text


def wrap(text: str, width: int = 52):
    """A long sentence as lines a label can hold (labels do not wrap)."""
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    if line:
        lines.append(line)
    return lines


# ── what Blender sees ───────────────────────────────────────────────────────

def draw_box(layout, r: RetiredTool) -> None:
    """The box of one retired tool: title, the sentence, Open in EMStudio and
    How to."""
    box = layout.box()
    head = box.row()
    head.label(text=f"{r.title} · {tr('Now in EMStudio')}", icon='INFO', translate=False)
    col = box.column(align=True)
    col.scale_y = 0.8
    for line in wrap(tr(r.text_en)):
        col.label(text=line, translate=False)
    row = box.row(align=True)
    row.operator("em.open_in_emstudio", text=tr("Open in EMStudio"), icon='WINDOW')
    op = row.operator("wm.url_open", text=tr("How to"), icon='HELP')
    op.url = r.emstudio_doc
    note = (tr("Retired in {since}; this box goes in {gone}") if r.state == REMOVED
            else tr("Disabled in {since}; removed in {gone}"))
    foot = box.row()
    foot.scale_y = 0.7
    foot.label(text=note.format(since=r.since, gone=r.gone_in), translate=False)


def retire_operator(cls, key: str):
    """A disabled tool's operator: its ``poll`` says no, with the sentence.
    The class keeps its idname and its properties (scripts read it, F3 lists
    it greyed out with the reason)."""
    r = entry(key)
    line = short_line(r)

    def poll(klass, context):
        klass.poll_message_set(tr(line))
        return False

    cls.poll = classmethod(poll)
    return cls


def register():
    import bpy  # type: ignore
    try:
        bpy.app.translations.unregister(__name__)
    except Exception:  # noqa: BLE001 — not registered yet
        pass
    bpy.app.translations.register(__name__, blender_dict())


def unregister():
    import bpy  # type: ignore
    try:
        bpy.app.translations.unregister(__name__)
    except Exception:  # noqa: BLE001
        pass
