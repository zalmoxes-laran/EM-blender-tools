'''
Micro-pannello Georeferencing in EMTools.

Mostra:
- campi editabili EPSG + shift_x/y/z + azimut (rotation)
- spie semaforiche per BGIS e 3DSC (verde/giallo/grigio/rosso)
- pulsanti Import/Export shift.txt, Sync all, Pull, Push to GeoNode
- sezione Advanced con toggle move_objects / sync_lat_lon

Regola spie (senza reprojection in scope 1.6):
- grigio  : addon non installato
- giallo  : addon installato ma valori divergenti da scene.em_georef
- verde   : addon installato e valori coincidenti
- rosso   : addon presente ma stato incoerente (es. EPSG impostato a
            'NotSet' con shift non-zero)
'''

from __future__ import annotations

import bpy
from bpy.types import Panel

from . import bgis_adapter, crs_check, dsc_adapter, graph_sync, propagation
from .i18n import tr


# Tolleranza numerica per considerare "uguali" due valori di shift.
# 1 mm (1e-3) è abbondantemente sotto ogni significato archeologico
# quando gli shift tipici sono dell'ordine di 1e5-1e6.
_SHIFT_TOLERANCE = 1e-3


def _compare_state(ref: dict, state: dict | None) -> str:
    '''Ritorna lo stato semaforico confrontando EMTools vs addon.

    Stati:
      grey   : addon non installato
      yellow : addon installato ma senza dati (nessun CRS / origin non set)
      red    : addon installato con dati divergenti da EMTools
      green  : addon installato e dati coincidenti con EMTools
    '''
    if state is None:
        return 'grey'

    epsg_state = (state.get('epsg') or '').strip() if state.get('epsg') else ''
    has_origin_state = any(
        state.get(k) is not None for k in ('shift_x', 'shift_y', 'shift_z')
    )

    if not epsg_state and not has_origin_state:
        return 'yellow'

    epsg_ref = (ref.get('epsg') or '').strip()

    if epsg_ref and epsg_state and epsg_state != epsg_ref:
        return 'red'
    if epsg_ref and not epsg_state:
        return 'red'

    for key in ('shift_x', 'shift_y', 'shift_z'):
        r = ref.get(key)
        s = state.get(key)
        if r is None or s is None:
            continue
        # 3DSC keeps the shift in 32-bit floats: equal at that precision is equal
        if abs(float(r) - float(s)) > _SHIFT_TOLERANCE \
                and graph_sync._f32(r) != graph_sync._f32(s):
            return 'red'

    return 'green'


_DOT_ICON = {
    'green': 'NODE_SOCKET_SHADER',
    'yellow': 'NODE_SOCKET_RGBA',
    'red': 'NODE_SOCKET_MATRIX',
    'grey': 'NODE_SOCKET_MENU',
}

_TOOLTIP_BGIS_MISSING = (
    "BlenderGIS not installed. When present, provides: scene CRS "
    "management, projected origin handling, CRS transforms (needs "
    "PyProj for non-UTM CRS)."
)
_TOOLTIP_DSC_MISSING = (
    "3D Survey Collection not installed. When present, provides: "
    "georeferenced DXF/point import, Cesium 3D Tiles export, "
    "shift.txt bidirectional sync."
)


