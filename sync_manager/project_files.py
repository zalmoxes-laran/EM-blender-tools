"""The proxies and the representation models as FILES of the EM project
(E.D., 23 Oct 2026: «li voglio poter referenziare anche all'esterno di
Blender»; his answer: the EM standard tree).

Until today a proxy existed in the graph as ``proxies/<US>.glb`` and on disk
only if the old Heriverse exporter (now dead code) had written it; a model
existed as a datablock of the .blend, or as a version in ``em_cache`` beside
it. Nothing put them where a reader outside Blender looks: the project tree
of :mod:`s3dgraphy.project_tree`.

* a proxy → ``<project>/EM/proxies/<unit>.glb`` — the url the graph already
  writes (``proxy_chain.proxy_url``) lands there when the em.json sits in
  ``EM/``, and the resolver looks in ``EM/proxies`` first anyway;
* a model → ``<project>/RM/<container>/<object>…glb``, written by «Export a
  version for a use…» with its destination set to the project (its recipe,
  its stamp, its version in the graph — the same gesture, another folder).

With no standard tree the same folders sit beside the active em.json
(``proxies/``, ``RM/<container>/``); a graph never saved as em.json has no
place to write to, and that is said.

The decisions are pure (:func:`project_folders`, :func:`model_folder`,
:func:`proxy_file`, :func:`unit_for_object`), measured by
``tests/test_project_files.py``; the Blender side sits below them.
"""

# NOT `from __future__ import annotations`: the operators are built inside a
# function with `bpy` imported lazily, and Blender evaluates their property
# annotations (the same note as asset_versions).
import os
import re
from typing import Any, Dict, Iterable, List, Optional

#: the folders of the standard tree this module writes into
PROXIES_IN_TREE = ("EM", "proxies")
MODELS_IN_TREE = ("RM",)
#: beside the em.json, when there is no standard tree
PROXIES_BESIDE = "proxies"
MODELS_BESIDE = "RM"
#: the folder of a model that sits in no container
NO_CONTAINER = "models"

NEED_A_PLACE = ("save the graph as em.json first (EM ▸ Save As…): proxies "
                "and models are written in its project, beside it")
#: MICRO-PX8 · the row names an em.json that is not on this computer
NOT_HERE = ("the graph's em.json is not on this computer ({path}): set its "
            "Path to the em.json here and Load it, then write the proxies")


def project_folders(project_root: Optional[str], emjson_path: Optional[str]
                    ) -> Optional[Dict[str, str]]:
    """``{proxies, models, base, standard}``: where proxies and models go.

    ``project_root`` (the folder with ``EM/``) wins; else the folder of the
    em.json; None when there is neither.

    MICRO-PX8 · an em.json path that is not absolute HERE is no place: the
    Basilica's .blend, saved on Windows, names
    ``C:\\Users\\Utente\\OneDrive - CNR\\…\\Basilica.em.json``, which on a Mac
    is a relative name — its «folder» was Blender's working directory (``/``
    for an app opened from the Finder) and every proxy failed or landed there."""
    if project_root:
        root = os.path.abspath(project_root)
        return {"proxies": os.path.join(root, *PROXIES_IN_TREE),
                "models": os.path.join(root, *MODELS_IN_TREE),
                "base": root, "standard": True}
    if emjson_path and os.path.isabs(emjson_path):
        here = os.path.dirname(os.path.abspath(emjson_path))
        return {"proxies": os.path.join(here, PROXIES_BESIDE),
                "models": os.path.join(here, MODELS_BESIDE),
                "base": here, "standard": False}
    return None


def safe_folder(label: str) -> str:
    """A container's label as a folder name: what a file system refuses
    becomes ``_``, the spaces and the accents stay (it is read by people)."""
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", str(label or "")).strip(" ._")
    return text or NO_CONTAINER


def model_folder(models_root: str, container_label: Optional[str]) -> str:
    """``RM/<container>`` (``RM/models`` for a model in no container)."""
    return os.path.join(models_root, safe_folder(container_label or ""))


def proxy_file(proxies_root: str, unit_name: str) -> Optional[str]:
    """``<proxies>/<unit>.glb``, the file the graph's ``proxies/<unit>.glb``
    names. None for a unit name that cannot be a file name (a separator in
    it): the url and the file would not meet."""
    name = str(unit_name or "")
    if not name or "/" in name or "\\" in name or name in (".", ".."):
        return None
    return os.path.join(proxies_root, f"{name}.glb")


def unit_for_object(object_name: str, unit_names: Iterable[str],
                    code: Optional[str] = None) -> Optional[str]:
    """The unit an object is the proxy of, matched as the old exporter did:
    the exact name, else ``<prefix>.<unit>`` (a graph's prefix). The longest
    unit wins a tie (``A.US1`` against ``US1`` and ``1``).

    MICRO-PX8 · with the graph's ``code`` a name ``<code>.<unit>`` is that
    unit's proxy before anything else; a name with spaces at its ends is read
    without them (``BSL.408994 `` — 43 proxies of the Basilica)."""
    names = [n for n in unit_names if n]
    name = str(object_name or "")
    for candidate in ((name, name.strip()) if name != name.strip() else (name,)):
        if code and candidate.startswith(code + "."):
            rest = candidate[len(code) + 1:]
            if rest in names:
                return rest
        if candidate in names:
            return candidate
        hits = [n for n in names if candidate.endswith("." + n)]
        if hits:
            return max(hits, key=len)
    return None


