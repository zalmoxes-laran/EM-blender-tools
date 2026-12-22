import bpy
import os
import textwrap
from bpy.props import EnumProperty

# Relative imports from parent modules
from ..import_operators.importer_graphml import EM_import_GraphML
from .. import icons_manager
from ..populate_lists import clear_lists, populate_blender_lists_from_graph
from ..functions import get_compatible_icon
from ..operators.graphml_converter import GRAPHML_OT_convert_borders
from ..import_operators.geom_georef import classify_georef_state, STATE_CONFIGURED
# XLSX_OT_to_graphml kept registered for F3 access but no longer used in panel UI

from s3dgraphy import get_graph, get_all_graph_ids


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def get_em_tools_version():
    """Legge la versione corrente dal manifest o da version.json come fallback"""
    try:
        # Prima prova a leggere dal manifest (che sarà sempre presente nel .blext)
        addon_dir = os.path.dirname(os.path.dirname(__file__))
        manifest_file = os.path.join(addon_dir, "blender_manifest.toml")

        if os.path.exists(manifest_file):
            with open(manifest_file, 'r') as f:
                manifest_content = f.read()

            # Cerca la versione principale nel manifest (non blender_version_min o altre versioni)
            # Pattern migliorato per catturare solo la versione principale
            import re
            version_match = re.search(r'^version\s*=\s*"([^"]+)"', manifest_content, re.MULTILINE)
            if version_match:
                return version_match.group(1)

        # Fallback su version.json (solo durante lo sviluppo)
        import json
        version_file = os.path.join(addon_dir, "version.json")

        if os.path.exists(version_file):
            with open(version_file, 'r') as f:
                config = json.load(f)

            # Genera la stringa di versione basata sul mode
            major = config.get('major', 1)
            minor = config.get('minor', 5)
            patch = config.get('patch', 0)
            mode = config.get('mode', 'dev')

            base = f"{major}.{minor}.{patch}"

            if mode == 'dev':
                dev_build = config.get('dev_build', 0)
                return f"{base}-dev.{dev_build}"
            elif mode == 'rc':
                rc_build = config.get('rc_build', 1)
                return f"{base}-rc.{rc_build}"
            else:  # stable
                return base

    except Exception as e:
        print(f"Error reading version information: {e}")

    # Fallback statico se non riesce a leggere
    return "unknown"


def validate_enum_value(obj, prop_name, get_items_func, context):
    """
    Valida che il valore di un EnumProperty esista ancora nella lista items.
    Se non esiste, lo resetta al default 'none'.

    Args:
        obj: Oggetto che contiene la proprietà (em_tools, graphml_file, aux_file)
        prop_name: Nome della proprietà (es: 'emdb_mapping')
        get_items_func: Funzione che genera gli items
        context: Blender context
    """
    try:
        if not hasattr(obj, prop_name):
            return False

        current_value = getattr(obj, prop_name)

        # Se è già 'none', ok
        if not current_value or current_value == 'none':
            return False

        # Ottieni la lista valida di items
        try:
            if callable(get_items_func):
                # Passa self e context alla funzione
                valid_items = get_items_func(obj, context)
            else:
                valid_items = get_items_func
        except Exception as e:
            print(f"[EMSetup] Error getting valid items for {prop_name}: {e}")
            return False

        # Estrai gli ID validi
        valid_ids = [item[0] for item in valid_items if len(item) > 0]

        # Se il valore corrente non è nella lista, resetta
        if current_value not in valid_ids:
            print(f"[EMSetup] Invalid {prop_name} value: '{current_value}' (not in {valid_ids}) - resetting to 'none'")
            setattr(obj, prop_name, 'none')
            return True  # Indica che c'è stata una modifica

        return False

    except Exception as e:
        print(f"Error validating {prop_name}: {e}")
        return False


def validate_all_mapping_enums(context):
    """
    Validates all EnumProperties that use dynamic mappings.
    Searches all locations where mappings may be stored.
    """
    from .properties import get_emdb_mappings, get_pyarchinit_mappings

    modified_count = 0

    try:
        if not hasattr(context, 'scene') or not hasattr(context.scene, 'em_tools'):
            print("[EMSetup] Cannot validate mappings: em_tools not found")
            return

        em_tools = context.scene.em_tools

        # 1. Valida le proprietà globali su em_tools
        print("Validating global mapping properties...")
        if validate_enum_value(em_tools, 'emdb_mapping', get_emdb_mappings, context):
            modified_count += 1
        if validate_enum_value(em_tools, 'pyarchinit_mapping', get_pyarchinit_mappings, context):
            modified_count += 1

        # 2. Valida i mapping nei GraphML files (se presenti)
        if hasattr(em_tools, 'graphml_files'):
            print(f"Validating {len(em_tools.graphml_files)} GraphML files...")
            for i, graphml_file in enumerate(em_tools.graphml_files):
                # 3. Valida gli auxiliary files
                if hasattr(graphml_file, 'auxiliary_files'):
                    print(f"  GraphML {i}: checking {len(graphml_file.auxiliary_files)} auxiliary files...")
                    for j, aux_file in enumerate(graphml_file.auxiliary_files):
                        if validate_enum_value(aux_file, 'emdb_mapping', get_emdb_mappings, context):
                            print(f"    - Reset auxiliary file {j} emdb_mapping")
                            modified_count += 1
                        if validate_enum_value(aux_file, 'pyarchinit_mapping', get_pyarchinit_mappings, context):
                            print(f"    - Reset auxiliary file {j} pyarchinit_mapping")
                            modified_count += 1

        if modified_count > 0:
            print(f"[EMSetup] Mapping validation complete: {modified_count} invalid values reset")
        else:
            print("[EMSetup] Mapping validation complete: all values valid")

    except Exception as e:
        print(f"Error in validate_all_mapping_enums: {e}")
        import traceback
        traceback.print_exc()


def get_mapping_description(mapping_file, mapping_type="emdb"):
    """Recupera la descrizione del mapping dal registry."""
    try:
        from s3dgraphy.mappings import mapping_registry

        # Usa il mapping type corretto
        registry_type = "emdb" if mapping_type == "emdb" else "pyarchinit"

        mapping_data = mapping_registry.load_mapping(mapping_file, registry_type)
        return mapping_data
    except Exception as e:
        print(f"Error loading mapping description: {str(e)}")
        return None


def _draw_wrapped_text(layout, context, text, icon=None, first_prefix="", next_prefix=""):
    """Draw text wrapped to current sidebar width."""
    region_width = getattr(context.region, "width", 320)
    # Approximate characters that fit in the N-panel width.
    wrap_width = max(32, min(110, int((region_width - 90) / 6.6)))

    wrapped_lines = textwrap.wrap(
        text.strip(),
        width=wrap_width,
        break_long_words=False,
        break_on_hyphens=False,
    )

    if not wrapped_lines:
        return

    for idx, wrapped in enumerate(wrapped_lines):
        prefix = first_prefix if idx == 0 else next_prefix
        line_text = f"{prefix}{wrapped}"
        if icon and idx == 0:
            layout.label(text=line_text, icon=icon)
        else:
            layout.label(text=line_text)


#: How many individual lines a warning family shows before collapsing into a
#: "… and N more of the same" tail. The point of the panel is that the author
#: recognises the PROBLEM; the exhaustive list belongs to the console.
_MAX_WARNINGS_PER_GROUP = 8


def _imported_warnings(active_file):
    """The import warnings for ``active_file``: records where the source knew
    what a warning was about, plain strings for the rest.

    The two are MERGED, not chosen between. Only the state families come with a
    record; the free-form warnings a source also emits — a duplicate extractor
    name, a malformed field — have none, and preferring the records alone would
    quietly drop them. ``digest_warnings`` takes the mixture and files each by
    kind or by text as appropriate.
    """
    records = []
    raw = getattr(active_file, "import_warning_records", "") or ""
    if raw:
        try:
            import json
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                records = [r for r in parsed if isinstance(r, dict)]
        except (ValueError, TypeError):
            records = []  # malformed cache: fall back to the strings alone

    covered = {(r.get("message") or "").strip() for r in records}
    text = getattr(active_file, "import_warnings", "") or ""
    extra = [line.strip() for line in text.split("\n")
             if line.strip() and line.strip() not in covered]
    return records + extra


