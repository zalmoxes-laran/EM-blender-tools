"""EM16-UX · dove sta ogni pannello, e le regole che il riordino ha fissato.

Le decisioni sono di E.D. (11-09-2026). Queste prove le recintano, e il criterio
che recintano è quello dichiarato nel prompt:

  · i **manager** registrano e curano entità del grafo → in alto;
  · gli **strumenti** producono geometria → annidati sotto un contenitore;
  · la **lente** non crea e non registra, cambia come vedi → accanto a ciò che
    mostra.

Le prove leggono i SORGENTI e non Blender, per una ragione: `bl_category` e
`bl_order` sono DICHIARAZIONI, e ciò che si vuole recintare è la dichiarazione —
un pannello che si sposta perché qualcuno ha cambiato l'ordine di registrazione
è esattamente il guasto che questo riordino chiude. La resa a schermo è stata
verificata in un Blender vero e sta nel referto.
"""

import ast
import pathlib
import re

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent

#: `build/` è un artefatto: contiene una copia di ogni file, e senza escluderla
#: ogni pannello si conterebbe due volte.
_ESCLUSI = ("__pycache__", ".venv", "build/", "tests/", "wheels/", "_dead_code/")


def _sorgenti():
    for f in sorted(_REPO.rglob("*.py")):
        rel = str(f.relative_to(_REPO))
        if any(x in rel for x in _ESCLUSI):
            continue
        yield rel, f


def _pannelli():
    """Ogni Panel dei sorgenti → categoria, order, parent, label."""
    out = {}
    for rel, f in _sorgenti():
        t = f.read_text(errors="replace")
        if "bl_category" not in t and "bl_parent_id" not in t:
            continue
        for m in re.finditer(r'^class\s+(\w+)\s*\([^)]*Panel[^)]*\)\s*:', t, re.M):
            fine = t.find("\nclass ", m.end())
            corpo = t[m.end(): fine if fine > 0 else len(t)]

            def v(k, _c=corpo):
                mm = re.search(rf'^\s+{k}\s*=\s*(.+)$', _c, re.M)
                if not mm:
                    return ""
                return mm.group(1).split("#")[0].strip().strip("\"'")

            out[m.group(1)] = {
                "file": rel, "categoria": v("bl_category"),
                "order": v("bl_order"), "parent": v("bl_parent_id"),
                "label": v("bl_label"),
            }
    return out


PANNELLI = _pannelli()

#: il sorgente del pannello d'ingresso, che è dove atterra la maggior parte
#: di questi giri. Le prove ne prendono FETTE fra marcatori.
SETUP = (_REPO / "em_setup" / "ui.py").read_text()
#: il menu EM in testata alla 3D View (EM16-UX punto C)
MENU = (_REPO / "em_header_menu.py").read_text()


def _senza_overview():
    """Il pannello `VIEW3D_PT_EM_Overview` NON deve esistere.

    UX3/A l'aveva creato per portarci la scala di promozione. E.D. l'ha
    guardato e l'ha eliminato: «il pannello overview non ha senso per me,
    eliminalo per ora». Questo aiuto esiste perché la rimozione sia
    *asserita* e non solo fatta: se un giorno torna, torna di proposito.
    """
    assert "class VIEW3D_PT_EM_Overview" not in SETUP
    return SETUP


def _carica(nome, rel):
    """Carica per PERCORSO un modulo dell'addon: i suoi `__init__.py`
    importano bpy e fuori da Blender non si caricano."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(nome, _REPO / rel)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _group_nodes():
    return _carica("_gn_ux", "rm_manager/group_nodes.py")


# ═══ A · TRE TAB, NON QUATTRO ════════════════════════════════════════════════

def test_LA_TAB_EM_SHELF_NON_ESISTE_PIU():
    """Il suo pannello si è trasferito, non è sparito: vedi la prova dopo."""
    orfani = {n: p["file"] for n, p in PANNELLI.items()
              if p["categoria"] == "EM Shelf"}
    assert orfani == {}, orfani


def test_LE_VERSIONI_E_I_LOD_SONO_NELL_OFFICINA():
    """U6 · Asset versions (le versioni e il cambio di LOD, U1) è il 3D. EMT-B
    (E.D. 22 dic 2026): nella postazione Model Workshop, seconda dopo l'RM. La
    sua classe nasce dentro una funzione, che lo scanner dei pannelli non
    legge: si guarda il sorgente."""
    src = (_REPO / "sync_manager" / "asset_versions.py").read_text()
    m = re.search(r'bl_label = "Asset versions".*?bl_category = "([^"]+)"\s*'
                  r'bl_parent_id = "([^"]+)".*?bl_order = (\d+)', src, re.S)
    assert m and m.groups() == ("EM", "EM_PT_ws_model_workshop", "2"), m and m.groups()


def test_E_LA_TAB_E_UNA_SOLA():
    """EMT-B (E.D., 22 dic 2026): «una sola scheda EM con quattro pannelli».
    Prima erano due (T1, 5 ott 2026: «EM» ed «EM Scene»); «EM Scene» sparisce
    perché tutto il suo contenuto passa in «EM»."""
    cat = {p["categoria"] for p in PANNELLI.values() if p["categoria"]}
    assert cat == {"EM"}, sorted(cat)


#: EMT-B · le quattro postazioni, nell'ordine (idname, label)
POSTAZIONI = (("EM_PT_ws_graph_time", "Graph & Time"),
              ("EM_PT_ws_model_workshop", "Model Workshop"),
              ("EM_PT_ws_refinement", "Refinement"),
              ("EM_PT_ws_exchange", "Exchange"))

#: EMT-B · ogni pannello vivo → la sua postazione, nell'ordine del MICRO
FIGLI = {
    "EM_PT_ws_graph_time": ["EM_SetupPanel", "VIEW3D_PT_ToolsPanel", "VIEW3D_PT_BasePanel",
                            "CF_PT_CronoFilterPanel", "VIEW3D_PT_activity_manager",
                            "VIEW3D_PT_ParadataPanel", "VIEW3D_PT_visual_panel",
                            "VIEW3D_PT_EM_GraphInfo"],
    #: EMT-E · l'officina produce: RM, (Asset versions), proiezione, georef.
    "EM_PT_ws_model_workshop": ["VIEW3D_PT_RM_Manager", "VIEW3D_PT_proxy_projection_panel",
                                "EM_PT_georef"],
    "EM_PT_ws_refinement": ["VIEW3D_PT_proxy_offset", "VIEW3D_PT_RMDoc_Manager",
                            "VIEW3D_PT_Anastylosis_Manager", "VIEW3D_PT_3DDocumentManager",
                            "EM_PT_retired_in_refinement"],
    #: EMT-E · lo scambio: (EMStudio e la stanza nel corpo), Files, Scaffale,
    #: Project storage, Publication Deck, gli export ultimi
    "EM_PT_ws_exchange": ["EM_PT_resources", "EM_PT_shelf", "EM_PT_project_storage",
                          "VIEW3D_PT_em_publication_deck", "EM_PT_exchange_exports"],
}


def test_LE_QUATTRO_POSTAZIONI_nell_ordine_e_solo_Graph_and_Time_aperta():
    top = {n: p for n, p in PANNELLI.items() if not p["parent"]}
    assert sorted(top, key=lambda n: int(top[n]["order"])) == [i for i, _ in POSTAZIONI], top
    for idn, label in POSTAZIONI:
        assert PANNELLI[idn]["label"] == label, (idn, PANNELLI[idn])
    src = (_REPO / "workstations.py").read_text()
    for idn, _ in POSTAZIONI:
        i = src.index(f"class {idn}(")
        corpo = src[i:src.index("\nclass ", i + 10) if "\nclass " in src[i + 10:] else len(src)]
        chiusa = "bl_options = {\"DEFAULT_CLOSED\"}" in corpo
        assert chiusa == (idn != "EM_PT_ws_graph_time"), idn


def test_OGNI_PANNELLO_VIVO_E_FIGLIO_DELLA_POSTAZIONE_GIUSTA_nell_ordine():
    for ws, figli in FIGLI.items():
        k = {n: int(p["order"]) for n, p in PANNELLI.items() if p["parent"] == ws}
        assert sorted(k, key=k.get) == figli, (ws, sorted(k, key=k.get))
    #: Asset versions nasce in una funzione: la prova sopra lo guarda
    #: nel sorgente, ed è il secondo dell'officina (fra RM e proiezione)
    assert int(PANNELLI["VIEW3D_PT_RM_Manager"]["order"]) < 2 < \
        int(PANNELLI["VIEW3D_PT_proxy_projection_panel"]["order"])


def test_LE_POSTAZIONI_PARLANO_ITALIANO_dal_sistema_di_traduzione():
    src = (_REPO / "workstations.py").read_text()
    for it in ("Il grafo e il tempo", "L'officina del modello", "La rifinitura", "Lo scambio"):
        assert f'"{it}"' in src, it
    assert "bpy.app.translations.register(__name__, blender_dict())" in src


def test_EXCHANGE_ridisegna_comandi_che_esistono():
    """Nessun operatore nuovo: consegna dei proxy, la stanza, gli export.
    EMT-E: era Delivery; il corpo disegna EMStudio e poi la stanza, gli
    export sono l'ultimo figlio."""
    src = _codice((_REPO / "workstations.py").read_text())
    for op in ("em.proxies_write_files", "em.proxies_send_to_emstudio",
               "draw_place_commands", "draw_mode_row", 'menu_contents("EM_MT_export")'):
        assert op in src, op
    #: …e la barra della Stratigrafia non li ripete più
    strat = _codice((_REPO / "stratigraphy_manager" / "ui.py").read_text())
    assert "em.proxies_write_files" not in strat
    assert "em.proxies_send_to_emstudio" not in strat
    #: EMT-E · nel corpo di Exchange: prima EMStudio, poi la stanza
    i = src.index("class EM_PT_ws_exchange(")
    corpo = src[i:min(src.index("\nclass ", i + 10), src.index("\ndef ", i + 10))]
    assert corpo.index("_draw_proxies(layout, context)") < \
        corpo.index("_draw_room(layout, context)")
    assert "_draw_exports" not in corpo, "gli export sono l'ultimo figlio"