def object_for_unit(unit: str, by_name: Dict[str, Any],
                    code: Optional[str] = None) -> Optional[Any]:
    """MICRO-PX8 · the object that is ``unit``'s proxy among ``by_name``
    (``{object name: object}``), the other way round from
    :func:`unit_for_object`: ``<code>.<unit>`` first — in the Basilica ``A4``
    and ``Cn3`` are also the names of two models of 3.7 and 1.9 million
    vertices, ``BSL.A4`` and ``BSL.Cn3`` their proxies of 8 and 28 —, then the
    exact name, then any ``<prefix>.<unit>``, then the same with spaces at the
    ends of the object's name. None when nothing is."""
    if code and f"{code}.{unit}" in by_name:
        return by_name[f"{code}.{unit}"]
    if unit in by_name:
        return by_name[unit]
    suffix = "." + unit
    hit = next((by_name[n] for n in sorted(by_name) if n.endswith(suffix)), None)
    if hit is not None:
        return hit
    trimmed = {n.strip(): n for n in by_name if n != n.strip()}
    if code and f"{code}.{unit}" in trimmed:
        return by_name[trimmed[f"{code}.{unit}"]]
    if unit in trimmed:
        return by_name[trimmed[unit]]
    return next((by_name[trimmed[n]] for n in sorted(trimmed) if n.endswith(suffix)), None)


def relative_url(base: str, path: str) -> str:
    """``path`` relative to ``base`` with ``/`` (what a graph writes)."""
    return os.path.relpath(path, base).replace(os.sep, "/")


#: MICRO-PX8 · the wire frame of «Send to EMStudio» (EMStudio `sync.ts`)
SENT_FRAME = "proxies_sent"


def sent_payload(graph_id: str, emjson: str, folder: str,
                 written: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """MICRO-PX8 · what Blender tells EMStudio after writing proxy files: the
    graph, the em.json they sit beside (EMStudio applies them only to the same
    file), and per unit its id, name, url, the digest and size of the bytes.
    EMStudio, master of the graph, writes the chain or the new digest itself
    and draws those units again — Blender's own graph is not sent."""
    items = []
    for w in written:
        items.append({"unit_id": str(w.get("unit_id") or ""),
                      "unit_name": str(w.get("unit_name") or ""),
                      "url": str(w.get("url") or ""),
                      "checksum": str(w.get("checksum") or ""),
                      "size_bytes": int(w.get("size_bytes") or 0)})
    return {"graph_id": str(graph_id or ""), "emjson": str(emjson or ""),
            "folder": str(folder or ""), "items": [i for i in items if i["unit_id"] and i["url"]]}


# ── MICRO-PX9 · a batch of proxies written in a hurry (pure parts) ───────────

def glb_scene_named(data: bytes, name: str) -> bytes:
    """The glb ``data`` with its scenes named ``name``, the rest byte for byte.

    MICRO-PX9 · the proxies are exported from a scene of their own (one object
    at a time, nothing else to walk), and the Khronos exporter writes the
    scene's name in the file: put back, the glb is the one an export from the
    user's scene writes. The JSON chunk is written again as the exporter
    writes it (``separators=(',', ':')``, padded with spaces): read and
    written again, the 1911 glb of the Basilica come back identical."""
    import json
    import struct
    if len(data) < 20 or data[:4] != b"glTF":
        return data
    json_len = struct.unpack_from("<I", data, 12)[0]
    if data[16:20] != b"JSON":
        return data
    doc = json.loads(data[20:20 + json_len].decode("utf-8"))
    scenes = doc.get("scenes") or []
    if all(s.get("name") == name for s in scenes):
        return data
    for s in scenes:
        s["name"] = name
    text = json.dumps(doc, separators=(",", ":"), allow_nan=False).encode("utf-8")
    text += b" " * ((4 - (len(text) & 3)) & 3)
    rest = data[20 + json_len:]
    head = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + len(rest))
    return head + struct.pack("<I", len(text)) + b"JSON" + text + rest


def sha256_of_bytes(data: bytes) -> str:
    """``sha256:<hex>`` — the spelling of the graph's checksums."""
    import hashlib
    return "sha256:" + hashlib.sha256(data).hexdigest()


def same_bytes_on_disk(path: str, data: bytes) -> bool:
    """The file at ``path`` holds exactly ``data`` (the size first, then the
    bytes): a proxy whose glb has not changed is not written again — nor its
    stamp — and a folder that a cloud client syncs is not touched."""
    try:
        if os.path.getsize(path) != len(data):
            return False
        with open(path, "rb") as fh:
            return fh.read() == data
    except OSError:
        return False


def duration_words(seconds: float) -> str:
    """``45 s``, ``2 min 05 s``, ``1 h 03 min``."""
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


