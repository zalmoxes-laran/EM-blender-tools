"""CMD1 · the COMMAND channel — EMStudio conducts, Blender is the 3D arm.

The sync channel until now carried an ECHO: a selection made over there showed
up over here. This is a different kind of message and needs saying plainly:
EMStudio asks Blender to **do** something — *model the proxy for this unit*,
*import this asset and bind it to that node* — Blender executes, and what comes
back is a **graph delta** that is merged into the em.json.

Three properties the design turns on:

* **The result is DATA, not a live state.** A command produces nodes and edges
  in em.json terms; they are the answer, and they survive the session because
  the em.json does. Nothing meaningful lives only in the socket.
* **Idempotent by `cmd_id`.** The id is a uuid5 over (verb, target, params), so
  re-sending the same command is the same command: the second time returns the
  first result instead of building a second proxy. A dropped reply must not cost
  you a duplicate.
* **Consent, and it is not the sync toggle.** Executing somebody's command
  changes YOUR scene. That is a stronger act than mirroring a selection, so it
  has its own switch and that switch is OFF by default — see
  `Scene.em_accept_commands` in `operators.py`.

The vocabulary is deliberately small: two verbs, both with a clear target and a
delta anybody can read. Generating a proxy from a point cloud, boolean surgery,
the FBK tools — all of that is a bigger conversation about what a command IS,
and inventing the vocabulary before the two ends agree on the mechanism is how
protocols rot.

bpy is imported lazily inside the verb bodies so the module can be imported (and
its pure parts exercised) outside Blender.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional, Tuple

#: Namespace for deterministic command ids. Shared with EMStudio's `commands.ts`
#: — the two ends must mint the SAME id for the same command, or idempotence
#: only works within one process and is therefore not idempotence.
CMD_NAMESPACE = uuid.UUID("6f1f2f4a-3f2a-5c7e-9d1b-4a6c8e2f0b31")

#: The verbs this host will execute. A verb that is not here is refused BY NAME,
#: which is the difference between "I do not do that" and a silent no-op.
VERBS = ("create_proxy_for_unit", "import_geometry", "promote_model", "blend_apply",
         "graph_code_rename")


def make_cmd_id(verb: str, target: str, params: Optional[Dict[str, Any]] = None) -> str:
    """The deterministic id of a command. Same command → same id, on both ends.

    The params are canonicalised (sorted keys, compact separators) so that two
    dictionaries that say the same thing hash the same — otherwise idempotence
    would depend on key order, which nobody controls.
    """
    import json

    payload = json.dumps(params or {}, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False)
    return str(uuid.uuid5(CMD_NAMESPACE, f"{verb}|{target}|{payload}"))


# ── the delta ────────────────────────────────────────────────────────────────

def _node_payload(node: Any) -> Dict[str, Any]:
    from s3dgraphy.exporter.emjson_exporter import _node_payload as _p
    return _p(node)


def _edge_payload(edge: Any) -> Dict[str, Any]:
    from s3dgraphy.exporter.emjson_exporter import _edge_payload as _p
    return _p(edge)


def build_delta(graph: Any, node_ids: List[str], edge_ids: List[str]) -> Dict[str, Any]:
    """The created nodes and edges, in em.json shape.

    Serialised with the em.json exporter's own functions rather than by hand:
    the delta must be readable by exactly the same reader as a file, or the two
    would drift and the drift would only show up in somebody's project.

    Ids that no longer resolve are skipped silently — they were reported as
    created by the writer, and a delta is a report, not a second source of truth.
    """
    nodes = []
    for nid in dict.fromkeys(node_ids):           # de-dup, keep order
        node = graph.find_node_by_id(nid)
        if node is not None:
            nodes.append(_node_payload(node))
    by_id = {getattr(e, "edge_id", None): e for e in graph.edges}
    edges = []
    for eid in dict.fromkeys(edge_ids):
        edge = by_id.get(eid)
        if edge is not None:
            edges.append(_edge_payload(edge))
    return {"nodes": nodes, "edges": edges}


# ── verb: create_proxy_for_unit ──────────────────────────────────────────────

def _bbox_hull(obj) -> List[float]:
    """The object's world-space bounding box as a flat convex-hull point list,
    in the SCENE frame (Y-up, metres).

    A box is a legitimate proxy — it is what the EM proxy workflow produces by
    hand — and its eight corners are the honest description of the volume this
    command asserts. The numbers are WORLD space: a hull in local coordinates
    would describe a shape nobody could place. And they are the scene's world,
    not Blender's: the graph keeps geometry in the frame of the model's glb
    (``(x, y, z)`` Blender → ``(x, z, -y)``, `scene_space`), which is what
    s3Dgraphy writes verbatim into glTF — a Z-up hull would stand up sideways
    next to the model it bounds.
    """
    from mathutils import Vector  # type: ignore
    from ..scene_space import flat_to_scene
    return flat_to_scene(obj.matrix_world @ Vector(corner) for corner in obj.bound_box)


def _proxy_object_for(node_name: str, context, graph):
    """The proxy object already bound to this node, or None."""
    import bpy  # type: ignore
    from ..operators.addon_prefix_helpers import node_name_to_proxy_name

    name = node_name_to_proxy_name(node_name, context=context, graph=graph)
    return bpy.data.objects.get(name) or bpy.data.objects.get(node_name)


def scene_proxy_units(context, graph) -> List[str]:
    """Y6 · the ids of the stratigraphic units whose proxy object is in this
    scene — matched by name exactly as `create_proxy_for_unit` matches them."""
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    out: List[str] = []
    for node in getattr(graph, "nodes", []):
        if not isinstance(node, StratigraphicNode):
            continue
        name = getattr(node, "name", None)
        if name and _proxy_object_for(name, context, graph) is not None:
            out.append(node.node_id)
    return out


def create_proxy_for_unit(target: str, params: Dict[str, Any], context,
                          graph) -> Dict[str, Any]:
    """Model the proxy of a stratigraphic unit, and report it as a delta.

    The mesh is a box placed at the 3D cursor (or at `params.location`), sized by
    `params.size` — a STARTING POINT somebody then shapes, which is how the proxy
    workflow already works. What makes it a proxy in EM terms is not the mesh but
    the chain this builds beside it: a `geometry` PropertyNode carrying a
    SemanticShape payload (`s3dgraphy.api.create_geometry_proxy`), which is the
    same chain the annotator and the 2D→3D path produce.

    Idempotent twice over: a unit whose proxy object already exists gets
    NOTHING new — the object is selected and the answer says ``already`` (Y5) —
    and `create_geometry_proxy` mints deterministic ids from (unit, payload).
    """
    import bpy  # type: ignore
    from s3dgraphy.api import create_geometry_proxy
    from ..operators.addon_prefix_helpers import node_name_to_proxy_name

    unit = graph.find_node_by_id(target)
    if unit is None:
        # a unit that is not in the graph is not a modelling problem, it is a
        # wrong target — say which, and do nothing
        return {"ok": False, "error": f"unit '{target}' is not in this graph"}

    node_name = getattr(unit, "name", None) or target
    proxy = _proxy_object_for(node_name, context, graph)
    reused = proxy is not None
    if reused:
        # Y5 · the unit HAS a proxy in this scene: say so, select it, write
        # nothing. Measured on Templu Mare (SU002, 3 Oct): the reused object
        # still went through `create_geometry_proxy` with its bbox, a payload
        # different from the scene's glb proxy, so a THIRD geometry property
        # (+ its shape, 2 nodes and 2 edges) joined «Proxy Geometry» and the
        # glb's «Shape for SU002». The chain of an existing object is the
        # scene update's job (`proxy_chain.ensure_unit_proxy`), not this verb's.
        try:
            for ob in context.selected_objects:
                ob.select_set(False)
            proxy.select_set(True)
            context.view_layer.objects.active = proxy
        except Exception:  # hidden/excluded object: selecting is a courtesy
            pass
        return {"ok": True, "delta": {"nodes": [], "edges": []},
                "info": {"proxy_object": proxy.name, "reused_object": True,
                         "already": True}}
    if proxy is None:
        size = float(params.get("size") or 1.0)
        loc = params.get("location")
        if isinstance(loc, (list, tuple)) and len(loc) == 3:
            location = tuple(float(v) for v in loc)
        else:
            location = tuple(context.scene.cursor.location)
        bpy.ops.mesh.primitive_cube_add(size=size, location=location)
        proxy = context.active_object
        proxy.name = node_name_to_proxy_name(node_name, context=context, graph=graph)
        proxy.data.name = proxy.name
        col = bpy.data.collections.get("Proxy")
        if col is None:
            col = bpy.data.collections.new("Proxy")
            context.scene.collection.children.link(col)
        for c in list(proxy.users_collection):
            c.objects.unlink(proxy)
        col.objects.link(proxy)

    shape = {"convexshapes": [_bbox_hull(proxy)]}
    result = create_geometry_proxy(graph, target, shape,
                                   name=params.get("name") or None)
    delta = build_delta(graph,
                        [result.shape_id, result.property_id] + result.extractor_ids,
                        result.edge_ids)
    return {
        "ok": True,
        "delta": delta,
        "info": {"proxy_object": proxy.name, "reused_object": reused,
                 "property_id": result.property_id, "shape_id": result.shape_id,
                 "warnings": result.warnings},
    }


# ── verb: import_geometry ────────────────────────────────────────────────────

def import_geometry(target: str, params: Dict[str, Any], context,
                    graph) -> Dict[str, Any]:
    """Import an asset's mesh and bind it to the graph as a RepresentationModel.

    `target` is the ResourceNode (a shelf entry). The file comes from the node's
    own `url`, so the command carries a REFERENCE and not a path: a path in a
    message is a path on somebody else's disk.

    The graph side reuses `shelf.hat_as_representation_model` — the same
    reference-by-stable-id hinge the Shelf tool uses, so an asset imported by
    command and one hatted by hand are the same thing in the graph.
    """
    from s3dgraphy.api import hat_as_representation_model
    from ..shelf_tool.operators import _import_mesh

    resource = graph.find_node_by_id(target)
    if resource is None:
        return {"ok": False, "error": f"resource '{target}' is not in this graph"}
    url = (getattr(resource, "url", None)
           or (getattr(resource, "data", {}) or {}).get("url") or "")
    path = str(params.get("path") or url)
    if not path:
        return {"ok": False,
                "error": f"resource '{target}' carries no url to import"}

    objects = _import_mesh(path)
    if not objects:
        # the graph is NOT written when the mesh did not arrive: an RM whose
        # model is not there is a claim about something nobody can look at
        return {"ok": False,
                "error": f"could not import '{path}' (missing file or no importer "
                         f"for that extension)"}

    epochs = params.get("epochs") or None
    info = hat_as_representation_model(
        graph, target, rm_id=params.get("rm_id") or None,
        name=params.get("name") or None,
        epochs=list(epochs) if isinstance(epochs, (list, tuple)) else None,
    )
    rm_id = info.get("rm_id")
    edge_ids = [e.edge_id for e in graph.edges
                if e.edge_source == rm_id or e.edge_target == rm_id]
    delta = build_delta(graph, [rm_id], edge_ids)
    for obj in objects:
        obj["em_resource_id"] = target
        obj["em_rm_node_id"] = rm_id
    return {"ok": True, "delta": delta,
            "info": {"imported_objects": [o.name for o in objects],
                     "rm_id": rm_id, "created": info.get("created"),
                     "skipped": info.get("skipped")}}


# ── verb: promote_model (the inverse of import_geometry) ─────────────────────

def _object_for_target(target: str, params: Dict[str, Any], context, graph):
    """The Blender object whose mesh this command publishes.

    Three ways of naming it, in order of explicitness: the command says which
    object; an object already bound to this resource (`em_resource_id`, written
    by `import_geometry`); or the proxy/model object of the unit, by the naming
    convention the whole addon uses.
    """
    import bpy  # type: ignore

    named = params.get("object")
    if named:
        return bpy.data.objects.get(str(named))
    for obj in bpy.data.objects:
        if obj.get("em_resource_id") == target:
            return obj
    node = graph.find_node_by_id(target) if graph is not None else None
    node_name = getattr(node, "name", None) or target
    return _proxy_object_for(node_name, context, graph)


def _export_gltf(obj, context) -> bytes:
    """The object as a **glTF-binary**, in memory.

    glTF because it is the published form the viewers read; .glb (single file)
    because an asset made of a file plus its neighbours is not one object and
    could not be content-addressed as one.

    The selection is saved and restored: a command must not leave the user's
    scene in a state they did not choose.
    """
    import os
    import tempfile

    import bpy  # type: ignore

    from .ghost import refuse
    refuse(obj)                   # EMT-H · a tileset's footprint never goes up
    selected = list(context.selected_objects)
    active = context.view_layer.objects.active
    tmp = os.path.join(tempfile.mkdtemp(prefix="em-promote-"), "asset.glb")
    try:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(filepath=tmp, export_format="GLB",
                                  use_selection=True)
        with open(tmp, "rb") as handle:
            return handle.read()
    finally:
        try:
            bpy.ops.object.select_all(action="DESELECT")
            for previous in selected:
                previous.select_set(True)
            context.view_layer.objects.active = active
        except Exception:  # noqa: BLE001 — restoring is best-effort, never fatal
            pass
        try:
            os.remove(tmp)
            os.rmdir(os.path.dirname(tmp))
        except OSError:
            pass


def _is_unit(node: Any) -> bool:
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    return isinstance(node, StratigraphicNode)


def _chain_edge_ids(graph, unit_id: str, chain: Dict[str, Any]) -> List[str]:
    """The edges of a proxy chain: unit → property → shape → resource."""
    links = {(unit_id, chain.get("property_id")),
             (chain.get("property_id"), chain.get("shape_id")),
             (chain.get("shape_id"), chain.get("resource_id"))}
    return [e.edge_id for e in graph.edges
            if (e.edge_source, e.edge_target) in links]


def _store_url(graph, ref: str) -> str:
    """The `url` a resident resource records: one base for the room
    (`resource_governance.room_base`), whatever host this Blender reached the
    node by. Empty outside a room."""
    from .. import resource_governance as governance
    from . import room
    if not room.is_configured():
        return ""
    where = room.room()
    base = governance.room_base(graph, str(where.get("room_id") or ""),
                                declared=room.public_base(),
                                connected=str(where.get("base_url") or ""))
    return governance.store_url(base, str(where.get("room_id") or ""), ref) if base else ""


def promote_model(target: str, params: Dict[str, Any], context,
                  graph) -> Dict[str, Any]:
    """Publish a node's mesh into the room's store, and reference it (DP-76).

    The inverse of `import_geometry`, and the gesture that stops the .blend from
    being both workshop and archive: the mesh is exported once in the canonical
    format, published into the room's content-addressed store, and the graph
    keeps a **reference** — url + checksum — instead of the bytes. The .blend
    stays the hi-res container you work in; the asset of record is the published
    glTF.

    `target` is what the model DEPICTS — a stratigraphic unit, or the resource
    itself when the model came in as one. The ResourceNode that carries the
    published asset is `params.resource_id`; failing that:

    * for a **stratigraphic unit** the model is its PROXY, and the proxy is a
      property of the unit (E.D., 30 Sep 2026): the bytes go into the
      ``proxy_model`` resource of ``US ─has_property→ geometry
      ─has_semantic_shape→ SemanticShape ─has_linked_resource→ resource``
      (`proxy_chain.ensure_unit_proxy`, s3Dgraphy's `create_geometry_proxy`),
      the form EMStudio's Space reads. A ``<US>.model`` an older EMtools left
      on the unit is migrated into that chain first (`migrate_unit_models`);
    * for anything else (an RM) `<target>.model`, linked from the target: a
      deterministic name, so promoting the same node twice is the same
      resource.

    The uploader identity is the one the ROOM reports for the token, never one
    the client declares — the same rule the relay follows for operations.
    """
    from s3dgraphy.api import promote_resource, promotion_delta

    from . import room

    if not room.is_configured():
        return {"ok": False,
                "error": "no room configured: set the room address and paste a "
                         "token for this session, then promote again"}
    obj = _object_for_target(target, params, context, graph)
    if obj is None:
        return {"ok": False,
                "error": f"no object in this scene holds the model of '{target}'"}
    from .ghost import is_ghost, refusal
    if is_ghost(obj):
        return {"ok": False, "error": refusal(obj)}

    node = graph.find_node_by_id(target)
    is_resource = getattr(node, "node_type", None) == "resource"
    unit_proxy = not is_resource and not params.get("resource_id") and _is_unit(node)
    resource_id = str(params.get("resource_id") or
                      (target if is_resource else f"{target}.model"))
    node_name = getattr(node, "name", None) or target

    try:
        data = _export_gltf(obj, context)
        info = room.put_asset(data, room.GLTF_MEDIA_TYPE)
    except room.RoomError as exc:
        # the graph is NOT written when the bytes did not arrive: a reference to
        # an asset nobody can fetch is the one thing worse than no reference
        return {"ok": False, "error": str(exc)}

    # P3 · `residency` è un parametro: il default resta `reference` (la frase di
    # sempre, e i test la tengono), ma «Bring into a room…» pubblica NEL
    # deposito della stanza e lo dice — `resident` è ciò che
    # `store_backed_geometry` elenca e quindi ciò che la verifica della scena
    # può riscaricare.
    residency = str(params.get("residency") or "reference")
    chain: Dict[str, Any] = {}
    if unit_proxy:
        # only now that the bytes are in the store: the chain is written when
        # there is something for its resource to hold
        from ..proxy_chain import (ensure_unit_proxy, migrate_old_proxies,
                                   migrate_unit_models)
        migrate_old_proxies(graph)
        migrate_unit_models(graph, [target])
        chain = ensure_unit_proxy(graph, target, node_name, author=info.get("author"))
        resource_id = str(chain.get("resource_id") or resource_id)
    # A resource that already HOLDS bytes is never rewritten (decision of 30
    # Sep 2026). Measured on 13 Oct 2026, 09:20:17 UTC: two proxies whose
    # objects had lost their digest were sent as «new», and `promote_resource`
    # wrote the new checksum and url over the resource the room had. Other
    # bytes are a revision; bytes a version already has move the pointer.
    from .. import resource_governance as governance
    url = _store_url(graph, info["ref"]) or info["url"]
    held = governance.write_bytes(
        graph, resource_id,
        {"path": f"{obj.name}.glb", "url": url, "checksum": info["sha256"],
         "size_bytes": info.get("size") or len(data), "media_type": room.GLTF_MEDIA_TYPE},
        residency=residency)
    if held["action"] != "write":
        rid = held["resource_id"]
        obj["em_resource_id"] = rid
        obj["em_asset_ref"] = info["ref"]
        obj["em_asset_sha256"] = info["ref"]
        from .scene_sync import record_fingerprint
        record_fingerprint(obj)
        return {"ok": True,
                "delta": build_delta(graph, [rid], [e.edge_id for e in graph.edges
                                                    if rid in (e.edge_source, e.edge_target)]),
                "info": {"object": obj.name, "resource_id": rid,
                         "property_id": chain.get("property_id"),
                         "shape_id": chain.get("shape_id"),
                         "ref": info["ref"], "size": info.get("size"),
                         "stored": bool(info.get("created")),
                         "already": bool(info.get("already")),
                         "revision_of": held.get("revision_of"),
                         "kept": held["action"], "process_id": None,
                         "warnings": []}}
    result = promote_resource(
        graph, resource_id, url=url, sha256=info["sha256"],
        media_type=room.GLTF_MEDIA_TYPE, author=info.get("author"),
        link_to=None if (is_resource or unit_proxy) else target,
        name=params.get("name") or f"{node_name} (glTF)",
        residency=residency)
    obj["em_resource_id"] = resource_id
    obj["em_asset_ref"] = info["ref"]
    # S1 · la stessa chiave della cache di `materialise` (PROP_DIGEST): l'oggetto
    # da cui il glb è nato TIENE quei byte, e la verifica della scena non deve
    # riscaricarli sopra di lui.
    obj["em_asset_sha256"] = info["ref"]
    # P2 · …and the mesh those bytes were made from, for «Sync the scene…»
    from .scene_sync import record_fingerprint
    record_fingerprint(obj)
    delta = promotion_delta(graph, result)
    if chain:
        extra = build_delta(graph, [chain["property_id"], chain["shape_id"]],
                            _chain_edge_ids(graph, target, chain))
        delta = {"nodes": extra["nodes"] + delta["nodes"],
                 "edges": extra["edges"] + delta["edges"]}
    return {"ok": True,
            "delta": delta,
            "info": {"object": obj.name, "resource_id": resource_id,
                     "property_id": chain.get("property_id"),
                     "shape_id": chain.get("shape_id"),
                     "ref": info["ref"], "size": info.get("size"),
                     "stored": bool(info.get("created")),
                     "already": bool(info.get("already")),
                     "process_id": result.get("process_id"),
                     "warnings": result.get("warnings") or []}}


# ── dispatch ─────────────────────────────────────────────────────────────────

def blend_apply(target: str, params: Dict[str, Any], context, graph) -> Dict[str, Any]:
    """MICRO-BLEND-OFFICINA-1 · EMStudio's «Apply» of «Check against the
    graph» while THIS Blender has the .blend open (never a second save)."""
    from .blend_officina import command_blend_apply
    return command_blend_apply(target, params, context, graph)


def graph_code_rename(target: str, params: Dict[str, Any], context, graph) -> Dict[str, Any]:
    """MICRO-PX10 · EMStudio changed the graph's code (``params`` ``old``,
    ``new``) and moved its proxy files: here the objects ``<old>.<unit>``
    become ``<new>.<unit>``, and Blender's graph takes the code and the urls
    (no file is moved here: EMStudio did it)."""
    import bpy  # type: ignore
    from . import project_files as pf
    old = str(params.get("old") or "").strip()
    new = str(params.get("new") or "").strip()
    why = pf.valid_code(new)
    if why:
        return {"ok": False, "error": why}
    names = pf.renamed_prefix((o.name for o in bpy.data.objects), old, new)
    for name, to in names:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.name = to
    mapping = {}
    for url in pf.proxy_urls_of(graph):
        parts = url.split("/")
        if parts[0] == "proxies" and len(parts) == 3 and parts[1] == old:
            mapping[url] = f"proxies/{new}/{parts[2]}"
        elif parts[0] == "proxies" and len(parts) == 2:
            mapping[url] = f"proxies/{new}/{parts[1]}"
    urls = pf.rewrite_proxy_urls(graph, mapping)
    pf.set_study_code(graph, new)
    try:
        em = context.scene.em_tools
        em.graphml_files[em.active_file_index].graph_code = new
    except (AttributeError, IndexError):
        pass
    print(f"[EM code] from EMStudio: {old or '—'} → {new}, {len(names)} object(s) renamed, "
          f"{urls} url(s)")
    return {"ok": True, "renamed": len(names), "urls": urls}


_HANDLERS = {
    "graph_code_rename": graph_code_rename,
    "create_proxy_for_unit": create_proxy_for_unit,
    "import_geometry": import_geometry,
    "promote_model": promote_model,
    "blend_apply": blend_apply,
}

#: cmd_id → result, for the run of this Blender session. Idempotence is a
#: promise about the WORLD (no second proxy), and this is what keeps the promise
#: cheap: a repeat returns the first answer without touching the scene.
_done: Dict[str, Dict[str, Any]] = {}


def clear_history() -> None:
    """Forget the executed commands (a new session, or a test)."""
    _done.clear()


def execute(msg: Dict[str, Any], context, graph) -> Dict[str, Any]:
    """Run one command message and return the `command_result` payload.

    Never raises: a command that fails comes back as `{ok: False, error}`, so a
    bad verb or a broken file is a message the other end can show rather than a
    traceback in a console nobody is watching.
    """
    cmd_id = str(msg.get("cmd_id") or "")
    verb = str(msg.get("verb") or "")
    target = str(msg.get("target") or "")
    params = msg.get("params") or {}
    if not isinstance(params, dict):
        params = {}

    if cmd_id and cmd_id in _done:
        out = dict(_done[cmd_id])
        out["repeated"] = True          # said, not hidden: the caller may care
        return out

    handler = _HANDLERS.get(verb)
    if handler is None:
        return {"ok": False, "cmd_id": cmd_id,
                "error": f"unknown verb '{verb}' (this host does: "
                         f"{', '.join(VERBS)})"}
    if graph is None:
        return {"ok": False, "cmd_id": cmd_id,
                "error": "no active graph in Blender — open a project first"}
    try:
        result = handler(target, params, context, graph)
    except Exception as exc:  # noqa: BLE001 — a command must not kill the host
        import traceback
        traceback.print_exc()
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    result["cmd_id"] = cmd_id
    if result.get("ok") and cmd_id:
        _done[cmd_id] = dict(result)
    return result
