"""Il proxy di una US come PROPRIETÀ, e il suo glb come RISORSA.

Decisione di E.D. (30 set 2026), scritta in s3Dgraphy (connections 1.6.28)::

    US ─has_property→ Property(geometry) ─has_semantic_shape→ SemanticShape
                                                   └─has_linked_resource→ ResourceNode(url, url_type proxy_model)

Fino a oggi EMtools scriveva la forma di prima (``US ─has_semantic_shape→
'<US>_shape'(url proxies/<US>.glb)``) e la riscriveva a ogni aggiornamento, così
la migrazione di s3Dgraphy in lettura veniva disfatta dal primo click. Qui si
scrive solo con l'API di s3Dgraphy (`create_geometry_proxy`,
`link_proxy_resource`), e la forma vecchia che si trova nel grafo in memoria
viene prima portata avanti con le stesse migrazioni che s3Dgraphy applica
all'apertura di un em.json.

**L'abbinamento con Blender resta per nome** (nome esatto, o suffisso
``.<US>``): lo fa chi chiama. Questo modulo non importa `bpy`, così la catena si
misura con pytest.

**L'identità del proxy è l'unità, non il percorso.** `create_geometry_proxy`
conia la forma da ``uuid5(url)``; un proxy migrato da un file vecchio tiene
invece il suo id ``'<US>_shape'``. Cercare per catena (unità → proprietà →
forma → risorsa) fa convergere i due: un secondo aggiornamento, o il primo dopo
aver aperto un em.json vecchio, trova il proxy che c'è e non ne conia un altro.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Tuple

#: la cartella dei glb dei proxy, relativa al progetto esportato
PROXY_DIR = "proxies"

_HAS_PROPERTY = "has_property"
_HAS_SEMANTIC_SHAPE = "has_semantic_shape"
_HAS_LINKED_RESOURCE = "has_linked_resource"


def code_folder(code: Optional[str]) -> Optional[str]:
    """MICRO-PX10 · la sottocartella dei proxy di un grafo: il suo codice
    (``BSL``), se è un nome di cartella possibile; None altrimenti (nessun
    codice, o un codice con un separatore: i proxy restano in ``proxies/``)."""
    text = str(code or "").strip()
    if not text or text in (".", "..") or any(c in text for c in '/\\:*?"<>|'):
        return None
    return text


def proxy_url(unit_name: str, code: Optional[str] = None) -> str:
    """Il percorso del glb di un proxy: ``proxies/<codice>/<US>.glb`` (E.D.,
    4 dic 2026, MICRO-PX10: per CODICE del grafo, non per nome del file
    em.json, che si rinomina), ``proxies/<US>.glb`` per un grafo senza codice.
    Il nome è quello dell'unità, senza il prefisso che l'oggetto Blender può
    avere."""
    folder = code_folder(code)
    if folder:
        return f"{PROXY_DIR}/{folder}/{unit_name}.glb"
    return f"{PROXY_DIR}/{unit_name}.glb"


def migrate_old_proxies(graph) -> Dict[str, Any]:
    """La forma vecchia che è nel grafo IN MEMORIA → la catena nuova.

    Un em.json vecchio viene migrato da s3Dgraphy quando si apre; un grafo
    costruito in questa sessione dal codice di prima (o da un GraphML) no.
    Stesse funzioni, stesso ordine dell'importer: prima la forma diventa
    proprietà, poi il suo ``url`` diventa risorsa ``proxy_model``. Idempotente.
    """
    from s3dgraphy.geometry.migrate import (migrate_legacy_proxies,
                                            migrate_shape_urls)
    legacy = migrate_legacy_proxies(graph)
    urls = migrate_shape_urls(graph)
    return {"properties": legacy.get("migrated", 0),
            "resources": len(urls.get("migrated", [])),
            "warnings": list(legacy.get("warnings", [])) + list(urls.get("warnings", []))}


def _targets(graph, source_id: str, edge_type: str) -> List[Any]:
    out = []
    for edge in graph.edges:
        if edge.edge_source == source_id and edge.edge_type == edge_type:
            node = graph.find_node_by_id(edge.edge_target)
            if node is not None:
                out.append(node)
    return out


def geometry_shapes(graph, unit_id: str) -> List[Any]:
    """Le SemanticShape che fanno da proxy all'unità, lungo la catena nuova."""
    shapes = []
    for prop in _targets(graph, unit_id, _HAS_PROPERTY):
        if getattr(prop, "node_type", None) != "property":
            continue
        if getattr(prop, "property_type", None) != "geometry":
            continue
        for shape in _targets(graph, prop.node_id, _HAS_SEMANTIC_SHAPE):
            if getattr(shape, "node_type", None) == "semantic_shape":
                shapes.append(shape)
    return shapes


