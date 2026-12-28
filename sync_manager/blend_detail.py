"""MICRO-BLEND-OFFICINA-2 · detail on request (E.D.'s answers of 31 Oct 2026,
D1–D4): EM Tools' half.

In Blender one always starts from a LIGHT SET — the coarsest level of a
tileset (a folder, its ``tileset.json`` or a ``.3tz``) or the lightest LOD of
a master — and asks for more detail by portions: «More detail here» on the
box of the selected objects, down one level or to the densest; «Less detail»
frees it. The estimate (triangles, texture, Blender's memory) is shown in
the confirmation BEFORE anything is loaded: no threshold decides alone (D1).

What is loaded is CACHE (D2): ``<em.json's folder>/em_cache/local/detail/
<recipe key>/``, never stamped — the tiles written there as ``.gltf`` +
``.bin`` + their images as files beside them (D4). The objects carry
``em_detail_recipe`` / ``em_detail_tile`` / ``em_detail_document`` and live in
the collection «Detail (cache)»; «Export as master» and «Register as a
version» refuse them. The room shares the RECIPE (area, level or resolution,
the document): kept in the document node's ``data.detail_recipes`` and sent
to the room as an ``update_node`` when one is joined; «Regenerate» makes the
same files from it on another computer.

A master that is not tiled: its lightest LOD first (a stamped file, imported
from where it is); «More detail here» is a CROP of the master at 5 cm (1 cm
only on a small area — D3), made by 3D Survey Collection's headless
``crop_to_area`` into the cache.

The paradata of a proxy modelled on a detail cite the DOCUMENT
(``detail.paradata_source``), never the cache: :func:`document_for_cache_path`
redirects a cache file to its document, and EM Tools' document creation
refuses a cache path.

The plans are s3Dgraphy's (``resources.detail``, ≥ 1.6.0.dev79); the few pure
functions here are measured by ``tests/test_blend_detail.py``.
"""

# NOT `from __future__ import annotations`: operators are built in a function.
import json
import os
import time
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

NEEDS_DEV79 = ("«Detail on request» needs s3dgraphy ≥ 1.6.0.dev79 (the next bundle of EM Tools): "
               "this Blender's s3dgraphy has no resources.detail")

#: the collection the cache objects live in
COLLECTION = "Detail (cache)"
#: the scene's memory of what is loaded (JSON): source, kind, cut, recipes
STATE_PROP = "em_detail_state"
P_RECIPE, P_TILE, P_DOC, P_SOURCE = "em_detail_recipe", "em_detail_tile", "em_detail_document", "em_detail_source"


def dt():
    """s3Dgraphy's ``resources.detail``."""
    try:
        from s3dgraphy.resources import detail
        return detail
    except ImportError as exc:
        raise RuntimeError(NEEDS_DEV79) from exc


# ── pure ─────────────────────────────────────────────────────────────────────

def area_from_boxes(boxes: Iterable[Sequence[Sequence[float]]], pad: float = 0.0) -> Optional[List[float]]:
    """The area (min xyz, max xyz) around a set of world-space corners — the
    boxes of the selected objects — grown by ``pad`` metres."""
    pts = [p for b in boxes for p in b]
    if not pts:
        return None
    lo = [min(p[i] for p in pts) - pad for i in range(3)]
    hi = [max(p[i] for p in pts) + pad for i in range(3)]
    return lo + hi


def is_tileset_path(path: str) -> bool:
    p = str(path or "").lower()
    return p.endswith(".3tz") or p.endswith("tileset.json") or (
        os.path.isdir(path) and os.path.exists(os.path.join(path, "tileset.json")))


def empty_state() -> Dict[str, Any]:
    return {"kind": "", "source": "", "document": "", "resource": "", "cut": [], "recipes": [],
            "tiles": {}, "level": None}


def read_state(raw: Any) -> Dict[str, Any]:
    try:
        got = json.loads(raw) if isinstance(raw, str) and raw else {}
    except ValueError:
        got = {}
    st = empty_state()
    if isinstance(got, dict):
        st.update({k: got[k] for k in st if k in got})
    return st


def _node_data(node) -> Dict[str, Any]:
    d = getattr(node, "data", None)
    if not isinstance(d, dict):
        d = {}
        try:
            node.data = d
        except Exception:  # noqa: BLE001
            pass
    return d


def _url_of(node) -> str:
    return str(getattr(node, "url", "") or (_node_data(node).get("url") or ""))


def resource_for_path(graph, path: str, em_folder: str) -> Optional[Any]:
    """The graph's resource (or document) whose url is ``path`` (the tileset's
    folder, its tileset.json or its .3tz; a master's file)."""
    if graph is None or not path:
        return None
    want = {os.path.normpath(path)}
    if os.path.basename(path).lower() == "tileset.json":
        want.add(os.path.normpath(os.path.dirname(path)))
    elif os.path.isdir(path):
        want.add(os.path.normpath(os.path.join(path, "tileset.json")))
    for n in getattr(graph, "nodes", []) or []:
        if getattr(n, "node_type", None) not in ("resource", "document", "link"):
            continue
        url = _url_of(n)
        if not url or "://" in url:
            continue
        ab = os.path.normpath(url if os.path.isabs(url) else os.path.join(em_folder, url))
        if ab in want:
            return n
    return None


def document_of(graph, node) -> Optional[Any]:
    """The DOCUMENT a resource stands for: the node itself if it is one, else
    a document joined to it by any edge (``has_linked_resource`` and kin)."""
    if node is None:
        return None
    if getattr(node, "node_type", None) == "document":
        return node
    nid = node.node_id
    for e in getattr(graph, "edges", []) or []:
        other = e.edge_source if e.edge_target == nid else e.edge_target if e.edge_source == nid else None
        if other is None:
            continue
        n = graph.find_node_by_id(other)
        if getattr(n, "node_type", None) == "document":
            return n
    return None


def recipe_document(graph, key: str) -> Optional[Any]:
    """The document node whose ``data.detail_recipes`` holds ``key``."""
    for n in getattr(graph, "nodes", []) or []:
        if getattr(n, "node_type", None) != "document":
            continue
        for r in (_node_data(n).get("detail_recipes") or []):
            if isinstance(r, dict) and r.get("key") == key:
                return n
    return None


def cache_key_of_path(path: str) -> str:
    """``…/em_cache/local/detail/<key>/…`` → ``key`` (or "")."""
    parts = str(path or "").replace("\\", "/").split("/")
    for i in range(len(parts) - 3):
        if parts[i:i + 3] == ["em_cache", "local", "detail"]:
            return parts[i + 3]
    return ""