class EM_PT_georef(Panel):
    bl_label = "Georeferencing"
    bl_idname = "EM_PT_georef"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_model_workshop"  # EMT-B: the workstation
    bl_order = 6
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        g = scene.em_georef

        sx, sy, sz = graph_sync.exact_shift(g)
        ref = {
            'epsg': g.epsg,
            'shift_x': sx,
            'shift_y': sy,
            'shift_z': sz,
        }

        bgis_state = bgis_adapter.read_state(scene) if bgis_adapter.is_available() else None
        dsc_state = dsc_adapter.read_state(scene) if dsc_adapter.is_available() else None

        bgis_status = _compare_state(ref, bgis_state)
        dsc_status = _compare_state(ref, dsc_state)

        # --- Editable fields ---
        col = layout.column(align=True)
        col.prop(g, "epsg", text="EPSG")
        # through our catalogue: «Shift X» is also Blender's Shift key
        col.prop(g, "shift_x", text=tr("Shift X"), translate=False)
        col.prop(g, "shift_y", text=tr("Shift Y"), translate=False)
        col.prop(g, "shift_z", text=tr("Shift Z"), translate=False)
        # The azimuth sits slightly apart from the shift: the shift is WHERE the
        # scene origin is, the azimuth is WHICH WAY the scene faces, and the two
        # are read by different consumers (BGIS/3DSC take the shift only).
        col.separator(factor=0.4)
        col.prop(g, "rotation", text="Azimuth °")
        # E.D.'s rule (23 Oct): shift Z is 0 for a project; another value is
        # said as a choice, never left silent
        z_note = propagation.shift_z_note(sz)
        if z_note:
            zbox = layout.box()
            for i, line in enumerate(_wrap(tr(z_note), 60)):
                zbox.label(text=line, icon='ERROR' if i == 0 else 'BLANK1',
                           translate=False)
        # the fields are 32-bit floats: the exact shift, when it differs, is said
        if (sx, sy, sz) != (g.shift_x, g.shift_y, g.shift_z):
            layout.label(text=tr(f"Exact shift: {sx:.3f}, {sy:.3f}, {sz:.3f} "
                                 f"(the fields show Blender's 32-bit floats)"),
                         icon='INFO', translate=False)

        # Without an EPSG the scene is not georeferenced, and the panel says
        # so: no CRS is passed to BlenderGIS or 3DSC (never 4326 by default).
        if propagation.epsg_or_none(g.epsg) is None:
            layout.row().label(text=propagation.NOT_GEOREFERENCED, icon='INFO')
        else:
            # Q7 · a CRS in degrees is said, with a projected one to use
            from .graph_align import projected_for
            try:
                said = projected_for(int(str(g.epsg).strip()), g.shift_x, g.shift_y)
            except ValueError:
                said = None
            if said:
                box = layout.box()
                for i, line in enumerate(_wrap(said[1], 60)):
                    box.label(text=line, icon='ERROR' if i == 0 else 'BLANK1')
                if said[0]:
                    box.operator("em.georef_use_projected", text=f"Use EPSG {said[0]}",
                                 icon='CHECKMARK').epsg = str(said[0])
            _draw_crs_box(layout, g, sx, sy)

        # --- Active graph indicator ---
        graph = graph_sync.get_active_graph()
        row = layout.row()
        if graph is not None:
            row.label(text=f"Active graph: {graph.graph_id}", icon='NODETREE')
        else:
            row.label(text="No active graph", icon='DOT')
        diff = _draw_graph_box(layout, g, graph)
        # MICRO lab sito Sarmizegetusa · the site of the graph, its footprint, its
        # GIS layers: what the em.json says, read only (EMStudio makes them)
        _draw_site_box(layout, graph)

        # --- Sync status (lights) ---
        box = layout.box()
        box.label(text="Sync status:")

        row = box.row(align=True)
        row.label(text="", icon=_DOT_ICON[bgis_status])
        if bgis_state is None:
            sub = row.row()
            sub.enabled = False
            sub.label(text="BlenderGIS (not installed)")
            row.label(text="", icon='INFO')
            # Tooltip via a disabled operator would be ideal; Blender 4.x
            # does not support native tooltips on labels — we expose the
            # hint via an inline help label toggle.
        else:
            row.label(text=f"BlenderGIS ({bgis_status})")

        row = box.row(align=True)
        row.label(text="", icon=_DOT_ICON[dsc_status])
        if dsc_state is None:
            sub = row.row()
            sub.enabled = False
            sub.label(text="3D Survey Collection (not installed)")
            row.label(text="", icon='INFO')
        else:
            row.label(text=f"3DSC ({dsc_status})")

        # Integration hints (collapsible via operator would be nicer;
        # for now shown inline only when at least one is missing).
        if bgis_state is None or dsc_state is None:
            hint_box = box.box()
            hint_box.scale_y = 0.7
            hint_box.label(text="Integrations available when installed:", icon='PLUGIN')
            if bgis_state is None:
                for line in _TOOLTIP_BGIS_MISSING.split('. '):
                    if line.strip():
                        hint_box.label(text=f"BGIS: {line.strip()}")
            if dsc_state is None:
                for line in _TOOLTIP_DSC_MISSING.split('. '):
                    if line.strip():
                        hint_box.label(text=f"3DSC: {line.strip()}")

        # --- Actions ---
        row = layout.row(align=True)
        row.operator("em.georef_import_shift_txt", text="Import shift.txt", icon='IMPORT')
        row.operator("em.georef_export_shift_txt", text="Export shift.txt", icon='EXPORT')

        # Propagate: push EMTools → installed addons
        has_any_addon = (bgis_state is not None) or (dsc_state is not None)
        row = layout.row()
        row.enabled = has_any_addon
        row.operator(
            "em.georef_sync_all",
            text="Propagate coordinates",
            icon='FORWARD',
        )

        # Pull: two dedicated buttons, each active only if that addon is present
        row = layout.row(align=True)
        sub = row.row()
        sub.enabled = bgis_state is not None
        op = sub.operator("em.georef_pull", text="Pull from BGIS", icon='TRIA_DOWN_BAR')
        op.source = 'bgis'
        sub = row.row()
        sub.enabled = dsc_state is not None
        op = sub.operator("em.georef_pull", text="Pull from 3DSC", icon='TRIA_DOWN_BAR')
        op.source = 'dsc'

        # Push and Pull with the graph side by side: the scene → the node, the
        # node → the scene. Pull is the explicit choice when the two differ.
        row = layout.row(align=True)
        row.enabled = graph is not None
        row.operator("em.georef_push_geonode", text="Push to GeoNode", icon='WORLD')
        sub = row.row(align=True)
        sub.alert = bool(diff)
        sub.operator("em.georef_pull_graph", text="Pull from graph", icon='IMPORT')

        # --- G1 · graphs of this scene ---
        _draw_graphs_box(layout, context)

        # --- Advanced ---
        if hasattr(layout, 'panel'):
            header, body = layout.panel("em_georef_advanced", default_closed=True)
            header.label(text="Advanced")
            if body is not None:
                body.prop(g, "move_objects_on_change")
                body.prop(g, "sync_lat_lon")
        else:
            # Fallback per Blender < 4.1 senza layout.panel()
            box = layout.box()
            box.label(text="Advanced:")
            box.prop(g, "move_objects_on_change")
            box.prop(g, "sync_lat_lon")