def warning_messages(em_tools, active_file):
    """Every warning of the active graph: the two the panel checks itself
    (the site ID left as a placeholder, epochs with placeholder dates) and
    those of the import. MICRO-EMTOOLS-PANNELLO · counted ONCE per redraw,
    for the counter ⚠ n of the file's row and for the list it opens."""
    out = []
    if getattr(active_file, "graph_code", "") in GRAPH_CODE_SEGNAPOSTO:
        out.append("Please add a proper site ID in the header")
    epochs = getattr(getattr(em_tools, "epochs", None), "list", None) or []
    if any(e.start_time == 10000 or e.end_time == 10000 for e in epochs):
        out.append("Update the epochs placeholder dates (xx)")
    # Prefer the structured records: they carry the s3Dgraphy `kind`,
    # so the digest files them exactly instead of matching English.
    # The flat strings are the fallback — for a GraphML source, whose
    # importer emits richer prose than the state families can, and
    # for anything loaded before the records existed.
    out.extend(_imported_warnings(active_file))
    return out


def _draw_warning_row(layout, context, message, record):
    """One warning line, with a reveal button when it points somewhere.

    The button carries the element id, and — for a degraded connection — the
    relations the datamodel would allow, in its tooltip. Those are shown as
    INFORMATION: which relation the edge should have carried is an authorial
    decision taken in the source graph, never something a click here rewrites.
    """
    node_id = record.get("node_id") if isinstance(record, dict) else None
    if not node_id:
        _draw_wrapped_warning(layout, context, message)
        return
    row = layout.row(align=True)
    op = row.operator("em.reveal_warning_node", text="",
                      icon='RESTRICT_SELECT_OFF', emboss=False)
    op.node_id = node_id
    candidates = record.get("candidates") or []
    if candidates:
        op.candidates = ", ".join(str(c) for c in candidates)
    _draw_wrapped_warning(row.column(align=True), context, message)


def _format_version_banner(active_file):
    """S6 version banner for ``active_file`` — the versions recorded at import.

    Returns "" when nothing is known, in which case the panel draws no banner
    at all rather than a row of dashes.
    """
    from .version_banner import format_banner
    source = ""
    fmt = getattr(active_file, "file_format", "") or ""
    if fmt:
        source = "em.json" if str(fmt).upper() == "EMJSON" else "GraphML"
    return format_banner(
        {
            "emjson_schema": getattr(active_file, "emjson_schema_version", ""),
            "em_datamodel": getattr(active_file, "em_datamodel_version", ""),
            "stratigraph": getattr(active_file, "stratigraph_version", ""),
        },
        source_label=source,
    )


def _draw_wrapped_warning(layout, context, text, bullet="- "):
    """Draw warning text wrapped to current sidebar width."""
    _draw_wrapped_text(
        layout,
        context,
        text,
        first_prefix=bullet,
        next_prefix="  ",
    )


def _draw_experimental_notice(layout, context):
    """Draw compact note for experimental sections."""
    note_box = layout.box()
    _draw_wrapped_text(
        note_box,
        context,
        "Sections marked with the Experimental symbol are experimental: \\" 
        "only use them on files with backups.",
        icon='INFO',
    )

class AUXILIARY_UL_files(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)


            if item.file_type == "emdb_xlsx":
                row.label(text="", icon_value=icons_manager.get_icon_value("EMdb_logo"))

            elif item.file_type == "pyarchinit":
                row.label(text="", icon_value=icons_manager.get_icon_value("pyarchinit"))

            elif item.file_type == "dosco":
                row.label(text="", icon_value=icons_manager.get_icon_value("em_logo"))

            elif item.file_type == "source_list":
                row.label(text="", icon='TEXT')

            elif item.file_type == "generic_xlsx":
                row.label(text="", icon='SPREADSHEET')

            elif item.file_type == "resource_collection":
                row.label(text="", icon='FILE_FOLDER')

            # Nome file
            row.prop(item, "name", text="", emboss=False)

            # Stato del file
            if item.file_type == "resource_collection":
                # Resource collections need resource_folder, not filepath
                if item.resource_folder:
                    row.label(text="", icon='CHECKMARK')
                else:
                    row.label(text="", icon='ERROR')
            elif item.filepath or item.dosco_folder:
                row.label(text="", icon='CHECKMARK')
            else:
                row.label(text="", icon='ERROR')

            # Quick actions
            #row.operator("auxiliary.reload", text="", icon="FILE_REFRESH", emboss=False).file_index = index
            row.operator("auxiliary.import_now", text="", icon="FILE_REFRESH", emboss=False)

           # ✅ NUOVO: Icona toggle per auto-reload
            icon_auto = 'CHECKBOX_HLT' if item.auto_reload_on_em_update else 'CHECKBOX_DEHLT'
            row.prop(item, "auto_reload_on_em_update", text="", icon=icon_auto, emboss=False)


class EMTOOLS_UL_files(bpy.types.UIList):
    """UIList to display the GraphML files with icons to indicate graph presence and actions"""
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        """Disegna un elemento nella lista dei GraphML."""

        # Prova tutti gli ID possibili per trovare il grafo
        graph_data = None
        if item.name:
            graph_data = get_graph(item.name)

        # Se non riesce a trovare il grafo con il nome attuale, prova con l'ID originale
        if not graph_data and hasattr(item, 'original_id') and item.original_id:
            graph_data = get_graph(item.original_id)

        is_graph_present = bool(graph_data and hasattr(graph_data, 'nodes') and len(graph_data.nodes) > 0)

        status_icon = get_compatible_icon('SEQUENCE_COLOR_04') if is_graph_present else get_compatible_icon('SEQUENCE_COLOR_01')
        # D7: a loaded graph whose file is gone from disk is not «connected»
        _gpath = getattr(item, 'graphml_path', '')
        if is_graph_present and _gpath and not os.path.exists(bpy.path.abspath(_gpath)):
            status_icon = 'ERROR'

#        # Aggiungi checkbox per pubblicabilità
#        row = layout.row()
#        row.prop(item, "is_publishable", text="")

        # Mostra il nome del file nella lista
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            # Mostra il codice del grafo (graph_code) invece del nome (UUID)
            graph_code = item.graph_code if hasattr(item, 'graph_code') and item.graph_code else item.name

            # Mostra il graph_code con icona NODE_SOCKET colorata per rimando visivo
            try:
                from ..stratigraphy_manager.ui import _get_graph_icon
                socket_icon = _get_graph_icon(graph_code)
            except ImportError:
                socket_icon = 'NODE_SOCKET_OBJECT'
            layout.label(text=graph_code, icon=socket_icon)

            # Mostra l'icona di stato
            row = layout.row()
            row.label(text="", icon=status_icon)

            # Pulsante per ricaricare il grafo (icona FILE_REFRESH) — dispatch
            # sul formato dell'entry: em.json usa l'importer em.json, altrimenti
            # GraphML. Senza questo, ricaricare un entry em.json lo parserebbe
            # come XML ("not well-formed").
            row = layout.row(align=True)
            if getattr(item, "file_format", "GRAPHML") == "EMJSON":
                op = row.operator("import.em_emjson", text="", icon="FILE_REFRESH", emboss=False)
                op.file_index = index
            else:
                op = row.operator("import.em_graphml", text="", icon="FILE_REFRESH", emboss=False)
                op.graphml_index = index

            # Disabilita il pulsante se l'icona è rossa (grafo non esistente)
            if is_graph_present:
                # U3 · the graph in the Node Editor is gone (_dead_code/graph_editor):
                # the graph's canvas is EMStudio's

                # Pulsante per aggiornare le liste (con icona FILE_REFRESH)
                row = layout.row(align=True)
                op = row.operator("em_tools.populate_lists", text="", icon="SEQ_SEQUENCER", emboss=False)
                op.graphml_index = index  # Passa l'indice corretto per aggiornare le liste

            else:
                # NODETREE placeholder: solo se experimental, per simmetria col bottone attivo (riga 530)
                if hasattr(context.scene, 'em_tools') and context.scene.em_tools.experimental_features:
                    row = layout.row()
                    row.enabled = False
                    row.label(text="", icon='NODETREE')
                row = layout.row()
                row.enabled = False  # Disabilita il layout (grigio)
                row.label(text="", icon="SEQ_SEQUENCER")  # Usa un'icona per mostrare un pulsante disabilitato



        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text=graph_code)