def is_cache_path(path: str) -> bool:
    p = "/" + str(path or "").replace("\\", "/").strip("/") + "/"
    return "/em_cache/local/" in p


def document_for_cache_path(graph, path: str) -> Optional[Any]:
    """A file of the detail cache → the DOCUMENT its recipe cites (the
    paradata cite the document, never the cache, E.D. 30 Oct)."""
    key = cache_key_of_path(path)
    return recipe_document(graph, key) if key else None


# ── MICRO-BLEND-OFFICINA-3 · the detail box (point 5) ───────────────────────

#: an Empty «cube» marked as the area of «More detail here»
BOX_PROP = "em_detail_box"
BOX_COLLECTION = "Detail boxes"
LAST_BOX = "em_detail_last_box"


def ray_plane(origin: Sequence[float], direction: Sequence[float], point: Sequence[float],
              normal: Sequence[float] = (0.0, 0.0, 1.0)) -> Optional[List[float]]:
    """Where the ray ``origin + t·direction`` (t ≥ 0) meets the plane through
    ``point`` with ``normal``; None when parallel or behind."""
    den = sum(d * n for d, n in zip(direction, normal))
    if abs(den) < 1e-9:
        return None
    t = sum((p - o) * n for p, o, n in zip(point, origin, normal)) / den
    if t < 0:
        return None
    return [o + t * d for o, d in zip(origin, direction)]


def rect_box(points: Iterable[Sequence[float]], z_lo: float, z_hi: float,
             min_half: float = 0.05) -> Optional[Dict[str, List[float]]]:
    """The box of a rectangle drawn on the ground: the xy bounds of
    ``points`` (the corners where the screen's rectangle meets the plane),
    from ``z_lo`` to ``z_hi``. → ``{center, half}`` (an Empty cube of display
    size 1: its scale is ``half``), None without points."""
    pts = [p for p in points if p is not None]
    if not pts:
        return None
    lo = [min(p[0] for p in pts), min(p[1] for p in pts), min(z_lo, z_hi)]
    hi = [max(p[0] for p in pts), max(p[1] for p in pts), max(z_lo, z_hi)]
    return {"center": [(a + b) / 2 for a, b in zip(lo, hi)],
            "half": [max(min_half, (b - a) / 2) for a, b in zip(lo, hi)]}


def box_area(matrix_rows: Sequence[Sequence[float]], size: float = 1.0) -> List[float]:
    """The area (min xyz, max xyz) of an Empty cube: its 8 corners (±size in
    its own space) through its world matrix (4×4, rows)."""
    corners = []
    for x in (-size, size):
        for y in (-size, size):
            for z in (-size, size):
                v = (x, y, z, 1.0)
                corners.append(tuple(sum(matrix_rows[r][c] * v[c] for c in range(4)) for r in range(3)))
    return area_from_boxes([corners])


def z_span(areas: Iterable[Sequence[float]]) -> Optional[Tuple[float, float]]:
    """The heights the loaded detail covers (its boxes), to give a box drawn
    on the ground the height of what it cuts; None when nothing is loaded."""
    got = [a for a in areas if a]
    if not got:
        return None
    return (min(a[2] for a in got), max(a[5] for a in got))


def pick_area(selected_box: Optional[Sequence[float]], last_box: Optional[Sequence[float]],
              selection: Optional[Sequence[float]]) -> Tuple[Optional[List[float]], str]:
    """The area of «More detail here» / «Less detail»: the detail box
    selected, else the last one made, else the box of the selection (as in
    round 2). → (area, where it comes from: ``box`` / ``last_box`` /
    ``selection`` / "")."""
    if selected_box:
        return list(selected_box), "box"
    if last_box:
        return list(last_box), "last_box"
    if selection:
        return list(selection), "selection"
    return None, ""