def _draw_crs_box(layout, g, sx, sy):
    """The CRS as PROJ's database knows it: the transformation to WGS 84 used
    at the shift and its accuracy, always; a deprecated code or a «ballpark»
    transformation as a clear warning with the replacement the database gives
    and «Convert to EPSG:NNNN» — never a silent substitution."""
    import json
    prop = crs_check.proposal(g.epsg, sx, sy)
    undo = None
    try:
        undo = json.loads(getattr(g, 'last_conversion', '') or 'null')
    except ValueError:
        undo = None
    if prop is None and not undo:
        return
    box = layout.box()
    if prop and prop.get('unavailable'):
        _say(box, "PROJ (pyproj) not available here: deprecated codes and "
                  "transformation accuracy cannot be checked", 'INFO')
    elif prop:
        info = prop.get('info') or {}
        if info.get('ok'):
            box.label(text=f"EPSG:{info['epsg']} · {info['name']}", icon='WORLD')
        if prop.get('operation'):
            _say(box, f"To WGS 84: {prop['operation']}", 'BLANK1')
        _say(box, f"Accuracy: {prop.get('accuracy', 'unknown')}", 'BLANK1')
        if prop.get('warn'):
            warn = box.box()
            warn.alert = True
            _say(warn, prop.get('reason', ''), 'ERROR')
            repl = prop.get('replacement')
            if repl:
                after = crs_check.accuracy_words(repl.get('to_wgs84'))
                _say(warn, f"Proposed: EPSG:{repl['epsg']} ({repl['name']})", 'LIGHT')
                if repl['same_grid']:
                    _say(warn, "Same grid: only the code changes, the shift stays",
                         'BLANK1')
                else:
                    _say(warn, "Another grid: the shift is reprojected; models "
                               "with absolute plan coordinates need it too", 'BLANK1')
                _say(warn, f"Accuracy: {prop.get('accuracy')} → {after}", 'BLANK1')
                warn.operator("em.georef_convert_epsg",
                              text=tr(f"Convert to EPSG:{repl['epsg']}"),
                              icon='FILE_REFRESH',
                              translate=False).epsg_to = str(repl['epsg'])
            else:
                _say(warn, "PROJ's database gives no replacement code", 'BLANK1')
    if undo:
        box.operator("em.georef_undo_conversion",
                     text=tr(f"Undo the conversion (back to EPSG:{undo.get('epsg')})"),
                     icon='LOOP_BACK', translate=False)