def progress_line(done: int, total: int, elapsed: float) -> str:
    """The status bar while the proxies are written: how many, how long is
    left at the pace so far, and how to stop."""
    pct = int(100 * done / total) if total else 100
    if done and total > done:
        left = f" · about {duration_words(elapsed / done * (total - done))} left"
    else:
        left = ""
    return (f"Writing proxy files {done}/{total} ({pct} %){left} · "
            f"Esc stops: the next Write resumes, unchanged proxies are skipped")


# ── Blender ───────────────────────────────────────────────────────────────────

def _bpy():  # pragma: no cover — bpy
    import bpy  # type: ignore
    return bpy


def active_emjson(context) -> str:  # pragma: no cover — bpy
    """The em.json the active graph is saved in, or ""."""
    bpy = _bpy()
    try:
        from .. import graph_origins
        em = context.scene.em_tools
        rows = list(em.graphml_files)
        if not (0 <= em.active_file_index < len(rows)):
            return ""
        row = rows[em.active_file_index]
        origin = graph_origins.origin_of(row, abspath=bpy.path.abspath)
        if not origin.is_emjson:
            return ""
        #: MICRO-PX8 · a path written on another computer (the Basilica's
        #: ``C:\\Users\\Utente\\…``) is relative here, and the origin made it
        #: absolute by joining it to Blender's working directory
        #: (``/private/tmp/…/C:\\Users\\…``): the raw one is returned, so it is
        #: seen for what it is (no place, :func:`no_place_line`)
        raw = graph_origins.file_path_of(row)
        if raw and not raw.startswith("//") and not os.path.isabs(raw):
            return raw
        return origin.path
    except Exception:  # noqa: BLE001
        return ""


def folders_here(context) -> Optional[Dict[str, str]]:  # pragma: no cover — bpy
    """:func:`project_folders` for this scene: the project of the active
    graph (``file_states.project_root``), else its em.json."""
    emjson = active_emjson(context)
    if emjson and not os.path.isabs(emjson):
        return None             # MICRO-PX8 · an em.json of another computer
    root = None
    try:
        from s3dgraphy.project_tree import find_project_root
        if emjson:
            root = find_project_root(emjson)
        if not root:
            from .file_states import project_root
            root = project_root(context)
    except Exception:  # noqa: BLE001
        root = None
    return project_folders(root, emjson)


def no_place_line(context) -> str:  # pragma: no cover — bpy
    """Why :func:`folders_here` is None, in the words the dialogs show."""
    emjson = active_emjson(context)
    if emjson and not os.path.isabs(emjson):
        return NOT_HERE.format(path=emjson)
    return NEED_A_PLACE


def container_label_of(scene, obj_name: str) -> str:  # pragma: no cover — bpy
    """The label of the first container that holds the object, or ""."""
    for c in getattr(scene, "rm_containers", ()):
        if any(e.name == obj_name for e in c.mesh_names):
            return c.label or c.doc_name or ""
    return ""


def models_folder_for(context, obj) -> Optional[str]:  # pragma: no cover — bpy
    """``RM/<container>`` for ``obj``, or None (no place to write)."""
    where = folders_here(context)
    if where is None:
        return None
    return model_folder(where["models"], container_label_of(context.scene, obj.name))


def _units(context, graph) -> Dict[str, str]:  # pragma: no cover — bpy
    """``{unit name: node id}`` of the active graph's stratigraphic list."""
    out = {}
    try:
        for item in context.scene.em_tools.stratigraphy.units:
            if item.name and item.id_node:
                out[item.name] = item.id_node
    except AttributeError:
        pass
    if not out and graph is not None:
        #: the list not filled yet: the graph's stratigraphic nodes
        try:
            from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
        except ImportError:
            return out
        for n in graph.nodes:
            if isinstance(n, StratigraphicNode) and getattr(n, "name", ""):
                out[n.name] = n.node_id
    return out


def _code(graph) -> Optional[str]:  # pragma: no cover — bpy
    try:
        from ..graph_code import graph_code_of
        return graph_code_of(graph)
    except Exception:  # noqa: BLE001
        return None


def proxy_targets(context, graph, *, selected_only: bool):  # pragma: no cover — bpy
    """``[(object, unit name, unit id)]``: the selected proxies, or every
    proxy of the active graph present in the scene."""
    bpy = _bpy()
    units = _units(context, graph)
    names = list(units)
    code = _code(graph)
    out, seen = [], set()
    pool = (list(context.selected_objects) if selected_only
            else [o for o in bpy.data.objects if o.type == "MESH"])
    if selected_only:
        for obj in pool:
            if obj.type != "MESH":
                continue
            unit = unit_for_object(obj.name, names, code)
            if unit and code and obj.name.strip() == unit \
                    and bpy.data.objects.get(f"{code}.{unit}") is not None:
                continue        # a model named as the unit: its proxy is <code>.<unit>
            if unit and unit not in seen:
                seen.add(unit)
                out.append((obj, unit, units[unit]))
        return out
    by_name = {o.name: o for o in pool}
    for unit in names:
        obj = object_for_unit(unit, by_name, code)
        if obj is not None and unit not in seen:
            seen.add(unit)
            out.append((obj, unit, units[unit]))
    return out