# NIGHT-RIM/A5 · `EM_OT_promotion_step_info` è cancellato, e con esso
# `em_setup/promotion_scale.py`. Erano il tooltip e le parole della scala di
# promozione, non raggiungibili da nessun pannello da quando E.D. ha
# eliminato l'EM Overview (UX3/A). Git li ricorda; una prova impedisce che
# tornino per sbaglio.

#: I due valori che `graph_code` prende quando un codice vero non c'è.
#: `MISSINGCODE` lo assegna s3Dgraphy quando il GraphML non ne porta uno
#: (`importer/import_graphml.py`); `site_id` è il segnaposto del template.
#: Il banner di warning più sotto li elenca, e la lista sta in un posto solo.
GRAPH_CODE_SEGNAPOSTO = ("site_id", "MISSINGCODE")


def _grafi_caricati(em_tools):
    """`[(etichetta, grafo), …]` per le entry con un grafo DAVVERO caricato.

    Serve a `EM_SetupPanel._catena` per sapere quanti grafi sono caricati in
    tutto — cioè se la guida a tre passi va mostrata (solo per il primo
    grafo) o no.

    Due cose prese dalla UIList dei grafi (`EMTOOLS_UL_files.draw_item`),
    perché questo pannello e quella lista devono dire la stessa cosa:

    * il **ripiego su `original_id`** quando `get_graph(nome)` non trova
      nulla: dopo un rename l'entry non trova più il grafo col nome nuovo, e
      contare un grafo in meno in silenzio è peggio che copiare due righe;
    * l'**etichetta**, che è `graph_code` e non `name` — dopo un import
      `name` è l'UUID del grafo. Un `graph_code` SEGNAPOSTO non fa da
      etichetta: con due entry senza codice si leggeva due volte
      «MISSINGCODE», che non distingue niente.

    NIGHT-RIM/A5: questa definizione è stata cancellata per sbaglio insieme
    all'operatore della scala che le stava accanto, e l'ha ripresa la prova
    strutturale di UX3 (`test_OGNI_FUNZIONE_DI_MODULO_CHIAMATA_ESISTE`) —
    la seconda volta che quell'errore capita e la prima che qualcuno lo
    prende al posto mio.
    """
    from s3dgraphy import get_graph
    fuori = []
    for gf in getattr(em_tools, "graphml_files", ()) or ():
        g = get_graph(gf.name)
        if not g and getattr(gf, "original_id", ""):
            g = get_graph(gf.original_id)
        if g is not None and getattr(g, "nodes", None):
            codice = getattr(gf, "graph_code", "")
            if codice in GRAPH_CODE_SEGNAPOSTO:
                codice = ""
            fuori.append((codice or gf.name, g))
    return fuori


def _study_language(active_file):
    """The working language of the active graph, or "" (also without a graph)."""
    try:
        from s3dgraphy import get_graph, api
        graph = get_graph(active_file.name)
        return (api.working_language(graph) or "") if graph is not None else ""
    except Exception:  # noqa: BLE001 — a panel never fails on a lookup
        return ""