def test_L_OFFICINA_PRODUCE_files_e_project_storage_sono_nello_scambio():
    """EMT-E (E.D., 22 dic 2026): Files e Project storage sono input/output."""
    officina = [n for n, p in PANNELLI.items()
                if p["parent"] == "EM_PT_ws_model_workshop"]
    for via in ("EM_PT_resources", "EM_PT_project_storage", "EM_PT_shelf"):
        assert via not in officina, via
        assert PANNELLI[via]["parent"] == "EM_PT_ws_exchange", via


def test_GRAPHML_RESTA_IN_IMPORT_IN_FONDO_segnato_deprecato():
    i = SETUP.index("class VIEW3D_PT_em_import")
    corpo = SETUP[i:SETUP.index("\ndef _draw_graphml_deprecated", i)]
    assert corpo.rstrip().splitlines()[-1].strip() == "_draw_graphml_deprecated(layout)", \
        "in fondo a Import"
    assert "GraphML: deprecated — better imported from EMStudio" in SETUP


def test_CONFLICT_RESOLUTION_E_UN_AVVISO_NEL_DATA_TREE_non_un_pannello():
    assert "EMTOOLS_PT_conflict_resolution" not in PANNELLI
    src = (_REPO / "operators" / "merge_conflict_ui.py").read_text()
    assert "class ConflictWarning:" in src
    assert "class EMTOOLS_PT_conflict_resolution" not in src
    assert "ConflictWarning.draw_if_any(layout, context)" in _codice(_data_tree())
    #: …disegnato solo quando c'è un conflitto
    i = src.index("def draw_if_any")
    assert "if not cls.active(context):" in src[i:i + 300]
    #: …con gli stessi comandi di prima
    for op in ("em.resolve_conflict", "em.resolve_all_conflicts", "em.apply_merge",
               "em.cancel_merge"):
        assert op in src, op


@pytest.mark.parametrize("classe,postazione", [
    (figlio, ws) for ws, figli in FIGLI.items() for figlio in figli
])
def test_OGNI_PANNELLO_E_DOVE_IL_PROMPT_DICE(classe, postazione):
    assert classe in PANNELLI, f"{classe} non esiste più: sparito nel trasloco?"
    assert PANNELLI[classe]["categoria"] == "EM", PANNELLI[classe]
    assert PANNELLI[classe]["parent"] == postazione, PANNELLI[classe]


def test_NESSUN_PANNELLO_E_SPARITO_NEL_TRASLOCO():
    """Il conto, perché un trasloco perde le cose in silenzio.

    30 pannelli prima (i 28 di primo livello più i 4 figli del graph editor e
    il `Settings` di Surface Areas, meno i doppi), più due da EM16-UX: il
    contenitore `EM_PT_proxy_surface_tools` e `VIEW3D_PT_EM_GraphInfo`
    (HDT-O, che torna pannello). UX3 ne aveva aggiunto un terzo,
    `VIEW3D_PT_EM_Overview`, e E.D. l'ha eliminato: quindi si era tornati a 32.
    NIGHT-DECK ne aggiunge uno — `VIEW3D_PT_em_publication_deck`, il
    Publication Deck in EM Bridge — e siamo a 33. MICRO-EMTOOLS-PROXY ne
    aggiunge uno, `VIEW3D_PT_em_readings` (le letture 3D, figlio del Visual
    Manager perché è la lente): 34.
    MICRO-EMTOOLS-MENO-E-MEGLIO (U3) stacca il grafo nel Node Editor: via
    i quattro pannelli di EMGraph Tools e il pannello EMGraph del 3D, ora in
    `_dead_code/graph_editor/`: 29. U4 ne aggiunge uno, «Import from tables»
    (`VIEW3D_PT_import_from_tables`, figlio di EM Data Tree), che prende il
    posto della modalità 3D GIS: 30. U6 divide l'EM Data Tree nei suoi tre
    mestieri, e gli ausiliari diventano il figlio `VIEW3D_PT_auxiliary_files`:
    31. E2 (decisioni della sera) aggiunge «Re-import a table»
    (`VIEW3D_PT_reimport_table`), accanto a Import from tables: 32; E3 porta
    Tapestry fuori, add-on suo (`TAPESTRY_PT_main_panel` non è più qui): 31.
    MICRO-DOVE-LAVORI (T1, D1): «Export Manager» ed «Export statistics»
    diventano dialoghi di EM ▸ Export, «EM Server» (mai importato) va in
    `_dead_code/`: 28.
    MICRO tre pannelli (13 ott 2026): «Project storage»
    (`EM_PT_project_storage`), le impostazioni del progetto tolte dai gesti
    quotidiani di Files: 32.
    MICRO-EMTOOLS-PANNELLO (30 ott 2026): «Where you work»
    (`VIEW3D_PT_em_sync`) diventa la prima riga dell'EM Data Tree, e i tre
    figli Import from tables / Re-import a table / Auxiliary files diventano
    UN figlio, «Import» (`VIEW3D_PT_em_import`): 32 − 1 − 3 + 1 = 29.
    MICRO EMT-B (E.D., 22 dic 2026): una scheda e quattro postazioni. Via le
    due teste di EM Scene (Contents, Space: −2), il contenitore «Proxy &
    surface tools» (−1), Proxy Box (−1), Surface Areas con le sue Settings
    (−2), Conflict Resolution, ora un avviso nel Data Tree (−1); dentro le
    quattro postazioni (+4) e il riquadro «Now in EMStudio» della Refinement
    (+1): 29 − 7 + 5 = 27.
    Il registro dei ritirati (`retired_tools.REGISTRY`) è l'ECCEZIONE
    DICHIARATA di questa prova: un pannello che manca deve essere un ritirato
    «removed», o non c'è perché il trasloco l'ha perso.
    Nessuno via per sbaglio — verificato contandoli, non stimandoli.
    """
    import importlib.util
    spec = importlib.util.spec_from_file_location("_rt_ux", _REPO / "retired_tools.py")
    rt = importlib.util.module_from_spec(spec)
    import sys
    sys.modules["_rt_ux"] = rt  # a dataclass wants its module registered
    spec.loader.exec_module(rt)
    tolti = {p for r in rt.REGISTRY if r.state == rt.REMOVED for p in r.panels}
    assert tolti == {"PROXYBOX_PT_main_panel", "VIEW3D_PT_SurfaceAreale",
                     "VIEW3D_PT_SurfaceAreale_Settings"}, tolti
    assert not (tolti & set(PANNELLI)), "un ritirato «removed» è ancora un pannello"
    #: i disabilitati restano pannelli: solo il riquadro
    for r in rt.REGISTRY:
        if r.state == rt.DISABLED:
            assert set(r.panels) <= set(PANNELLI), r.panels
    #: EMT-E: 28, gli export di Exchange sono diventati il suo ultimo figlio
    assert len(PANNELLI) == 28, sorted(PANNELLI)
    assert "VIEW3D_PT_em_sync" not in PANNELLI
    for gone in ("EM_PT_scene_contents", "EM_PT_scene_space", "EM_PT_proxy_surface_tools",
                 "EMTOOLS_PT_conflict_resolution"):
        assert gone not in PANNELLI, gone
    for gone in ("VIEW3D_PT_ExportPanel", "EM_PT_ExportPanel", "VIEW3D_PT_ServerPanel"):
        assert gone not in PANNELLI, gone
    assert "TAPESTRY_PT_main_panel" not in PANNELLI
    assert PANNELLI["VIEW3D_PT_em_import"]["parent"] == "VIEW3D_PT_EM_Tools_Setup"
    for gone in ("VIEW3D_PT_reimport_table", "VIEW3D_PT_auxiliary_files",
                 "VIEW3D_PT_import_from_tables"):
        assert gone not in PANNELLI, gone
    assert not any(n.startswith("GRAPHEDIT_PT_") or n == "VIEW3D_PT_graphedit_sync" for n in PANNELLI)
    assert PANNELLI["VIEW3D_PT_em_readings"]["parent"] == "VIEW3D_PT_visual_panel"
    assert "VIEW3D_PT_EM_Overview" not in PANNELLI