def export_proxy_glb(context, obj, path: str) -> None:  # pragma: no cover — bpy
    """The proxy as the old exporter wrote it: this object alone, in world
    coordinates, its modifiers applied, no materials' images, a glb. The
    object is made visible and selectable for the export and put back."""
    bpy = _bpy()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    selected = list(context.selected_objects)
    active = context.view_layer.objects.active
    #: MICRO-PX8 · a proxy in a collection excluded from the view layer cannot
    #: be selected («not in View Layer»): 46 of the Basilica's 1911 (USM2…)
    #: were not written. It is linked to the scene's collection for the export
    #: and unlinked after — the .blend keeps its collections as they were.
    lent = obj.name not in context.view_layer.objects
    if lent:
        context.scene.collection.objects.link(obj)
    was = {"hide_viewport": obj.hide_viewport, "hide_select": obj.hide_select,
           "hidden": obj.hide_get()}
    try:
        obj.hide_viewport = False
        obj.hide_select = False
        obj.hide_set(False)
        for o in selected:
            o.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(
            filepath=path, export_format="GLB", use_selection=True,
            export_apply=True, export_texcoords=True, export_normals=True,
            export_materials="NONE", export_yup=True, export_extras=False,
            export_animations=False)
    finally:
        try:
            obj.select_set(False)
        except RuntimeError:
            pass
        if lent:
            try:
                context.scene.collection.objects.unlink(obj)
            except RuntimeError:
                pass
        obj.hide_viewport = was["hide_viewport"]
        obj.hide_select = was["hide_select"]
        try:
            obj.hide_set(was["hidden"])
        except RuntimeError:     # not in the view layer again
            pass
        for o in selected:
            try:
                o.select_set(True)
            except Exception:  # noqa: BLE001
                pass
        try:
            context.view_layer.objects.active = active
        except Exception:  # noqa: BLE001
            pass


def register_proxy_file(graph, unit_id: str, unit_name: str, path: str,
                        *, migrate: bool = True, digest: Optional[str] = None,
                        size: Optional[int] = None) -> Dict[str, Any]:  # pragma: no cover — s3dgraphy
    """The unit's proxy resource names these bytes: url ``proxies/<unit>.glb``
    and their checksum. A resource with no bytes yet takes them; the same
    bytes change nothing; other bytes make a REVISION (``replace_file``), the
    way a resource changes in this ecosystem. → ``{resource_id, state}``."""
    from s3dgraphy import api
    from s3dgraphy.room_import.node import sha256_of_file
    from ..proxy_chain import ensure_unit_proxy, migrate_old_proxies, proxy_url
    if migrate:     # MICRO-PX8 · a batch migrates once (write_proxies), not per proxy
        migrate_old_proxies(graph)
    got = ensure_unit_proxy(graph, unit_id, unit_name)
    rid = got["resource_id"]
    try:
        rid = api.current_revision(graph, rid)
    except Exception:  # noqa: BLE001
        pass
    node = graph.find_node_by_id(rid)
    data = node.data if node is not None and isinstance(node.data, dict) else {}
    if digest is None:      # MICRO-PX9 · a batch knows the bytes it wrote
        digest = sha256_of_file(path)
        digest = digest if str(digest).startswith("sha256:") else f"sha256:{digest}"
    if size is None:
        size = os.path.getsize(path)
    url = proxy_url(unit_name)
    old = str(data.get("checksum") or "")
    if old == digest:
        return {"resource_id": rid, "state": "unchanged"}
    if not old:
        data.update(url=url, checksum=digest, media_type="model/gltf-binary")
        if hasattr(node, "url"):
            node.url = url
        try:
            node.set_measures(size_bytes=size)
        except Exception:  # noqa: BLE001
            data["size_bytes"] = size
        return {"resource_id": rid, "state": "registered"}
    out = api.replace_file(graph, rid, None, checksum=digest, url=url,
                           size_bytes=size, media_type="model/gltf-binary")
    return {"resource_id": out.get("new_resource_id") or rid, "state": "revised"}