class EM_SetupPanel(bpy.types.Panel):

    bl_label = "EM Data Tree"
    bl_idname = "VIEW3D_PT_EM_Tools_Setup"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_graph_time"  # EMT-B: the workstation
    bl_order = 1


    # ── C3 (EM16-UX2) · LA VERSIONE A DESTRA, E IL TITOLO INTERO ─────────
    #
    # B4 aveva tolto la versione dal titolo e messa in `draw_header`. Sbagliato
    # a video: `draw_header` disegna nella striscia PRIMA del titolo, quindi la
    # versione finiva a sinistra, troncata, davanti al nome — `⧗ 1.6.0-de… EM
    # Data Tree`. Con `alignment = 'RIGHT'` si allinea dentro quella striscia,
    # che resta a sinistra del titolo: allineare non sposta.
    #
    # `draw_header_preset` è la striscia a DESTRA (quella dove i pannelli
    # nativi mettono i preset), e non contende spazio al titolo. Se a pannello
    # stretto Blender taglia, taglia la versione e non il nome del pannello —
    # che è il comportamento che si vuole.
    #
    # E via l'icona. Era `template_icon(icon_value=get_icon_value("em_logo"))`,
    # che E.D. legge come «una clessidra che non significa niente». Misurato:
    # `em_logo` È nell'elenco delle icone caricate (`icons_manager.py:54` →
    # `em_logo_small.png`, presente), e `template_icon` ha `scale` di default
    # 1.0 — quindi né icona mancante né icona sovradimensionata. La causa vera
    # del glifo non l'ho identificata da un Blender in background (gli
    # `icon_id` delle preview valgono 0 senza GUI), e non l'ho inventata: qui
    # si fa quello che la revisione chiede, cioè togliere. Se la si vuole
    # rimettere, la forma giusta è quella che questo stesso file usa alla riga
    # 483 — `label(text="", icon_value=…)`, che disegna a dimensione icona.
    def draw_header_preset(self, context):
        layout = self.layout
        layout.label(text=get_em_tools_version())


    # ══════════════════════════════════════════════════════════════════
    # UX3/B · la catena «aggiungi → path → carica», e i pezzi che la dicono
    # ══════════════════════════════════════════════════════════════════

    @staticmethod
    def _kw_icona(custom, builtin):
        """Gli argomenti-icona per `label`/`operator`: la nostra se c'è.

        `icons_manager.get_icon_value()` torna **0** quando la collezione
        previews non è caricata o il file manca, e `icon_value=0` disegna il
        vuoto — non un ripiego. Quindi lo zero va controllato qui, e in quel
        caso si passa l'icona di Blender.

        REGRESSIONE DA NON RIFARE: UX3 aveva portato via questo metodo per
        sbaglio, insieme al `_draw_promotion_scale` che gli stava accanto.
        `_draw_graph_info` lo chiama, quindi aprire `Graph info` sollevava
        `AttributeError` a metà del disegno e Blender smetteva di disegnare
        lì: a video si vedeva l'etichetta `US/USV` e poi il pannello finiva,
        senza Epochs, Properties, Documents, EM Warnings e Auxiliary
        Resources. C'è una prova che adesso verifica che ogni `self._x(`
        chiamato in una classe sia DEFINITO in quella classe.
        """
        if custom:
            valore = icons_manager.get_icon_value(custom)
            if valore:
                return {"icon_value": valore}
        return {"icon": builtin}

    @staticmethod
    def _catena(context, em_tools):
        """Dove siamo nella catena. Un dizionario, letto da tutto il resto.

        Lo stato lo calcolo UNA volta per ridisegno e lo passo in giro: se
        ogni pezzo se lo ricalcolasse, i pezzi potrebbero non essere
        d'accordo fra loro — ed è esattamente il modo in cui un'interfaccia
        a stati si contraddice.

        `caricato` usa lo stesso test della UIList dei grafi (grafo presente
        E con nodi), ripiego su `original_id` compreso: un grafo «presente»
        ma vuoto non è caricato, e `em_tools.populate_lists` lo rifiuta per
        la stessa ragione.
        """
        files = getattr(em_tools, "graphml_files", None)
        idx = getattr(em_tools, "active_file_index", -1)
        attivo = None
        if files and 0 <= idx < len(files):
            attivo = files[idx]

        stato = {
            "ha_grafo": bool(files and len(files)),
            "attivo": attivo,
            "indice": idx,
            "ha_path": bool(attivo and getattr(attivo, "graphml_path", "")),
            "caricato": False,
            "emjson": (attivo is not None
                       and getattr(attivo, "file_format", "GRAPHML") == "EMJSON"),
            # Quanti grafi sono caricati IN TUTTO, non solo l'attivo: è ciò
            # che distingue «non ho ancora mai visto un contenuto» da «ne ho
            # già uno e sto aggiungendo il secondo».
            #
            # È DERIVATO dallo stato vivo, e questa è la parte che conta: un
            # flag «l'utente ha già visto la guida» salvato da qualche parte
            # sarebbe stato che può mentire — resta acceso dopo che il grafo
            # è stato rimosso, non segue un file .blend che cambia mano, e
            # quando mente non c'è modo di accorgersene guardando. Contare i
            # grafi caricati non può desincronizzarsi da niente, perché non è
            # una memoria: è una domanda fatta ogni volta.
            "grafi_caricati": len(_grafi_caricati(em_tools)),
        }
        if attivo is not None:
            try:
                from s3dgraphy import get_graph
                g = get_graph(attivo.name)
                if not g and getattr(attivo, "original_id", ""):
                    g = get_graph(attivo.original_id)
                stato["caricato"] = bool(
                    g is not None and getattr(g, "nodes", None))
            except Exception:                       # noqa: BLE001
                stato["caricato"] = False
        return stato

    # P2 (6 Oct 2026) · the step guide «To see a content: 1 Add graph · 2 Set
    # path · 3 Load» is gone, and with it the preference `show_setup_guide`:
    # the empty tree offers Add graph alone, the steps are its tooltip.

    # P2 · the load dispatch (em.json / GraphML) is `graph_tree.load_op`, in
    # one place for the bar, the row's ↻ and the Load beside the Path.

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        em_tools = scene.em_tools

        # V2 · where you work, with whom and as what is «Where you work»'s, just
        # above: the tree says WHAT is mounted — the study (a file or the
        # room), its graphs, the one you write in — and nothing of the room.

        # The datamodel the wheel carries, when it is not the one the pin
        # promises (aligned draws nothing: a quiet panel is the normal case).
        try:
            from .version_banner import datamodel_check_once, format_datamodel_check
            _dm_line = format_datamodel_check(datamodel_check_once())
            if _dm_line:
                dm_col = layout.box().column(align=True)
                dm_col.alert = datamodel_check_once()["state"] == "differs"
                _draw_wrapped_text(dm_col, context, _dm_line, icon='ERROR')
        except Exception:  # noqa: BLE001 — the panel must draw without it
            pass

        # ========================================================================
        # SEZIONE LANDSCAPE MODE - (in advanced mode)
        # ========================================================================

        # U4 · there is one way of working: the 3D GIS mode and its switch are
        # gone, a table makes a real graph («Import from tables» below)

        # ── UX3/B · LA VIA PIÙ CORTA PER VEDERE UN CONTENUTO ─────────
        #
        # La sequenza vera è: aggiungi un grafo → dai il path → carica.
        # L'interfaccia non la diceva: su una scena vuota si vedevano sei
        # bottoni icona uguali, un campo Path e nessun ordine.
        #
        # Il principio non è spiegare la sequenza, è fare in modo che a
        # ogni passo l'unica cosa accesa sia quella giusta.
        _stato = self._catena(context, em_tools)

        # MICRO-EMTOOLS-PANNELLO (E.D., 30 Oct 2026) · the FIRST ROW is where
        # you work — the chip that opens EM ▸ Mode, its dot, the detail in its
        # tooltip (the panel «Where you work» that stood above is gone) — and,
        # at its right end, the bar of the graphs (+ − ▾)
        from .graph_tree import draw_graph_tree, draw_toolbar
        try:
            from ..sync_manager.panel import draw_mode_row
            draw_mode_row(layout, context, tools=lambda bar: draw_toolbar(
                bar, context, em_tools, _stato))
        except Exception as exc:  # noqa: BLE001 — the tree draws without it
            print(f"[EM Data Tree] where you work not drawn: {exc}")
            draw_toolbar(layout.row(align=True), context, em_tools, _stato)

        # MICRO EMT-B (E.D. 22 Dec 2026) · Conflict Resolution is no longer a
        # panel: a warning box here, drawn only while «Re-import a table» has
        # differences to settle (the same commands as the panel it was)
        try:
            from ..operators.merge_conflict_ui import ConflictWarning
            ConflictWarning.draw_if_any(layout, context)
        except Exception as exc:  # noqa: BLE001 — the tree draws without it
            print(f"[EM Data Tree] conflict warning not drawn: {exc}")

        _active = (em_tools.graphml_files[em_tools.active_file_index]
                   if 0 <= em_tools.active_file_index < len(em_tools.graphml_files)
                   else None)
        _warnings = (warning_messages(em_tools, _active) if _active is not None else [])

        # M1 · the graphs as a tree «file or room → graphs», like EMStudio's
        # EMTree: each graph under the place it comes from, and «Save» on a
        # branch writes that file with its own graphs only. With no rows
        # the old list stays (empty state, same as before).
        if len(em_tools.graphml_files):
            draw_graph_tree(layout, context, em_tools, warnings=len(_warnings))
            # MICRO-PX10 · the graph's code, shown and changed with care: it
            # names the proxies' folder and prefixes the objects
            if _active is not None and _stato.get("ha_grafo"):
                try:
                    from ..graph_code import graph_code_of
                    from s3dgraphy import get_graph as _gg
                    _code_now = graph_code_of(_gg(_active.name)) or ""
                except Exception:  # noqa: BLE001
                    _code_now = ""
                code_row = layout.row(align=True)
                code_row.label(text=f"Code: {_code_now or '— (none)'}", icon="SORTALPHA")
                code_row.operator("em.graph_code_change", text="Change…", icon="GREASEPENCIL")
        else:
            row = layout.row()
            row.template_list("EMTOOLS_UL_files", "", em_tools, "graphml_files", em_tools, "active_file_index", rows=2)

        if not _stato["ha_grafo"]:
            # STATO VUOTO · zero grafi, una strada sola. La riga dei sei
            # bottoni NON si disegna: con la lista vuota cinque su sei non
            # hanno nulla su cui agire, e sei icone uguali di cui una sola
            # funziona sono un indovinello.
            vuoto = layout.row()
            vuoto.scale_y = 1.5
            vuoto.operator('em_tools.add_file', text="Add graph",
                           icon='ADD')



        # Merge (experimental). G1 · «Save GraphML» and «Save As…» to GraphML
        # are gone: a GraphML is read once and the graph lives in em.json
        # (decision of E.D., 4 Oct 2026); Save and Save As above write it.
        # E2 · the merge of an updated table is «Re-import a table», a
        # sub-panel of its own and no longer experimental
        if em_tools.experimental_features:

            # Hybrid-C Phase 4: Bake auxiliaries into the graph. Shown only
            # when the active graph carries any injected content
            # (nodes/edges tagged ``injected_by``, attribute
            # overrides, or orphan entries). One-way op: the
            # enrichment layer becomes graph-native in the file.
            try:
                from ..operators.aux_lifecycle import has_injected_content
                from s3dgraphy import get_graph as _sg_get_graph
                _bake_available = False
                if em_tools.active_file_index >= 0 and em_tools.graphml_files:
                    _gf = em_tools.graphml_files[em_tools.active_file_index]
                    _g = _sg_get_graph(_gf.name)
                    _bake_available = has_injected_content(_g)
            except ImportError:
                _bake_available = False
            if _bake_available:
                bake_row = layout.row(align=True)
                bake_row.alert = True
                bake_row.operator(
                    'em.aux_bake_to_graphml',
                    text="Bake auxiliaries into the graph",
                    icon='FILE_TICK')

        # (Multigraph Mode è nella riga di icone sopra — B3.)

        # MICRO-EMTOOLS-PANNELLO · the warnings are a counter ⚠ n on the file's
        # row; the list only when it is opened from there, nothing when zero
        if _active is not None and _warnings and _active.show_warnings_section:
            self._draw_graph_warnings(context, layout, em_tools, _active, _warnings)

        # U6 · the auxiliary files, the tables: «Import» below, one sub-panel

    def _draw_graph_info(self, context, layout, active_file):
        """B2 · i numeri e i metadati del grafo attivo."""
        ############# box con le statistiche del file ##################
        box = layout.box()
        row = box.row(align=True)
        split = row.split()

        # PERCHÉ QUI LE ICONE NOSTRE SONO SOLO UNA
        #
        # Il primo giro le aveva messe tutte e tre (`US`, `property`,
        # `document`). Misurate le immagini: `US.png` è **253×128** e
        # `property.png` **225×99** — sono i glifi della palette del grafo, i
        # rettangoli in stile yEd, non icone. In uno slot quadrato Blender li
        # schiaccia, e a dimensione d'etichetta `US` si legge come una
        # barretta rossa e `property` come una macchia. `document.png` invece
        # è 64×64, cioè un'icona vera, e resta.
        #
        # Quindi US/USV e Properties tornano alle icone di Blender. Il disegno
        # autentico non è stato scartato per gusto: è inservibile a 16px
        # finché non esiste una versione quadrata, e quella è una cosa da
        # disegnare, non da programmare.
        #
        # UX3/C · US/USV prende `proxies_rows` (64×64, quadrata), che è la
        # stessa che lo Stratigraphy Manager mostra accanto a «Total Rows»
        # (`stratigraphy_manager/ui.py:216`): è già il segno di casa per
        # «unità stratigrafiche», e a differenza di `US.png` è un'icona e non
        # un glifo di palette. Sostituisce il `MESH_CUBE` di UX2, che era un
        # ripiego preso dal contatore `US:` del Document Manager.
        #
        # `Epochs` resta con `TIME` perché un'icona di epoca in `icons/` non
        # c'è, e non ne ho riusata una di un altro nodo.

        # US/USV count - legge il valore cached
        col = split.column()
        col.label(text="US/USV")
        col.label(text=str(active_file.stratigraphic_count),
                  **self._kw_icona("proxies_rows", 'MESH_CUBE'))

        # Separatore verticale
        col.separator()

        # Epochs count - legge il valore cached
        col = split.column()
        col.label(text="Epochs")
        col.label(text=str(active_file.epoch_count), icon='TIME')

        # Properties count - legge il valore cached
        col = split.column()
        col.label(text="Properties")
        col.label(text=str(active_file.property_count), icon='PROPERTIES')

        # Documents count - legge il valore cached
        col = split.column()
        col.label(text="Documents")
        col.label(text=str(active_file.document_count),
                  **self._kw_icona("document", 'FILE_TEXT'))

        # Metadata row: Author, License, Embargo
        has_meta = (active_file.graph_author or active_file.graph_license
                    or active_file.graph_embargo)
        if has_meta:
            meta_row = box.row(align=True)
            meta_split = meta_row.split()

            if active_file.graph_author:
                col = meta_split.column()
                col.label(text="Author")
                if active_file.graph_author_orcid:
                    op = col.operator("em.open_author_url",
                                      text=active_file.graph_author,
                                      icon='USER')
                    op.url = active_file.graph_author_orcid
                else:
                    col.label(text=active_file.graph_author, icon='USER')

            if active_file.graph_license:
                col = meta_split.column()
                col.label(text="License")
                if active_file.graph_license_url:
                    op = col.operator("em.open_license_url",
                                      text=active_file.graph_license,
                                      icon='COPY_ID')
                    op.url = active_file.graph_license_url
                else:
                    col.label(text=active_file.graph_license, icon='COPY_ID')

            if active_file.graph_embargo:
                col = meta_split.column()
                col.label(text="Embargo")
                col.label(text=active_file.graph_embargo, icon='LOCKED')

        # La lingua dello studio (GraphNode.data.language): sempre visibile,
        # anche quando manca, perché è quando manca che serve — l'export RDF
        # lascia senza lingua i testi, e il suo avviso rimanda qui.
        study_lang = _study_language(active_file)
        lang_row = box.row(align=True)
        lang_row.label(text="Language")
        if study_lang:
            lang_row.label(text=study_lang, icon='WORLD')
        else:
            lang_row.label(text="not declared", icon='ERROR')
        lang_row.operator("em.set_study_language",
                          text="Change" if study_lang else "Declare",
                          icon='GREASEPENCIL')

        ####################################################


        # …e il banner di versione: sapere con quale versione del
        # linguaggio stai lavorando è informazione del grafo, non un
        # avviso — quindi sta qui dentro e non fuori.

        # S6 — version banner. MICRO-EMTOOLS-PANNELLO · no longer a line
        # here: it is in the tooltip of the file's name, on the tree's row
        # (`graph_tree.origin_tooltip`), always there without a row.

    def _draw_graph_warnings(self, context, layout, em_tools, active_file,
                             warning_messages=None):
        """The list of the graph's warnings, opened from the counter ⚠ n of
        the file's row (MICRO-EMTOOLS-PANNELLO: there are no rows for them
        while it is closed, and none at all when they are zero)."""
        if warning_messages is None:
            warning_messages = _all_warnings(em_tools, active_file)
        warning_count = len(warning_messages)

        if warning_count > 0:
            from .warning_digest import digest_warnings
            groups = digest_warnings(warning_messages)

            warning_box = layout.box()
            header_row = warning_box.row(align=True)
            header_row.prop(
                active_file,
                "show_warnings_section",
                text=f"EM Warnings ({warning_count})",
                icon='TRIA_DOWN',
                emboss=False,
            )
            help_op = header_row.operator("em.help_popup", text="", icon='QUESTION')
            help_op.title = "EM Warnings"
            help_op.text = (
                "Issues raised while reading this graph,\n"
                "whatever its source (GraphML or em.json).\n"
                "Common causes:\n"
                "- Missing site ID in the swimlane header\n"
                "- Epochs with placeholder dates (xx)\n"
                "- Nodes whose shape/colour matches no EM type\n"
                "- Groups with no palette colour, hence no role\n"
                "- Connections degraded to generic_connection\n"
                "Nothing here is guessed for you: fix the SOURCE\n"
                "graph, then reload."
            )
            help_op.url = "panels/em_setup.html#em-warnings"
            help_op.project = 'em_tools'

            if True:
                # Grouped by problem, biggest first. A flat list of ~100
                # near-identical lines is unreadable, and unread warnings
                # fix nothing.
                for group in groups:
                    grp_box = warning_box.box()
                    grp_box.label(
                        text=f"{group.label} ({group.count})",
                        icon=group.icon)
                    warning_col = grp_box.column(align=True)
                    shown = group.messages[:_MAX_WARNINGS_PER_GROUP]
                    for i, warning_msg in enumerate(shown):
                        # A warning that names an element gets a button
                        # that goes there: reading it and going to look
                        # are the same gesture. A warning with no record
                        # (a free-form line) simply has no button.
                        record = (group.records[i]
                                  if i < len(group.records) else None)
                        _draw_warning_row(warning_col, context,
                                          warning_msg, record)
                    hidden = group.count - _MAX_WARNINGS_PER_GROUP
                    if hidden > 0:
                        # Never let a cap read as "that was all of them".
                        warning_col.label(
                            text=f"… and {hidden} more of the same "
                                 f"(see the console for the full list)",
                            icon='DOT')

                op = warning_box.operator("em.open_docs", text="Data Funnel guide", icon="URL")
                op.url = "data_funnel.html#important-considerations"
                op.project = 'em'

        # DEPRECATED: DosCo is now integrated as an Auxiliary Resource type
        # The legacy DosCo section has been removed. DosCo is now managed
        # through the Auxiliary Resources UIList with file_type="dosco"
        # Legacy properties (dosco_dir on GraphMLFileItem) are kept for backward compatibility


    def _draw_auxiliary_files(self, context, layout, active_file):
        """I file ausiliari del grafo attivo (era in coda a `draw`)."""
        # Expanded settings
        box = layout.box()
        box.prop(active_file, "expanded", icon="TRIA_DOWN" if active_file.expanded else "TRIA_RIGHT", emboss=False)

        if active_file.expanded:
            # Lista dei file ausiliari
            row = box.row()
            row.template_list("AUXILIARY_UL_files", "", active_file, "auxiliary_files",
                            active_file, "active_auxiliary_index", rows=3)

            # Bottoni per aggiungere/rimuovere file ausiliari
            row = box.row(align=True)
            row.operator('auxiliary.add_file', text="Add", icon="ADD")
            row.operator('auxiliary.remove_file', text="Remove", icon="REMOVE")

            # Se c'è un file ausiliario selezionato
            if active_file.active_auxiliary_index >= 0 and active_file.auxiliary_files:
                aux_file = active_file.auxiliary_files[active_file.active_auxiliary_index]

                # Tipo (sempre visibile)
                row = box.row()
                row.prop(aux_file, "file_type", text="Type")

                # Path: mostra filepath solo per tipi che lo richiedono
                if aux_file.file_type not in ("dosco", "resource_collection"):
                    row = box.row()
                    row.prop(aux_file, "filepath", text="Path")

                # EMdb mapping
                if aux_file.file_type == "emdb_xlsx":
                    row = box.row()
                    row.prop(aux_file, "emdb_mapping", text="Format")
                    row.operator("emtools.open_mapping_preferences",
                                text="",
                                icon='PREFERENCES')

                elif aux_file.file_type == "pyarchinit":
                    row = box.row()
                    row.prop(aux_file, "pyarchinit_mapping", text="Table Mapping")
                    row.operator("emtools.open_mapping_preferences",
                                text="",
                                icon='PREFERENCES')
                    row = box.row()
                    row.prop(aux_file, "pyarchinit_import_geometries")
                    if aux_file.pyarchinit_import_geometries:
                        sub = box.row()
                        sub.alignment = 'RIGHT'
                        sub.prop(aux_file, "pyarchinit_geom_force_update")
                        if classify_georef_state(context.scene.em_georef) != STATE_CONFIGURED:
                            warn = box.row()
                            warn.label(
                                text="Set shift in Georeferencing panel first",
                                icon='ERROR',
                            )

                    # Mapping details (collapsible to reduce clutter)
                    if aux_file.pyarchinit_mapping != "none":
                        toggle_row = box.row(align=True)
                        icon = 'TRIA_DOWN' if aux_file.show_pyarchinit_mapping_info else 'TRIA_RIGHT'
                        toggle_row.prop(
                            aux_file,
                            "show_pyarchinit_mapping_info",
                            text="Mapping Info",
                            icon=icon,
                            emboss=False
                        )

                        if aux_file.show_pyarchinit_mapping_info:
                            desc_box = box.box()
                            mapping_data = get_mapping_description(aux_file.pyarchinit_mapping, "pyarchinit")
                            if mapping_data:
                                desc_box.label(text=f"Name: {mapping_data['name']}")
                                if "description" in mapping_data:
                                    desc_box.label(text=mapping_data["description"])
                                if "table_settings" in mapping_data:
                                    desc_box.label(text=f"Table: {mapping_data['table_settings']['table_name']}")

                elif aux_file.file_type == "dosco":
                    # DosCo folder path
                    row = box.row()
                    row.prop(aux_file, "dosco_folder", text="Set Path")

                    # Help button
                    op = row.operator("em.open_docs", text="", icon="HELP")
                    op.url = "panels/em_setup.html#emsetup"
                    op.project = 'em_tools'

                    # DosCo options
                    dosco_box = box.box()
                    _draw_wrapped_text(
                        dosco_box,
                        context,
                        "Populate extractors, documents and combiners using DosCo files:",
                    )

                    row = dosco_box.row()
                    row.prop(aux_file, "dosco_overwrite_paths", text="Overwrite paths with DosCo files")

                    row = dosco_box.row()
                    row.prop(aux_file, "dosco_preserve_web_urls", text="Preserve web URLs (don't overwrite http/https)")

                    # Info box with examples
                    info_box = dosco_box.box()
                    _draw_wrapped_text(
                        info_box,
                        context,
                        "When enabled, node paths will be linked to files in DosCo",
                    )
                    info_box.label(text="Examples:")
                    _draw_wrapped_text(
                        info_box,
                        context,
                        "Node GT16.D.01 -> Searches for GT16.D.01 and D.01 in DosCo",
                    )

                elif aux_file.file_type == "source_list":
                    # Source List - simple filepath
                    source_box = box.box()
                    _draw_wrapped_text(
                        source_box,
                        context,
                        "Source List updates descriptions for Document nodes",
                    )
                    _draw_wrapped_text(
                        source_box,
                        context,
                        "Excel file must contain a 'sources' sheet with:",
                    )
                    _draw_wrapped_text(
                        source_box,
                        context,
                        "Column 'Name': node name to match",
                    )
                    _draw_wrapped_text(
                        source_box,
                        context,
                        "Column 'Description': description to set",
                    )

                elif aux_file.file_type == "resource_collection":
                    # Resource Collection - standalone resource folder
                    row = box.row()
                    row.prop(aux_file, "resource_folder", text="Resources Folder")

                    # Warning if absolute path
                    if aux_file.resource_folder:
                        if os.path.isabs(aux_file.resource_folder) and not aux_file.resource_folder.startswith('//'):
                            warn_box = box.box()
                            warn_box.alert = True
                            warn_col = warn_box.column(align=True)
                            _draw_wrapped_text(
                                warn_col,
                                context,
                                "Use relative path (// prefix) for cross-PC compatibility",
                                icon='ERROR',
                            )
                            _draw_wrapped_text(
                                warn_col,
                                context,
                                "Example: //Resources or //../../SharedFolder/Resources",
                            )

                    # Target node types and scan mode
                    row = box.row()
                    row.prop(aux_file, "target_node_types", text="Target Nodes")

                    row = box.row()
                    row.prop(aux_file, "scan_mode", text="Scan Mode")

                    # Scan & Link button
                    row = box.row()
                    row.scale_y = 1.2
                    row.operator("auxiliary.import_now", text="Scan & Link Resources", icon='VIEWZOOM')

                    # U5 · the thumbnails are no longer made here, from a
                    # folder of this auxiliary file: the images of the units
                    # are resources, proposed by name in the EM tree and
                    # confirmed in Stratigraphy Manager ▸ Images of the unit,
                    # their thumbnails a cache keyed by sha256
                    box.label(text="Images of the units: Stratigraphy Manager ▸ Images of the unit",
                              icon='IMAGE_DATA')

                # ── Hybrid-C lifecycle: attached count, orphan
                # list, revert-this-aux (Phase 2). Only shown
                # when there is live injector data on the graph
                # for this auxiliary file. ──
                try:
                    from ..operators.aux_lifecycle import (
                        compute_injector_id_for_aux,
                        count_attached,
                        iter_orphans_for,
                    )
                    from s3dgraphy import get_graph as _sg_get_graph
                except ImportError:
                    compute_injector_id_for_aux = None

                if compute_injector_id_for_aux:
                    injector_id = compute_injector_id_for_aux(aux_file)
                    _graph = _sg_get_graph(active_file.name) if injector_id else None
                    attached = count_attached(_graph, injector_id) if injector_id else 0
                    orphan_entries = list(iter_orphans_for(_graph, injector_id)) \
                        if injector_id else []
                    if injector_id and (attached or orphan_entries):
                        life_box = box.box()
                        header_row = life_box.row(align=True)
                        header_row.label(
                            text=(f"Lifecycle — "
                                  f"{attached} attached"
                                  f"{', ' + str(len(orphan_entries)) + ' orphans' if orphan_entries else ''}"),
                            icon='FILE_REFRESH')
                        revert_op = header_row.operator(
                            "em.aux_revert_injector",
                            text="", icon='LOOP_BACK')
                        revert_op.injector_id = injector_id

                        if orphan_entries:
                            orph_row = life_box.row(align=True)
                            orph_icon = ('TRIA_DOWN'
                                         if aux_file.show_aux_orphans
                                         else 'TRIA_RIGHT')
                            orph_row.prop(
                                aux_file, "show_aux_orphans",
                                text=f"Orphan rows ({len(orphan_entries)})",
                                icon=orph_icon, emboss=False)
                            if aux_file.show_aux_orphans:
                                for entry in orphan_entries:
                                    kid = str(entry.get("key_id", "?"))
                                    entry_row = life_box.row(align=True)
                                    entry_row.label(
                                        text=kid, icon='ERROR')
                                    create_op = entry_row.operator(
                                        "em.aux_create_host_for_orphan",
                                        text="Create host",
                                        icon='ADD')
                                    create_op.injector_id = injector_id
                                    create_op.key_id = kid

            # ── B5 · HDT-O È USCITA ───────────────────────────────────
            # È un pannello suo (`graph_info/ui.py::VIEW3D_PT_EM_GraphInfo`),
            # subito dopo questo nel tab EM e chiuso di default. Il renderer
            # della sezione resta e non è stato duplicato: quel pannello chiama
            # lo stesso `_draw_body`.
            #
            # ── B6 · DTC È USCITA E NON TORNA ─────────────────────────────
            # La stessa funzione (`dtc_authoring.ui.draw_dtc_section`) la
            # disegna già il pannello `Resources & Shelf`, e là resta — in sola
            # consultazione. La ragione non è di spazio: il DTC è il grafo
            # dello STORAGE, non dell'interpretazione. L'authoring va a EM
            # Studio; Blender registra ciò che consuma.
            #
            # ── LA SEZIONE UTILS È USCITA ─────────────────────────────────
            # Convert 1.x→1.5, Create, Proxy Prefixes, Experimental e gli
            # strumenti sperimentali stanno nel menu EM in testata
            # (`em_header_menu.py` → EM ▸ Utils): sono comandi RARI e GLOBALI,
            # e un menu è il posto giusto per quelli. Un pannello d'ingresso
            # non è un cassetto degli attrezzi.
        ################################################################################
        ################################################################################