# ═══ A1 · GLI STRUMENTI DI DISEGNO: CHE COSA RESTA ═════════════════════════

def test_IL_CONTENITORE_DEGLI_STRUMENTI_NON_C_E_PIU_e_i_ritirati_sono_un_riquadro():
    """EMT-B · Proxy Box e Surface Areas sono tolti (E.D.: «puoi già
    toglierli»): il contenitore teneva solo Offset proxy, ed è in _dead_code.
    Al loro posto, per un rilascio, il riquadro «Now in EMStudio» nella
    Refinement, che disegna SOLO i riquadri del registro (più la riga del
    ponte degli areali, l'unica strada per cui un areale di EMStudio torna)."""
    assert "EM_PT_proxy_surface_tools" not in PANNELLI
    assert (_REPO / "_dead_code" / "proxy_surface_tools.py").exists()
    p = PANNELLI["EM_PT_retired_in_refinement"]
    assert p["parent"] == "EM_PT_ws_refinement" and p["label"] == "Now in EMStudio"
    src = (_REPO / "workstations.py").read_text()
    i = src.index("class EM_PT_retired_in_refinement")
    corpo = _codice(src[i:src.index("\ndef ", i)])
    assert "rt.draw_box(self.layout, r)" in corpo
    assert corpo.count(".operator(") == 0, "il riquadro non chiama operatori da sé"


def test_OFFSET_PROXY_E_UNO_STRUMENTO_NON_UNA_LENTE():
    """La regola: sposta geometria, quindi è uno strumento. Il Visual Manager
    è la lente — colora proprietà del grafo — e colorare non è questo. (U2:
    «Offset proxy» prende il posto del gonfiaggio, ora in _dead_code.) EMT-B:
    nella Refinement, il primo."""
    assert PANNELLI["VIEW3D_PT_proxy_offset"]["parent"] == "EM_PT_ws_refinement"
    assert PANNELLI["VIEW3D_PT_proxy_offset"]["order"] == "1"
    assert "VIEW3D_PT_ProxyInflatePanel" not in PANNELLI


def test_LA_PROIEZIONE_E_NELL_OFFICINA_segnata_sperimentale():
    """EMT-B (domanda 10 del bozzetto): la proiezione dei proxy sull'RM resta,
    nell'officina, con la parola «experimental» a destra del titolo (l'icona
    resta a sinistra). Misurato il 22 dic: il pannello non era registrato da
    nessuno; ora lo registra il suo pacchetto, e il poll lo mostra solo con
    le funzioni sperimentali accese."""
    p = PANNELLI["VIEW3D_PT_proxy_projection_panel"]
    assert p["parent"] == "EM_PT_ws_model_workshop", p
    src = (_REPO / "proxy_to_rm_projection" / "ui.py").read_text()
    i = src.index("def draw_header_preset")
    assert 'label(text="experimental")' in src[i:i + 300]
    init = (_REPO / "proxy_to_rm_projection" / "__init__.py").read_text()
    assert "bpy.utils.register_class(VIEW3D_PT_proxy_projection_panel)" in init


def test_E_IL_VISUAL_MANAGER_RESTA_NEL_TAB_EM():
    """Non per abitudine: colora proprietà del grafo, non oggetti — la mesh è
    la superficie su cui il grafo si rende visibile."""
    assert PANNELLI["VIEW3D_PT_visual_panel"]["categoria"] == "EM"
    assert PANNELLI["VIEW3D_PT_visual_panel"]["parent"] == "EM_PT_ws_graph_time"


def test_E_CRONOFILTER_E_ADIACENTE_A_EPOCHS():
    """In multigrafo CronoFilter prende il posto di Epochs: adiacenti, e la
    fusione è una fase successiva (fuori scope, dichiarato)."""
    assert int(PANNELLI["CF_PT_CronoFilterPanel"]["order"]) == \
        int(PANNELLI["VIEW3D_PT_BasePanel"]["order"]) + 1


def test_IL_DOCUMENT_MANAGER_E_NELLA_RIFINITURA_cosi_com_e():
    """EMT-B (domanda 7: «adesso così com'è; in una seconda mandata lo
    semplifichiamo»): nella Refinement, dopo RMDoc e Anastilosi, intero."""
    p = PANNELLI["VIEW3D_PT_3DDocumentManager"]
    assert p["parent"] == "EM_PT_ws_refinement" and p["order"] == "4", p


# ═══ A2 · FILES E SCAFFALE (U6: erano «Resources & Shelf») ═══════════════════

def test_IL_PANNELLO_NON_SI_CHIAMA_PIU_COME_LA_SUA_TAB():
    """U6 · «Files», come nella barra di EMStudio; T1 · nel 3D (EM Scene),
    dopo Asset versions."""
    p = PANNELLI["EM_PT_resources"]
    # MICRO tre pannelli (13 Oct 2026) · «Files», the everyday gestures; the
    # project's settings are «Project storage», closed, below it
    assert p["label"] == "Files", p["label"]
    assert PANNELLI["EM_PT_project_storage"]["label"] == "Project storage"
    assert p["categoria"] == "EM"
    assert p["parent"] == "EM_PT_ws_exchange"  # EMT-E: era nell'officina
    assert p["label"] != p["categoria"]


def test_LO_SHELF_E_DISABILITATO_un_riquadro_e_niente_altro():
    """EMT-B (domanda 4): lo Scaffale è disabilitato con il meccanismo dei
    ritirati — il pannello resta (nell'officina, dov'erano i Files) e disegna
    SOLO il riquadro «Now in EMStudio»; i suoi operatori dicono di no nel
    poll; le PropertyGroup restano registrate. Si toglie nella 1.7."""
    p = PANNELLI["EM_PT_shelf"]
    assert p["parent"] == "EM_PT_ws_exchange", p  # EMT-E: accanto a Files
    src = (_REPO / "shelf_tool" / "ui.py").read_text()
    i = src.index("class EM_PT_shelf")
    j = src.index("\nclasses = (", i)
    corpo = _codice(src[i:j])
    assert 'draw_box(self.layout, entry("shelf"))' in corpo
    assert ".operator(" not in corpo and "template_list" not in corpo
    ops = (_REPO / "shelf_tool" / "operators.py").read_text()
    assert 'retire_operator(cls, "shelf")' in ops
    props = (_REPO / "shelf_tool" / "properties.py").read_text()
    assert "class EM_ShelfProps(PropertyGroup)" in props