def source_texture_px(path: str) -> int:
    """The texture pixels a mesh file brings (an OBJ's .mtl maps, a glTF's
    images beside it), read from the images' first bytes: a crop keeps the
    master's materials, so its memory is mostly these (measured on Templu
    Mare's OB_INT_L_LOD0: 67 Mpx, ~260 MB of the crop's ~275 MB)."""
    try:
        from s3dgraphy.resources.use_profiles import image_size
    except ImportError:
        return 0
    folder = os.path.dirname(path)
    images: List[str] = []
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".obj":
            mtls = []
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if line.startswith("mtllib "):
                        mtls.append(line[7:].strip())
                    if i > 2000:
                        break
            for m in mtls:
                with open(os.path.join(folder, m), "r", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        if line.strip().lower().startswith(("map_kd ", "map_ka ")):
                            images.append(line.strip().split(None, 1)[1].split()[-1])
        elif ext == ".gltf":
            with open(path, "r", encoding="utf-8") as fh:
                images = [im.get("uri") for im in (json.load(fh).get("images") or []) if im.get("uri")]
    except OSError:
        return 0
    px = 0
    for im in dict.fromkeys(images):
        try:
            with open(os.path.join(folder, im), "rb") as fh:
                w, h, _f = image_size(fh.read(65536))
            px += w * h
        except OSError:
            continue
    return px


def estimate_lines(est: Dict[str, Any]) -> List[str]:
    """The confirmation's lines for an estimate (``detail.estimate``)."""
    if est.get("from_room"):
        return [f"{est.get('pieces', 0)} pieces · ≈ {(est.get('file_bytes') or 0) / 1048576:,.1f} MB to read "
                f"from the room (triangles known only after)"]
    out = [f"{est.get('pieces', 0)} pieces · {est.get('triangles', 0):,} triangles · "
           f"{(est.get('texture_px') or 0) / 1e6:.1f} Mpx of texture",
           f"≈ {est.get('ram_mb', 0):,.0f} MB in Blender · "
           f"{(est.get('file_bytes') or 0) / 1048576:,.1f} MB to write into the cache"]
    if est.get("unknown"):
        out.append(f"{est['unknown']} pieces not measured")
    return out


# ── reading a tileset (cached by path and mtime) ─────────────────────────────

_OPEN: Dict[str, Tuple[float, Any, Any]] = {}


def open_tileset(path: str):
    """``(tree, read_bytes)`` for a tileset, kept while its file is unchanged."""
    D = dt()
    if is_room_source(path):                 # EMT-H · read by parts from the room
        from . import ghost
        store = ghost.store_for(path)
        return ghost.light(store)[0], store.read
    key = os.path.normpath(path)
    try:
        mt = os.path.getmtime(path if not os.path.isdir(path) else os.path.join(path, "tileset.json"))
    except OSError:
        mt = 0.0
    got = _OPEN.get(key)
    if got and got[0] == mt:
        return got[1], got[2]
    tree, rb = D.open_tileset(path)
    _OPEN[key] = (mt, tree, rb)
    return tree, rb


def is_room_source(path: str) -> bool:
    return str(path or "").startswith("room:")


def refine_of(path: str, cut: Sequence[str], area: Sequence[float], to: Any,
              tree: Any = None) -> Dict[str, Any]:
    """``detail.refine`` on a tileset here, or on one read by parts from the
    room (where the nested tileset.json the area reaches are opened first)."""
    if is_room_source(path):
        from . import ghost
        return ghost.refine(ghost.store_for(path), cut, area, to=to)[1]
    return dt().refine(tree if tree is not None else open_tileset(path)[0], cut, area, to=to)


#: the estimate of the open dialog, over a room's tileset: a redraw asks nothing
_ROOM_ESTIMATE: Dict[str, Any] = {}


def tiles_estimate(path: str, ids: Sequence[str]) -> Dict[str, Any]:
    D = dt()
    if is_room_source(path):
        # nothing is downloaded before the person confirms: the sizes only
        from . import ghost
        key = json.dumps([path, list(ids)])
        if _ROOM_ESTIMATE.get("key") != key:
            _ROOM_ESTIMATE.update(key=key, bytes=ghost.weight(ghost.store_for(path), list(ids)))
        return {**D.estimate([None] * len(ids)), "from_room": True, "file_bytes": _ROOM_ESTIMATE["bytes"]}
    _tree, rb = open_tileset(path)
    stats = []
    for i in ids:
        b = rb(i)
        try:
            stats.append(D.glb_stats(b) if b else None)
        except ValueError:
            stats.append(None)
    return D.estimate(stats)


# ── Blender ──────────────────────────────────────────────────────────────────

def _bpy():  # pragma: no cover — bpy
    import bpy
    return bpy


def em_folder_of(context) -> str:  # pragma: no cover — bpy
    bpy = _bpy()
    try:
        from .project_files import active_emjson
        em = active_emjson(context)
        if em:
            return os.path.dirname(em)
    except Exception:  # noqa: BLE001
        pass
    return os.path.dirname(bpy.data.filepath) if bpy.data.filepath else ""


def _graph(context):  # pragma: no cover — bpy
    try:
        from ..functions import check_active_graph
        ok, graph = check_active_graph(context, show_message=False)
        return graph if ok else None
    except Exception:  # noqa: BLE001
        return None


def get_state(context) -> Dict[str, Any]:  # pragma: no cover — bpy
    return read_state(context.scene.get(STATE_PROP))


def put_state(context, st: Dict[str, Any]) -> None:  # pragma: no cover — bpy
    context.scene[STATE_PROP] = json.dumps(st)


def _collection(context):  # pragma: no cover — bpy
    bpy = _bpy()
    col = bpy.data.collections.get(COLLECTION)
    if col is None:
        col = bpy.data.collections.new(COLLECTION)
    if col.name not in context.scene.collection.children:
        try:
            context.scene.collection.children.link(col)
        except RuntimeError:
            pass
    return col


def _import_gltf(path: str) -> List[Any]:  # pragma: no cover — bpy
    bpy = _bpy()
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def _import_any(path: str) -> List[Any]:  # pragma: no cover — bpy
    bpy = _bpy()
    before = set(bpy.data.objects)
    ext = os.path.splitext(path)[1].lower()
    if ext in (".gltf", ".glb"):
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=path)
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise RuntimeError(f"cannot import {os.path.basename(path)}")
    return [o for o in bpy.data.objects if o not in before]


def _adopt(context, objs, *, recipe: str, document: str, source: str, tile: str = "") -> None:  # pragma: no cover
    col = _collection(context)
    for o in objs:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        o[P_RECIPE] = recipe
        o[P_DOC] = document
        o[P_SOURCE] = source
        if tile:
            o[P_TILE] = tile


def _matrix(m: Sequence[float]):  # pragma: no cover — bpy
    from mathutils import Matrix
    # column-major (glTF, 3D Tiles) → Blender's rows
    return Matrix([[m[0], m[4], m[8], m[12]], [m[1], m[5], m[9], m[13]],
                   [m[2], m[6], m[10], m[14]], [m[3], m[7], m[11], m[15]]])


def load_tiles(context, path: str, ids: Sequence[str], folder: str, *, recipe: str, document: str,
               resource: str = "") -> Dict[str, Any]:  # pragma: no cover — bpy
    """Write the tiles ``ids`` into ``folder`` (textures outside) and import
    them, each placed by its node's transform."""
    from mathutils import Matrix
    D = dt()
    tree, rb = open_tileset(path)
    from_room = is_room_source(path)
    made: Dict[str, List[str]] = {}
    for tid in ids:
        node = tree["nodes"].get(tid)
        blob = rb(tid) if node else None
        if not blob:
            continue
        got = D.unpack_glb(blob, folder, D.tile_name(tid))
        from . import ghost
        readable, plain = ghost.without_ktx2(got["gltf"])
        objs = _import_gltf(readable)
        for o in objs if plain else ():
            o[ghost.PROP_PLAIN] = True
        T = _matrix(node["transform"])
        if got.get("rtc_center"):
            T = T @ Matrix.Translation(got["rtc_center"])
        for o in objs:
            if o.parent is None or o.parent not in objs:
                o.matrix_world = T @ o.matrix_world
        _adopt(context, objs, recipe=recipe, document=document, source=path, tile=tid)
        if from_room:
            # EMT-H · tiles of a room's tileset are never the model: no way out
            store = ghost.store_for(path)
            for o in objs:
                ghost.mark(o, resource, path, store.verdict(), ghost.SAID_DETAIL, store.uncertain)
        made[tid] = [o.name for o in objs]
    return made


def room_recipe(graph, source: str, *, document: str, resource: str, area: Sequence[float],
                level: Any) -> Dict[str, Any]:
    """The recipe of a detail of a room's tileset: its resource, the locator
    the graph records and the digest — never the «room:» of this session."""
    node = graph.find_node_by_id(resource) if graph is not None and resource else None
    return dt().recipe(document=document, resource=resource, source=_url_of(node) if node is not None else "",
                       source_digest=source.split(":", 2)[-1], area=area, level=level)