def draw_import_from_tables(layout, context, em_tools):
    """U4 · «Import from tables» (Analysis 1 of the UI audit): ONE gesture that
    makes a real graph from a table — Excel through a mapping, an Excel sheet,
    pyArchInit (SQLite or PostgreSQL, with its filters) — saves it as em.json
    and lists it with the other graphs; for pyArchInit, the US geometries too
    (Enzo Cocca's reader, unchanged). It took the place of the 3D GIS mode,
    whose fields these are."""
    box = layout.column()
    _say(box, "Makes a NEW graph from a table, saved as its own em.json.")
    can_import = draw_table_source(box, context, em_tools, geometries=True)

    # the new graph: its code and its em.json (both may stay empty)
    out = box.column(align=True)
    out.prop(em_tools, "table_graph_code", text="Graph code")
    out.prop(em_tools, "table_output_path", text="Save as")
    row = box.row(align=True)
    row.scale_y = 1.5
    row.enabled = can_import
    row.operator("em.import_from_table", text="New graph from the table", icon='IMPORT')


def _say(layout, sentence, icon='INFO'):
    """A sentence of a panel, wrapped by hand: Blender does not wrap labels."""
    import textwrap
    col = layout.column(align=True)
    for i, line in enumerate(textwrap.wrap(sentence, 46)):
        col.label(text=line, icon=icon if i == 0 else 'BLANK1')