def test_LE_DUE_SEZIONI_CARTELLO_sono_sparite():
    """Dicevano solo «managed in the Document Manager panel». Un pannello tiene
    solo ciò che possiede."""
    src = (_REPO / "resources_tab" / "ui.py").read_text()
    for morto in ("_draw_documents", "_draw_rm", "show_documents", "show_rm"):
        assert morto not in src, f"{morto} è ancora là"
    assert "Managed in the Document Manager panel" not in src


# ═══ B · L'EM DATA TREE ══════════════════════════════════════════════════════

def test_A5_LA_SCALA_DI_PROMOZIONE_E_CANCELLATA():
    """NIGHT-RIM/A5 · `promotion_scale.py` e `EM_OT_promotion_step_info` sono
    cancellati, e con loro le sei prove che li misuravano.

    Erano codice non raggiungibile dalla rimozione del pannello Overview
    (UX3/A, decisa da E.D. guardandolo). UX3 li aveva lasciati sul disco
    perché «per ora» diceva che la decisione era reversibile, e una prova
    dichiarava quello stato di limbo. A5 chiude il limbo: «cancellali, con le
    prove che li dichiaravano. Git li ricorda.»

    Questa prova resta a impedire che tornino per sbaglio: se un giorno la
    scala serve di nuovo, si riprende da git di proposito.
    """
    assert not (_REPO / "em_setup" / "promotion_scale.py").exists()
    #: sul codice spogliato: il commento che spiega la cancellazione NOMINA
    #: le cose cancellate, ed è giusto che lo faccia (la regola del pagliaio)
    assert "promotion_scale" not in _codice(SETUP)
    assert "promotion_step_info" not in _codice(SETUP)


def test_A_IL_PANNELLO_EM_OVERVIEW_E_STATO_RIMOSSO():
    """Storia intera, perché è la parte che si dimentica.

    UX3/A aveva creato `VIEW3D_PT_EM_Overview`, primo del tab `EM` e aperto,
    per portarci la scala di promozione con la somma su tutti i grafi
    caricati. La ragione era buona (i quattro numeri venivano da scope
    diversi e in multigrafo due cambiavano e due no), e le prove di quel giro
    asserivano pannello, ordine, somme e tooltip.

    E.D. l'ha guardato a video e l'ha eliminato: «il pannello overview non ha
    senso per me, eliminalo per ora». Quindi le prove del pannello sono
    andate via con lui, e resta questa, che asserisce la rimozione.

    La scala NON è stata rimessa nell'EM Data Tree, da cui UX3 l'aveva tolta:
    rimetterla lì sarebbe reintrodurre in un altro posto la cosa eliminata.
    """
    _senza_overview()
    assert "VIEW3D_PT_EM_Overview," not in SETUP, "ancora registrato"
    #: e l'operatore della scala non c'è più affatto (A5)
    assert "promotion_step_info" not in _codice(SETUP)
    #: …e il conto dei pannelli: 32 dopo la rimozione, 33 da NIGHT-DECK. Qui
    #: interessa l'ASSENZA di Overview, non il totale — che ha la sua prova.
    assert "VIEW3D_PT_EM_Overview" not in PANNELLI


def test_B2_GRAPH_INFO_e_collassabile_chiuso_e_si_chiama_cosi():
    """P2 (6 Oct 2026) · Graph info is a SUB-PANEL of the EM Data Tree, closed
    by default: the toggle `show_graph_info` was saved in the .blend, and a
    file saved open greeted every reopening with the numbers of the graph
    (measured on the copy of Templu Mare). The property stays, nothing draws
    it."""
    p = PANNELLI["VIEW3D_PT_em_graph_info"]
    assert p["label"] == "Graph info"
    assert p["parent"] == "VIEW3D_PT_EM_Tools_Setup"
    assert p["order"] == "0", "first of the tree's sub-panels"
    i = SETUP.index("class VIEW3D_PT_em_graph_info")
    corpo = SETUP[i:SETUP.index("\nclass ", i + 10)]
    assert "bl_options = {'DEFAULT_CLOSED'}" in corpo
    assert '"show_graph_info"' not in _codice(_data_tree()), "the old toggle is not drawn"
    props = (_REPO / "em_props.py").read_text()
    m = re.search(r'show_graph_info: BoolProperty\((.*?)\)  # type: ignore',
                  props, re.S)
    assert m and "default=False" in m.group(1)

def test_C1_LA_RIGA_DI_COMANDI_RIEMPIE_LA_RIGA():
    """P2 (6 Oct 2026) · the six named buttons in equal columns (grid_flow)
    became a compact bar of icons ABOVE the tree, like the toolbar of
    EMStudio's EMtree: + Add graph, ↻ Reload, Save, − Remove, and the rest in
    the ▾ menu (Save as…, Save all files, Multigraph)."""
    tree = (_REPO / "em_setup" / "graph_tree.py").read_text()
    i = tree.index("def draw_toolbar(")
    bar = tree[i:tree.index("class EM_MT_graph_more", i)]
    assert "grid_flow" not in bar
    # MICRO-EMTOOLS-PANNELLO · the bar is the right end of the first row
    # (the chip of where you work): + − ▾; ↻ is on each graph's row, Save on
    # the file's row
    for idname in ("em_tools.add_file", "em_tools.remove_file"):
        assert f'"{idname}", text=""' in bar, idname
    assert "export.em_save" not in bar and "load_op(" not in bar
    assert bar.index("em_tools.add_file") < bar.index("em_tools.remove_file")
    assert 'bar.menu("EM_MT_graph_more"' in bar
    menu = tree[tree.index("class EM_MT_graph_more"):tree.index("CLASSES = (")]
    for idname in ("export.em_saveas", "em.graph_save_all",
                   "em.toggle_landscape_mode", "EM_MT_LandscapeInfo"):
        assert idname in menu, idname
    corpo = _data_tree()
    j = corpo.index("draw_mode_row(layout, context, tools=lambda bar: draw_toolbar(")
    assert j < corpo.index("draw_graph_tree(layout, context, em_tools"), "the bar is above"
    assert "_riga_comandi" not in corpo

def test_C1_E_I_TOOLTIP_VENGONO_DAGLI_OPERATORI_non_da_una_tupla_morta():
    """The bar's icons carry no text: their names are the operators'
    descriptions, never a tuple of strings written by hand."""
    tree = (_REPO / "em_setup" / "graph_tree.py").read_text()
    i = tree.index("def draw_toolbar(")
    bar = tree[i:tree.index("class EM_MT_graph_more", i)]
    assert "descrizione" not in bar and "for idname" not in bar
    ops = (_REPO / "em_setup" / "operators.py").read_text()
    k = ops.index('bl_idname = "em_tools.add_file"')
    assert "To see a content" in ops[k:k + 400], "the steps went to Add graph's tooltip"