def state_of_source(source: str) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The state «More detail here» works on, read off the scene's tiles of
    ``source``: with several ghosts, each keeps its own cut."""
    st = empty_state()
    tiles = [o for o in _bpy().data.objects if o.get(P_SOURCE) == source and o.get(P_TILE)]
    if tiles:
        st.update(kind="tileset", source=source, document=str(tiles[0].get(P_DOC) or ""),
                  resource=str(tiles[0].get("em_ghost_of") or ""),
                  cut=sorted({str(o[P_TILE]) for o in tiles}))
    return st


def follow_selection(context) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The scene's state, moved to the ghost that is selected (if one is)."""
    st = get_state(context)
    act = context.view_layer.objects.active
    for o in ([act] if act is not None and act.select_get() else []) + list(context.selected_objects):
        source = str(o.get(P_SOURCE) or "")
        if is_room_source(source):
            return st if source == st["source"] else state_of_source(source)
    return st


def _make_recipe(context, st: Dict[str, Any], area: Sequence[float], level: Any
                 ) -> Tuple[Dict[str, Any], str]:  # pragma: no cover — bpy
    """→ ``(recipe, folder of its files)`` for the source in ``st``."""
    D = dt()
    path = st["source"]
    if is_room_source(path):
        from .ghost import cache_root
        r = room_recipe(_graph(context), path, document=st["document"], resource=st["resource"], area=area,
                        level=level)
        return r, D.cache_folder(cache_root(context), r)
    em = em_folder_of(context)
    src = os.path.relpath(path, em).replace(os.sep, "/") if em else path
    r = D.recipe(document=st["document"], resource=st["resource"], source=src, area=area, level=level)
    return r, D.cache_folder(em, r)


def drop_tiles(context, tile_ids: Iterable[str], source: str = "") -> int:  # pragma: no cover — bpy
    """The tiles ``tile_ids`` of ``source`` leave the scene (two tilesets may
    both have a ``Data/a.glb``)."""
    bpy = _bpy()
    gone = set(tile_ids)
    n = 0
    for o in list(bpy.data.objects):
        if o.get(P_TILE) in gone and (not source or o.get(P_SOURCE) == source):
            mesh = o.data if o.type == "MESH" else None
            bpy.data.objects.remove(o, do_unlink=True)
            if mesh is not None and mesh.users == 0:
                bpy.data.meshes.remove(mesh)
            n += 1
    return n


def _keep_recipe(context, r: Dict[str, Any], document_node) -> str:  # pragma: no cover — bpy
    """The recipe into the document's data (D2), and to the room."""
    D = dt()
    if document_node is None:
        return "no document of the graph cites this source: the recipe is kept only in this scene"
    data = _node_data(document_node)
    who = ""
    try:
        from . import room as _room
        who = str((_room.room() or {}).get("author") or "")
    except Exception:  # noqa: BLE001
        pass
    if not D.add_recipe(data, r, made_by=who, at=time.strftime("%Y-%m-%dT%H:%M:%S")):
        return "the recipe was already in the graph"
    try:
        from .operators import emit_op
        emit_op({"op": "update_node", "node_id": document_node.node_id,
                 "patch": {"data": {"detail_recipes": data["detail_recipes"]}}})
    except Exception as exc:  # noqa: BLE001 — the scene keeps it anyway
        return f"recipe kept in the graph; not sent: {exc}"
    return "recipe kept in the graph (and sent to the room when joined)"


def document_for_resource(graph, res) -> Optional[Any]:
    """The document a resource stands for. s3Dgraphy's
    ``graph_compose.document_of_resource`` when there (≥ 1.6.0.dev80): it
    follows a version to its asset's document, a repackaging (the .3tz) up to
    its version, and a container's whole (a tileset registered as the level
    «Intero») to the only document of the container's meshes — on Templu
    Mare the RB tileset → D.01. Else (or when it finds none) the node joined
    to it by any edge, as before."""
    if graph is None or res is None:
        return None
    if getattr(res, "node_type", None) != "document":
        try:
            from s3dgraphy.resources.graph_compose import document_of_resource
        except ImportError:
            document_of_resource = None
        if document_of_resource is not None:
            try:
                did = document_of_resource(graph, res.node_id)
            except Exception:  # noqa: BLE001 — a graph the function does not read
                did = None
            if did:
                node = graph.find_node_by_id(did)
                if node is not None:
                    return node
    return document_of(graph, res)


def source_document(context, path: str):  # pragma: no cover — bpy
    graph = _graph(context)
    res = resource_for_path(graph, path, em_folder_of(context))
    return res, document_for_resource(graph, res)


def plan_light(context, path: str, level: Optional[int]) -> Dict[str, Any]:  # pragma: no cover — bpy
    tree, _rb = open_tileset(path)
    cut = dt().light_set(tree, level)
    return {"cut": cut, "estimate": tiles_estimate(path, cut), "levels": tree["levels"]}


def do_load_set(context, path: str, level: Optional[int]) -> Dict[str, Any]:  # pragma: no cover — bpy
    D = dt()
    st = get_state(context)
    if st["kind"] == "tileset" and st["cut"] and not is_room_source(st["source"]):
        drop_tiles(context, st["cut"], st["source"])
    tree, _rb = open_tileset(path)
    cut = D.light_set(tree, level)
    res, doc = source_document(context, path)
    root = tree["nodes"][tree["root"]]
    em = em_folder_of(context)
    src = os.path.relpath(path, em).replace(os.sep, "/") if em else path
    r = D.recipe(document=getattr(doc, "node_id", "") or "", resource=getattr(res, "node_id", "") or "",
                 source=src, area=root["aabb"] or [0, 0, 0, 0, 0, 0],
                 level=level if level is not None else 0)
    folder = D.cache_folder(em, r)
    load_tiles(context, path, cut, folder, recipe=r["key"], document=r["document"])
    st.update(kind="tileset", source=path, document=r["document"], resource=r["resource"], cut=cut,
              level=level, recipes=[r])
    put_state(context, st)
    return {"cut": cut, "recipe": r, "folder": folder}


def _right_heights(context, path: str, area: Sequence[float]) -> List[float]:  # pragma: no cover — bpy
    """EMT-K · before tiles of a room's tileset are changed: those whose height
    was uncertain are corrected if it can be done now, and the area asked over
    them goes with them. Tiles at two different heights are refused."""
    area = list(area)
    if is_room_source(path):
        from . import file_states, ghost
        for row in ghost.settle_heights(_graph(context), path):
            area[2] += row["by"]
            area[5] += row["by"]
            file_states.check_soon()         # the row in Files says it too
        ghost.same_heights(path)
    return area


def plan_more(context, area: Sequence[float], to: Any) -> Dict[str, Any]:  # pragma: no cover — bpy
    st = follow_selection(context)
    got = refine_of(st["source"], st["cut"], area, to)
    got["estimate"] = tiles_estimate(st["source"], got["load"])
    return got