def draw_reimport_table(layout, context, em_tools):
    """E2 · «Re-import a table»: the newer version of the table the active
    graph was made from updates that graph, which already has work on it."""
    box = layout.column()
    graph_ok = (0 <= em_tools.active_file_index < len(em_tools.graphml_files))
    _say(box, "Updates the active graph, which already has work on it, with a "
              "newer version of its table: each difference field by field, the "
              "epochs of the new units checked, the result written to its em.json.")
    _say(box, "Not an auxiliary file: an auxiliary is not saved into the graph, "
              "it is grafted on top of it each time the graph is loaded.", icon='BLANK1')
    if not graph_ok:
        box.label(text="Load the graph to update first", icon='ERROR')
        return
    can_import = draw_table_source(box, context, em_tools, geometries=False)
    row_g = em_tools.graphml_files[em_tools.active_file_index]
    row = box.row(align=True)
    row.scale_y = 1.5
    row.enabled = can_import and not em_tools.merge_active
    row.operator("em.reimport_table",
                 text=f"Update {row_g.graph_code or 'the graph'} from the table",
                 icon='FILE_REFRESH')
    if em_tools.merge_active:
        box.label(text="Choices waiting in Conflict Resolution (top of the Data Tree)", icon='ERROR')


def draw_table_source(box, context, em_tools, geometries=True):
    """The table: its kind and its fields, shared by Import from tables and
    Re-import a table (the same properties, so set once). → can it be read."""
    row = box.row()
    row.prop(em_tools, "table_import_type", expand=True)

    # Box specifico per le opzioni del tipo selezionato
    options_box = box.box()

    if em_tools.table_import_type == "generic_xlsx":
        options_box.label(text="One sheet of an Excel file:")

        # File Excel
        options_box.prop(em_tools, "generic_xlsx_file", text="Excel file")

        # Sheet dropdown (solo se file è selezionato e proprietà esiste)
        if em_tools.generic_xlsx_file and hasattr(em_tools, 'generic_xlsx_sheet'):
            options_box.prop(em_tools, "generic_xlsx_sheet", text="Sheet Name")

            # Colonna ID (solo se sheet è selezionato)
            if (hasattr(em_tools, 'generic_xlsx_sheet') and
                em_tools.generic_xlsx_sheet and
                em_tools.generic_xlsx_sheet != "none" and
                hasattr(em_tools, 'xlsx_id_column')):
                options_box.prop(em_tools, "xlsx_id_column", text="ID Column")

                # Colonna descrizione opzionale (solo se ID è selezionato)
                if (hasattr(em_tools, 'xlsx_id_column') and
                    em_tools.xlsx_id_column and
                    em_tools.xlsx_id_column != "none" and
                    hasattr(em_tools, 'generic_xlsx_desc_column')):
                    options_box.prop(em_tools, "generic_xlsx_desc_column", text="Description Column (Optional)")

    elif em_tools.table_import_type == "pyarchinit":
        options_box.label(text="A pyArchInit database:")
        options_box.prop(em_tools, "pyarchinit_connection_mode",
                         text="Connection", expand=True)
        if em_tools.pyarchinit_connection_mode == "postgres":
            pg_box = options_box.box()
            pg_box.prop(em_tools, "pyarchinit_pg_host", text="Host")
            pg_box.prop(em_tools, "pyarchinit_pg_port", text="Port")
            pg_box.prop(em_tools, "pyarchinit_pg_dbname", text="Database")
            pg_box.prop(em_tools, "pyarchinit_pg_user", text="User")
            pg_box.prop(em_tools, "pyarchinit_pg_password", text="Password")
            creds = pg_box.row(align=True)
            creds.operator("emtools.pyarchinit_pg_save_password",
                           text="Save to keychain", icon='LOCKED')
            creds.operator("emtools.pyarchinit_pg_forget_password",
                           text="Forget", icon='UNLOCKED')
        else:
            options_box.prop(em_tools, "pyarchinit_db_path",
                             text="SQLite Database")
        options_box.prop(em_tools, "pyarchinit_mapping", text="Select Mapping")
        options_box.operator("emtools.open_mapping_preferences",
                    text="",
                    icon='PREFERENCES')
        row = options_box.row()
        if geometries:
            row.prop(em_tools, "pyarchinit_import_geometries")
        if geometries and em_tools.pyarchinit_import_geometries:
            sub = options_box.row()
            sub.alignment = 'RIGHT'
            sub.prop(em_tools, "pyarchinit_geom_force_update")
            if classify_georef_state(context.scene.em_georef) != STATE_CONFIGURED:
                warn = options_box.row()
                warn.label(
                    text="Set shift in Georeferencing panel first",
                    icon='ERROR',
                )

        # Mostra info sul mapping selezionato
        if em_tools.pyarchinit_mapping != "none":
            desc_box = options_box.box()
            desc_box.label(text="Mapping Info:")
            mapping_data = get_mapping_description(em_tools.pyarchinit_mapping, "pyarchinit")
            if mapping_data:
                row = desc_box.row()
                row.label(text=f"Name: {mapping_data['name']}")
                if "description" in mapping_data:
                    desc_box.label(text=mapping_data["description"])
                if "table_settings" in mapping_data:
                    desc_box.label(text=f"Table: {mapping_data['table_settings']['table_name']}")

        # Dynamic filter dropdowns (populated by the mapping's
        # ``is_filter`` columns — see s3dgraphy 1.6).
        active_filters = [
            i for i in range(1, 6)
            if em_tools.get(f"pyarchinit_filter_{i}_column")
        ]
        if active_filters:
            filter_box = options_box.box()
            filter_box.label(text="Filter rows by:", icon='FILTER')
            for i in active_filters:
                label = em_tools.get(
                    f"pyarchinit_filter_{i}_label", f"Filter {i}"
                )
                required = em_tools.get(
                    f"pyarchinit_filter_{i}_required", False
                )
                text = label + (" *" if required else "")
                row = filter_box.row()
                row.prop(em_tools, f"pyarchinit_filter_{i}", text=text)

    elif em_tools.table_import_type == "emdb_xlsx":
        options_box.label(text="An Excel read through a mapping:")
        options_box.prop(em_tools, "emdb_xlsx_file", text="Excel file")
        options_box.prop(em_tools, "emdb_mapping", text="Mapping")
        options_box.operator("emtools.open_mapping_preferences",
                    text="",
                    icon='PREFERENCES')

        # Mostra una descrizione del formato selezionato
        if em_tools.emdb_mapping != "none":
            desc_box = options_box.box()
            desc_box.label(text="Format Description:")
            mapping_data = get_mapping_description(em_tools.emdb_mapping)
            if mapping_data:
                # Header
                row = desc_box.row()
                row.label(text=f"Name: {mapping_data['name']}")

                # Description
                if "description" in mapping_data:
                    desc_box.label(text=mapping_data["description"])

                # Required Excel columns
                if "required_columns" in mapping_data:
                    col_box = desc_box.box()
                    col_box.label(text="Required Excel columns:")
                    for col in mapping_data["required_columns"]:
                        col_box.label(text=f"- {col}")

    # Validazione campi obbligatori per abilitare il pulsante Import
    can_import = False

    if em_tools.table_import_type == "generic_xlsx":
        # Richiede: file, sheet, ID column
        can_import = bool(
            em_tools.generic_xlsx_file and
            hasattr(em_tools, 'generic_xlsx_sheet') and
            em_tools.generic_xlsx_sheet and
            em_tools.generic_xlsx_sheet != "none" and
            hasattr(em_tools, 'xlsx_id_column') and
            em_tools.xlsx_id_column and
            em_tools.xlsx_id_column != "none"
        )
    elif em_tools.table_import_type == "pyarchinit":
        # Richiede un mapping e una connessione valida: in SQLite
        # il file DB, in PostgreSQL host+db+user (la password è
        # verificata all'avvio dell'import, non qui — #27 Sub-2).
        conn_mode = getattr(em_tools, "pyarchinit_connection_mode", "sqlite")
        if conn_mode == "postgres":
            conn_ok = bool(
                (em_tools.pyarchinit_pg_host or "").strip() and
                (em_tools.pyarchinit_pg_dbname or "").strip() and
                (em_tools.pyarchinit_pg_user or "").strip()
            )
        else:
            conn_ok = bool(em_tools.pyarchinit_db_path)
        can_import = bool(
            conn_ok and
            em_tools.pyarchinit_mapping != "none"
        )
    elif em_tools.table_import_type == "emdb_xlsx":
        # Richiede: file, mapping
        can_import = bool(
            em_tools.emdb_xlsx_file and
            em_tools.emdb_mapping != "none"
        )

    return can_import


class VIEW3D_PT_em_graph_info(bpy.types.Panel):
    """P2 (6 Oct 2026) · «Graph info» as a sub-panel of the EM Data Tree,
    closed by default. It was a box with a toggle (`em_tools.show_graph_info`)
    saved in the .blend: a file saved with it open greeted every reopening
    with the numbers of the graph. A sub-panel opens and closes like the
    others, and a new one is closed. The property stays (it is in saved
    files) and nothing draws it."""
    bl_label = "Graph info"
    bl_idname = "VIEW3D_PT_em_graph_info"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM"
    bl_parent_id = "VIEW3D_PT_EM_Tools_Setup"
    bl_order = 0
    bl_options = {'DEFAULT_CLOSED'}

    @classmethod
    def poll(cls, context):
        em_tools = context.scene.em_tools
        return 0 <= em_tools.active_file_index < len(em_tools.graphml_files)

    def draw(self, context):
        em_tools = context.scene.em_tools
        active_file = em_tools.graphml_files[em_tools.active_file_index]
        EM_SetupPanel._draw_graph_info(EM_SetupPanel, context, self.layout, active_file)


#: MICRO-EMTOOLS-PANNELLO · the three voices of «Import», one shown at a time
IMPORT_SECTIONS = (
    ("TABLES", "From tables", "Import from tables: a table (pyArchInit, EMdb, "
     "an xlsx) makes a NEW graph, saved as em.json"),
    ("REIMPORT", "Re-import", "Re-import a table: the newer version of the "
     "table a graph came from, into that graph"),
    ("AUX", "Auxiliary files", "The tables, DosCo and source lists that "
     "ENRICH the active graph, grafted on it at each load"),
)