def test_C3_LA_VERSIONE_E_A_DESTRA_col_titolo_intero():
    """AGGIORNATA da EM16-UX2/C3, e la ragione è che B4 era sbagliata a video.

    B4 metteva la versione in `draw_header` con `alignment = 'RIGHT'`. Ma
    `draw_header` disegna nella striscia PRIMA del titolo: allineare a destra
    dentro quella striscia non la sposta a destra del pannello, e il risultato
    era `⧗ 1.6.0-de… EM Data Tree` — la versione troncata davanti al nome.

    `draw_header_preset` è la striscia a destra, quella dove i pannelli nativi
    mettono i preset, e non contende spazio al titolo.
    """
    assert 'bl_label = "EM Data Tree"' in SETUP
    assert 'bl_label = f"EM Data Tree' not in SETUP
    assert "def draw_header_preset" in SETUP
    #: la fetta finiva a `_draw_promotion_scale`, che UX3 ha portato via.
    #: Adesso il marcatore è il `draw_header_preset` dell'EM Data Tree, che
    #: è il SECONDO del file: il primo è quello dell'Overview (UX3/A), e
    #: prendere il primo misurerebbe il pannello sbagliato.
    i = SETUP.index("def draw_header_preset",
                    SETUP.index("class EM_SetupPanel"))
    j = SETUP.index("def _catena", i)
    preset = SETUP[i:j]
    assert "get_em_tools_version()" in preset
    #: …e la clessidra è andata via
    assert "template_icon" not in preset
    #: …e non c'è più un `draw_header` che disegna a sinistra del titolo
    assert "def draw_header(self" not in SETUP


def test_B5_HDT_O_E_UN_PANNELLO_PROPRIO_in_fondo_al_grafo_e_il_tempo():
    """EMT-B · «The graph» è l'ultimo di Graph & Time (l'ordine del MICRO);
    il Data Tree è il primo."""
    p = PANNELLI["VIEW3D_PT_EM_GraphInfo"]
    assert p["categoria"] == "EM"
    assert p["parent"] == "EM_PT_ws_graph_time"
    assert p["order"] == "8", p
    assert PANNELLI["EM_SetupPanel"]["order"] == "1"
    src = (_REPO / "graph_info" / "ui.py").read_text()
    assert "'DEFAULT_CLOSED'" in src, "aperto di default"
    assert "draw_graph_info_section" not in _codice(SETUP), \
        "ancora disegnato inline dal Data Tree"


def test_B5_E_IL_RENDERER_NON_E_DUPLICATO():
    """Un corpo, due cornici possibili: il pannello chiama lo stesso
    `_draw_body` della sezione."""
    src = (_REPO / "graph_info" / "ui.py").read_text()
    assert src.count("def _draw_body") == 1
    assert "_draw_body(self.layout, context, p)" in src
    assert "_purge_stale_panel" not in src, (
        "il purge cancellerebbe il pannello che questo modulo registra")


def _codice(testo):
    """Il sorgente senza commenti NÉ docstring: la regola del pagliaio.

    Imparata il 4 ottobre sui commenti — questo file PARLA di
    `draw_dtc_section` per spiegare perché il DTC è uscito, e un'asserzione
    sull'assenza di quel nome morderebbe un commento onesto invece del
    codice. ALLARGATA da UX3 alle **docstring**, dopo averci ricascato due
    volte: `ui.py` spiega in una docstring che NON scorre `graph.nodes`, e
    l'asserzione «`graph.nodes` non c'è» mordeva quella spiegazione.

    Le stringhe normali NON si toccano: un'asserzione come «`rmdoc_list` non
    compare» deve poter mordere un `getattr(scene, "rmdoc_list")`, che è
    codice vero anche se il nome è fra virgolette.

    Il taglio delle docstring è a stati sui `\"\"\"`, non via `ast`: questa
    funzione riceve FETTE di file (il corpo di un metodo, il blocco fra due
    marcatori) e una fetta non si parsa.
    """
    fuori, dentro = [], False
    for r in testo.splitlines():
        spoglio = r.strip()
        if dentro:
            if spoglio.endswith('\"\"\"') or spoglio == '\"\"\"':
                dentro = False
            continue
        if spoglio.startswith("#"):
            continue
        if spoglio.startswith('\"\"\"') or spoglio.startswith('r\"\"\"'):
            #: docstring su una riga sola: apre e chiude qui
            corpo = spoglio.lstrip("r")
            if not (len(corpo) > 6 and corpo.endswith('\"\"\"')):
                dentro = True
            continue
        fuori.append(r)
    return "\n".join(fuori)


def test_B6_IL_DTC_E_USCITO_dal_data_tree_e_resta_in_resources():
    assert "draw_dtc_section" in SETUP, "la prosa non spiega più l'uscita?"
    assert "draw_dtc_section" not in _codice(SETUP), \
        "il DTC è ancora disegnato dal Data Tree"
    res = (_REPO / "resources_tab" / "ui.py").read_text()
    #: D1 (E.D., 5 Oct 2026) · and out of Files too: a card per selected asset
    #: (`provenance_card`) in RM, Asset versions and Document Manager; in Files
    #: (MICRO tre pannelli) it is in the Details of the selected row, in plain
    #: sentences — not a box of its own
    assert "draw_dtc_section" not in _codice(res), "the DTC section is back in Files"
    assert "provenance_card.draw" not in _codice(res)
    assert "provenance_card.story" in (_REPO / "sync_manager" / "files_list.py").read_text()
    for rel in ("rm_manager/ui.py", "sync_manager/asset_versions.py",
                "document_manager/ui.py"):
        assert "provenance_card.draw" in (_REPO / rel).read_text(), rel


def test_LA_SEZIONE_UTILS_E_USCITA_dal_pannello():
    codice = _codice(SETUP)
    assert 'text="Utils"' not in codice
    assert "show_advanced_tools" not in codice


def test_B7_NESSUN_BOX_ROSSO_ripete_piu_la_stessa_frase():
    """Cinque punti disegnavano la stessa frase su quattro righe. Adesso una
    riga e il resto dietro il `?`, e l'helper sta in UN posto."""
    ripetizioni = [rel for rel, f in _sorgenti()
                   if 'label(text="The bundled s3dgraphy is out of date.")'
                   in f.read_text(errors="replace")]
    assert ripetizioni == [], ripetizioni
    helpers = (_REPO / "ui_helpers.py").read_text()
    assert "def draw_s3dgraphy_too_old" in helpers
    usanti = [rel for rel, f in _sorgenti()
              if "draw_s3dgraphy_too_old(" in f.read_text(errors="replace")
              and rel != "ui_helpers.py"]
    #: EMT-B · erano 4: lo Scaffale, disabilitato, non lo chiama più
    assert len(usanti) >= 3, usanti


def test_B7_E_IL_ROSSO_E_UN_ARGOMENTO_non_un_default():
    """Il rosso in Blender è l'errore. Una funzione OPZIONALE che non c'è non
    è un errore, e l'helper lo rende una scelta di chi chiama."""
    helpers = (_REPO / "ui_helpers.py").read_text()
    assert "alert=True" in helpers
    # F1 (5 ott 2026) · l'unico chiamante col ramo non-rosso era la sezione
    # object store di Files, andata in `_dead_code/` e poi cancellata (18 ott
    # 2026, l'object store è S3): il ramo resta nell'helper
    assert "def draw_s3dgraphy_too_old" in helpers and "alert" in helpers


# ═══ C · IL MENU EM IN TESTATA ═══════════════════════════════════════════════

def test_C_IL_MENU_SI_AGGANCIA_ALLA_TESTATA_e_si_stacca():
    assert "VIEW3D_MT_editor_menus.append" in MENU
    assert "VIEW3D_MT_editor_menus.remove" in MENU, "non si stacca"


def test_C_LE_TRE_VOCI():
    menu = {n.name for n in ast.walk(ast.parse(MENU))
            if isinstance(n, ast.ClassDef)
            and any(getattr(b, "attr", "") == "Menu" for b in n.bases)}
    assert {"EM_MT_header", "EM_MT_utils", "EM_MT_settings",
            "EM_MT_about"} <= menu, menu
    for voce in ("EM_MT_utils", "EM_MT_settings", "EM_MT_about"):
        assert f'layout.menu("{voce}"' in MENU, voce


def test_C_UTILS_PORTA_i_comandi_che_erano_nel_pannello():
    for op in ("graphml.convert_borders", "create.collection",
               "em.manage_object_prefixes"):
        assert op in MENU, op


def test_C_LO_STATO_LO_RENDE_BLENDER_non_lo_costruiamo_noi():
    """`layout.prop` sul booleano: in un menu Blender rende già la spunta di
    attivo, e costruirla a mano darebbe due verità sullo stesso stato."""
    assert 'layout.prop(em_tools, "experimental_features"' in MENU
    assert "toggle=True" not in MENU
    assert "CHECKBOX" not in MENU