def _fmt(key, value):
    if value is None or value == '':
        return '—'
    if key == 'epsg':
        return f"EPSG:{value}"
    if key == 'rotation':
        return f"{float(value):.2f}°"
    return f"{float(value):.3f}"


_FIELD_LABEL = {'epsg': 'EPSG', 'shift_x': 'Shift X', 'shift_y': 'Shift Y',
                'shift_z': 'Shift Z', 'rotation': 'Azimuth'}


def _draw_site_box(layout, graph):
    from .site_info import site_lines, site_summary
    try:
        lines = site_lines(site_summary(graph))
    except Exception:  # a graph the reader does not expect: the panel stays up
        lines = []
    if not lines:
        return
    box = layout.box()
    for i, line in enumerate(lines):
        box.label(text=tr(line), icon='WORLD' if i == 0 else 'BLANK1', translate=False)


def _draw_graph_box(layout, g, graph):
    """What the active graph's GeoPositionNode says against the scene: the
    line of the last opening (read into the scene, agrees, differs) and, when
    the two differ, field by field — scene vs graph. Nothing is overwritten
    here: «Pull from graph» and «Push to GeoNode» are the two choices."""
    note = getattr(g, 'graph_note', '') or ''
    values = graph_sync.pull_from_geonode(graph) if graph is not None else None
    diff = []
    if values and graph_sync.is_georeferenced(values):
        diff = graph_sync.differences(graph_sync.scene_values(g), values)
    if not note and not diff:
        return diff
    box = layout.box()
    if note:
        _say(box, note, 'INFO')
    if diff:
        box.alert = True
        _say(box, "Scene and graph differ (nothing overwritten):", 'ERROR')
        col = box.column(align=True)
        for key, sv, gv in diff:
            col.label(text=tr(f"{_FIELD_LABEL[key]}: scene {_fmt(key, sv)} · "
                              f"graph {_fmt(key, gv)}"), translate=False)
        # MICRO georef al salvataggio · what the next save does with it
        if graph_sync.scene_graph_id(bpy.context.scene) == graph.graph_id:
            plan = graph_sync.save_plan(g, graph)
            if plan['outcome'] == 'conflict':
                text = ("Never aligned to these values: a save asks first "
                        "(Push, Pull or Keep)")
            elif plan['outcome'] == 'write':
                text = ("The scene changed since it agreed with the graph: "
                        "the next save writes it into the graph")
            else:
                text = ""
            if text:
                _say(box, text, 'FILE_TICK')
    return diff


def _draw_graphs_box(layout, context):
    '''G1 · with more than one graph: which one is the scene's reference, the
    button that aligns the others, and what was applied to each.'''
    em_tools = getattr(context.scene, 'em_tools', None)
    rows = list(getattr(em_tools, 'graphml_files', ()) or ())
    if len(rows) < 2:
        return
    g = context.scene.em_georef
    box = layout.box()
    box.label(text="Graphs in this scene", icon='ORIENTATION_GLOBAL')
    box.prop_search(g, "reference_graph", em_tools, "graphml_files",
                    text="Scene CRS from")
    box.operator("em.georef_align_graphs", icon='ORIENTATION_GLOBAL')
    col = box.column(align=True)
    for row in rows:
        note = getattr(row, 'geo_note', '') or 'not aligned yet'
        label = row.graph_code or row.name
        col.label(text=f"{label}: {note}",
                  icon='PINNED' if row.name == g.reference_graph else 'DOT')


CLASSES = (EM_PT_georef,)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass


def _wrap(text, width):
    import textwrap
    return textwrap.wrap(text, width) or [""]


def _say(layout, text, icon='NONE', width=60):
    """A sentence in the interface's language (``i18n.tr``), wrapped: the icon
    on the first line, the others indented."""
    for i, line in enumerate(_wrap(tr(text), width)):
        layout.label(text=line, icon=icon if i == 0 else 'BLANK1', translate=False)