def do_more(context, area: Sequence[float], to: Any) -> Dict[str, Any]:  # pragma: no cover — bpy
    st = follow_selection(context)
    path = st["source"]
    area = _right_heights(context, path, area)
    got = refine_of(path, st["cut"], area, to)
    r, folder = _make_recipe(context, st, area, to)
    load_tiles(context, path, got["load"], folder, recipe=r["key"], document=r["document"],
               resource=st["resource"])
    drop_tiles(context, got["drop"], path)
    st["cut"] = got["cut"]
    st["recipes"] = list(st.get("recipes") or []) + [r]
    put_state(context, st)
    graph = _graph(context)
    doc = graph.find_node_by_id(st["document"]) if (graph is not None and st["document"]) else None
    said = _keep_recipe(context, r, doc)
    return {"loaded": len(got["load"]), "dropped": len(got["drop"]), "recipe": r, "said": said}


def do_less(context, area: Sequence[float], to: Any) -> Dict[str, Any]:  # pragma: no cover — bpy
    st = follow_selection(context)
    path = st["source"]
    area = _right_heights(context, path, area)
    tree, _rb = open_tileset(path)
    got = dt().coarsen(tree, st["cut"], area, to=to)
    # what comes back up is what the light set's folder (or a new one) holds
    r, folder = _make_recipe(context, st, area, f"up:{to}")
    load_tiles(context, path, got["load"], folder, recipe=r["key"], document=r["document"],
               resource=st["resource"])
    drop_tiles(context, got["drop"], path)
    st["cut"] = got["cut"]
    put_state(context, st)
    return {"loaded": len(got["load"]), "dropped": len(got["drop"])}


def regenerate(context, r: Dict[str, Any], *, tileset_path: str = "") -> Dict[str, Any]:  # pragma: no cover
    """«Regenerate from the recipe»: the same cut (a tileset's), or the same
    crop, into this computer's cache."""
    D = dt()
    em = em_folder_of(context)
    path = tileset_path or (os.path.join(em, r["source"]) if not os.path.isabs(r["source"]) else r["source"])
    if r.get("kind") == "crop":
        return crop_into_cache(context, path, r["area"], r.get("resolution") or D.CROP_DEFAULT_M,
                               document=r.get("document") or "", resource=r.get("resource") or "")
    from . import ghost
    if not os.path.exists(path):
        # EMT-H · the tileset is only in the room: its tiles, read by parts
        graph = _graph(context)
        node = graph.find_node_by_id(r.get("resource") or "") if graph is not None else None
        path = (ghost.source_of(_node_data(node)) if node is not None else "") or path
    if is_room_source(path):
        _right_heights(context, path, [0.0] * 6)
        em = ghost.cache_root(context)
        tree = ghost.settle(ghost.store_for(path), lambda t: D.plan_tiles(t, r)["cut"])
    else:
        tree, _rb = open_tileset(path)
    got = D.plan_tiles(tree, r)
    st = get_state(context)
    if st["kind"] == "tileset" and st["source"] == path and st["cut"]:
        drop_tiles(context, st["cut"], path)
    load_tiles(context, path, got["cut"], D.cache_folder(em, r), recipe=r["key"], document=r.get("document") or "",
               resource=r.get("resource") or "")
    st.update(kind="tileset", source=path, document=r.get("document") or "", resource=r.get("resource") or "",
              cut=got["cut"], recipes=[r])
    put_state(context, st)
    return {"loaded": len(got["cut"])}


# ── a master that is not tiled ───────────────────────────────────────────────

def find_3dsc_headless():  # pragma: no cover — bpy
    import sys
    for name, mod in list(sys.modules.items()):
        if name.endswith(".headless") and hasattr(mod, "crop_to_area"):
            return mod
    raise RuntimeError("the crop of a master is 3D Survey Collection's (crop_to_area): "
                       "enable 3D Survey Collection ≥ 1.7.0-dev.25")