def test_C_ABOUT_dice_DUE_versioni_e_le_URL_vengono_da_version_json():
    assert "get_em_tools_version()" in MENU
    assert "_s3dgraphy_version" in MENU
    assert "version.json" in MENU
    corpo = MENU.split('"""', 2)[2]
    assert "https://" not in corpo, "URL cablata nel codice invece di version.json"


def test_C_E_LE_URL_ESISTONO_DAVVERO_in_version_json():
    import json
    docs = json.loads((_REPO / "version.json").read_text()).get("docs") or {}
    assert docs.get("em_tools", {}).get("url_base", "").startswith("https://")
    assert docs.get("em", {}).get("url_base", "").startswith("https://")


# ═══ D · L'ICONA, NON LA PAROLA ══════════════════════════════════════════════

def test_D_NESSUN_TITOLO_DICE_PIU_EXPERIMENTAL():
    colpe = {n: p["label"] for n, p in PANNELLI.items()
             if "Experimental" in (p["label"] or "")}
    assert colpe == {}, colpe


@pytest.mark.parametrize("rel,classe", [
    ("proxy_to_rm_projection/ui.py", "VIEW3D_PT_proxy_projection_panel"),
])
def test_D_MA_L_ICONA_C_E_nell_header(rel, classe):
    """L'icona c'era GIÀ in tutti e cinque: la parola nel titolo era un
    duplicato. Questa prova tiene la metà che resta."""
    t = (_REPO / rel).read_text()
    m = re.search(rf'^class\s+{classe}\s*\(', t, re.M)
    fine = t.find("\nclass ", m.end())
    corpo = t[m.end(): fine if fine > 0 else len(t)]
    assert "def draw_header" in corpo, f"{classe} non ha draw_header"
    assert "EXPERIMENTAL" in corpo, f"{classe} non mostra l'icona"


def test_D_E_NIENTE_ROSSO_per_sperimentale():
    """In Blender il rosso è l'errore, e questo repository lo usa sul serio nei
    box di indisponibilità. Estenderlo a «sperimentale» insegnerebbe a non
    leggere il rosso, e il giorno dopo si perde un errore vero. (T1: Export
    statistics è un dialogo di EM ▸ Export, senza header e senza rosso.)"""
    t = (_REPO / "em_statistics" / "dialog.py").read_text()
    assert "alert" not in t


# ═══ E · UN MESSAGGIO SOLO ═══════════════════════════════════════════════════

OPS = (_REPO / "rm_manager" / "container_operators.py").read_text()


def test_E_UN_GRAFO_SENZA_NODI_RM_da_UN_messaggio_non_N():
    """`rmcontainer.project` su un grafo che viene da import GraphML trova zero
    nodi RM — per disegno: `graphml_patcher.INTERNAL_NODE_TYPES` li esclude.
    Novantotto volte la stessa frase non è informazione: è rumore che nasconde
    le altre."""
    assert "has no RM nodes yet" in OPS
    #: il comando da eseguire prima sta nella frase condivisa, che l'operatore
    #: chiama invece di ricomporre (EM16-UX2/C2 l'ha estratta per riusarla nel
    #: tooltip della cella `Models`).
    assert "no_rm_nodes_yet(" in OPS
    assert "Promote to RM" in _group_nodes().no_rm_nodes_yet(1, 1)
    #: e NON elenca un warning per mesh
    cont = (_REPO / "rm_manager" / "containers.py").read_text()
    assert "nessun nodo con questo id nel grafo" not in cont, (
        "torna a fare un warning per mesh")
    assert 'esito["unknown_containers"] += 1' in cont


def test_E_E_NON_CREA_NIENTE_implicitamente():
    i = OPS.index("has no RM nodes yet")
    finestra = OPS[i - 900: i + 900]
    assert "Nothing was created" in finestra
    assert "{'CANCELLED'}" in finestra


def test_E_MA_NEL_CASO_MISTO_la_frase_resta_vera():
    """Se QUALCOSA è stato scritto, «nothing was created» sarebbe falsa: si
    dicono le due cose."""
    i = OPS.index("has no RM nodes yet")
    finestra = OPS[i - 1200: i + 1400]
    assert "Caso misto" in finestra
    assert "But {manca}" in finestra


# ═══ UX3/B · LA VIA PIÙ CORTA PER VEDERE UN CONTENUTO ════════════════════════

def _data_tree():
    """Il corpo della classe `EM_SetupPanel`, senza la tupla `classes`."""
    i = SETUP.index("class EM_SetupPanel")
    return SETUP[i:SETUP.index("classes = (", i)]


def test_B_STATO_VUOTO_una_strada_sola_e_col_testo():
    """With zero graphs: one road, Add graph with its TEXT. The bar is drawn
    only when there are rows (its commands need a graph to act on)."""
    corpo = _data_tree()
    i = corpo.index('if not _stato["ha_grafo"]:')
    vuoto = corpo[i:i + 600]
    assert 'text="Add graph"' in vuoto and "em_tools.add_file" in vuoto
    # MICRO-EMTOOLS-PANNELLO · the bar (+ − ▾) is on the first row with
    # where you work, drawn always; − is off with no graph
    assert "draw_toolbar(" in corpo[:corpo.index('if not _stato["ha_grafo"]:')]

def test_B_LA_GUIDA_USA_draw_requirement_row_e_SPARISCE():
    """P2 (6 Oct 2026) · the step guide «To see a content: 1 Add graph · 2 Set
    path · 3 Load» is GONE (E.D.: Add graph alone, the explanation in its
    tooltip)."""
    corpo = _codice(_data_tree())
    for gone in ("_guida", "To see a content", "draw_requirement_row", '"Set path"'):
        assert gone not in corpo, gone

def test_B_IL_CARICAMENTO_E_IN_EVIDENZA_finche_non_e_fatto():
    """P2 · the Path is inside the selected graph's row, not under the tree;
    while the graph is not loaded, Load with its text is beside it."""
    tree = (_REPO / "em_setup" / "graph_tree.py").read_text()
    i = tree.index("def _draw_active_path(")
    path = tree[i:tree.index("\ndef ", i + 10)]
    assert 'line.prop(row, "graphml_path", text="")' in path
    assert 'text="Load"' in path and "not present" in path
    assert "_draw_active_path(col, row, i, present, origin)" in tree
    assert '"graphml_path", text="Path"' not in _codice(_data_tree())

def test_B_IL_DISPATCH_DEL_CARICAMENTO_STA_IN_UN_POSTO_SOLO():
    """Two importers and not one: an em.json given to the GraphML importer is
    parsed as XML; the index property is named differently. The dispatch is
    `graph_tree.load_op`, and the tree and the bar call nothing else."""
    tree = (_REPO / "em_setup" / "graph_tree.py").read_text()
    i = tree.index("def load_op(")
    j = tree.index("\ndef ", i + 10)
    op = tree[i:j]
    assert "import.em_emjson" in op and "import.em_graphml" in op
    assert "op.file_index" in op and "op.graphml_index" in op
    assert "import.em_graphml" not in _codice(tree[:i] + tree[j:])
    assert "import.em_graphml" not in _codice(_data_tree())

def test_B_SPENTO_CON_LA_RAGIONE_non_spento_muto():
    """`poll_message_set` è il modo di Blender per dire nel tooltip PERCHÉ un
    bottone è spento, e in casa era già usato
    (`stratigraphy_manager/operators.py`). I poll di Save/Save As già
    spegnevano i bottoni; non dicevano la ragione."""
    src = (_REPO / "export_operators" / "exporter_emjson.py").read_text()
    assert src.count("cls.poll_message_set(") == 2, (
        "Save e Save As, entrambi")
    assert "add a graph, set its Path, then Load" in src, (
        "il messaggio deve dire la SEQUENZA, non solo che manca qualcosa")