def _draw_auxiliary_section(layout, context):
    em_tools = context.scene.em_tools
    if em_tools.active_file_index < 0 or not len(em_tools.graphml_files):
        layout.label(text="Add and load a graph first: the auxiliary files enrich it", icon='INFO')
        return
    active_file = em_tools.graphml_files[em_tools.active_file_index]
    _say(layout, "Not saved into the graph: grafted on top of the loaded "
                 "graph each time it is loaded. To change the graph "
                 "itself, Re-import a table.")
    EM_SetupPanel._draw_auxiliary_files(None, context, layout, active_file)


class VIEW3D_PT_em_import(bpy.types.Panel):
    """MICRO-EMTOOLS-PANNELLO (E.D., 30 Oct 2026) · «Import from tables»,
    «Re-import a table» and «Auxiliary files» were three sub-panels, three
    rows of the closed tree: now ONE, «Import», with the three as a choice at
    its head and the chosen one's form under it (U6/E2: a table that makes a
    graph · the same table newer into its graph · the files that enrich it)."""
    bl_label = "Import"
    bl_idname = "VIEW3D_PT_em_import"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM"
    bl_parent_id = "VIEW3D_PT_EM_Tools_Setup"
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}

    def draw(self, context):
        layout = self.layout
        wm = context.window_manager
        layout.row(align=True).prop(wm, "em_import_section", expand=True)
        which = wm.em_import_section
        if which == "REIMPORT":
            draw_reimport_table(layout, context, context.scene.em_tools)
        elif which == "AUX":
            _draw_auxiliary_section(layout, context)
        else:
            draw_import_from_tables(layout, context, context.scene.em_tools)
        _draw_graphml_deprecated(layout)


def _draw_graphml_deprecated(layout):
    """EMT-B (E.D. 22 Dec 2026) · GraphML stays in Import, at the bottom,
    marked deprecated: the rational way is EMStudio, and the work is in
    em.json. Nothing new: a GraphML is still loaded as the Path of a graph
    (+ Add graph, then Load), and turned into an em.json at load."""
    box = layout.box()
    col = box.column(align=True)
    col.label(text="GraphML: deprecated — better imported from EMStudio",
              icon='FILE_CACHE')
    sub = col.column(align=True)
    sub.scale_y = 0.8
    sub.label(text="A .graphml as a graph's Path still loads (+ Add graph, Load)")
    sub.label(text="and becomes an em.json")
    box.operator("em.open_in_emstudio", text="Open in EMStudio", icon='WINDOW')


class AUXILIARY_MT_context_menu(bpy.types.Menu):
    bl_idname = "AUXILIARY_MT_context_menu"
    bl_label = "Auxiliary File Specials"

    def draw(self, context):
        layout = self.layout
        em_tools = context.scene.em_tools
        graphml = em_tools.graphml_files[em_tools.active_file_index]
        aux_file = graphml.auxiliary_files[graphml.active_auxiliary_index]

        layout.operator("auxiliary.reload", text="Reload File")
        layout.operator("auxiliary.import_now", text="Import Now")
        layout.separator()

        # Sottomenu per il tipo di file
        layout.prop(aux_file, "file_type", text="Change Type")

        if aux_file.file_type == "emdb_xlsx":
            layout.prop(aux_file, "emdb_mapping", text="Change Format")


# ============================================================================
# CLASSES TUPLE (UI classes only, not helper functions)
# ============================================================================

classes = (
    AUXILIARY_UL_files,
    EMTOOLS_UL_files,
    EM_SetupPanel,
    VIEW3D_PT_em_graph_info,
    VIEW3D_PT_em_import,
    AUXILIARY_MT_context_menu,
)


# ============================================================================
# REGISTER/UNREGISTER
# ============================================================================

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.em_import_section = bpy.props.EnumProperty(
        name="Import", items=IMPORT_SECTIONS, default="TABLES",
        description="Which of the three: from tables, re-import, auxiliary files")


def unregister():
    try:
        del bpy.types.WindowManager.em_import_section
    except AttributeError:
        pass
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except Exception as e:
            print(f"Error unregistering {cls.__name__}: {e}")


if __name__ == "__main__":
    register()


#: the module function under another name, for the method whose argument
#: shadows it
_all_warnings = warning_messages