def glb_proxy(graph, unit_id: str) -> Tuple[Optional[Any], Optional[Any]]:
    """``(shape, resource)`` del proxy-glb dell'unità, o ``(None, None)``.

    Un proxy-glb è una forma della catena che raggiunge una risorsa
    ``proxy_model``. I convessi di `sync_manager.commands` (bbox, senza risorsa)
    sono un altro proxy della stessa unità e non si toccano.
    """
    from s3dgraphy.geometry.proxy import linked_proxy_resources
    shapes = geometry_shapes(graph, unit_id)
    for shape in shapes:
        linked = linked_proxy_resources(graph, shape.node_id)
        if linked:
            return shape, linked[0]
    # Niente ripiego sul percorso `proxies/…`: dalla dev23 `migrate_shape_urls`
    # ritipizza `proxy_model` la risorsa della forma che è payload di una
    # proprietà geometry, qualunque tipo avesse («External link» dell'export
    # di prima di 21dcf93, `3d_model`, e la distribution di un grafo già
    # aperto con la dev22 ribundlata). Chi chiama migra prima di cercare.
    return None, None


def graph_code(graph) -> Optional[str]:
    """MICRO-PX10 · il codice del grafo (``graph_code.graph_code_of``), o None."""
    try:
        from .graph_code import graph_code_of
    except ImportError:          # caricato da solo (i test)
        try:
            from graph_code import graph_code_of  # type: ignore
        except ImportError:
            return None
    try:
        return graph_code_of(graph)
    except Exception:  # noqa: BLE001
        return None


def ensure_unit_proxy(graph, unit_id: str, unit_name: str, *,
                      author: Optional[str] = None,
                      code: Optional[str] = "") -> Dict[str, Any]:
    """Il proxy-glb dell'unità: c'è → lo si riusa, non c'è → lo si crea.

    Non riscrive il percorso di un proxy che c'è già: il nome del file lo
    decide l'export Heriverse (che lo pulisce con `clean_filename`) e lo scrive
    nella risorsa; rimetterlo qui a ogni aggiornamento farebbe oscillare il
    grafo fra due valori.

    MICRO-PX10 · una catena nuova nomina ``proxies/<codice>/<US>.glb``:
    ``code`` è il codice del grafo (``""``, il default, lo legge dal grafo;
    None: nessuna sottocartella).

    Returns ``{shape_id, property_id, resource_id, created, warnings}``.
    """
    shape, resource = glb_proxy(graph, unit_id)
    if shape is not None:
        prop_ids = [e.edge_source for e in graph.edges
                    if e.edge_target == shape.node_id
                    and e.edge_type == _HAS_SEMANTIC_SHAPE]
        return {"shape_id": shape.node_id,
                "property_id": prop_ids[0] if prop_ids else None,
                "resource_id": resource.node_id, "created": False,
                "warnings": []}

    from s3dgraphy.api import create_geometry_proxy
    if code == "":
        code = graph_code(graph)
    result = create_geometry_proxy(graph, unit_id, {"url": proxy_url(unit_name, code)},
                                   author=author)
    shape = graph.find_node_by_id(result.shape_id)
    if shape is not None and result.created:
        # il nome è un'etichetta; quello di prima («Shape for US») si legge
        # meglio di «<uuid> geometry», che è il default di s3Dgraphy
        shape.name = f"Shape for {unit_name}"
    return {"shape_id": result.shape_id, "property_id": result.property_id,
            "resource_id": result.resource_id, "created": result.created,
            "warnings": list(result.warnings)}


