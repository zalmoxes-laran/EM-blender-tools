"""RM container logic (DP-47 extension / DP-07 wrapper).

An **RM container** groups several mesh objects under a single
DocumentNode. The Document is the graph-side wrapper; the container
is the EMTools-side PropertyGroup on ``scene.rm_containers`` that
tracks which Blender mesh objects belong to it. A mesh can belong to
SEVERAL containers (E.D., 23 Oct 2026 — until then at most one, decision
Q_C): «Survey 2015» and «Reconstruction, 2nd century AD» may share a mesh.

Containers are MANDATORY for a representation model (E.D., 23 Oct 2026):
an epoch is given to a mesh only inside a container, and each container
carries its DEFAULT epochs (``RMContainerItem.epochs``), given to every
mesh that joins it. In the graph the epochs stay on each model — the
container's epochs are a scene-side default, not a second statement.

Ownership:
- Authoritative mesh list → ``RMContainerItem.mesh_names``.
- Mesh custom property ``em_rm_container_doc_id`` is a reverse-lookup
  convenience (the LAST container with a document the mesh joined);
  ``mesh_names`` wins if they disagree.
- Blender Collections are NOT source of truth — users are free to
  keep meshes in any collection they prefer.

This module exposes:

- :func:`sync_rm_containers` — validates mesh existence, removes
  missing entries, raises sanitisation warnings, and on first open
  bundles un-linked legacy RMs into an automatic "Legacy RMs" container.
- :func:`find_container_for_mesh` — reverse lookup.
- :func:`add_mesh_to_container` / :func:`remove_mesh_from_container` —
  mutate both the PropertyGroup list and the scene graph
  (``has_representation_model`` edge from Document to RM node).
- :func:`unregister_container` — drops the container + removes all
  ``has_representation_model`` edges from the linked Document to the
  contained meshes' RM nodes (the DocumentNode itself stays).
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import bpy  # type: ignore
import mathutils  # type: ignore — R5: il bounding box in coordinate di mondo


# EM16-RMNG: la proiezione del container nel grafo. In un modulo suo e senza
# `bpy` — la stessa ragione che `epoch_edges.py` dà per sé: così la logica sul
# grafo si misura fuori da Blender.
from . import group_nodes as _gn

LEGACY_CONTAINER_LABEL = "Legacy RMs"
UNASSIGNED_CONTAINER_LABEL = "Unassigned RMs"


def is_rm_candidate(obj) -> bool:
    """Return True when ``obj`` is a valid RM candidate: either a
    MESH, a CURVE, or an EMPTY that is NOT a collection-instance
    proxy. Cesium tilesets are stored on plain empties with a
    ``tileset_path`` custom property, so the EMPTY case is required.
    Matches the filter used by ``rm.promote_to_rm`` so a container
    can hold exactly the same object types the existing RM pipeline
    already handles.
    """
    if obj is None:
        return False
    # EMT-H · the ghost of a tileset is not a model
    from ..sync_manager.ghost import is_ghost
    if is_ghost(obj):
        return False
    if obj.type in ('MESH', 'CURVE'):
        return True
    if obj.type == 'EMPTY' and obj.instance_type != 'COLLECTION':
        return True
    return False


def _active_graph(context):
    """Return (graph_info, graph) tuple, or (None, None) when there is
    no active graph (no graphml loaded).
    """
    em_tools = context.scene.em_tools
    if em_tools.active_file_index < 0 \
            or em_tools.active_file_index >= len(em_tools.graphml_files):
        return None, None
    try:
        from s3dgraphy import get_graph
        gi = em_tools.graphml_files[em_tools.active_file_index]
        return gi, get_graph(gi.name)
    except Exception:
        return None, None


def _resolve_doc_name(graph, doc_node_id: str) -> str:
    """Return the DocumentNode's display name (e.g. ``D.01``) or empty
    string if the node is missing.
    """
    if not doc_node_id or graph is None:
        return ""
    try:
        n = graph.find_node_by_id(doc_node_id)
        return (getattr(n, "name", "") or "") if n is not None else ""
    except Exception:
        return ""


def containers_of_mesh(scene, mesh_name: str) -> List[int]:
    """The indices of EVERY container that holds ``mesh_name`` (a mesh may
    be in several, 23 Oct 2026), in list order."""
    out: List[int] = []
    if not mesh_name:
        return out
    for idx, container in enumerate(scene.rm_containers):
        if any(entry.name == mesh_name for entry in container.mesh_names):
            out.append(idx)
    return out


def find_container_for_mesh(scene, mesh_name: str) -> Optional[int]:
    """Return the index of the FIRST container that holds ``mesh_name``, or
    ``None`` when the mesh is not in any container — the question «is it an
    orphan?». A mesh may be in several (:func:`containers_of_mesh`).
    """
    found = containers_of_mesh(scene, mesh_name)
    return found[0] if found else None


def documents_of_mesh(scene, obj) -> List[str]:
    """The Documents of the containers that hold ``obj`` (in list order), and
    the reverse-lookup ``em_rm_container_doc_id`` when no container says one."""
    out: List[str] = []
    for idx in containers_of_mesh(scene, obj.name) if scene is not None else []:
        doc = scene.rm_containers[idx].doc_node_id or ""
        if doc and doc not in out:
            out.append(doc)
    prop = str(obj.get("em_rm_container_doc_id", "") or "")
    if prop and prop not in out:
        out.append(prop)
    return out


def rename_mesh_in_containers(scene, old_name: str, new_name: str) -> int:
    """Rename ``old_name`` to ``new_name`` in every container's
    ``mesh_names`` entry. Returns the number of entries updated.

    Used after a LOD switch renames the underlying object so the
    container's stored mesh name keeps tracking the live object.
    Without this, the rm_list filter (which compares item.name to
    container.mesh_names) would lose the entry on the next redraw.
    """
    if not old_name or old_name == new_name:
        return 0
    updated = 0
    for container in scene.rm_containers:
        for entry in container.mesh_names:
            if entry.name == old_name:
                entry.name = new_name
                updated += 1
    return updated


# ══════════════════════════════════════════════════════════════════════
# NIGHT-RIM/A4 · UN SOLO IDENTIFICATORE PER L'RM
# ══════════════════════════════════════════════════════════════════════
#
# Decisione di E.D.: **l'identificatore è l'UUID sulla custom property
# `em_rm_node_id`. Il nome dell'oggetto è un'etichetta.**
#
# Prima ne convivevano quattro: `f"{obj.name}_model"` (in nove punti fra
# `graph_updaters`, `rm_manager/operators`, `heriverse/operator`,
# `shelf_tool/operators`), l'UUID in `em_rm_node_id`, un terzo UUID in
# `surface_areale/postprocess`, e il ritorno dal grafo alla scena **per
# stringa**, con match su sottostringa. Quattro identità dello stesso oggetto
# significa che due qualsiasi di esse possono divergere senza che nulla lo
# dica.
#
# ## LA MIGRAZIONE È PIGRA, E NON C'È UN PASSAGGIO IN BLOCCO
#
# Un oggetto senza la property la ottiene **al primo gesto che lo riguarda**,
# risalendo per nome UNA VOLTA SOLA e scrivendo la prop. Niente riscrittura
# all'apertura del file, niente passata su tutta la scena: sono i due modi in
# cui una migrazione tocca dati che non doveva toccare.
#
# Se il nome non risolve, si lascia com'è e si torna `None`: **mai inventare
# un id.** Un id inventato qui sarebbe un nodo RM fantasma nel grafo.
ID_MODEL_LEGACY = "_model"


def resolve_rm_node_id(graph, mesh_obj, *, scene=None, migra=True):
    """L'id del nodo RM di questa mesh, o `None`. NON crea nodi.

    Ordine di risoluzione, dal più autorevole al più debole:

    1. `em_rm_node_id` sulla mesh, **se quell'id esiste ancora nel grafo**
       (una prop che punta al vuoto non è autorevole: il nodo può essere
       stato rimosso da un'altra parte);
    2. la voce corrispondente in `scene.rm_list`, che il vecchio RM Manager
       teneva per mesh;
    3. l'**eredità** `f"{nome}_model"`, ma solo se quel nodo c'è davvero nel
       grafo — ed è qui che avviene la migrazione pigra: l'id trovato per
       nome viene scritto nella property, una volta sola.

    `migra=False` per i chiamanti che non devono scrivere niente (una
    diagnosi, un pannello in sola lettura): risolve e non tocca la mesh.
    """
    if graph is None or mesh_obj is None:
        return None

    def esiste(nid):
        if not nid:
            return False
        try:
            return graph.find_node_by_id(nid) is not None
        except Exception:                           # noqa: BLE001
            return False

    # 1 · la property, se punta a qualcosa
    existing = mesh_obj.get("em_rm_node_id", "")
    if esiste(existing):
        return existing

    # 2 · rm_list
    if scene is not None:
        try:
            for rm_item in scene.rm_list:
                if rm_item.name == mesh_obj.name and esiste(rm_item.node_id):
                    if migra:
                        mesh_obj["em_rm_node_id"] = rm_item.node_id
                    return rm_item.node_id
        except Exception:                           # noqa: BLE001
            pass

    # 3 · l'eredità per nome, e la migrazione pigra
    eredita = f"{mesh_obj.name}{ID_MODEL_LEGACY}"
    if esiste(eredita):
        if migra:
            mesh_obj["em_rm_node_id"] = eredita
        return eredita

    # …e basta. Nessun id inventato.
    return None


# ══════════════════════════════════════════════════════════════════════
# NIGHT-RIM2/B2 · LA PROMOZIONE CREA IL NODO, E LA RISORSA INTERNA
# ══════════════════════════════════════════════════════════════════════
#
# Decisione di E.D.: `rm.promote_to_rm` deve creare il nodo RM nel grafo,
# **subito**. Prima non lo creava: il `representation_model` compariva solo
# dopo l'export, perché lo fabbricava `update_graph_with_scene_data` —
# misurato la notte scorsa, l'oggetto risultava promosso e nel grafo non
# c'era niente.
#
# Insieme al nodo nasce la RISORSA INTERNA, con locator `blend://` e l'arco
# `has_linked_resource` dall'RM. Il pattern è quello di
# `s3Dgraphy/shelf/core.py::_hat_facet`: riusa-o-crea, e l'arco si mette solo
# se non c'è già — così richiamarla è idempotente, che è la condizione perché
# l'export possa ripassarci sopra senza fare doppioni.
#
# DUE NODI, NON DUE INDIRIZZI (decisione 2 di E.D.): la risorsa interna e
# quella pubblicata sono nodi distinti, legati da una derivazione. Un solo
# nodo con un url che a volte è `blend://` romperebbe Heriverse, che si
# aspetta un url di formato adeguato.

#: Il suffisso dell'id della risorsa interna. Derivato dall'id dell'RM, come
#: ogni altro id di questa notte: così il secondo passaggio la TROVA.
SUFFISSO_RISORSA_INTERNA = "_res_blend"


def blend_locator_per(obj) -> str:
    """Il locator `blend://` di questo oggetto, o `""` se non è formabile.

    Il locator cita il file dove il datablock **vive davvero** (decisione 5):
    per un oggetto linkato da una libreria è il file della libreria — un
    rilievo resta `rilievo2015.blend`, non lo studio aperto che lo linka.

    PERCORSO RELATIVO O ASSOLUTO è una questione **non decisa** (elenco delle
    questioni aperte, voce B). Qui c'è il minimo che non la pregiudica:
    relativo al .blend corrente quando si può, assoluto altrimenti, e la
    scelta sta in questa funzione sola — cambiarla resta una modifica sola.

    Torna `""` quando il file non è mai stato salvato: **non** si inventa un
    percorso temporaneo. Chi chiama lo sa e lo dice.
    """
    import bpy
    import os
    try:
        from s3dgraphy.resources.resolver import make_blend_locator
    except ImportError as e:
        # NON un ripiego muto. Questo `except` ha già nascosto una volta la
        # sua stessa causa: la s3Dgraphy caricata da Blender è la copia del
        # WHEEL, che non ha `make_blend_locator` finché il wheel non viene
        # ricostruito (`python scripts/rebundle_s3dgraphy.py`) o la libreria
        # di sviluppo vendorizzata (`./em.sh s3d`). Tornavo "" e il locator
        # risultava «non formabile» come se il file non fosse salvato — due
        # diagnosi opposte con lo stesso sintomo, che è esattamente il difetto
        # che questa notte esiste per togliere di mezzo.
        print("[EM WARNING] blend:// non disponibile in questa s3Dgraphy "
              f"({e}). Ricostruisci il wheel o vendorizza la libreria di "
              "sviluppo: il locator interno resta non risolvibile.")
        return ""

    # DOVE VIVE DAVVERO IL DATABLOCK, in ordine di precisione. NIGHT-RES/R2:
    # per un RM esportato da un'istanza il master **non sta nel file aperto**,
    # e le tre forme del linking sono diverse:
    #
    #   * `obj.library`            — l'oggetto intero è linkato;
    #   * `obj.data.library`       — l'oggetto è locale ma la MESH è linkata
    #                                (il modo comune: linka il rilievo,
    #                                istanzialo qui);
    #   * `instance_collection`    — un empty che istanzia una collection
    #                                linkata.
    #
    # Lo studio aperto è CONTESTO, non indirizzo. Se il file linkato si sposta
    # il master diventa irrisolvibile: è un'informazione, non un guasto, e
    # l'audit la conta fra le irrisolvibili.
    dati = getattr(obj, "data", None)
    collezione = getattr(obj, "instance_collection", None)
    sorgente = ""
    for candidata in (getattr(obj, "library", None),
                      getattr(dati, "library", None),
                      getattr(collezione, "library", None)):
        percorso_lib = getattr(candidata, "filepath", "") if candidata else ""
        if percorso_lib:
            sorgente = percorso_lib
            break
    if not sorgente:
        sorgente = bpy.data.filepath
    if not sorgente:
        return ""
    assoluto = bpy.path.abspath(sorgente)

    corrente = bpy.data.filepath
    percorso = assoluto
    if corrente:
        try:
            base = os.path.dirname(bpy.path.abspath(corrente))
            relativo = os.path.relpath(assoluto, base)
            #: relativo solo se non esce dal volume e non è un labirinto di
            #: `..`: un relativo peggiore dell'assoluto non è un vantaggio
            if not relativo.startswith(".." + os.sep + ".."):
                percorso = relativo
        except ValueError:
            #: volumi diversi su Windows: `relpath` solleva, l'assoluto regge
            percorso = assoluto

    return make_blend_locator(percorso, "Object", obj.name)


def _misure_da_mesh(mesh, oggetto) -> dict:
    """Conteggi, ingombro in coordinate di mondo e materiali, da una mesh e
    dall'oggetto che le dà la trasformazione. Una funzione sola perché le due
    strade — base e valutata — devono misurare **le stesse cose**: se
    divergessero, confrontare due impronte non vorrebbe dire più niente."""
    misure = {}
    vertici = getattr(mesh, "vertices", None)
    poligoni = getattr(mesh, "polygons", None)
    if vertici is not None:
        misure["v"] = len(vertici)
    if poligoni is not None:
        misure["f"] = len(poligoni)
    # L'INGOMBRO SOLO SE ABBIAMO MISURATO DELLA GEOMETRIA.
    #
    # Un empty ha un `bound_box` di otto zeri, che trasformato dà otto volte
    # la sua posizione: non solleva, quindi il vecchio `try/except` non lo
    # prendeva e il commento accanto — «un empty non ha un ingombro: assente,
    # non zero» — diceva una cosa che il codice non faceva. Misurato
    # (NIGHT-FIN/T2): un empty usciva con `bb=0,0,0,0,0,0`.
    #
    # Adesso è vero: senza conteggi non c'è geometria, e senza geometria un
    # ingombro è un numero su niente. L'impronta di un empty resta vuota, che
    # vuol dire «non so» — e per un tileset esterno è la risposta giusta: la
    # sua sorgente non è in questo file.
    if misure:
        try:
            matrice = oggetto.matrix_world
            angoli = [matrice @ mathutils.Vector(c) for c in oggetto.bound_box]
            misure["bb"] = [
                min(a.x for a in angoli), min(a.y for a in angoli),
                min(a.z for a in angoli), max(a.x for a in angoli),
                max(a.y for a in angoli), max(a.z for a in angoli)]
        except (AttributeError, TypeError):
            pass
    nomi = sorted(str(m.name) for m in (getattr(mesh, "materials", None) or [])
                  if m is not None)
    if nomi:
        misure["mat"] = "|".join(nomi)
    return misure


def misura_oggetto(obj) -> dict:
    """Le misure STRUTTURALI di un oggetto — e su QUALE mesh, che è la
    domanda che NIGHT-FIN/T2 ha chiuso.

    Conteggi, gli otto vertici del bounding box portati in coordinate di
    mondo, i nomi dei materiali. Niente viene serializzato.

    **DUE STRADE, e la scelta è il numero di modificatori.**

    Senza modificatori la mesh base *è* quella valutata, quindi valutarla
    sarebbe pagare per niente. Con almeno un modificatore no: NIGHT-RES aveva
    misurato un falso negativo — alzare il livello di una subdivision cambia
    ciò che l'export scrive e l'impronta non se ne accorgeva — e nella
    pubblicazione un falso negativo costa più di un falso positivo: un «è
    aggiornato» sbagliato pubblica roba vecchia credendola fresca, mentre un
    «rifai il bake» di troppo costa un bottone.

    **I costi, misurati** (14-09-2026, per oggetto, media su molti giri):

    ====================================  ========  ==========
    scena                                 base      valutata
    ====================================  ========  ==========
    10 cubi, nessun modificatore          5,31 µs   7,80 µs
    10 cubi + subsurf 2 (96 facce)        5,13 µs   13,35 µs
    20 mesh da 3750 facce, nessun mod.    5,00 µs   8,27 µs
    …le stesse + subsurf 1 (15k facce)    5,25 µs   217,12 µs
    ====================================  ========  ==========

    Il costo della valutata cresce con la mesh RISULTANTE, non con quella
    base: 217 µs su 15 000 facce valutate sono 0,2 s su mille oggetti, e si
    pagano **solo dove i modificatori ci sono**. Sono anche una frazione di
    ciò che l'export sta già spendendo su quegli stessi oggetti, visto che per
    scrivere il glTF la mesh valutata gli serve comunque.

    **`ev=1` viaggia nelle misure** quando la strada è stata la seconda. Due
    impronte prese su mesh diverse non sono confrontabili come se fossero la
    stessa cosa, ed è la regola che già distingue `struct:` da `mtime:`.
    Effetto laterale voluto: aggiungere un modificatore che non cambia niente
    rende la derivata stantia. È un falso positivo, cioè il verso giusto.

    **LIMITE CHE RESTA** (e sta anche in `resource_levels.impronta_strutturale`,
    perché è lì che qualcuno potrebbe credere il contrario): l'impronta **non è
    crittografica**. Spostare un vertice dentro il bounding box senza cambiare
    conteggi né materiali dà la stessa impronta — misurato. Il suo mestiere è
    spegnere il rumore, non dimostrare l'identità; per quella c'è lo sha256
    dei byte prodotti, che il verbale scrive già.

    Torna `{}` quando non c'è niente da misurare: chi legge distingue «non so»
    da «diverso».
    """
    if obj is None:
        return {}
    if not getattr(obj, "modifiers", None):
        return _misure_da_mesh(getattr(obj, "data", None), obj)

    # ── la strada della mesh VALUTATA ──────────────────────────────────────
    valutato = None
    try:
        grafo = bpy.context.evaluated_depsgraph_get()
        valutato = obj.evaluated_get(grafo)
        mesh = valutato.to_mesh()
    except (AttributeError, RuntimeError) as exc:
        # DETTO, non ingoiato: senza un depsgraph (un contesto che non ce
        # l'ha, un oggetto che non sa produrre una mesh) si ripiega sulla
        # base, che è la misura di prima — ma allora il falso negativo del
        # modificatore torna, e chi legge deve saperlo.
        print(f"[EM WARNING] {getattr(obj, 'name', '?')}: mesh valutata non "
              f"disponibile ({exc}); impronta sulla mesh base, un cambio di "
              f"modificatore non si vedrà")
        return _misure_da_mesh(getattr(obj, "data", None), obj)
    try:
        misure = _misure_da_mesh(mesh, valutato)
        misure["ev"] = 1
        return misure
    finally:
        try:
            valutato.to_mesh_clear()
        except (AttributeError, RuntimeError):
            pass


def impronta_di(obj) -> str:
    """L'impronta strutturale di un oggetto — misura + forma canonica."""
    from .. import resource_levels as _rl
    return _rl.impronta_strutturale(misura_oggetto(obj))


def percorso_del_grezzo(res_node) -> str:
    """Il percorso ASSOLUTO del file che contiene il grezzo, o `""`.

    NIGHT-RIM3/B4 · serve a impronta­re la sorgente al momento del bake. Il
    locator `blend://` porta un percorso che può essere **relativo** al
    .blend corrente (è la scelta di B1), e un'impronta presa su un percorso
    relativo dipenderebbe dalla cartella di lavoro: qui si risolve una volta
    sola, contro il file aperto.

    Per una risorsa che non è `blend://` si torna il suo url se è un percorso
    locale: anche un rilievo `.obj` su disco è un grezzo impronta­bile.
    """
    import bpy
    import os
    if res_node is None:
        return ""
    url = str((getattr(res_node, "data", None) or {}).get("url") or "")
    if not url:
        return ""
    try:
        from s3dgraphy.resources.resolver import parse_blend_locator
    except ImportError as e:
        #: decisione 14: niente `except Exception` che maschera un ImportError
        print("[EM WARNING] parse_blend_locator non disponibile "
              f"({e}): impronta del grezzo non calcolabile")
        return ""
    pezzi = parse_blend_locator(url)
    percorso = pezzi[0] if pezzi else url
    if not percorso:
        return ""
    if os.path.isabs(percorso):
        return percorso
    corrente = bpy.data.filepath
    if not corrente:
        return ""
    return os.path.normpath(
        os.path.join(os.path.dirname(bpy.path.abspath(corrente)), percorso))


def basi_dei_locator(context=None) -> list:
    """Le cartelle rispetto a cui un locator relativo può essere scritto.

    D5 · Accanto a :func:`percorso_del_grezzo`, che risolve un `blend://`, e
    per lo stesso motivo: **un percorso relativo non dipende dalla cartella di
    lavoro del processo**, dipende da dove il modello dice che sta. Qui si
    raccolgono le basi che esistono davvero, nell'ordine in cui hanno più
    probabilità di essere quella giusta:

    1. la cartella **DosCo** del grafo attivo — i documenti ci vivono dentro e
       il loro url è relativo a lei (`functions.py`);
    2. la cartella del **progetto esportato** — le derivate portano
       `dosco/…`, `proxies/…`, `tilesets/…`, relativi a lei;
    3. la cartella dell'**export**, un gradino sopra la precedente;
    4. la cartella del **.blend** aperto, che è la base di riferimento di
       Blender per tutto il resto.

    Lista vuota = nessuna base nota, e chi chiama deve dire «non ho potuto
    guardare», non «non ci sono».
    """
    import bpy
    import os
    ctx = context or bpy.context
    scene = getattr(ctx, "scene", None)
    basi = []

    em_tools = getattr(scene, "em_tools", None) if scene else None
    voce = None
    if em_tools is not None and getattr(em_tools, "graphml_files", None):
        indice = getattr(em_tools, "active_file_index", -1)
        if 0 <= indice < len(em_tools.graphml_files):
            voce = em_tools.graphml_files[indice]
    if voce is not None:
        try:
            from ..em_setup.resource_utils import resolve_dosco_dir
            basi.append(resolve_dosco_dir(voce) or "")
        except ImportError as exc:
            #: decisione 14: un ImportError si dichiara, non si ingoia
            print(f"[EM WARNING] resolve_dosco_dir non disponibile ({exc}): "
                  f"i locator relativi ai documenti non si risolvono")
            basi.append(bpy.path.abspath(getattr(voce, "dosco_dir", "") or "")
                        if getattr(voce, "dosco_dir", "") else "")

    export = getattr(scene, "heriverse_export_path", "") if scene else ""
    if export:
        radice = os.path.normpath(bpy.path.abspath(export))
        nome = (getattr(scene, "heriverse_project_name", "")
                or os.path.splitext(os.path.basename(bpy.data.filepath))[0])
        if nome:
            basi.append(os.path.join(radice, f"{nome}_multigraph"))
        basi.append(radice)

    if bpy.data.filepath:
        basi.append(os.path.dirname(bpy.path.abspath(bpy.data.filepath)))

    fuori = []
    for b in basi:
        b = str(b or "")
        if b and b not in fuori and os.path.isdir(b):
            fuori.append(b)
    return fuori


class ModelNotHere(RuntimeError):
    """The object's model lives in a graph that is not the active one."""


def seat_model_of(scene, graph, obj):
    """Q2 · the object's OWN model node in ``graph``, or a sentence.

    → ``(rm_id or None, note)``. ``None`` only for an object that never had a
    model (no ``em_rm_node_id``): then the caller makes one, as before.

    Measured on 4 Oct 2026 (Templu Mare): ME_PODIO carries
    ``em_rm_node_id = 40f840cf-…`` and is a member of the container «Survey
    2015» (D.01), but the graph is a GraphML, and a GraphML never carries the
    ``representation_model`` nodes (``graphml_patcher.INTERNAL_NODE_TYPES``, by
    design). «Add version…» found no node, made ``ME_PODIO_model`` and cut the
    object off D.01 and its units. Now, in this order:

    1. the id is in the active graph → that node;
    2. the id is in ANOTHER loaded graph → refused, naming the graph to make
       active (the version belongs where the model is);
    3. the id is nowhere, and the object's document (its container's, or
       ``em_rm_container_doc_id``) IS in the active graph → the model is seated
       again WITH ITS OWN ID, ``Document —has_representation_model→ model`` as
       ``add_mesh_to_container`` writes it: identity and container intact;
    4. otherwise → refused: the sentence says which graph to load.
    """
    rm_id = str(obj.get("em_rm_node_id", "") or "")
    if not rm_id:
        return None, ""
    if graph.find_node_by_id(rm_id) is not None:
        return rm_id, ""
    try:
        from s3dgraphy import get_all_graph_ids, get_graph
        for gid in get_all_graph_ids():
            other = get_graph(gid)
            if other is None or other is graph:
                continue
            if other.find_node_by_id(rm_id) is not None:
                raise ModelNotHere(
                    f"{obj.name}'s model ({rm_id[:8]}…) is in the graph "
                    f"{gid}: make that graph the "
                    f"active one (EM panel) and add the version there")
    except ImportError:
        pass
    #: a mesh may be in several containers: the first Document of its
    #: containers that the active graph carries
    docs = documents_of_mesh(scene, obj)
    doc_id = next((d for d in docs if graph.find_node_by_id(d) is not None),
                  docs[0] if docs else "")
    doc = graph.find_node_by_id(doc_id) if doc_id else None
    if doc is None:
        raise ModelNotHere(
            f"{obj.name}'s model ({rm_id[:8]}…) is in no loaded graph"
            + (f", nor is its document ({doc_id[:8]}…)" if doc_id else "")
            + ": load the graph this object's model was made in (an .em.json "
              "keeps the models; a GraphML does not), then add the version")
    from s3dgraphy.nodes.representation_node import RepresentationModelNode
    graph.add_node(RepresentationModelNode(node_id=rm_id, name=obj.name,
                                           type="RM", description=""))
    if not _has_edge(graph, doc_id, rm_id, "has_representation_model"):
        graph.add_edge(edge_id=f"{doc_id}_has_representation_model_{rm_id}",
                       edge_source=doc_id, edge_target=rm_id,
                       edge_type="has_representation_model")
    return rm_id, (f"{obj.name}'s model seated again in the graph with its own id, "
                   f"under {getattr(doc, 'name', '') or doc_id} (a GraphML does not "
                   f"carry models)")


def seat_scene_models(scene, graph) -> dict:
    """G1 · the scene's models into a graph that came from a GraphML.

    A GraphML never carries the ``representation_model`` nodes; the scene does
    (``em_rm_node_id`` on the object, its container's Document, its epochs in
    ``EM_ep_belong_ob``). When the GraphML becomes an em.json they go in, so the
    file — and a room seeded from it — has them. Measured on 4 Oct 2026: the room
    templu-mare-q11, born from the GraphML of Templu Mare, had 66 models in its
    storage and none in its graph («Units with a proxy 0/105», no RM).

    An object's model is seated in ``graph`` when the object BELONGS to it: its
    container's Document is in the graph, or every epoch it names is one of the
    graph's. A model already in ANOTHER loaded graph stays there. The id is the
    object's own (``em_rm_node_id``) — the identity Q2 keeps — and only an
    object that never had one gets the legacy ``<name>_model``. Then
    ``Document —has_representation_model→ model`` (as `add_mesh_to_container`)
    and ``epoch —has_representation_model→ model`` (as
    `update_representation_models`). Idempotent.

    → ``{"seated", "present", "documents", "epochs", "elsewhere", "skipped"}``.
    """
    from s3dgraphy.nodes.representation_node import RepresentationModelNode
    from .epoch_edges import sync_epoch_edges

    counts = {"seated": 0, "present": 0, "documents": 0, "epochs": 0,
              "elsewhere": 0, "skipped": 0}
    epochs = {n.name for n in graph.nodes
              if getattr(n, "node_type", None) == "EpochNode"}
    others = []
    try:
        from s3dgraphy import get_all_graph_ids, get_graph
        others = [g for g in (get_graph(gid) for gid in get_all_graph_ids())
                  if g is not None and g is not graph]
    except ImportError:
        pass
    publishable = {}
    for item in getattr(scene, "rm_list", ()) or ():
        publishable[item.name] = item.is_publishable

    for obj in bpy.data.objects:
        if obj.type not in {"MESH", "CURVE", "EMPTY"}:
            continue
        rm_id = str(obj.get("em_rm_node_id", "") or "")
        scene_epochs = [ep.epoch for ep in getattr(obj, "EM_ep_belong_ob", ())
                        if ep.epoch and ep.epoch != "no_epoch"]
        #: every Document of its containers that this graph carries (a mesh
        #: may be in several containers)
        docs_here = [d for d in documents_of_mesh(scene, obj)
                     if graph.find_node_by_id(d) is not None]
        doc_id = docs_here[0] if docs_here else ""
        doc = graph.find_node_by_id(doc_id) if doc_id else None
        if not rm_id and not scene_epochs and doc is None:
            continue                                  # not a model at all
        belongs = doc is not None or (scene_epochs and
                                      all(e in epochs for e in scene_epochs))
        if not belongs:
            counts["skipped"] += 1
            continue
        if rm_id and graph.find_node_by_id(rm_id) is None and any(
                o.find_node_by_id(rm_id) is not None for o in others):
            counts["elsewhere"] += 1
            continue
        if not rm_id:
            rm_id = f"{obj.name}_model"
            obj["em_rm_node_id"] = rm_id
        if graph.find_node_by_id(rm_id) is None:
            graph.add_node(RepresentationModelNode(node_id=rm_id, name=obj.name,
                                                   type="RM", description=""))
            counts["seated"] += 1
        else:
            counts["present"] += 1
        for d in docs_here:
            if not _has_edge(graph, d, rm_id, "has_representation_model"):
                graph.add_edge(edge_id=f"{d}_has_representation_model_{rm_id}",
                               edge_source=d, edge_target=rm_id,
                               edge_type="has_representation_model")
                counts["documents"] += 1
        if publishable.get(obj.name, True) and scene_epochs:
            counts["epochs"] += sync_epoch_edges(graph, rm_id, scene_epochs)[0]
    return counts


def ensure_rm_and_internal_resource(scene, graph, obj):
    """Il nodo RM di questa mesh e la sua risorsa interna.

    Torna `(rm_id, res_id, avvisi)`. `res_id` è `None` quando la risorsa non
    si è potuta formare; `avvisi` è una lista di stringhe da mostrare in UNA
    riga, mai in un popup.

    Idempotente: chiamarla due volte non crea doppioni, perché gli id sono
    derivati e si cercano prima di creare.

    **Il locator che cambia NON è una revisione** (MICRO risorsa-file, parte
    2). Quando il `.blend` si salva per la prima volta, o si rinomina, il
    `blend://` della risorsa interna si aggiorna QUI, sulla risorsa che c'è:
    l'identità del datablock (lo stesso oggetto, nello stesso file) non
    cambia, cambia solo dove lo si trova. È il contrario di una texture
    riesportata — byte nuovi, quindi una risorsa nuova con `was_revision_of`
    (`resource_levels.registra_derivata` → `api.replace_file`). Un datablock non
    ha un digest di byte da confrontare: ciò che lo identifica è il suo nome
    nel file, e quello è il locator.
    """
    avvisi = []
    if graph is None or obj is None:
        return None, None, avvisi

    try:
        from s3dgraphy import api as _s3d_api
        from s3dgraphy.nodes.representation_node import RepresentationModelNode
    except Exception as e:                          # noqa: BLE001
        return None, None, [f"s3Dgraphy non disponibile: {e}"]

    # ── il nodo RM ────────────────────────────────────────────────────
    rm_id = resolve_rm_node_id(graph, obj, scene=scene)
    if not rm_id:
        rm_id = f"{obj.name}{ID_MODEL_LEGACY}"
    rm_node = graph.find_node_by_id(rm_id)
    if rm_node is None:
        rm_node = RepresentationModelNode(
            node_id=rm_id,
            name=f"Model for {obj.name}",
            type="RM",
            description="",
        )
        graph.add_node(rm_node)
    #: l'identificatore è la property, e qui è «il primo gesto che riguarda
    #: l'oggetto». Si scrive solo se cambia: toccarla marca il .blend come
    #: modificato.
    if obj.get("em_rm_node_id", "") != rm_id:
        obj["em_rm_node_id"] = rm_id

    # ── la risorsa interna ────────────────────────────────────────────
    res_id = f"{rm_id}{SUFFISSO_RISORSA_INTERNA}"
    locator = blend_locator_per(obj)
    res_node = graph.find_node_by_id(res_id)
    if res_node is None:
        #: la risorsa interna è il MASTER, e i suoi byte sono un datablock: lo
        #: si DICHIARA alla nascita (s3Dgraphy lo leggerebbe comunque dal
        #: `blend://`, ma un fatto letto non è un fatto detto). Un grafo di
        #: prima, che ha il nodo senza tier né packaging, non viene riscritto
        #: qui: lo legge `effective_tier` / `effective_packaging`.
        res_node = _s3d_api.add_resource(
            graph, resource_id=res_id,
            name=f"Blend datablock for {obj.name}",
            kind="3d_model", tier="master", packaging="datablock",
            files=[{"url": locator}] if locator else [],
            description=f"The mesh as it lives inside the .blend ({obj.name})",
        )
    elif locator and res_node.data.get("url") != locator:
        #: il file è stato salvato dopo, o rinominato: il locator si fissa
        #: adesso, e l'id NON cambia
        res_node.data["url"] = locator

    if not locator:
        #: NON si inventa un percorso temporaneo. La risorsa esiste, e dice
        #: di non essere ancora risolvibile.
        res_node.data["unresolved"] = True
        avvisi.append("Save the .blend to fix the internal resource locator")
    else:
        res_node.data.pop("unresolved", None)

    # ── l'arco, solo se non c'è ───────────────────────────────────────
    if not _has_edge(graph, rm_id, res_id, "has_linked_resource"):
        graph.add_edge(
            edge_id=f"{rm_id}_has_linked_resource_{res_id}",
            edge_source=rm_id,
            edge_target=res_id,
            edge_type="has_linked_resource",
        )
    return rm_id, res_id, avvisi


def _ensure_rm_node_for_mesh(scene, graph, mesh_obj) -> Optional[str]:
    """Return the node_id of the RepresentationModelNode that
    represents this mesh in the graph. Resolution order:

    1. The mesh's ``em_rm_node_id`` custom property (if still valid).
    2. The matching entry in ``scene.rm_list`` (legacy RM Manager
       already tracks an RM node_id per mesh).
    3. Create a fresh RepresentationModelNode.

    The resolved id is written back to the mesh's ``em_rm_node_id`` so
    subsequent calls hit case 1.
    """
    if graph is None or mesh_obj is None:
        return None
    # NIGHT-RIM/A4 · i primi tre casi (property, rm_list, eredità per nome
    # con migrazione pigra) sono `resolve_rm_node_id`: erano scritti qui e
    # sono diventati la risoluzione unica che usano tutti i percorsi.
    risolto = resolve_rm_node_id(graph, mesh_obj, scene=scene)
    if risolto:
        return risolto
    # Case 3: create a fresh RepresentationModelNode.
    try:
        from s3dgraphy.exporter.graphml.utils import generate_uuid
        from s3dgraphy.nodes.representation_node import RepresentationModelNode
    except Exception:
        return None
    rm_id = generate_uuid()
    rm_node = RepresentationModelNode(
        node_id=rm_id,
        name=mesh_obj.name,
        type="RM",
        description="",
    )
    graph.add_node(rm_node)
    mesh_obj["em_rm_node_id"] = rm_id
    return rm_id


def _has_edge(graph, source_id: str, target_id: str,
               edge_type: str) -> bool:
    for e in graph.edges:
        if (e.edge_source == source_id
                and e.edge_target == target_id
                and e.edge_type == edge_type):
            return True
    return False


def add_mesh_to_container(context, container, mesh_obj) -> Tuple[bool, str]:
    """Add ``mesh_obj`` to ``container``. Returns ``(ok, reason)``.

    Creates the RepresentationModelNode for the mesh if needed, adds
    the ``has_representation_model`` edge from the linked Document to
    the RM node, sets the mesh's reverse-lookup custom property, and
    appends the mesh name to the container's list.

    A mesh already in ANOTHER container is added too, and stays there: a
    mesh may be in several containers (E.D., 23 Oct 2026). Only a mesh
    already in THIS container is skipped. The mesh joining gets the
    container's default epochs (``container.epochs``), ADDED to the ones
    it has — through ``operators.assign_epochs``, the one way epochs are
    written.
    """
    if not is_rm_candidate(mesh_obj):
        return False, (
            f"Object {getattr(mesh_obj, 'name', '?')!r} is not an RM "
            f"candidate (need MESH / CURVE / plain EMPTY)")
    scene = context.scene
    if any(entry.name == mesh_obj.name for entry in container.mesh_names):
        return False, f"Mesh {mesh_obj.name!r} already in this container"
    # Graph side (only when the container is linked to a Document).
    _graph_info, graph = _active_graph(context)
    if graph is not None and container.doc_node_id:
        rm_id = _ensure_rm_node_for_mesh(scene, graph, mesh_obj)
        if rm_id and not _has_edge(
                graph, container.doc_node_id, rm_id,
                "has_representation_model"):
            try:
                graph.add_edge(
                    edge_id=(f"{container.doc_node_id}_"
                             f"has_representation_model_{rm_id}"),
                    edge_source=container.doc_node_id,
                    edge_target=rm_id,
                    edge_type="has_representation_model",
                )
            except Exception as e:
                return False, f"Failed to add edge: {e}"
        mesh_obj["em_rm_container_doc_id"] = container.doc_node_id
    # Property-group side.
    entry = container.mesh_names.add()
    entry.name = mesh_obj.name
    # EM16-RMNG · group side, IN ADDITION to everything above and never
    # instead of it. Only when the projection already exists: creating it here
    # would mean writing a new node into the graph as a side effect of adding
    # a mesh, and the projection is an explicit act (see `rmcontainer.project`).
    if graph is not None and container.group_node_id:
        rm_id = mesh_obj.get("em_rm_node_id", "")
        if rm_id:
            _gn.add_member(graph, container.group_node_id, rm_id)
    # E.D. 23 Oct 2026 · the container's default epochs, ADDED to the mesh's
    default = [e.name for e in getattr(container, "epochs", ()) if e.name]
    if default and graph is not None:
        # MICRO EMT-D · D8: the container's epochs are names, the graph's are
        # nodes. A container serving two graphs carries epochs the active
        # graph does not have: the mesh gets them in the scene, not in the
        # graph — said in the Log, not left to be found.
        ep_names = {getattr(n, "name", "") for n in graph.nodes
                    if getattr(n, "node_type", "") == "EpochNode"}
        missing = [e for e in default if e not in ep_names]
        if missing:
            _em_log(f"[RM containers] {container.label!r}: {mesh_obj.name} — "
                    f"{len(missing)} epoch(s) of the container not in the active "
                    f"graph {getattr(graph, 'graph_id', '')}: "
                    + ", ".join(missing), "WARNING")
    if default:
        try:
            from .operators import assign_epochs
            assign_epochs(context, [mesh_obj], default, graph)
        except Exception as exc:                        # noqa: BLE001
            return True, (f"Mesh {mesh_obj.name!r} added, but its epochs were "
                          f"not given: {exc}")
    return True, ""


def remove_mesh_from_container(context, container, mesh_name: str,
                                 drop_edge: bool = True) -> bool:
    """Remove ``mesh_name`` from ``container``. When ``drop_edge`` is
    True and the container is linked to a Document, also remove the
    ``has_representation_model`` edge from the Document to the mesh's
    RM node. Returns True on success.
    """
    # Property-group side.
    hit_idx = None
    for i, entry in enumerate(container.mesh_names):
        if entry.name == mesh_name:
            hit_idx = i
            break
    if hit_idx is None:
        return False
    container.mesh_names.remove(hit_idx)
    # A mesh may be in several containers: the Document→model edge stays when
    # another container of the mesh is wrapped by the SAME Document.
    shared_doc = bool(container.doc_node_id) and any(
        scene_c.doc_node_id == container.doc_node_id
        for scene_c in (context.scene.rm_containers[i]
                        for i in containers_of_mesh(context.scene, mesh_name))
        if scene_c != container)
    # Graph side.
    if drop_edge and container.doc_node_id and not shared_doc:
        _graph_info, graph = _active_graph(context)
        mesh_obj = bpy.data.objects.get(mesh_name)
        rm_id = mesh_obj.get("em_rm_node_id", "") if mesh_obj else ""
        if graph is not None and rm_id:
            edge_id = (f"{container.doc_node_id}_"
                       f"has_representation_model_{rm_id}")
            for i, e in enumerate(list(graph.edges)):
                if (e.edge_id == edge_id
                        or (e.edge_source == container.doc_node_id
                            and e.edge_target == rm_id
                            and e.edge_type == "has_representation_model")):
                    try:
                        graph.remove_edge(e.edge_id)
                    except Exception:
                        pass
                    break
        if mesh_obj is not None \
                and mesh_obj.get("em_rm_container_doc_id", "") \
                == container.doc_node_id:
            try:
                del mesh_obj["em_rm_container_doc_id"]
            except KeyError:
                pass
    # EM16-RMNG · the membership edge goes, and NOTHING else: the model keeps
    # its epoch edges and the Document keeps its direct edge to it. Outside the
    # `drop_edge` guard on purpose — membership mirrors `mesh_names`, which
    # changed regardless of whether the caller wanted the documentary edge
    # touched.
    if container.group_node_id:
        _graph_info2, graph2 = _active_graph(context)
        mesh_obj2 = bpy.data.objects.get(mesh_name)
        rm_id2 = mesh_obj2.get("em_rm_node_id", "") if mesh_obj2 else ""
        if graph2 is not None and rm_id2:
            if _gn.remove_member(graph2, container.group_node_id, rm_id2):
                # D1 · an explicit removal, and the Log says it
                _em_log(f"[RM containers] {container.label or container.doc_name!r}: "
                        f"1 membership dropped from the graph "
                        f"({mesh_name} → {rm_id2}), removed from the container",
                        "WARNING")
    return True


def unregister_container(context, container_index: int) -> bool:
    """Drop a container from ``scene.rm_containers``. Also removes all
    ``has_representation_model`` edges from the linked Document to the
    mesh RM nodes contained here (Q_B). The DocumentNode itself stays.
    """
    scene = context.scene
    if container_index < 0 or container_index >= len(scene.rm_containers):
        return False
    container = scene.rm_containers[container_index]
    # Rip out each mesh's edge + custom prop first.
    mesh_names = [e.name for e in container.mesh_names]
    for mn in mesh_names:
        remove_mesh_from_container(context, container, mn, drop_edge=True)
    # EM16-RMNG · and the group node with them. What goes is the group, its
    # membership edges and the Document→GROUP edge; what stays is the
    # DocumentNode itself and the Document→MODEL direct edges — the behaviour
    # this function already had (Q_B), preserved to the letter.
    if container.group_node_id:
        _graph_info, graph = _active_graph(context)
        if graph is not None:
            _gn.remove_group(graph, container.group_node_id)
    scene.rm_containers.remove(container_index)
    if scene.rm_containers_index >= len(scene.rm_containers):
        scene.rm_containers_index = max(0, len(scene.rm_containers) - 1)
    return True


def _add_warning(scene, container_label: str, mesh_name: str):
    w = scene.rm_container_warnings.add()
    w.container_label = container_label
    w.mesh_name = mesh_name


def bootstrap_legacy_container_if_needed(context) -> None:
    """Cheap one-time guard run on panel draw.

    When ``scene.rm_containers`` is empty AND there is pre-existing
    content in ``scene.rm_list``, bundle every still-existing RM
    entry into a single unlinked "Legacy RMs" container so the
    two-level UI always has at least one container to show.

    This is O(1) in the common case: once any container exists, the
    first check short-circuits and no mesh iteration happens — safe
    to call on every draw.
    """
    scene = context.scene
    if len(scene.rm_containers) != 0:
        return
    if len(scene.rm_list) == 0:
        return
    legacy = scene.rm_containers.add()
    legacy.label = LEGACY_CONTAINER_LABEL
    legacy.doc_node_id = ""
    legacy.doc_name = ""
    for rm in scene.rm_list:
        if rm.name and rm.name in bpy.data.objects:
            entry = legacy.mesh_names.add()
            entry.name = rm.name
    scene.rm_containers_index = 0


def sync_rm_containers(context) -> None:
    """Full sanitisation pass — reached from the ``rmcontainer.sync``
    operator AND before every em.json Save
    (:func:`project_containers_before_save`). NOT called on panel draw (it
    walks every mesh in every container and would slow the UI down).

    - For each container, drop mesh entries whose Blender object has
      been deleted. Each drop emits a :class:`RMContainerWarning` so
      the user is told which mesh went missing. This is the SCENE list
      only: the graph keeps the model's membership (MICRO EMT-D, D1).
    - Refresh cached ``doc_name`` for each container from the graph.
    - Runs :func:`bootstrap_legacy_container_if_needed` at the end so
      a manual sync also seeds the Legacy container when nothing has
      been imported yet.
    - Reconciles the groups already projected — and NEVER removes from the
      graph a member whose object is not in this scene: a scene that does
      not hold a model says nothing about where it belongs. Members leave
      a group only by an explicit gesture (removing the mesh from the
      container, or a mesh in the scene that is not in the container), and
      the Log says how many.
    """
    scene = context.scene
    _graph_info, graph = _active_graph(context)

    # 1. Validate & refresh existing containers.
    for container in scene.rm_containers:
        # Drop missing meshes
        i = len(container.mesh_names) - 1
        while i >= 0:
            mn = container.mesh_names[i].name
            if mn and mn not in bpy.data.objects:
                _add_warning(scene, container.label or container.doc_name
                             or "<unnamed>", mn)
                container.mesh_names.remove(i)
            i -= 1
        # Refresh doc_name cache
        if container.doc_node_id:
            fresh = _resolve_doc_name(graph, container.doc_node_id)
            if fresh:
                container.doc_name = fresh

    # 2. Legacy bootstrap (no-op when containers already exist).
    bootstrap_legacy_container_if_needed(context)

    # 3. EM16-RMNG · reconcile the graph projection with the containers.
    #
    # HERE and not on load: this function is reached from the `rmcontainer.sync`
    # operator (a button) and before an em.json Save — never from a panel draw
    # and never from a file load. Opening a .blend therefore never rewrites the
    # graph, and the Save never drops a member whose object this scene lacks
    # (MICRO EMT-D, D1: TempluMare opened in an empty scene and saved lost 97
    # memberships out of 97).
    #
    # `project_containers` is what creates the MISSING groups, and it is a
    # second, separate button (`rmcontainer.project`): a sync on a project
    # that has no projection yet must not decide to make one. So sync only
    # reconciles what already exists, and reports divergences.
    reconcile_container_groups(context, create_missing=False)


def reconcile_container_groups(context, create_missing: bool = False) -> dict:
    """Make the graph's RM groups agree with ``scene.rm_containers``.

    ``mesh_names`` is the input and the graph is the output — never the other
    way round. Returns a summary the operators turn into a report line.

    ``create_missing=False`` (what sync does) touches only containers that
    already carry a ``group_node_id``: a project with no projection stays
    without one until somebody asks for it.
    ``create_missing=True`` (what the projection button does) is the migration
    of an existing .blend.

    NOTHING IS DELETED IN SILENCE: every divergence the reconciliation cannot
    resolve becomes an :class:`RMContainerWarning`, with the same mechanism
    already used for a mesh that vanished from the scene.
    """
    scene = context.scene
    _graph_info, graph = _active_graph(context)
    esito = {"created": 0, "added": 0, "removed": 0, "refused": 0,
             "unknown": 0, "unknown_containers": 0, "skipped_no_graph": 0}
    if graph is None:
        esito["skipped_no_graph"] = len(scene.rm_containers)
        return esito

    for container in scene.rm_containers:
        gid = container.group_node_id
        if not gid:
            if not create_missing:
                continue
            gid = _gn.group_node_id_for(container.label, container.doc_node_id)
            container.group_node_id = gid

        # The model node ids of this container's meshes, in mesh_names order.
        model_ids = _container_model_ids(scene, graph, container)

        rapporto = _gn.reconcile_container(
            graph, gid,
            label=container.label or container.doc_name or gid,
            model_node_ids=model_ids,
            doc_node_id=container.doc_node_id,
            keep=members_without_object(scene, graph, gid),
        )
        esito["created"] += 1 if rapporto["created"] else 0
        esito["added"] += len(rapporto["added"])
        esito["removed"] += len(rapporto["removed"])
        esito["kept"] = esito.get("kept", 0) + len(rapporto.get("kept") or [])
        _say_kept_and_removed(container.label or container.doc_name or gid,
                              rapporto, f" (group {gid})")
        esito["refused"] += len(rapporto["refused"])
        esito["unknown"] += len(rapporto.get("unknown") or [])
        # A model the graph says belongs to ANOTHER group: reported, not
        # resolved. Resolving it would mean choosing which of two user
        # intentions to discard.
        for rm_id in rapporto["refused"]:
            _add_warning(scene,
                         container.label or container.doc_name or "<unnamed>",
                         f"{rm_id} (already in another group in the graph)")
        # …e i modelli che il grafo non conosce.
        #
        # EM16-UX/E · UN messaggio, non N. Misurato sul file di lavoro di E.D.
        # il 10-09-2026: 98 mesh su 99 portano un `em_rm_node_id` che non
        # risolve in nessuno dei due grafi caricati, perché quel grafo viene da
        # un import GraphML e `graphml_patcher.INTERNAL_NODE_TYPES` esclude i
        # `representation_model` dal GraphML — per disegno, non per guasto.
        #
        # Un warning per mesh darebbe 98 righe che dicono la stessa cosa, e
        # novantotto volte la stessa frase non è informazione: è rumore che
        # nasconde le altre. Quindi si contano e si dice una volta, con il
        # comando da eseguire prima. NESSUNA creazione implicita di nodi.
        ignoti = rapporto.get("unknown") or []
        if ignoti:
            esito["unknown_containers"] += 1
            esito.setdefault("_ignoti_per_container", []).append(
                (container.label or container.doc_name or "<unnamed>",
                 len(ignoti)))
    return esito


def members_without_object(scene, graph, group_node_id) -> List[str]:
    """MICRO EMT-D · D1. The members of the graph group that have NO object in
    this scene (by ``em_rm_node_id``, rm_list, the legacy ``<name>_model`` or
    the node name — the resolution :func:`check_containers_on_open` uses).
    These are what a reconciliation must keep: the scene says nothing about
    them."""
    if graph is None or not group_node_id:
        return []
    by_prop = {}
    for obj in bpy.data.objects:
        rid = obj.get("em_rm_node_id", "")
        if rid:
            by_prop.setdefault(rid, obj)
    return [m for m in _gn.members_of(graph, group_node_id)
            if _object_for_model(scene, graph, m, by_prop) is None]


def _say_kept_and_removed(label, rapporto, where=""):
    """D1 · the Log always says how many memberships were kept and dropped."""
    kept = rapporto.get("kept") or []
    removed = rapporto.get("removed") or []
    if kept:
        _em_log(f"[RM containers] {label!r}: {len(kept)} membership(s) kept "
                f"in the graph{where} — their model has no object in this "
                f"scene", "WARNING")
    if removed:
        _em_log(f"[RM containers] {label!r}: {len(removed)} membership(s) "
                f"dropped from the graph{where} — the mesh is in the scene "
                f"and no longer in the container", "WARNING")


def _container_model_ids(scene, graph, container) -> List[str]:
    """The model node ids of the container's meshes, in ``mesh_names`` order.

    Through :func:`resolve_rm_node_id`, the resolution every other path uses:
    a mesh of the Templu Mare whose RM node is the legacy ``<name>_model`` and
    whose ``em_rm_node_id`` was never written is still found. A mesh the graph
    does not know is passed on as its raw property, so the reconciliation
    reports it as ``unknown`` instead of losing it."""
    out = []
    for entry in container.mesh_names:
        obj = bpy.data.objects.get(entry.name)
        if obj is None:
            continue            # reported by sync_rm_containers
        rm_id = (resolve_rm_node_id(graph, obj, scene=scene)
                 or obj.get("em_rm_node_id", ""))
        if rm_id and rm_id not in out:
            out.append(rm_id)
    return out


def _seat_by_place(context, graph, container) -> dict:
    """MICRO salva (17 Oct 2026) · before the projection, the container's
    meshes that carry no RM of the graph are matched BY PLACE to the RM that
    has their box (IoU ≥ 0.9, ``place_twins``: the rule «Link to document…»
    already writes), and the match is written on the mesh as its
    ``em_rm_node_id`` — the migration ``resolve_rm_node_id`` does for a legacy
    name. Measured on GreatTemple_2026_v2.blend: the 10 ME_ meshes of
    Survey2015 resolve to no RM, their SM_OB_*_LOD1 have the same box to the
    millimetre; without this the save left Survey2015 out of the em.json.
    → ``{mesh: rm_id}`` written."""
    try:
        from .alternative_operators import place_twins
        twins = place_twins(context, graph, container)
    except Exception as exc:                            # noqa: BLE001
        _em_log(f"[RM containers] {container.label!r}: match by place "
                f"skipped ({exc})", "WARNING")
        return {}
    done = {}
    for mesh_name, rm_id in twins.items():
        obj = bpy.data.objects.get(mesh_name)
        if obj is None or graph.find_node_by_id(rm_id) is None:
            continue
        if graph.find_node_by_id(str(obj.get("em_rm_node_id", ""))) is not None:
            continue
        obj["em_rm_node_id"] = rm_id
        done[mesh_name] = rm_id
    if done:
        _em_log(f"[RM containers] {container.label!r}: {len(done)} mesh(es) "
                f"matched by place to their model (same box) — "
                + ", ".join(f"{m} → {r}" for m, r in sorted(done.items())[:4])
                + (", …" if len(done) > 4 else ""), "WARNING")
    return done


class _ContainerView:
    """A container as ``group_nodes`` reads it: the PropertyGroup's fields plus
    the model ids resolved against ONE graph."""

    def __init__(self, container, model_node_ids, scene=None):
        self.item = container
        self.label = container.label or container.doc_name or ""
        self.doc_node_id = container.doc_node_id
        self.group_node_id = container.group_node_id
        self.model_node_ids = model_node_ids
        self._scene = scene

    def keep_node_ids(self, graph, group_node_id):
        """D1 · the members ``project_all`` must not remove."""
        if self._scene is None:
            return []
        return members_without_object(self._scene, graph, group_node_id)


def _em_log(message, level="INFO"):
    try:
        from ..functions import em_log
        em_log(message, level)
    except Exception:                                   # noqa: BLE001
        print(f"[EM {level}] {message}")


def project_containers_before_save(context, graph_ids) -> dict:
    """MICRO-EMTOOLS-CONTENITORI · before an em.json is written, every container
    of the scene is in the graphs that file carries.

    1. :func:`sync_rm_containers` — the sanitisation pass (missing meshes out
       of the SCENE list, with a warning each) and the reconciliation of what
       is already projected; a member whose object is not in this scene stays
       in the graph (MICRO EMT-D, D1);
    2. for each graph being written, :func:`group_nodes.project_all` — every
       container that concerns it is reconciled, the missing groups CREATED.

    ``mesh_names`` stays authoritative and the graph is the projection; the
    group sits beside the Document→model and epoch↔model edges, never instead.
    Creating here is not the load-time rewrite the Project button was kept
    apart from: saving is the user writing the graph, and a file that does
    not carry its containers is the bug this function closes.

    Returns the totals; the divergences become RMContainerWarning rows and one
    line in the console Log."""
    scene = context.scene
    esito = {"graphs": 0, "groups": 0, "created": 0, "added": 0,
             "removed": 0, "refused": 0, "unknown": 0}
    if not len(scene.rm_containers) and not len(scene.rm_list):
        return esito
    try:
        sync_rm_containers(context)
    except Exception as exc:                            # noqa: BLE001
        _em_log(f"[RM containers] sync before save failed: {exc}", "WARNING")
    try:
        from s3dgraphy import get_graph
    except Exception:                                   # noqa: BLE001
        return esito
    for gid in graph_ids:
        graph = get_graph(gid) if gid else None
        if graph is None:
            continue
        try:
            for c in scene.rm_containers:
                _seat_by_place(context, graph, c)
            viste = [_ContainerView(c, _container_model_ids(scene, graph, c),
                                    scene=scene)
                     for c in scene.rm_containers]
            fatti = _gn.project_all(graph, viste)
        except Exception as exc:                        # noqa: BLE001
            # the file is still written: a save refused for the projection
            # would lose the user's work for the sake of a derived thing
            _em_log(f"[RM containers] projection into {gid} failed, the file "
                    f"is saved without it: {exc}", "ERROR")
            continue
        projected = {id(v.item) for v, _g, _r in fatti}
        for vista in viste:
            if id(vista.item) in projected or not len(vista.item.mesh_names):
                continue
            # MICRO salva · said, never silent: before, Survey2015 (10 meshes
            # with no RM id) was left out of the file without a word
            if not any(graph.find_node_by_id(m) is not None
                       for m in vista.model_node_ids):
                esito["left_out"] = esito.get("left_out", 0) + 1
                _em_log(f"[RM containers] {vista.label!r}: none of its "
                        f"{len(vista.item.mesh_names)} mesh(es) has a model "
                        f"in graph {gid} — the container is not in this "
                        f"em.json", "WARNING")
        if not fatti:
            continue
        esito["graphs"] += 1
        for vista, group_id, rapporto in fatti:
            if vista.item.group_node_id != group_id:
                vista.item.group_node_id = group_id
            esito["groups"] += 1
            esito["created"] += 1 if rapporto["created"] else 0
            esito["added"] += len(rapporto["added"])
            esito["removed"] += len(rapporto["removed"])
            esito["kept"] = esito.get("kept", 0) + len(rapporto.get("kept") or [])
            esito["refused"] += len(rapporto["refused"])
            esito["unknown"] += len(rapporto.get("unknown") or [])
            for rm_id in rapporto["refused"]:
                _add_warning(scene, vista.label or "<unnamed>",
                             f"{rm_id} (already in another group in the graph)")
            _say_kept_and_removed(vista.label or group_id, rapporto,
                                  f" {gid} (group {group_id})")
    if esito["groups"]:
        _em_log(f"[RM containers] before save: {esito['groups']} group(s) in "
                f"{esito['graphs']} graph(s), {esito['created']} created, "
                f"{esito['added']} membership(s) added, {esito['removed']} "
                f"dropped, {esito.get('kept', 0)} kept (no object in this "
                f"scene), {esito['refused']} refused, {esito['unknown']} "
                f"model(s) unknown to the graph", "WARNING"
                if (esito["refused"] or esito["unknown"]) else "INFO")
    return esito


def _object_for_model(scene, graph, model_node_id, by_prop):
    """The scene object an RM node is the projection of, or None."""
    obj = by_prop.get(model_node_id)
    if obj is not None:
        return obj
    for rm in scene.rm_list:
        if rm.node_id == model_node_id and rm.name in bpy.data.objects:
            return bpy.data.objects[rm.name]
    if model_node_id.endswith(ID_MODEL_LEGACY):
        obj = bpy.data.objects.get(model_node_id[:-len(ID_MODEL_LEGACY)])
        if obj is not None:
            return obj
    node = graph.find_node_by_id(model_node_id)
    name = getattr(node, "name", "") if node is not None else ""
    return bpy.data.objects.get(name) if name else None


def check_containers_on_open(context, graphs) -> List[str]:
    """MICRO-EMTOOLS-CONTENITORI · an em.json with RM groups has been opened.

    * the scene has NO container → the containers are REBUILT from the groups
      (label, Document, members found by ``em_rm_node_id`` / rm_list / legacy
      ``<name>_model`` / node name). A member with no object in this scene is
      a line, not a container entry;
    * the scene HAS containers → they are COMPARED, and each difference is a
      line. Nothing is corrected: neither the graph nor ``mesh_names``.

    Every line goes to the console Log and to the RM container warnings the
    panel header shows. Returns the lines."""
    scene = context.scene
    righe = []
    graphs = [g for g in graphs if g is not None]
    tutti = [(g, _gn.groups_in(g)) for g in graphs]
    if not any(gr for _g, gr in tutti):
        return righe
    if not len(scene.rm_containers):
        by_prop = {}
        for obj in bpy.data.objects:
            rid = obj.get("em_rm_node_id", "")
            if rid:
                by_prop.setdefault(rid, obj)
        for graph, gruppi in tutti:
            for g in gruppi:
                c = scene.rm_containers.add()
                c.label = g["label"]
                c.doc_node_id = g["doc_node_id"]
                c.doc_name = _resolve_doc_name(graph, g["doc_node_id"])
                c.group_node_id = g["id"]
                assenti = 0
                for mid in g["members"]:
                    obj = _object_for_model(scene, graph, mid, by_prop)
                    if obj is None:
                        assenti += 1
                        continue
                    if any(e.name == obj.name for e in c.mesh_names):
                        continue
                    e = c.mesh_names.add()
                    e.name = obj.name
                riga = (f"container {g['label']!r} rebuilt from the graph: "
                        f"{len(c.mesh_names)} mesh(es)")
                if assenti:
                    riga += f", {assenti} model(s) with no object in this scene"
                righe.append(riga)
        scene.rm_containers_index = 0
    else:
        for graph, gruppi in tutti:
            if not gruppi:
                continue
            viste = [_ContainerView(c, _container_model_ids(scene, graph, c))
                     for c in scene.rm_containers]
            righe.extend(_gn.compare_with_graph(graph, viste))
    # the panel's copy of each container's alternative (the graph is the truth)
    try:
        from .alternative_operators import apply_view, refresh_from_graph
        for c in scene.rm_containers:
            if not c.group_node_id:
                # MICRO tileset, shift e epoche (25 Oct 2026) · a container
                # whose group was written in an em.json the .blend was not
                # saved after (E.D.'s «tls»: rmgroup_tls in the em.json, no
                # id in the scene) IS that group — the same stable id the
                # comparison above already matches it by
                gid = _gn.group_node_id_for(c.label, c.doc_node_id)
                for graph in graphs:
                    node = graph.find_node_by_id(gid)
                    if node is not None and getattr(node, "node_type", "") == _gn.GROUP_NODE_TYPE:
                        c.group_node_id = gid
                        if not c.doc_node_id:
                            g = next((x for x in _gn.groups_in(graph) if x["id"] == gid), None)
                            if g and g["doc_node_id"]:
                                c.doc_node_id = g["doc_node_id"]
                                c.doc_name = _resolve_doc_name(graph, g["doc_node_id"])
                        righe.append(f"container {c.label!r}: its group {gid} found in the graph")
                        break
                if not c.group_node_id:
                    continue
            for graph in graphs:
                if graph is not None and graph.find_node_by_id(c.group_node_id) is not None:
                    refresh_from_graph(c, graph)
                    if c.alt_asset_id:
                        apply_view(c, context, members=False)
                    break
    except Exception as exc:  # noqa: BLE001 — opening never fails for a copy
        _em_log(f"[RM containers] on open: alternatives not read ({exc})", "WARNING")
    try:
        from .frame_operators import refresh_object_frames
        refresh_object_frames(graphs)
    except Exception as exc:  # noqa: BLE001
        _em_log(f"[RM containers] on open: tileset frames not read ({exc})", "WARNING")
    for riga in righe:
        _em_log(f"[RM containers] on open: {riga}", "WARNING")
        _add_warning(scene, "em.json", riga)
    return righe


def active_container(scene):
    """Return the currently-active :class:`RMContainerItem` or None."""
    if not scene.rm_containers:
        return None
    idx = scene.rm_containers_index
    if idx < 0 or idx >= len(scene.rm_containers):
        return None
    return scene.rm_containers[idx]


def mesh_names_of_active_container(scene) -> List[str]:
    """Convenience: list of mesh names in the active container, or an
    empty list when no container is active.
    """
    ac = active_container(scene)
    if ac is None:
        return []
    return [entry.name for entry in ac.mesh_names]


def _lod_base_name(name: str) -> str:
    """LOD-stripped form of ``name`` (``Foo_LOD2`` → ``Foo``).

    Mirrors ``ui._base_name`` so orphan detection matches the very
    comparison the UIList filter performs. Imported lazily to keep
    this module free of import cycles with ``operators``.
    """
    try:
        from .operators import _split_lod_name
        base, _ = _split_lod_name(name or "")
        return base or name
    except Exception:
        return name


def unassigned_rm_names(scene) -> List[str]:
    """Return the names of ``rm_list`` entries that belong to no
    container — the RMs the UI cannot reach.

    ``RM_UL_List`` filters strictly by the active container's
    ``mesh_names``, and every per-row editor (epoch sub-list, tileset
    path, publish flag) keys off ``scene.rm_list_index``. An RM in no
    container therefore has no selectable row: it cannot be edited,
    re-assigned to another epoch, or even inspected.

    Orphans appear when an object joins ``rm_list`` outside the
    container flow (e.g. a Cesium tileset added by ``rm.add_tileset``
    before EM 1.5.x) or when the container that held it was
    unregistered. Only reported once at least one container exists —
    with zero containers the filter falls back to showing everything
    and the Legacy bootstrap is the right answer instead.
    """
    if not scene.rm_containers:
        return []
    assigned = set()
    for container in scene.rm_containers:
        for entry in container.mesh_names:
            assigned.add(_lod_base_name(entry.name))
    orphans = []
    for rm in scene.rm_list:
        if not rm.name or rm.name not in bpy.data.objects:
            continue
        if _lod_base_name(rm.name) not in assigned:
            orphans.append(rm.name)
    return orphans