def master_ladder(context, obj) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The LODs of the active object's master (light / intermediate /
    densest) with their files, from the graph."""
    graph = _graph(context)
    if graph is None:
        raise RuntimeError("no active graph")
    from .asset_versions import master_of
    from s3dgraphy import api
    mid = master_of(graph, obj, context.scene)
    if not mid:
        raise RuntimeError(f"{obj.name}: no master in the graph")
    em = em_folder_of(context)
    entries = []
    for e in api.versions_of(graph, mid):
        node = graph.find_node_by_id(e.get("id"))
        url = _url_of(node) if node is not None else ""
        if url and "://" not in url:
            e = dict(e)
            e["path"] = url if os.path.isabs(url) else os.path.normpath(os.path.join(em, url))
            entries.append(e)
    got = dt().master_levels(entries)
    got["master_id"] = mid
    got["document"] = getattr(document_for_resource(graph, graph.find_node_by_id(mid)), "node_id", "") or ""
    return got


def load_master_level(context, path: str, *, document: str, resource: str) -> List[str]:  # pragma: no cover
    """A LOD of a master is a stamped file: imported from where it is (no
    copy), tagged as detail so it is never stamped again from here."""
    objs = _import_any(path)
    _adopt(context, objs, recipe="", document=document, source=path)
    st = get_state(context)
    st.update(kind="master", source=path, document=document, resource=resource, cut=[], recipes=[])
    put_state(context, st)
    return [o.name for o in objs]


def crop_into_cache(context, source: str, area: Sequence[float], resolution: float, *,
                    document: str = "", resource: str = "") -> Dict[str, Any]:  # pragma: no cover — bpy
    """The crop of a master (D3) through 3DSC, into the cache, imported."""
    D = dt()
    em = em_folder_of(context)
    src = os.path.relpath(source, em).replace(os.sep, "/") if em else source
    r = D.recipe(kind="crop", document=document, resource=resource, source=src, area=area,
                 resolution=resolution)
    folder = D.cache_folder(em, r)
    H = find_3dsc_headless()
    out = H.crop_to_area(source, list(area), resolution, folder, name="crop", emit=False)
    if not out.get("ok"):
        raise RuntimeError(out.get("error") or "the crop failed")
    objs = _import_gltf(out["path"])
    _adopt(context, objs, recipe=r["key"], document=document, source=source)
    graph = _graph(context)
    doc = graph.find_node_by_id(document) if (graph is not None and document) else None
    said = _keep_recipe(context, r, doc)
    st = get_state(context)
    st["recipes"] = list(st.get("recipes") or []) + [r]
    put_state(context, st)
    return {"recipe": r, "result": out, "objects": [o.name for o in objs], "said": said}


def selection_area(context, pad: float = 0.0) -> Optional[List[float]]:  # pragma: no cover — bpy
    from mathutils import Vector
    boxes = []
    for o in context.selected_objects:
        if o.type not in ("MESH", "EMPTY", "CURVE"):
            continue
        boxes.append([tuple(o.matrix_world @ Vector(c)) for c in o.bound_box])
    return area_from_boxes(boxes, pad)


def _rows(m) -> List[List[float]]:  # pragma: no cover — bpy
    return [[m[r][c] for c in range(4)] for r in range(4)]


def area_of_box(obj) -> List[float]:  # pragma: no cover — bpy
    return box_area(_rows(obj.matrix_world), float(getattr(obj, "empty_display_size", 1.0) or 1.0))


def is_box(obj) -> bool:
    try:
        return bool(obj is not None and obj.get(BOX_PROP))
    except Exception:  # noqa: BLE001
        return False


def last_box(context):  # pragma: no cover — bpy
    bpy = _bpy()
    obj = bpy.data.objects.get(str(context.scene.get(LAST_BOX) or ""))
    if is_box(obj):
        return obj
    boxes = [o for o in context.scene.objects if is_box(o)]
    return boxes[-1] if boxes else None


def detail_area(context, pad: float = 0.0) -> Tuple[Optional[List[float]], str]:  # pragma: no cover — bpy
    """MICRO-BLEND-OFFICINA-3 · the area asked: the detail box (selected, else
    the last), else the box of the selection (:func:`pick_area`)."""
    sel = next((o for o in context.selected_objects if is_box(o)), None)
    last = last_box(context) if sel is None else None

    def grown(a):
        return [a[0] - pad, a[1] - pad, a[2] - pad, a[3] + pad, a[4] + pad, a[5] + pad] if a else None
    others = [o for o in context.selected_objects if not is_box(o)]
    selection = None
    if others:
        from mathutils import Vector
        boxes = [[tuple(o.matrix_world @ Vector(c)) for c in o.bound_box] for o in others
                 if o.type in ("MESH", "EMPTY", "CURVE")]
        selection = area_from_boxes(boxes, pad)
    return pick_area(grown(area_of_box(sel)) if sel is not None else None,
                     grown(area_of_box(last)) if last is not None else None, selection)


def loaded_z_span(context) -> Optional[Tuple[float, float]]:  # pragma: no cover — bpy
    from mathutils import Vector
    areas = []
    for o in context.scene.objects:
        if o.type == "MESH" and is_detail(o):
            areas.append(area_from_boxes([[tuple(o.matrix_world @ Vector(c)) for c in o.bound_box]]))
    return z_span(areas)


def make_box(context, center: Sequence[float], half: Sequence[float], name: str = "Detail box"):  # pragma: no cover
    """An Empty «cube» marked as a detail box, selected and active."""
    bpy = _bpy()
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "CUBE"
    obj.empty_display_size = 1.0
    obj.location = tuple(center)
    obj.scale = tuple(half)
    obj[BOX_PROP] = True
    col = bpy.data.collections.get(BOX_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(BOX_COLLECTION)
    if col.name not in context.scene.collection.children:
        context.scene.collection.children.link(col)
    col.objects.link(obj)
    for o in context.view_layer.objects:
        o.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    context.scene[LAST_BOX] = obj.name
    return obj


def view_box(context) -> Dict[str, List[float]]:  # pragma: no cover — bpy
    """A box at the centre of the view (or at the 3D cursor), about a sixth
    of what is seen, as high as the loaded detail when there is one."""
    rv3d = getattr(getattr(context, "space_data", None), "region_3d", None)
    if rv3d is not None:
        c = list(rv3d.view_location)
        h = max(0.5, min(50.0, float(rv3d.view_distance) / 6.0))
    else:
        c = list(context.scene.cursor.location)
        h = 2.0
    zs = loaded_z_span(context)
    if zs:
        return {"center": [c[0], c[1], (zs[0] + zs[1]) / 2], "half": [h, h, max(0.05, (zs[1] - zs[0]) / 2)]}
    return {"center": c, "half": [h, h, h]}


def is_detail(obj) -> bool:
    try:
        return bool(obj.get(P_RECIPE) or obj.get(P_TILE) or obj.get(P_SOURCE))
    except Exception:  # noqa: BLE001
        return False


# ── operators, panel ─────────────────────────────────────────────────────────

def _operator_classes():  # pragma: no cover — bpy
    bpy = _bpy()
    from bpy.props import EnumProperty, FloatProperty, IntProperty, StringProperty

    START = [("lightest", "Lightest", "the coarsest level of the tileset, or the lightest LOD"),
             ("intermediate", "Intermediate", "a level in the middle"),
             ("level", "A level", "the level given below")]

    class EM_OT_detail_load_set(bpy.types.Operator):
        """Load the light set of a tileset (folder, tileset.json, .3tz) or of the active
        object's master: the estimate is shown before anything is loaded"""
        bl_idname = "em.detail_load_set"
        bl_label = "Load the light set"
        bl_options = {"REGISTER", "UNDO"}
        filepath: StringProperty(name="Tileset", subtype="FILE_PATH", default="")  # type: ignore
        start: EnumProperty(name="Start from", items=START, default="lightest")  # type: ignore
        level: IntProperty(name="Level", default=2, min=0)  # type: ignore

        def _level(self, path: str):
            if self.start == "lightest":
                return None
            if self.start == "level":
                return self.level
            tree, _rb = open_tileset(path)
            return max(0, int(tree["depth"]) // 2)

        def invoke(self, context, event):
            try:
                dt()
            except RuntimeError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            if not self.filepath:
                self.filepath = context.scene.get("em_detail_last_source", "") or ""
            return context.window_manager.invoke_props_dialog(self, width=520)

        def draw(self, context):
            col = self.layout.column()
            col.prop(self, "filepath")
            col.prop(self, "start")
            if self.start == "level":
                col.prop(self, "level")
            path = bpy.path.abspath(self.filepath)
            if path and is_tileset_path(path):
                try:
                    p = plan_light(context, path, self._level(path))
                    col.label(text="Levels: " + ", ".join(f"{k}:{v}" for k, v in p["levels"].items()))
                    for line in estimate_lines(p["estimate"]):
                        col.label(text=line, icon="MEMORY")
                except Exception as exc:  # noqa: BLE001
                    col.label(text=str(exc), icon="ERROR")
            elif not path and context.active_object is not None:
                col.label(text=f"No tileset: the lightest LOD of {context.active_object.name}'s master",
                          icon="INFO")

        def execute(self, context):
            path = bpy.path.abspath(self.filepath)
            try:
                if path and is_tileset_path(path):
                    context.scene["em_detail_last_source"] = self.filepath
                    got = do_load_set(context, path, self._level(path))
                    self.report({"INFO"}, f"Light set: {len(got['cut'])} tile(s) in the cache")
                    return {"FINISHED"}
                obj = context.active_object
                if obj is None:
                    self.report({"WARNING"}, "Give a tileset, or select an object with a master")
                    return {"CANCELLED"}
                lad = master_ladder(context, obj)
                pick = lad["light"] if self.start == "lightest" else lad["intermediate"]
                if not pick:
                    self.report({"WARNING"}, "The master has no file to load")
                    return {"CANCELLED"}
                names = load_master_level(context, pick["path"], document=lad["document"],
                                          resource=lad["master_id"])
                self.report({"INFO"}, f"Loaded {pick.get('level') or 'master'}: {len(names)} object(s)")
                return {"FINISHED"}
            except Exception as exc:  # noqa: BLE001
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}

    TO = [("next", "One level more", "the next level of the tileset"),
          ("densest", "Densest", "down to the densest level where asked")]
    RES = [("0.05", "5 cm", "the default for a master that is not tiled"),
           ("0.01", "1 cm", "only on a small area (a few metres a side)")]

    class EM_OT_detail_more_here(bpy.types.Operator):
        """More detail on the detail box (the selected one, else the last), else on the box of the
        selected objects: the estimate before confirming"""
        bl_idname = "em.detail_more_here"
        bl_label = "More detail here"
        bl_options = {"REGISTER", "UNDO"}
        to: EnumProperty(name="Down to", items=TO, default="next")  # type: ignore
        resolution: EnumProperty(name="Resolution", items=RES, default="0.05")  # type: ignore
        pad: FloatProperty(name="Margin (m)", default=0.0, min=0.0)  # type: ignore

        def invoke(self, context, event):
            try:
                dt()
            except RuntimeError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            if detail_area(context)[0] is None:
                self.report({"WARNING"}, "Add or draw a detail box, or select the objects whose box "
                                         "asks for more detail")
                return {"CANCELLED"}
            return context.window_manager.invoke_props_dialog(self, width=520)

        def draw(self, context):
            col = self.layout.column()
            st = follow_selection(context)
            area, frm = detail_area(context, self.pad)
            a = area or [0] * 6
            said = {"box": "the detail box selected", "last_box": "the last detail box",
                    "selection": "the box of the selection"}.get(frm, "")
            col.label(text=f"Area {a[3] - a[0]:.1f} × {a[4] - a[1]:.1f} × {a[5] - a[2]:.1f} m — {said}")
            col.prop(self, "pad")
            if st["kind"] == "tileset":
                col.prop(self, "to")
                try:
                    p = plan_more(context, area, self.to)
                    col.label(text=f"{len(p['load'])} tiles to load, {len(p['drop'])} to drop")
                    for line in estimate_lines(p["estimate"]):
                        col.label(text=line, icon="MEMORY")
                except Exception as exc:  # noqa: BLE001
                    col.label(text=str(exc), icon="ERROR")
            else:
                col.prop(self, "resolution")
                src = st["source"] if st["kind"] == "master" else ""
                p = dt().crop_plan(area, float(self.resolution),
                                   texture_px=source_texture_px(src) if src else 0)
                col.label(text=p["say"], icon="MEMORY" if p["ok"] else "ERROR")

        def execute(self, context):
            st = follow_selection(context)
            area = detail_area(context, self.pad)[0]
            try:
                if st["kind"] == "tileset":
                    got = do_more(context, area, self.to)
                    self.report({"INFO"}, f"Loaded {got['loaded']}, dropped {got['dropped']} — {got['said']}")
                    return {"FINISHED"}
                plan = dt().crop_plan(area, float(self.resolution))
                if not plan["ok"]:
                    self.report({"WARNING"}, plan["say"])
                    return {"CANCELLED"}
                obj = context.active_object
                lad = master_ladder(context, obj) if obj is not None and not st["source"] else None
                source = (lad["densest"]["path"] if lad else "") or ""
                if lad is None and st["kind"] == "master":
                    graph = _graph(context)
                    from s3dgraphy import api
                    master = graph.find_node_by_id(st["resource"]) if graph is not None else None
                    url = _url_of(master) if master is not None else ""
                    source = (url if os.path.isabs(url) else os.path.join(em_folder_of(context), url)) \
                        if url else st["source"]
                if not source:
                    self.report({"WARNING"}, "No master to crop: load the light set first")
                    return {"CANCELLED"}
                got = crop_into_cache(context, source, area, float(self.resolution),
                                      document=st["document"] or (lad or {}).get("document", ""),
                                      resource=st["resource"] or (lad or {}).get("master_id", ""))
                self.report({"INFO"}, f"Crop: {got['result'].get('triangles')} triangles — {got['said']}")
                return {"FINISHED"}
            except Exception as exc:  # noqa: BLE001
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}

    UP = [("previous", "One level less", "back one level"),
          ("light", "Back to the light set", "the light set's level")]

    class EM_OT_detail_less(bpy.types.Operator):
        """Less detail on the box of the selected objects (frees memory)"""
        bl_idname = "em.detail_less"
        bl_label = "Less detail"
        bl_options = {"REGISTER", "UNDO"}
        to: EnumProperty(name="Up to", items=UP, default="previous")  # type: ignore

        def invoke(self, context, event):
            if follow_selection(context)["kind"] != "tileset":
                self.report({"WARNING"}, "Less detail works on a tileset's light set; delete a crop by hand")
                return {"CANCELLED"}
            return context.window_manager.invoke_props_dialog(self)

        def execute(self, context):
            area = detail_area(context)[0]
            if area is None:
                self.report({"WARNING"}, "Select the tiles (or objects, or a detail box) where to free detail")
                return {"CANCELLED"}
            try:
                got = do_less(context, area, self.to)
            except Exception as exc:  # noqa: BLE001
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            self.report({"INFO"}, f"Dropped {got['dropped']}, loaded {got['loaded']}")
            return {"FINISHED"}

    class EM_OT_detail_regenerate(bpy.types.Operator):
        """Regenerate the recipes of the room (the active document's) into this computer's cache"""
        bl_idname = "em.detail_regenerate"
        bl_label = "Regenerate from the recipes"
        bl_options = {"REGISTER", "UNDO"}
        document: StringProperty(default="")  # type: ignore

        def execute(self, context):
            graph = _graph(context)
            D = dt()
            recs = []
            for n in getattr(graph, "nodes", []) or []:
                if getattr(n, "node_type", None) == "document" and (not self.document or n.node_id == self.document):
                    recs += D.recipes_of(_node_data(n))
            if not recs:
                self.report({"INFO"}, "No recipe of detail in the graph")
                return {"CANCELLED"}
            n = 0
            for r in recs:
                try:
                    regenerate(context, r)
                    n += 1
                except Exception as exc:  # noqa: BLE001
                    self.report({"WARNING"}, f"{r.get('key')}: {exc}")
            self.report({"INFO"}, f"Regenerated {n} of {len(recs)}")
            return {"FINISHED"}

    class EM_OT_detail_add_box(bpy.types.Operator):
        """Add a detail box: an Empty cube at the centre of the view, to move and scale over
        where you want more detail («More detail here» uses it)"""
        bl_idname = "em.detail_add_box"
        bl_label = "Add a detail box"
        bl_options = {"REGISTER", "UNDO"}

        def execute(self, context):
            b = view_box(context)
            obj = make_box(context, b["center"], b["half"])
            self.report({"INFO"}, f"{obj.name}: move and scale it, then «More detail here»")
            return {"FINISHED"}

    class EM_OT_detail_draw_box(bpy.types.Operator):
        """Draw a detail box: drag a rectangle in the 3D view over the ground (the plane of the
        loaded detail, else of the 3D cursor); it becomes the area of «More detail here».
        Esc or right click: cancel"""
        bl_idname = "em.detail_draw_box"
        bl_label = "Draw a detail box"
        bl_options = {"REGISTER", "UNDO"}

        _start = None
        _now = None
        _handle = None

        @classmethod
        def poll(cls, context):
            return context.area is not None and context.area.type == "VIEW_3D"

        def _draw(self, context):
            if self._start is None or self._now is None:
                return
            import gpu
            from gpu_extras.batch import batch_for_shader
            (x0, y0), (x1, y1) = self._start, self._now
            sh = gpu.shader.from_builtin("UNIFORM_COLOR")
            batch = batch_for_shader(sh, "LINE_LOOP", {"pos": [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]})
            sh.uniform_float("color", (1.0, 0.6, 0.1, 1.0))
            batch.draw(sh)

        def _stop(self, context):
            if self._handle is not None:
                bpy.types.SpaceView3D.draw_handler_remove(self._handle, "WINDOW")
                self._handle = None
            context.area.header_text_set(None)
            context.area.tag_redraw()

        def invoke(self, context, event):
            self._start = self._now = None
            self._handle = bpy.types.SpaceView3D.draw_handler_add(self._draw, (context,), "WINDOW", "POST_PIXEL")
            context.area.header_text_set("Drag a rectangle over the ground · Esc / right click: cancel")
            context.window_manager.modal_handler_add(self)
            return {"RUNNING_MODAL"}

        def modal(self, context, event):
            context.area.tag_redraw()
            if event.type in ("ESC", "RIGHTMOUSE"):
                self._stop(context)
                return {"CANCELLED"}
            if event.type == "LEFTMOUSE" and event.value == "PRESS":
                self._start = self._now = (event.mouse_region_x, event.mouse_region_y)
            elif event.type == "MOUSEMOVE" and self._start is not None:
                self._now = (event.mouse_region_x, event.mouse_region_y)
            elif event.type == "LEFTMOUSE" and event.value == "RELEASE" and self._start is not None:
                self._now = (event.mouse_region_x, event.mouse_region_y)
                self._stop(context)
                return self._make(context)
            return {"RUNNING_MODAL"}

        def _make(self, context):
            from bpy_extras import view3d_utils
            region, rv3d = context.region, context.space_data.region_3d
            zs = loaded_z_span(context)
            plane_z = (zs[0] + zs[1]) / 2 if zs else float(context.scene.cursor.location.z)
            (x0, y0), (x1, y1) = self._start, self._now
            pts = []
            for xy in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
                o = view3d_utils.region_2d_to_origin_3d(region, rv3d, xy)
                d = view3d_utils.region_2d_to_vector_3d(region, rv3d, xy)
                pts.append(ray_plane(tuple(o), tuple(d), (0.0, 0.0, plane_z)))
            if any(p is None for p in pts):
                self.report({"WARNING"}, "The rectangle does not meet the ground: look from above")
                return {"CANCELLED"}
            lo, hi = (zs if zs else (plane_z - 2.0, plane_z + 2.0))
            b = rect_box(pts, lo, hi)
            obj = make_box(context, b["center"], b["half"])
            self.report({"INFO"}, f"{obj.name}: {2 * b['half'][0]:.1f} × {2 * b['half'][1]:.1f} × "
                                  f"{2 * b['half'][2]:.1f} m — «More detail here» uses it")
            return {"FINISHED"}

    return (EM_OT_detail_load_set, EM_OT_detail_more_here, EM_OT_detail_less, EM_OT_detail_regenerate,
            EM_OT_detail_add_box, EM_OT_detail_draw_box)