def proxy_resource_for_export(graph, unit_ids: Iterable[str], url: str
                              ) -> Tuple[Optional[str], Optional[str], bool]:
    """La risorsa ``proxy_model`` che l'export Heriverse aggiorna.

    Cerca il proxy-glb fra le unità date (quelle che portano il nome
    esportato) e ne scrive il percorso nella RISORSA — non più nell'``url``
    della forma. Returns ``(shape_id, resource_id, changed)``; ``(None, None,
    False)`` se nessuna unità ha un proxy-glb.

    Il percorso si scrive qui solo su una risorsa che non ha ancora byte
    misurati (nessun ``checksum``: un segnaposto). Una risorsa con il suo
    digest è un fatto su certi byte: chi la aggiorna è il bake che segue
    (`resource_levels.registra_derivata`), che fa una REVISIONE se i byte sono
    cambiati invece di spostare il locator di quella vecchia (MICRO
    risorsa-file, parte 2). ``changed`` dice comunque se il percorso è diverso.
    """
    for unit_id in unit_ids:
        shape, resource = glb_proxy(graph, unit_id)
        if shape is None:
            continue
        data = resource.data if isinstance(getattr(resource, "data", None), dict) else {}
        changed = str(data.get("url") or "") != url
        if changed and not data.get("checksum"):
            data["url"] = url
            resource.data = data
            if hasattr(resource, "url"):
                resource.url = url
        return shape.node_id, resource.node_id, changed
    return None, None, False


#: il suffisso della risorsa che `promote_model` coniava per il proxy di
#: un'unità fino alla 1.6.0-dev.14 (``US ─has_linked_resource→ '<US>.model'``):
#: una convenzione solo di EMtools, che EMStudio non legge
LEGACY_MODEL_SUFFIX = ".model"


def _first_revision_id(graph, resource_id: str) -> str:
    """La risorsa da cui una catena di revisioni è partita (``new
    ─was_revision_of→ old``): un ``<US>.model`` rimandato da «Sync the scene…»
    è una revisione con un id derivato, e la citazione dell'unità è passata a
    lei."""
    cur, seen = resource_id, set()
    while cur not in seen:
        seen.add(cur)
        older = next((e.edge_target for e in graph.edges
                      if e.edge_type == "was_revision_of" and e.edge_source == cur),
                     None)
        if older is None:
            return cur
        cur = older
    return cur


def legacy_unit_models(graph, unit_ids: Optional[Iterable[str]] = None
                       ) -> List[Tuple[str, Any, Any]]:
    """``(unit_id, unit, resource)`` per ogni ``US ─has_linked_resource→
    '<US>.model'`` (o una sua revisione) che il grafo ha ancora."""
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    wanted = set(unit_ids) if unit_ids is not None else None
    out = []
    for edge in list(graph.edges):
        if edge.edge_type != _HAS_LINKED_RESOURCE:
            continue
        if wanted is not None and edge.edge_source not in wanted:
            continue
        unit = graph.find_node_by_id(edge.edge_source)
        resource = graph.find_node_by_id(edge.edge_target)
        if not isinstance(unit, StratigraphicNode) or \
                getattr(resource, "node_type", None) != "resource":
            continue
        if _first_revision_id(graph, resource.node_id) == \
                f"{unit.node_id}{LEGACY_MODEL_SUFFIX}":
            out.append((unit.node_id, unit, resource))
    return out