def test_B_LO_STATO_DELLA_CATENA_SI_CALCOLA_UNA_VOLTA():
    """Se ogni pezzo se lo ricalcolasse, i pezzi potrebbero non essere
    d'accordo fra loro — ed è il modo in cui un'interfaccia a stati si
    contraddice a video."""
    corpo = _data_tree()
    assert corpo.count("self._catena(") == 1, "un solo calcolo per ridisegno"
    i = corpo.index("def _catena")
    j = corpo.index("def draw(self, context)", i)
    catena = corpo[i:j]
    #: `caricato` usa lo stesso test della UIList: presente E con nodi
    assert "original_id" in catena, "ripiego della UIList dopo un rename"
    assert 'getattr(g, "nodes", None)' in catena, (
        "un grafo presente ma VUOTO non è caricato: lo dice anche "
        "em_tools.populate_lists, che lo rifiuta")
    for chiave in ("ha_grafo", "ha_path", "caricato", "emjson"):
        assert f'"{chiave}"' in catena, chiave


# ═══ UX3/C · L'ICONA DELLE US ════════════════════════════════════════════════

def test_C_US_USV_USA_proxies_rows_il_segno_di_casa():
    """`proxies_rows` (64×64, quadrata) è la stessa che lo Stratigraphy
    Manager mostra accanto a «Total Rows», quindi è già il segno di casa per
    «unità stratigrafiche». Sostituisce il `MESH_CUBE` di UX2, che era un
    ripiego preso dal contatore `US:` del Document Manager.

    E NON `US.png`, che è un glifo di palette 253×128: schiacciato in uno
    slot quadrato si legge come una barretta rossa — misurato in UX2.
    """
    i = SETUP.index("def _draw_graph_info")
    j = SETUP.index("\nclass ", i)
    gi = SETUP[i:j]
    assert '_kw_icona("proxies_rows"' in gi
    assert '_kw_icona("US"' not in gi, "il glifo di palette non torna"
    #: le altre celle sistemate in UX2 non si toccano
    assert "icon='TIME'" in gi, "Epochs resta TIME: un'epoca in icons/ non c'è"
    assert "icon='PROPERTIES'" in gi
    assert '_kw_icona("document"' in gi

    #: e il file è davvero quadrato, altrimenti è lo stesso errore di prima
    from struct import unpack
    d = (_REPO / "icons" / "proxies_rows.png").read_bytes()[:33]
    w, h = unpack(">II", d[16:24])
    assert w == h, f"proxies_rows è {w}x{h}: non è un'icona"


# ═══ UX3/D · LA CATENA DEL DOCUMENTO ════════════════════════════════════════

DOCUI = (_REPO / "document_manager" / "ui.py").read_text()


def test_D_TRE_FASCE_nello_stesso_ordine_col_titolo_anche_se_vuote():
    """Il pannello è il posto dove si impara la struttura, perché la mostra su
    un caso concreto. Perché insegni deve leggersi SEMPRE UGUALE.

    Il titolo c'è anche a fascia vuota, ed è il punto: una fascia vuota che
    porta il titolo insegna che quel posto esiste e che lì manca qualcosa.
    Prima i blocchi comparivano e sparivano a seconda del documento, e due
    documenti diversi davano due pannelli di forma diversa.
    """
    i = DOCUI.index("UX3/D · TRE FASCE")
    j = DOCUI.index("# DP-32 propagative metadata", i)
    corpo = DOCUI[i:j]

    #: l'ordine, che è il senso della cosa
    a = corpo.index('text="What it is"')
    b = corpo.index('text="What it documents"')
    c = corpo.index('text="What represents it"')
    assert a < b < c, "cosa è → cosa documenta → cosa lo rappresenta"

    #: i titoli NON sono dentro un `if`: si disegnano sempre
    for titolo in ('text="What it is"', 'text="What it documents"',
                   'text="What represents it"'):
        riga = corpo[:corpo.index(titolo)].rsplit("\n", 1)[-1]
        assert riga.strip().startswith(("f1.", "f2.", "f3.")), riga

    #: e ogni fascia che può essere vuota lo DICE
    assert "No stratigraphic unit cites this document" in corpo
    assert "No RM container wraps this document" in corpo
    assert "Not placed in space (no quad)" in corpo


def test_D_I_CONTATORI_DUPLICATI_SONO_VIA():
    """`RM: n · RMDoc: n · RMSF: n · US: n` se ne va: quei numeri appartengono
    ai rispettivi pannelli, e ripetuti qui potevano CONTRADDIRE l'EM
    Overview — la scala conta i nodi `representation_model` dei grafi, questa
    riga contava `len(scene.rm_list)`, che sono oggetti di scena: sul file di
    E.D. 0 e 99 nello stesso momento."""
    codice = _codice(DOCUI)
    for morto in ('f"RM: {rm_count}"', 'f"RMDoc: {rmdoc_count}"',
                  'f"RMSF: {rmsf_count}"', 'f"US: {docs_with_us}"'):
        assert morto not in codice, f"{morto} è ancora lì"
    assert "rmsf_count" not in codice and "docs_with_us" not in codice

    #: resta il sommario della SUA lista
    assert 'f"{total} Documents"' in codice
    assert 'f"Canonicals: {canonicals}"' in codice
    #: …e il conteggio PER DOCUMENTO, che non è duplicato da nessuno
    assert "Linked RMs: " in codice


def test_D_LA_RISALITA_dal_container_al_documento():
    """Si impara un grafo percorrendolo nei due versi; in un verso solo resta
    un albero. L'operatore NON è nuovo: `em.rmdoc_jump_to_document` esiste e
    fa esattamente questo."""
    src = (_REPO / "rm_manager" / "ui.py").read_text()
    assert "em.rmdoc_jump_to_document" in src
    i = src.index("UX3/D · LA RISALITA")
    j = src.index("SECTION 2 (MIDDLE)", i)
    blocco = src[i:j]
    assert "salta.doc_node_id = ac.doc_node_id" in blocco
    #: senza documento non c'è dove andare: un trattino, non un bottone morto
    assert 'if ac.doc_node_id:' in blocco
    assert 'text="—"' in blocco
    #: e il `doc:` non è più dentro la stessa label degli altri due pezzi
    assert 'f"doc: {ac.doc_name' not in src

    #: l'operatore riusato è registrato
    ops = (_REPO / "document_manager" / "operators.py").read_text()
    assert "RMDOC_OT_jump_to_document," in ops, "non registrato"


# ═══ UX3/E · IL COLLASSO DELLA SEZIONE RDF ══════════════════════════════════

def test_E_RDF_SI_COLLASSA_COL_MECCANISMO_CHE_CE_GIA():
    """T1 · l'RDF è un dialogo di EM ▸ Export, uno per esportatore: non srotola
    più sotto gli altri. Il dialogo disegna UN fornitore (`p.draw`), e la
    proprietà `rdf_expanded` resta chiusa di default per chi la legge ancora.
    """
    dialogs = (_REPO / "export_manager" / "dialogs.py").read_text()
    assert "p.draw(layout.box(), context)" in dialogs
    assert 'MENU_PROVIDERS = ("tabular", "rdf", "pyarchinit")' in dialogs

    init = (_REPO / "__init__.py").read_text()
    i = init.index("rdf_expanded: BoolProperty(")
    j = init.index(")", init.index("default=", i))
    prop = init[i:j]
    assert "default=False" in prop, "chiusa di default"

    #: e l'id del provider è quello che la proprietà nomina
    rdf = (_REPO / "export_manager" / "providers" / "rdf" / "__init__.py").read_text()
    assert 'id="rdf"' in rdf


def test_B_LA_GUIDA_E_SOLO_PER_IL_PRIMO_GRAFO_e_lo_stato_e_DERIVATO():
    """La parte che decide se questo assetto infragilisce la UI o no.

    Il conteggio dei grafi caricati è **derivato** dallo stato vivo a ogni
    ridisegno, non memorizzato. Un flag «l'utente ha già visto la guida»
    salvato da qualche parte sarebbe stato che può mentire: resta acceso dopo
    che il grafo è stato rimosso, non segue un .blend che cambia mano, e
    quando mente non c'è modo di accorgersene guardando. Contare i grafi
    caricati non può desincronizzarsi, perché non è una memoria — è una
    domanda fatta ogni volta.

    Questa prova recinta proprio quello: nessuna proprietà di scena, nessun
    contatore, nessun «già visto» da nessuna parte.
    """
    corpo = _data_tree()
    i = corpo.index("def _catena")
    j = corpo.index("def draw(self, context)", i)
    catena = corpo[i:j]
    assert '"grafi_caricati": len(_grafi_caricati(em_tools))' in catena, (
        "il conteggio si deriva dalla stessa funzione che usa l'Overview")
    #: e NON c'è memoria da nessuna parte
    for memoria in ("guida_vista", "guide_seen", "already_seen",
                    "guida_mostrata", "first_run"):
        assert memoria not in _codice(SETUP), (
            f"{memoria}: uno stato memorizzato è uno stato che può mentire")


def test_B_LA_GUIDA_SI_SPEGNE_DALLE_PREFERENZE_e_in_dubbio_resta_accesa():
    """P2 · with the guide gone its preference is gone too, and the value kept
    in the user preferences is dropped silently at registration."""
    prefs = (_REPO / "mapping_preferences.py").read_text()
    assert "show_setup_guide: BoolProperty(" not in prefs
    assert 'RETIRED_PREFS = ("show_setup_guide",)' in prefs
    k = prefs.index("def register():")
    assert "forget_retired_prefs()" in prefs[k:k + 400]

def test_B_LE_PREFERENZE_SI_LEGGONO_DA_UN_ACCESSORE_SOLO():
    """È il punto in cui questa cosa si romperebbe, quindi ha una prova sua.

    `context.preferences.addons[<chiave>].preferences` vuole il pacchetto
    RADICE, quello su cui `EMToolsMappingPreferences` mette
    `bl_idname = __package__`. Da un sottomodulo `__package__` è
    `…EM-blender-tools.em_setup`, e quella chiave non esiste: `KeyError`.
    Spezzarlo sul punto non aiuta — come add-on la radice è un segmento
    (`EM-blender-tools`), come estensione sono tre
    (`bl_ext.<repo>.EM-blender-tools`).
    """
    root = (_REPO / "__init__.py").read_text()
    assert "def get_addon_preferences(" in root
    i = root.index("def get_addon_preferences(")
    j = root.index("\n\n\n", i)
    acc = root[i:j]
    assert "addons[__package__].preferences" in acc
    assert "except (KeyError, AttributeError)" in acc, (
        "deve tornare None, non sollevare: una preferenza illeggibile non "
        "deve spegnere un pannello")
    assert "return None" in acc

    #: e nessun sottomodulo se lo rifà da sé
    for f in ("em_setup/ui.py", "document_manager/ui.py", "rm_manager/ui.py"):
        src = (_REPO / f).read_text()
        assert "addons[__package__]" not in _codice(src), (
            f"{f}: da un sottomodulo __package__ non è la chiave giusta")


# ═══ LA PROVA CHE AVREBBE PRESO IL GUASTO DI OGGI ════════════════════════════

def test_OGNI_self_METODO_CHIAMATO_ESISTE_NELLA_SUA_CLASSE():
    """Due volte nello stesso giro ho rotto il disegno così, e a video il
    sintomo è lo stesso: Blender **smette di disegnare** al punto
    dell'eccezione e il pannello finisce a metà, senza dire niente.

    Il primo caso: togliendo `_draw_promotion_scale` da `EM_SetupPanel` la
    fetta si è portata via anche `_kw_icona`, che le stava accanto.
    `_draw_graph_info` lo chiama, quindi aprire `Graph info` sollevava
    `AttributeError` e a video restava l'etichetta `US/USV` e poi il vuoto —
    via Epochs, Properties, Documents, EM Warnings, Auxiliary Resources.

    Il secondo: rimuovendo il pannello Overview è sparita la definizione di
    `_grafi_caricati`, che `_catena` chiama per decidere se mostrare la guida.

    Nessuna prova se ne accorgeva, perché tutte misuravano il TESTO del
    sorgente («`_kw_icona("proxies_rows"` compare») e non la struttura. Questa
    legge le classi con `ast` e verifica che ogni `self._nome(` chiamato sia
    definito nella stessa classe o in una sua antenata del file.
    """
    import ast
    problemi = []
    for rel, f in _sorgenti():
        try:
            albero = ast.parse(f.read_text(errors="replace"))
        except SyntaxError:
            continue
        classi = {n.name: n for n in ast.walk(albero) if isinstance(n, ast.ClassDef)}

        def _antenate(c, visti=None):
            """the class's ancestors DEFINED IN THE FILE (a mixin beside it)"""
            visti = visti if visti is not None else set()
            for b in c.bases:
                if isinstance(b, ast.Name) and b.id in classi and b.id not in visti:
                    visti.add(b.id)
                    _antenate(classi[b.id], visti)
            return [classi[n] for n in visti]

        for cls in classi.values():
            definiti = {n.name for c in [cls, *_antenate(cls)] for n in c.body
                        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
            definiti |= {t.id for n in cls.body
                         if isinstance(n, ast.Assign)
                         for t in n.targets if isinstance(t, ast.Name)}
            #: le annotazioni (le PropertyGroup di Blender: `step: StringProperty`)
            definiti |= {n.target.id for n in cls.body
                         if isinstance(n, ast.AnnAssign)
                         and isinstance(n.target, ast.Name)}
            #: gli ATTRIBUTI assegnati da qualunque metodo contano come
            #: definiti: `self._timer = None` in `execute` è legittimo, e una
            #: prova che lo segnalasse sarebbe rumore
            for nodo in ast.walk(cls):
                if (isinstance(nodo, ast.Assign)
                        and any(isinstance(t, ast.Attribute)
                                and isinstance(t.value, ast.Name)
                                and t.value.id == "self" for t in nodo.targets)):
                    definiti |= {t.attr for t in nodo.targets
                                 if isinstance(t, ast.Attribute)}

            #: e si guardano solo le CHIAMATE `self._x(...)`, che è la forma
            #: che rompe il disegno
            for nodo in ast.walk(cls):
                if not (isinstance(nodo, ast.Call)
                        and isinstance(nodo.func, ast.Attribute)
                        and isinstance(nodo.func.value, ast.Name)
                        and nodo.func.value.id == "self"):
                    continue
                nome = nodo.func.attr
                #: solo i nostri, cioè quelli con l'underscore: il resto lo
                #: mette Blender sulla classe base (`layout`, `report`, …)
                if not nome.startswith("_") or nome.startswith("__"):
                    continue
                if nome not in definiti:
                    problemi.append(f"{rel}: {cls.name}.self.{nome}() "
                                    f"chiamato ma non definito nella classe")
    assert not problemi, "\n".join(problemi)


def test_OGNI_FUNZIONE_DI_MODULO_CHIAMATA_ESISTE(  ):
    """La gemella della precedente per le funzioni di modulo: `_catena`
    chiamava `_grafi_caricati()` dopo che la rimozione del pannello Overview
    ne aveva portato via la definizione. `py_compile` non se ne accorge —
    è un `NameError` a tempo di esecuzione, cioè a tempo di DISEGNO.

    Recintata su `em_setup/ui.py`, che è il file dove è capitato e dove i
    pannelli si dividono gli aiuti a livello di modulo.
    """
    import ast
    albero = ast.parse(SETUP)
    definiti = {n.name for n in albero.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    definiti |= {t.id for n in albero.body if isinstance(n, ast.Assign)
                 for t in n.targets if isinstance(t, ast.Name)}
    #: i nomi importati contano come definiti
    for n in ast.walk(albero):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            definiti |= {(a.asname or a.name).split(".")[0] for a in n.names}

    mancanti = set()
    for n in ast.walk(albero):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                and n.func.id.startswith("_")
                and not n.func.id.startswith("__")
                and n.func.id not in definiti):
            mancanti.add(n.func.id)
    assert not mancanti, f"chiamate a nomi non definiti nel modulo: {mancanti}"