def stamp_proxy(context, obj, path: str, resource_id: str, unit_name: str,
                *, blend_saved: Optional[bool] = None) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The proxy's dtcstamp beside its glb (``birth_stamp``): exported from its
    object in this .blend, the resource id the graph gave it."""
    from .. import birth_stamp as BS
    return BS.stamp_blender_export(path, objects=[obj], technique="glTF export of the proxy",
                                   parameters={"unit": unit_name},
                                   resource_id=resource_id,
                                   label=f"Proxy of {unit_name}",
                                   register_in_graph=False, context=context,
                                   blend_saved=blend_saved)


#: MICRO-PX9 · what the last «Write proxy files…» did (a probe reads it)
LAST_WRITE: Optional[Dict[str, Any]] = None
#: MICRO-PX9 · the scene the proxies are exported from, one at a time
EXPORT_SCENE = "EM proxy export"
#: how long one step of the modal writer works before Blender draws again
STEP_SECONDS = 0.25


class ProxyBatch:  # pragma: no cover — bpy
    """MICRO-PX9 · the proxies of a batch written in a hurry.

    Before: each proxy changed the selection in the user's scene and called
    the glTF exporter there, which walked the whole scene (2669 objects of
    the Basilica, its photogrammetric meshes), moved the scene to frame 0 and
    back, and the stamp asked git for the add-on's commit: 0.17–0.4 s per
    proxy, more in a Blender with its viewport. Now each proxy is linked
    alone (with its parents, unselected, as in the user's scene) into a scene
    of its own, exported from there into memory, its scene name put back
    (:func:`glb_scene_named`, the same bytes), and written only if the bytes
    are not already on disk; the user's scene, its selection and its frame
    are not touched.

    :meth:`step` works for a time budget and says whether there is more, so a
    modal operator can draw a progress bar and stop on Esc; :meth:`close`
    removes the scene. Resuming is the same call again: a proxy whose glb
    and stamp are already there with the same bytes is skipped («unchanged»).
    """

    def __init__(self, context, graph, targets):
        import tempfile
        where = folders_here(context)
        if where is None:
            raise RuntimeError(no_place_line(context))
        self.graph = graph
        self.targets = list(targets)
        self.index = 0
        self.where = where
        self.scene_name = context.scene.name
        self.user_scene = context.scene
        self.user_layer = context.view_layer
        bpy = _bpy()
        #: the stamps say whether the .blend was saved when the batch began:
        #: the export scene below makes the file «changed»
        self.blend_saved = bool(bpy.data.filepath) and not bpy.data.is_dirty
        self.started = None
        self.out = {"written": [], "revised": [], "unchanged": [], "skipped": [],
                    "stamped": 0, "failed": [], "folder": where["proxies"],
                    "stamp_note": "", "files": [], "stopped": False,
                    "total": len(self.targets), "seconds": 0.0}
        self._scene = None
        self._tmp = tempfile.mkdtemp(prefix="em-proxies-")
        #: every stamp names the .blend by its sha256: 5.5 s for the
        #: Basilica's 644 MB, read once (``birth_stamp.file_sha256`` keeps it).
        #: Read in a thread, so the progress bar is there and Esc works while
        #: it is read; the first stamp waits for it.
        import threading
        from .. import birth_stamp as BS
        blend = bpy.path.abspath(bpy.data.filepath) if bpy.data.filepath else ""
        self.blend_mb = (os.path.getsize(blend) // (1024 * 1024)) if blend and os.path.isfile(blend) else 0
        self._reading = threading.Thread(target=BS.file_sha256, args=(blend,),
                                         name="em-blend-digest", daemon=True)
        self._reading.start()
        os.makedirs(where["proxies"], exist_ok=True)
        try:
            from ..proxy_chain import migrate_old_proxies
            migrate_old_proxies(graph)
        except Exception:  # noqa: BLE001 — each proxy says its own failure below
            pass

    # the scene of the export ------------------------------------------------
    def _export_scene(self):
        bpy = _bpy()
        if self._scene is None or self._scene.name not in bpy.data.scenes:
            self._scene = bpy.data.scenes.new(EXPORT_SCENE)
            #: the exporter moves the scene to frame 0 (export_current_frame
            #: off) as it did in the user's scene: here it costs nothing
            self._scene.frame_current = self.user_scene.frame_current
            self._scene.unit_settings.scale_length = self.user_scene.unit_settings.scale_length
        return self._scene

    def export_bytes(self, context, obj) -> bytes:
        """The proxy's glb, as :func:`export_proxy_glb` writes it."""
        bpy = _bpy()
        scene = self._export_scene()
        layer = scene.view_layers[0]
        chain, o = [], obj
        while o is not None:                 # the parents, as in the user's scene
            chain.append(o)
            o = o.parent
        lent = [o for o in chain if o.name not in scene.collection.objects]
        for o in lent:
            scene.collection.objects.link(o)
        was = {"hide_viewport": obj.hide_viewport, "hide_select": obj.hide_select}
        tmp = os.path.join(self._tmp, "proxy.glb")
        try:
            if obj.hide_viewport:
                obj.hide_viewport = False
            if obj.hide_select:
                obj.hide_select = False
            for other in layer.objects:
                if other.select_get(view_layer=layer) and other is not obj:
                    other.select_set(False, view_layer=layer)
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            with context.temp_override(scene=scene, view_layer=layer):
                bpy.ops.export_scene.gltf(
                    filepath=tmp, export_format="GLB", use_selection=True,
                    use_active_scene=True, export_apply=True,
                    export_texcoords=True, export_normals=True,
                    export_materials="NONE", export_yup=True, export_extras=False,
                    export_animations=False)
        finally:
            for o in lent:
                try:
                    scene.collection.objects.unlink(o)
                except RuntimeError:
                    pass
            if obj.hide_viewport != was["hide_viewport"]:
                obj.hide_viewport = was["hide_viewport"]
            if obj.hide_select != was["hide_select"]:
                obj.hide_select = was["hide_select"]
        with open(tmp, "rb") as fh:
            data = fh.read()
        return glb_scene_named(data, self.scene_name)

    # one proxy ----------------------------------------------------------------
    def write_one(self, context, obj, unit: str, unit_id: str) -> None:
        out = self.out
        path = proxy_file(self.where["proxies"], unit)
        if path is None:
            out["failed"].append(f"{unit}: not a file name")
            return
        try:
            data = self.export_bytes(context, obj)
            digest = sha256_of_bytes(data)
            same = same_bytes_on_disk(path, data)
            if not same:
                with open(path, "wb") as fh:
                    fh.write(data)
            reg = register_proxy_file(self.graph, unit_id, unit, path, migrate=False,
                                      digest=digest, size=len(data))
        except Exception as exc:  # noqa: BLE001 — said per proxy
            out["failed"].append(f"{unit}: {exc}")
            return
        out["written"].append(unit)
        out["files"].append({"unit_id": unit_id, "unit_name": unit,
                             "url": relative_url(os.path.dirname(self.where["proxies"]), path),
                             "checksum": digest, "size_bytes": len(data)})
        if reg["state"] == "revised":
            out["revised"].append(unit)
        elif reg["state"] == "unchanged":
            out["unchanged"].append(unit)
        if same and _stamp_says(path, digest):
            out["skipped"].append(unit)       # the same bytes, their stamp there
            out["stamped"] += 1
            return
        #: the stamp reads the user's scene (its graph, its RMs), not the
        #: export scene the window shows during a step
        with context.temp_override(scene=self.user_scene, view_layer=self.user_layer):
            st = stamp_proxy(context, obj, path, reg["resource_id"], unit,
                             blend_saved=self.blend_saved)
        if st.get("state") in ("stamped", "revised", "unchanged"):
            out["stamped"] += 1
        elif not out["stamp_note"]:
            out["stamp_note"] = st.get("line") or ""

    # the loop -----------------------------------------------------------------
    def step(self, context, budget: Optional[float] = None) -> bool:
        """Write proxies for ``budget`` seconds (all of them with None).
        → True while some are left."""
        import time
        self._reading.join()
        if self.started is None:
            self.started = time.perf_counter()
        until = None if budget is None else time.perf_counter() + budget
        #: the exporter shows the scene it walks in the window
        #: (``window.scene = …``). Shown back after EACH proxy, the user's scene
        #: rebuilt its dependency graph each time — a proxy linked to the
        #: export scene tags every graph's relations: 64 ms per proxy in the
        #: Basilica, against 2 ms for the export. The window shows the export
        #: scene for one step and the user's scene comes back at its end,
        #: before Blender draws: one rebuild per step.
        window = getattr(context, "window", None)
        shown = window.scene if window is not None else None
        scene = self._export_scene()
        try:
            if window is not None and shown != scene:
                window.scene = scene
            while self.index < len(self.targets):
                obj, unit, unit_id = self.targets[self.index]
                self.index += 1
                self.write_one(context, obj, unit, unit_id)
                if until is not None and time.perf_counter() >= until:
                    break
        finally:
            if window is not None and shown is not None and window.scene != shown:
                window.scene = shown
        self.out["seconds"] = time.perf_counter() - self.started
        return self.index < len(self.targets)

    @property
    def done(self) -> int:
        return self.index

    @property
    def ready(self) -> bool:
        """The .blend's digest has been read (the stamps need it)."""
        return not self._reading.is_alive()

    def progress(self) -> str:
        if not self.ready:
            return (f"Writing proxy files: reading the .blend ({self.blend_mb} MB) "
                    f"for their stamps… · Esc stops")
        return progress_line(self.index, len(self.targets), self.out["seconds"])

    def close(self, *, stopped: bool = False) -> Dict[str, Any]:
        import shutil
        bpy = _bpy()
        self.out["stopped"] = stopped and self.index < len(self.targets)
        if self._scene is not None:
            try:
                bpy.data.scenes.remove(self._scene)
            except (ReferenceError, RuntimeError):
                pass
            self._scene = None
        shutil.rmtree(self._tmp, ignore_errors=True)
        return self.out


def _stamp_says(path: str, digest: str) -> bool:  # pragma: no cover — dtcstamp
    """The stamp beside ``path`` is of these bytes."""
    try:
        from .. import birth_stamp as BS
        target = BS.stamp_path_for(path)
        if not os.path.isfile(target):
            return False
        stamp = BS._dtcstamp().read_stamp(target)
        return (stamp.get("self") or {}).get("digest") == digest
    except Exception:  # noqa: BLE001 — no stamp read: it is written again
        return False


def write_proxies(context, graph, targets) -> Dict[str, Any]:  # pragma: no cover — bpy
    """Each ``(object, unit, unit id)`` written, registered and stamped, in
    one go (:class:`ProxyBatch`; the operator steps it with a progress bar).
    → ``{written, revised, unchanged, skipped, stamped, failed, folder, files}``."""
    batch = ProxyBatch(context, graph, targets)
    try:
        batch.step(context)
    finally:
        out = batch.close()
    return out


def _operator_classes():  # pragma: no cover — bpy
    bpy = _bpy()

    def _graph(context):
        from ..functions import is_graph_available
        ok, graph = is_graph_available(context)
        return graph if ok else None

    class EM_OT_proxies_write_files(bpy.types.Operator):
        """Write the proxies as glb files into the EM project
        (EM/proxies/<unit>.glb, or proxies/ beside the em.json), with their
        checksum in the graph and a dtcstamp beside each, so the graph can
        name them outside Blender"""

        bl_idname = "em.proxies_write_files"
        bl_label = "Write proxy files…"
        bl_options = {"REGISTER"}

        which: bpy.props.EnumProperty(  # type: ignore
            name="Which", default="ALL",
            items=[("SELECTED", "The selected proxies", ""),
                   ("ALL", "Every proxy of the graph", "")])
        #: MICRO-PX9 · step by step with a progress bar, Esc stops (set by
        #: invoke: the dialog's «Write»; a script may ask for it too)
        progress: bpy.props.BoolProperty(  # type: ignore
            name="Progress", default=False, options={"HIDDEN", "SKIP_SAVE"})

        @classmethod
        def poll(cls, context):
            return context.scene.em_tools.active_file_index >= 0

        def invoke(self, context, event):
            graph = _graph(context)
            if graph is None:
                self.report({"ERROR"}, "no graph loaded")
                return {"CANCELLED"}
            self.which = ("SELECTED" if proxy_targets(context, graph, selected_only=True)
                          else "ALL")
            self.progress = True    # MICRO-PX9 · from the UI: a progress bar, Esc stops
            return context.window_manager.invoke_props_dialog(
                self, width=460, title="Write proxy files", confirm_text="Write")

        def draw(self, context):
            col = self.layout.column()
            graph = _graph(context)
            col.row().prop(self, "which", expand=True)
            n = len(proxy_targets(context, graph, selected_only=self.which == "SELECTED")) \
                if graph is not None else 0
            col.label(text=f"{n} proxy file(s)", icon="MESH_CUBE")
            where = folders_here(context)
            if where is None:
                col.label(text=no_place_line(context), icon="ERROR")
                return
            col.label(text=f"Into {where['proxies']}", icon="FILE_FOLDER")
            col.label(text="A file there already is replaced; its stamp keeps "
                           "the previous one", icon="INFO")

        def execute(self, context):
            graph = _graph(context)
            if graph is None:
                self.report({"ERROR"}, "no graph loaded")
                return {"CANCELLED"}
            targets = proxy_targets(context, graph,
                                    selected_only=self.which == "SELECTED")
            if not targets:
                self.report({"WARNING"}, "no proxy of this graph in the scene")
                return {"CANCELLED"}
            try:
                batch = ProxyBatch(context, graph, targets)
            except RuntimeError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            if self.progress and context.window is not None and not bpy.app.background:
                #: MICRO-PX9 · step by step, Blender draws in between: the
                #: status bar says how many and how long, Esc stops
                self._batch = batch
                wm = context.window_manager
                self._timer = wm.event_timer_add(0.01, window=context.window)
                wm.progress_begin(0, len(batch.targets))
                wm.modal_handler_add(self)
                context.workspace.status_text_set(batch.progress())
                return {"RUNNING_MODAL"}
            try:
                batch.step(context)
            finally:
                out = batch.close()
            global LAST_WRITE
            LAST_WRITE = out
            self._say(out)
            return {"FINISHED"}

        def modal(self, context, event):
            batch = self._batch
            if event.type == "ESC" and event.value == "PRESS":
                return self._end(context, stopped=True)
            if event.type != "TIMER":
                return {"PASS_THROUGH"}
            if not batch.ready:
                context.workspace.status_text_set(batch.progress())
                return {"RUNNING_MODAL"}
            try:
                more = batch.step(context, STEP_SECONDS)
            except Exception as exc:  # noqa: BLE001 — the batch closes, the error is said
                self.report({"ERROR"}, f"writing the proxies stopped: {exc}")
                return self._end(context, stopped=True)
            context.window_manager.progress_update(batch.done)
            context.workspace.status_text_set(batch.progress())
            if not more:
                return self._end(context, stopped=False)
            return {"RUNNING_MODAL"}

        def _end(self, context, *, stopped):
            wm = context.window_manager
            if getattr(self, "_timer", None) is not None:
                wm.event_timer_remove(self._timer)
                self._timer = None
            wm.progress_end()
            context.workspace.status_text_set(None)
            out = self._batch.close(stopped=stopped)
            self._batch = None
            global LAST_WRITE
            LAST_WRITE = out
            self._say(out)
            for area in context.screen.areas if context.screen else ():
                area.tag_redraw()
            return {"CANCELLED"} if stopped else {"FINISHED"}

        def _say(self, out):
            for f in out["failed"][:4]:
                self.report({"WARNING"}, f"not written: {f}")
            if out["stamp_note"]:
                self.report({"WARNING"}, f"stamp: {out['stamp_note']}")
            head = (f"stopped at {len(out['written']) + len(out['failed'])}/{out['total']} "
                    f"(Write again to go on) · " if out.get("stopped") else "")
            self.report({"INFO"}, f"{head}{len(out['written'])} proxy file(s) in "
                                  f"{out['folder']} in {duration_words(out['seconds'])} · "
                                  f"{len(out['skipped'])} already there, "
                                  f"{len(out['revised'])} revised · "
                                  f"{out['stamped']} stamped · save the graph")

    class EM_OT_proxies_send_to_emstudio(bpy.types.Operator):
        """Write the selected proxies into the project (as «Write proxy
        files…») and tell EMStudio, connected as a sidecar, to take them:
        EMStudio keeps the graph, writes their chain or their new digest and
        draws them again, without reopening the file. EMStudio takes them
        when its Settings ▸ Connections say «Blender's graph: the file in
        EMStudio is the master»"""

        bl_idname = "em.proxies_send_to_emstudio"
        bl_label = "Send to EMStudio"
        bl_options = {"REGISTER"}

        @classmethod
        def poll(cls, context):
            try:
                from .operators import is_running, client_count
                if not is_running():
                    cls.poll_message_set("EMStudio is not connected: Mode ▸ Work with EMStudio")
                    return False
                if not client_count():
                    cls.poll_message_set("the sidecar is on and no EMStudio is connected to it")
                    return False
            except Exception:  # noqa: BLE001
                return False
            return context.scene.em_tools.active_file_index >= 0 and bool(context.selected_objects)

        def execute(self, context):
            import json
            graph = _graph(context)
            if graph is None:
                self.report({"ERROR"}, "no graph loaded")
                return {"CANCELLED"}
            targets = proxy_targets(context, graph, selected_only=True)
            if not targets:
                self.report({"WARNING"}, "no proxy of this graph among the selected objects")
                return {"CANCELLED"}
            try:
                out = write_proxies(context, graph, targets)
            except RuntimeError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            from . import operators as ops
            from ..sync_bridge.wire import envelope
            payload = sent_payload(getattr(graph, "graph_id", "") or "", active_emjson(context),
                                   out["folder"], out["files"])
            srv = ops._server
            told = 0
            if srv is not None and srv.running and payload["items"]:
                srv.broadcast(json.dumps(envelope(SENT_FRAME, payload, source=ops._SOURCE,
                                                  graph_id=payload["graph_id"] or None)))
                told = srv.client_count()
            for f in out["failed"][:4]:
                self.report({"WARNING"}, f"not written: {f}")
            self.report({"INFO"}, f"{len(payload['items'])} proxy file(s) in {out['folder']} · "
                                  f"sent to {told} EMStudio")
            return {"FINISHED"}

    class EM_OT_container_write_models(bpy.types.Operator):
        """Write the models of this container into the project
        (RM/<container>/): «Export a version for a use…» on its meshes, with
        the project's RM folder as destination"""

        bl_idname = "em.container_write_models"
        bl_label = "Write its models to the project…"
        bl_options = {"REGISTER"}

        container_index: bpy.props.IntProperty(default=-1)  # type: ignore

        def invoke(self, context, event):
            return self.execute(context)

        def execute(self, context):
            scene = context.scene
            conts = getattr(scene, "rm_containers", ())
            idx = self.container_index if self.container_index >= 0 \
                else getattr(scene, "rm_containers_index", -1)
            if not (0 <= idx < len(conts)):
                self.report({"ERROR"}, "no container chosen")
                return {"CANCELLED"}
            if folders_here(context) is None:
                self.report({"ERROR"}, NEED_A_PLACE)
                return {"CANCELLED"}
            objs = [o for o in (bpy.data.objects.get(e.name) for e in conts[idx].mesh_names)
                    if o is not None and o.type == "MESH"]
            if not objs:
                self.report({"WARNING"}, "no mesh in this container")
                return {"CANCELLED"}
            for o in context.view_layer.objects:
                o.select_set(False)
            for o in objs:
                try:
                    o.select_set(True)
                except RuntimeError:      # not in this view layer
                    pass
            context.view_layer.objects.active = objs[0]
            return bpy.ops.em.asset_prepare_for_use("INVOKE_DEFAULT", destination="PROJECT")

    return (EM_OT_proxies_write_files, EM_OT_proxies_send_to_emstudio,
            EM_OT_container_write_models)


def draw_container_files(layout, context, container) -> None:  # pragma: no cover — bpy
    """The row in RM Manager's container box: write its models to the
    project, and where they go."""
    row = layout.row(align=True)
    op = row.operator("em.container_write_models", icon="EXPORT")
    op.container_index = getattr(context.scene, "rm_containers_index", -1)
    where = folders_here(context)
    sub = layout.row()
    sub.scale_y = 0.8
    if where is None:
        sub.label(text="Save the graph as em.json to give its models a folder",
                  icon="INFO")
    else:
        folder = model_folder(where["models"], container.label or container.doc_name)
        sub.label(text=f"→ {relative_url(where['base'], folder)}/", icon="FILE_FOLDER")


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
        except Exception:  # noqa: BLE001
            pass