#: i fatti sui byte che passano dalla ``<US>.model`` alla risorsa della catena
_BYTE_FIELDS = ("url", "checksum", "media_type", "residency", "tier",
                "size_bytes", "addresses")


def migrate_unit_models(graph, unit_ids: Optional[Iterable[str]] = None
                        ) -> Dict[str, Any]:
    """``US ─has_linked_resource→ '<US>.model'`` → la forma canonica.

    Il glb pubblicato da un EMtools di prima diventa la risorsa
    ``proxy_model`` della catena (``US ─has_property→ geometry
    ─has_semantic_shape→ SemanticShape ─has_linked_resource→ risorsa``, id da
    `proxy_resource_id`): i fatti sui byte (url, checksum, residenza…) passano
    a lei, la genesi (``dtc_had_output``) la nomina, e l'unità smette di
    citare la ``<US>.model``. Poi la ``<US>.model`` esce dal grafo
    (`resource_governance.close_legacy_models`, 13 ott 2026): lasciata viva,
    nessuna revisione la superava e `materialise` la riportava in scena appena
    il proxy veniva modificato. I suoi byte restano nello store.

    Una catena che ha già byte DIVERSI non viene sovrascritta: lo si dice e
    la ``<US>.model`` resta citata. Idempotente: un secondo passaggio non
    trova niente da fare.

    Returns ``{migrated: [{unit_id, old, new}], closed, warnings}``.
    """
    import uuid

    report: Dict[str, Any] = {"migrated": [], "closed": [], "warnings": []}
    for unit_id, unit, old in legacy_unit_models(graph, unit_ids):
        chain = ensure_unit_proxy(graph, unit_id, getattr(unit, "name", None) or unit_id)
        new = graph.find_node_by_id(chain.get("resource_id") or "")
        if new is None:
            report["warnings"].append(
                f"{unit_id}: no proxy chain could be made; '{old.node_id}' left as it is")
            continue
        old_data = old.data if isinstance(getattr(old, "data", None), dict) else {}
        new_data = new.data if isinstance(getattr(new, "data", None), dict) else {}
        if new_data.get("checksum") and old_data.get("checksum") and \
                new_data["checksum"] != old_data["checksum"]:
            report["warnings"].append(
                f"{unit_id}: the proxy chain already holds other bytes; "
                f"'{old.node_id}' left as it is")
            continue
        if not new_data.get("checksum"):
            for key in _BYTE_FIELDS:
                if key in old_data:
                    new_data[key] = old_data[key]
            new.data = new_data
            if hasattr(new, "url") and new_data.get("url"):
                new.url = new_data["url"]
        for edge in list(graph.edges):
            if edge.edge_type == "dtc_had_output" and edge.edge_target == old.node_id:
                eid = str(uuid.uuid5(uuid.NAMESPACE_URL,
                                     f"em-proxy-chain|{edge.edge_source}|dtc_had_output|{new.node_id}"))
                if graph.find_edge_by_id(eid) is None:
                    graph.add_edge(eid, edge.edge_source, new.node_id, "dtc_had_output")
        for edge in list(graph.edges):
            if edge.edge_type == _HAS_LINKED_RESOURCE and \
                    edge.edge_source == unit_id and edge.edge_target == old.node_id:
                graph.remove_edge(edge.edge_id)
        report["migrated"].append({"unit_id": unit_id, "old": old.node_id,
                                   "new": new.node_id})
    if report["migrated"]:
        try:
            from . import resource_governance as governance
        except ImportError:
            import resource_governance as governance
        closed = governance.close_legacy_models(
            graph, [m["unit_id"] for m in report["migrated"]])
        report["closed"] = closed["closed"]
        report["warnings"] += closed["warnings"]
    return report


def units_named(graph, name: str) -> List[str]:
    """Gli id delle unità stratigrafiche con quel nome (l'export ragiona per
    nome, il grafo per id)."""
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    return [n.node_id for n in graph.nodes
            if isinstance(n, StratigraphicNode) and getattr(n, "name", None) == name]