def draw(layout, context) -> None:  # pragma: no cover — bpy
    """«Detail on request» in «Asset versions»."""
    box = layout.box()
    box.label(text="Detail on request (cache, never stamped)", icon="MOD_MULTIRES")
    st = read_state(context.scene.get(STATE_PROP))
    col = box.column(align=True)
    col.operator("em.detail_load_set", icon="IMPORT", text="Load the light set…")
    row = col.row(align=True)
    row.operator("em.detail_add_box", icon="CUBE", text="Add a detail box")
    row.operator("em.detail_draw_box", icon="SELECT_SET", text="Draw a detail box")
    row = col.row(align=True)
    has_box = any(is_box(o) for o in context.scene.objects)
    row.enabled = bool(st["kind"]) and (bool(context.selected_objects) or has_box)
    row.operator("em.detail_more_here", icon="ZOOM_IN", text="More detail here")
    row.operator("em.detail_less", icon="ZOOM_OUT", text="Less detail")
    col.operator("em.detail_regenerate", icon="FILE_REFRESH", text="Regenerate from the recipes")
    if st["kind"]:
        box.label(text=f"{st['kind']}: {os.path.basename(st['source'])} · {len(st['cut'])} tiles · "
                       f"{len(st['recipes'])} recipe(s)", icon="INFO")


_CLASSES: tuple = ()


def register():  # pragma: no cover — bpy
    bpy = _bpy()
    global _CLASSES
    _CLASSES = _operator_classes()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():  # pragma: no cover — bpy
    bpy = _bpy()
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass
