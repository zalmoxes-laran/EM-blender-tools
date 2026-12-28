"""MICRO EMT-F · in «With an app» EMStudio leads and EM Tools follows.

E.D., 23 Dec 2026, 00:07: the study is opened in EMStudio and this Blender
receives it. The transport stays as it is (Blender serves the sidecar on
127.0.0.1, EMStudio connects); what changes is who decides what is open. The
other road (load in Blender → EMStudio receives the snapshot) stays.

The contract, the same in EMStudio's MICRO (SC1) and here:

* ``study_offer`` (studio → tool) — ``{path, graph_id, graph_code, reason}``:
  the absolute path of the SAVED em.json on this computer, the graph active in
  EMStudio, and why it is offered (``auto``: Blender answered
  ``no_graph_loaded``; ``asked``: the person pressed the command).
* ``study_offer_result`` (tool → studio) — ``{accepted, reason, path,
  loaded_graphs, active, proxies_loaded, proxies_missing, models_on_disk,
  models_only_in_room}``. Accepted: the snapshot EMStudio asked for leaves by
  itself as soon as the graph is in memory (B1, ``grafo_caricato``) — it is
  not asked again.

The four rules (:func:`decide`, pure):

1. Blender EMPTY → the whole em.json is loaded with the importer of always
   (every graph, the shelf), ``graph_id`` is activated, the proxies come into
   the scene from ``proxies/<code>/`` beside the em.json (the files «Write
   proxy files» writes, the same qualified names). The representation models
   are NOT loaded (they weigh): they are counted, and «Bring the models of
   this study» (Model Workshop) brings those already on this disk. The files
   only in the room are listed, never downloaded: that stays «Compose a .blend
   from the graph» in EMStudio.
2. The SAME study (same path) → only ``graph_id`` is activated.
3. ANOTHER study → refused, with a reason that names it. Nothing is replaced
   silently.
4. The entry gate at ``nothing`` → refused with the reason; ``selection`` and
   ``everything`` accept (opening a study in an empty Blender changes no
   existing graph).

The pure parts (the rules, the proxy files, the models' count, the line of the
panel) need no Blender and are measured by ``tests/test_study_offer.py``; the
rest (``receive``, the import of the glb, the operator) by
``tests/blender_regression_sidecar_offer.py``.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any, Callable, Dict, Iterable, List, Optional

#: the two wire types (WIRE 2 envelope, payload inside)
OFFER = "study_offer"
RESULT = "study_offer_result"

#: why EMStudio offers the study
REASON_AUTO = "auto"
REASON_ASKED = "asked"

#: what :func:`decide` says to do
LOAD = "load"
ACTIVATE = "activate"
REFUSE = "refuse"

#: the gate value that refuses everything from EMStudio (`operators.SYNC_ACCEPT`)
GATE_NOTHING = "nothing"

#: the folder of the proxies beside the em.json (`proxy_chain.PROXY_DIR`)
PROXY_DIR = "proxies"
#: the collection a proxy lives in (`commands.create_proxy_for_unit`)
PROXY_COLLECTION = "Proxy"

#: the profile the models are counted and brought with: the working one of
#: «Compose a .blend from the graph» (light versions, else the master)
MODELS_PROFILE = "modelling"

#: the states of a proxy file brought from disk
PROXY_OK = "ok"
PROXY_DIGEST_DIFFERS = "digest_differs"
PROXY_NO_DIGEST = "no_digest_in_graph"


# ── pure: the rules ─────────────────────────────────────────────────────────

def same_path(a: str, b: str) -> bool:
    """Two em.json paths are the same file on this computer."""
    if not a or not b:
        return False
    return (os.path.normcase(os.path.realpath(os.path.abspath(a)))
            == os.path.normcase(os.path.realpath(os.path.abspath(b))))


def decide(offer: Dict[str, Any], *, gate: str, open_paths: Iterable[str],
           loaded_ids: Iterable[str] = (),
           exists: Callable[[str], bool] = os.path.isfile) -> Dict[str, Any]:
    """What to do with an offer → ``{action, reason}``.

    ``gate``: the entry gate (``em_sync_accept``). ``open_paths``: the files of
    the graphs LISTED in this Blender (a row whose graph is not in memory is
    still a study open here). ``loaded_ids``: the graphs in memory — the same
    study listed but not loaded is loaded again, not only activated."""
    path = str(offer.get("path") or "")
    gid = str(offer.get("graph_id") or "")
    if gate == GATE_NOTHING:
        return {"action": REFUSE,
                "reason": "this Blender accepts nothing from EMStudio "
                          "(Where you work ▸ Permissions: Accept = Nothing)"}
    if not path:
        return {"action": REFUSE, "reason": "the offer names no em.json"}
    if not os.path.isabs(path):
        return {"action": REFUSE,
                "reason": f"the em.json is not a path on this computer: {path}"}
    if not exists(path):
        return {"action": REFUSE,
                "reason": f"the em.json is not on this computer: {path} "
                          f"(save the study in EMStudio first)"}
    opened = [p for p in dict.fromkeys(str(p or "") for p in open_paths) if p]
    others = [p for p in opened if not same_path(p, path)]
    if others:
        return {"action": REFUSE,
                "reason": f"Blender has another study open: {os.path.basename(others[0])}"}
    if not opened:
        return {"action": LOAD, "reason": "Blender was empty: the study is loaded"}
    if gid and gid not in set(loaded_ids):
        return {"action": LOAD,
                "reason": "the same study, listed here but not in memory: loaded again"}
    return {"action": ACTIVATE, "reason": "the same study: its graph is activated"}


def empty_result(offer: Dict[str, Any]) -> Dict[str, Any]:
    """The answer's shape, every key present (the contract's list)."""
    return {"accepted": False, "reason": "", "path": str(offer.get("path") or ""),
            "loaded_graphs": [], "active": "", "proxies_loaded": 0,
            "proxies_missing": 0, "models_on_disk": 0, "models_only_in_room": 0}


# ── pure: the proxies from their files ──────────────────────────────────────

FILE_SEPARATORS = '/\\:*?"<>|'


def _file_safe(name: str) -> str:
    """``30395/30389`` → ``30395_30389`` (`project_files.file_safe`)."""
    return "".join("_" if c in FILE_SEPARATORS else c for c in str(name or ""))


def _code_folder(code: Optional[str]) -> Optional[str]:
    """`proxy_chain.code_folder`: the code if it can be a folder name."""
    text = str(code or "").strip()
    if not text or text in (".", "..") or any(c in text for c in FILE_SEPARATORS):
        return None
    return text


def proxy_folders(emjson_path: str, code: Optional[str],
                  project_root: Optional[str] = None) -> List[str]:
    """Where «Write proxy files» puts a graph's glb: ``proxies/<code>/`` beside
    the em.json (``proxies/`` for a graph with no code), and the same under the
    project's ``EM/`` when the study sits in a standard tree. First the one
    beside the em.json; no duplicates."""
    folder = _code_folder(code)
    bases = []
    if emjson_path:
        bases.append(os.path.join(os.path.dirname(os.path.abspath(emjson_path)), PROXY_DIR))
    if project_root:
        bases.append(os.path.join(os.path.abspath(project_root), "EM", PROXY_DIR))
    out: List[str] = []
    for b in bases:
        f = os.path.join(b, folder) if folder else b
        if not any(same_path(f, o) or f == o for o in out):
            out.append(f)
    return out


def object_name(unit: str, code: Optional[str]) -> str:
    """The proxy's name in the scene: ``<code>.<unit>`` (the qualified name
    «Write proxy files» finds first, `project_files.object_for_unit`), the
    bare unit for a graph with no code."""
    return f"{code}.{unit}" if code else str(unit)


def sha256_of_file(path: str) -> str:
    """``sha256:<hex>``, the spelling of the graph's checksums."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return "sha256:" + h.hexdigest()


def find_proxies(emjson_path: str, code: Optional[str], units: Dict[str, str],
                 expected: Optional[Dict[str, str]] = None, *,
                 project_root: Optional[str] = None,
                 digest: Callable[[str], str] = sha256_of_file) -> Dict[str, Any]:
    """The proxy files of a graph, matched to its units.

    ``units``: ``{unit name: node id}``; ``expected``: ``{unit name: checksum}``
    — the digest the graph's proxy resource names. A glb whose digest does
    not match is brought all the same, and flagged.

    → ``{folder, items: [{unit, unit_id, path, object, digest, expected,
    state}], missing: [unit names the graph gives a proxy and no file has],
    orphans: [file names no unit answers]}``."""
    expected = {k: str(v or "") for k, v in (expected or {}).items()}
    by_file = {}
    for name in units:
        by_file.setdefault(name, name)
        by_file.setdefault(_file_safe(name), name)
    items: List[Dict[str, Any]] = []
    orphans: List[str] = []
    seen = set()
    used_folder = ""
    for folder in proxy_folders(emjson_path, code, project_root):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        used_folder = used_folder or folder
        for fname in names:
            if not fname.lower().endswith(".glb") or ".prev-" in fname:
                continue
            stem = fname[:-4]
            unit = by_file.get(stem)
            if unit is None:
                orphans.append(fname)
                continue
            if unit in seen:
                continue
            seen.add(unit)
            path = os.path.join(folder, fname)
            got = digest(path)
            want = expected.get(unit, "")
            state = (PROXY_NO_DIGEST if not want else
                     PROXY_OK if want == got else PROXY_DIGEST_DIFFERS)
            items.append({"unit": unit, "unit_id": units[unit], "path": path,
                          "object": object_name(unit, code), "digest": got,
                          "expected": want, "state": state})
    missing = sorted(u for u, want in expected.items() if want and u not in seen)
    return {"folder": used_folder or (proxy_folders(emjson_path, code, project_root) or [""])[0],
            "items": items, "missing": missing, "orphans": orphans}


# ── pure: the models, counted with «Compose a .blend from the graph»'s plan ──

def classify_models(plan: Dict[str, Any], *,
                    exists: Callable[[str], bool] = os.path.isfile,
                    cache_bases: Iterable[str] = ()) -> Dict[str, Any]:
    """The items of ``graph_compose.compose_from_graph`` (planned with
    ``in_room=True`` so a file not here is still named by its sha256), split
    by where their bytes are.

    * on disk: an ``import`` / ``link`` / ``append`` whose file exists, or a
      ``fetch`` whose file is already in an ``em_cache/files`` (the project's,
      or one of ``cache_bases``: the same relative path under another base);
    * only in the room: a ``fetch`` not on this disk — listed, never fetched;
    * missing: the plan's ``missing`` (no file anywhere, or no sha256).

    Tilesets are left aside (their light set is the detail on request).

    → ``{on_disk: [item], only_in_room: [item], missing: [{name, say_it}],
    tilesets: [item]}``; an item on disk has ``file`` set to the file found."""
    out: Dict[str, Any] = {"on_disk": [], "only_in_room": [], "missing": [], "tilesets": []}
    project = str(plan.get("project_folder") or "")
    for it in plan.get("items") or []:
        if it.get("kind") == "tileset":
            out["tilesets"].append(it)
            continue
        src = dict(it.get("source") or {})
        f = str(src.get("file") or "")
        how = src.get("how")
        if how in ("import", "link", "append") and f and exists(f):
            out["on_disk"].append({**it, "file": f})
            continue
        if how in ("fetch", "link", "append") and f:
            found = ""
            candidates = [f]
            if project and f.startswith(os.path.join(project, "")):
                rel = os.path.relpath(f, project)
                candidates += [os.path.join(b, rel) for b in cache_bases if b]
            for c in candidates:
                if exists(c):
                    found = c
                    break
            if found:
                out["on_disk"].append({**it, "file": found})
            elif src.get("fetch"):
                out["only_in_room"].append(it)
            else:
                out["missing"].append({"name": it.get("name"), "say_it": src.get("say_it") or ""})
            continue
        out["missing"].append({"name": it.get("name"), "say_it": src.get("say_it") or "no file"})
    for m in plan.get("missing") or []:
        out["missing"].append({"name": m.get("name"), "say_it": m.get("say_it") or ""})
    return out


def models_line(models: Dict[str, Any]) -> str:
    """«3 models on disk, 1 only in the room» — the words of the panel."""
    d, r = len(models.get("on_disk") or []), len(models.get("only_in_room") or [])
    bits = [f"{d} model{'s' if d != 1 else ''} on disk"]
    if r:
        bits.append(f"{r} only in the room")
    return ", ".join(bits)


def offer_line(result: Dict[str, Any]) -> str:
    """The line of «Where you work» after an accepted offer: the study's name
    and the numbers."""
    name = os.path.basename(str(result.get("path") or "")) or "the study"
    n = len(result.get("loaded_graphs") or [])
    p, pm = int(result.get("proxies_loaded") or 0), int(result.get("proxies_missing") or 0)
    d, r = int(result.get("models_on_disk") or 0), int(result.get("models_only_in_room") or 0)
    bits = [f"From EMStudio: {name}", f"{n} graph{'s' if n != 1 else ''}",
            f"{p} prox{'ies' if p != 1 else 'y'}" + (f" ({pm} missing)" if pm else ""),
            f"{d} model{'s' if d != 1 else ''} on disk"
            + (f", {r} only in the room" if r else "")]
    return " · ".join(bits)


# ── Blender ─────────────────────────────────────────────────────────────────

#: the last answer given to an offer (the panel's line, the probe's eyes)
LAST: Dict[str, Any] = {}


def _bpy():  # pragma: no cover — bpy
    import bpy  # type: ignore
    return bpy


def open_paths(context) -> List[str]:  # pragma: no cover — bpy
    """The files of the graphs listed in this Blender (absolute)."""
    bpy = _bpy()
    out = []
    for row in context.scene.em_tools.graphml_files:
        raw = str(getattr(row, "graphml_path", "") or "")
        out.append(bpy.path.abspath(raw) if raw else f"(no file: {row.name})")
    return out


def loaded_ids(context) -> List[str]:  # pragma: no cover — s3dgraphy
    from s3dgraphy import get_graph
    return [r.name for r in context.scene.em_tools.graphml_files if get_graph(r.name) is not None]


def _row_index(context, graph_id: str) -> int:  # pragma: no cover — bpy
    for i, r in enumerate(context.scene.em_tools.graphml_files):
        if r.name == graph_id:
            return i
    return -1


def _graph_code(graph) -> Optional[str]:  # pragma: no cover — s3dgraphy
    try:
        from ..graph_code import graph_code_of
        return graph_code_of(graph)
    except Exception:  # noqa: BLE001
        return None


def graph_units(graph) -> Dict[str, str]:  # pragma: no cover — s3dgraphy
    """``{unit name: node id}`` of the graph's stratigraphic units."""
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    return {n.name: n.node_id for n in graph.nodes
            if isinstance(n, StratigraphicNode) and getattr(n, "name", "")}


def expected_digests(graph, units: Dict[str, str]) -> Dict[str, str]:  # pragma: no cover
    """``{unit name: checksum}``: the digest the unit's proxy resource names
    (its current revision), for the units that have one."""
    from s3dgraphy import api
    from ..proxy_chain import glb_proxy
    out = {}
    for name, uid in units.items():
        try:
            _shape, res = glb_proxy(graph, uid)
        except Exception:  # noqa: BLE001
            continue
        if res is None:
            continue
        try:
            res = graph.find_node_by_id(api.current_revision(graph, res.node_id)) or res
        except Exception:  # noqa: BLE001
            pass
        data = res.data if isinstance(getattr(res, "data", None), dict) else {}
        if data.get("checksum"):
            out[name] = str(data["checksum"])
    return out


def _project_root(path: str) -> Optional[str]:  # pragma: no cover — s3dgraphy
    try:
        from s3dgraphy.project_tree import find_project_root
        return find_project_root(path)
    except Exception:  # noqa: BLE001
        return None


def bring_proxies(context, graph, emjson_path: str) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The graph's proxies from their files into the scene, in «Proxy», named
    as «Write proxy files» names them. A unit whose proxy object is already in
    the scene is left as it is (counted ``kept``). → :func:`find_proxies`'
    dict plus ``loaded``, ``kept``, ``failed``."""
    bpy = _bpy()
    from .blend_compose import import_joined
    from ..operators.addon_prefix_helpers import node_name_to_proxy_name
    code = _graph_code(graph)
    units = graph_units(graph)
    found = find_proxies(emjson_path, code, units, expected_digests(graph, units),
                         project_root=_project_root(emjson_path))
    col = bpy.data.collections.get(PROXY_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(PROXY_COLLECTION)
        context.scene.collection.children.link(col)
    elif col.name not in context.scene.collection.children and \
            not any(col.name in c.children for c in bpy.data.collections):
        context.scene.collection.children.link(col)
    loaded, kept, failed = [], [], []
    for it in found["items"]:
        name = node_name_to_proxy_name(it["unit"], context=context, graph=graph)
        it["object"] = name
        if bpy.data.objects.get(name) is not None:
            kept.append(it["unit"])
            continue
        try:
            obj = import_joined(it["path"], name)
        except Exception as exc:  # noqa: BLE001 — one proxy never stops the others
            failed.append(f"{it['unit']}: {exc}")
            continue
        col.objects.link(obj)
        obj["em_asset_sha256"] = it["digest"]
        loaded.append(it["unit"])
        if it["state"] == PROXY_DIGEST_DIFFERS:
            print(f"[study offer] {name}: the glb's digest is not the graph's "
                  f"({it['digest'][:19]}… ≠ {it['expected'][:19]}…): brought all the same")
    if loaded:
        try:
            from ..functions import update_icons
            update_icons(context, "em_list")
        except Exception as exc:  # noqa: BLE001 — the list's icons are cosmetic
            print(f"[study offer] unit icons not refreshed: {exc}")
    found.update(loaded=loaded, kept=kept, failed=failed)
    return found


def models_plan(context, graph=None, emjson_path: str = "") -> Dict[str, Any]:  # pragma: no cover
    """The models of the active graph (or ``graph``), by where their bytes
    are: :func:`classify_models` on «Compose a .blend from the graph»'s plan
    (profile modelling, ``in_room=True`` so a file only in the room is named)."""
    bpy = _bpy()
    from .blend_compose import gc, decorate_plan
    from . import file_states
    if graph is None:
        from ..functions import check_active_graph
        ok, graph = check_active_graph(context, show_message=False)
        if not ok or graph is None:
            raise RuntimeError("no active graph: load an em.json first")
    if not emjson_path:
        from .project_files import active_emjson
        emjson_path = active_emjson(context) or ""
    em_folder = os.path.dirname(emjson_path) if emjson_path else ""
    if not em_folder:
        raise RuntimeError("the active graph has no em.json on this computer")
    project = _project_root(emjson_path) or os.path.dirname(em_folder)
    known = file_states.ULTIMI if file_states.ULTIMI.get("graph_id") == str(
        getattr(graph, "graph_id", "")) else {}
    plan = gc().compose_from_graph(graph, MODELS_PROFILE, em_folder=em_folder,
                                   project_folder=project, how="link",
                                   resolved=known.get("results") or None, in_room=True)
    plan = decorate_plan(graph, plan, em_folder=em_folder, project_folder=project,
                         em_json=emjson_path)
    bases = [em_folder]
    if bpy.data.filepath:
        bases.append(os.path.dirname(bpy.path.abspath(bpy.data.filepath)))
    return classify_models(plan, cache_bases=bases)


def models_sums(models: Dict[str, Any]) -> Dict[str, Any]:  # pragma: no cover — bpy
    """MICRO EMT-I · the sums of the study's models: here, and in the room."""
    from . import room_counts
    rows, seen = [], set()
    for it in models["on_disk"]:
        path = it.get("file") or ""
        if path not in seen and os.path.isfile(path):
            seen.add(path)
            rows.append({"sha": path, "size": os.path.getsize(path), "asset": "", "kind": "model",
                         "where": "disk"})
    for it in models["only_in_room"]:
        for f in (it.get("source") or {}).get("fetch") or []:
            sha = "sha256:" + str(f.get("sha256") or "").split(":")[-1].lower()
            if sha not in seen:
                seen.add(sha)
                rows.append({"sha": sha, "size": None, "asset": "", "kind": "model", "where": ""})
    return room_counts.sums(rows, what="The models of this study")


def bring_models(context, items: List[Dict[str, Any]]) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The models ON DISK into the scene: one object per model, named as the
    model, in a collection named as its container, with the graph's tags —
    as «Compose a .blend from the graph» makes them, in THIS scene. A model
    whose object is here already is left. Nothing is downloaded."""
    bpy = _bpy()
    from .blend_compose import import_joined, load_block, write_tags, _graph_collection
    made, kept, failed = [], [], []
    have = {str(o.get("em_rm_node_id") or ""): o for o in bpy.data.objects if o.get("em_rm_node_id")}
    for it in items:
        name = it.get("name") or it.get("model_id") or "model"
        mid = str((it.get("tags") or {}).get("em_rm_node_id") or "")
        if (mid and mid in have) or bpy.data.objects.get(name) is not None:
            kept.append(name)
            continue
        src = it.get("source") or {}
        f = it.get("file") or src.get("file") or ""
        try:
            if src.get("how") in ("link", "append"):
                mesh = load_block(f, src.get("block") or "", src.get("block_type") or "Mesh",
                                  link=(src.get("how") == "link"))
                if mesh is None:
                    raise RuntimeError(f"{src.get('block')} is not in {os.path.basename(f)}")
                obj = bpy.data.objects.new(name, mesh)
            else:
                obj = import_joined(f, name)
            _graph_collection(context.scene, it.get("container_name") or "(no container)").objects.link(obj)
            write_tags(obj, it.get("tags") or {})
            made.append(obj.name)
        except Exception as exc:  # noqa: BLE001 — one model never stops the others
            failed.append(f"{name}: {exc}")
    return {"made": made, "kept": kept, "failed": failed}


def receive(payload: Dict[str, Any], context, *, gate: str) -> Dict[str, Any]:  # pragma: no cover
    """A ``study_offer`` on the main thread → the ``study_offer_result``.

    The snapshot is not sent here: the caller (`operators`) lets it leave by
    itself (`grafo_caricato`) once the graph is active and its proxies are in
    the scene, so the snapshot's ``scene_proxies`` already counts them."""
    bpy = _bpy()
    from s3dgraphy import get_graph
    result = empty_result(payload)
    path = str(payload.get("path") or "")
    gid = str(payload.get("graph_id") or "")
    verdict = decide(payload, gate=gate, open_paths=open_paths(context),
                     loaded_ids=loaded_ids(context))
    result["reason"] = verdict["reason"]
    if verdict["action"] == REFUSE:
        LAST.clear()
        LAST.update(result)
        return result
    if verdict["action"] == LOAD:
        try:
            got = getattr(bpy.ops, "import").em_emjson(filepath=path)
        except RuntimeError as exc:
            got = {"ERROR": str(exc)}
        if got != {"FINISHED"}:
            result["reason"] = f"the em.json did not load: {got}"
            LAST.clear()
            LAST.update(result)
            return result
    rows = context.scene.em_tools.graphml_files
    result["loaded_graphs"] = [r.name for r in rows if get_graph(r.name) is not None
                               and same_path(bpy.path.abspath(r.graphml_path), path)]
    idx = _row_index(context, gid) if gid else -1
    if idx < 0:
        note = (f"graph {gid} is not in this em.json: " if gid else "no graph named: ")
        idx = context.scene.em_tools.active_file_index
        result["reason"] = note + "the file's active graph is open"
    if 0 <= idx < len(rows):
        if idx != context.scene.em_tools.active_file_index or verdict["action"] == ACTIVATE:
            try:
                bpy.ops.em.graph_activate(index=idx)
            except RuntimeError as exc:
                print(f"[study offer] activation: {exc}")
        result["active"] = rows[context.scene.em_tools.active_file_index].name
    result["accepted"] = bool(result["active"])
    graph = get_graph(result["active"]) if result["active"] else None
    if graph is None:
        result["accepted"] = False
        result["reason"] = "the study loaded but no graph is active"
        LAST.clear()
        LAST.update(result)
        return result
    try:
        px = bring_proxies(context, graph, path)
        result["proxies_loaded"] = len(px["loaded"]) + len(px["kept"])
        result["proxies_missing"] = len(px["missing"])
        result["proxies_digest_differs"] = [i["unit"] for i in px["items"]
                                            if i["state"] == PROXY_DIGEST_DIFFERS]
        if px["failed"]:
            result["proxies_failed"] = px["failed"]
    except Exception as exc:  # noqa: BLE001 — the study is open all the same
        result["proxies_failed"] = [f"the proxies were not brought: {exc}"]
    try:
        models = models_plan(context, graph, path)
        result["models_on_disk"] = len(models["on_disk"])
        result["models_only_in_room"] = len(models["only_in_room"])
        result["models_only_in_room_names"] = [str(i.get("name") or "") for i in models["only_in_room"]]
    except Exception as exc:  # noqa: BLE001 — the count is a courtesy
        result["models_note"] = f"models not counted: {exc}"
    LAST.clear()
    LAST.update(result)
    return result


def _operator_classes():  # pragma: no cover — bpy
    bpy = _bpy()

    class EM_OT_bring_study_models(bpy.types.Operator):
        """Bring into this scene the representation models of the open study that are
        already on this disk (beside the em.json or in em_cache/files), as «Compose a
        .blend from the graph» chooses them. Nothing is downloaded: the files only in
        the room stay «Compose a .blend from the graph» in EMStudio"""
        bl_idname = "em.bring_study_models"
        bl_label = "Bring the models of this study"
        bl_options = {"REGISTER", "UNDO"}

        @classmethod
        def poll(cls, context):
            try:
                return context.scene.em_tools.active_file_index >= 0
            except AttributeError:
                return False

        def execute(self, context):
            try:
                models = models_plan(context)
            except Exception as exc:  # noqa: BLE001
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            # MICRO EMT-I · the sums first (this gesture downloads nothing:
            # what is only in the room comes with Files or Sync)
            try:
                sums = models_sums(models)
                self.report({"INFO"}, sums["line"])
                if sums["files"]:
                    self.report({"INFO"}, "Nothing is downloaded here: «Sync the scene…» or «Download» "
                                          "in Files brings what is only in the room")
            except Exception as exc:  # noqa: BLE001 — the models here come all the same
                print(f"[counts] not counted: {exc}")
            got = bring_models(context, models["on_disk"])
            for line in got["failed"][:6]:
                self.report({"WARNING"}, line)
            for it in models["only_in_room"][:6]:
                self.report({"INFO"}, f"{it.get('name')}: only in the room (Compose a .blend "
                                      f"from the graph, in EMStudio)")
            LAST_MODELS["line"] = models_line(models)
            self.report({"INFO"}, f"Models: {len(got['made'])} brought, {len(got['kept'])} already "
                                  f"here, {len(models['only_in_room'])} only in the room, "
                                  f"{len(got['failed'])} failed")
            return {"FINISHED"}

    return (EM_OT_bring_study_models,)


#: the last count of «Bring the models of this study» (the panel's line)
LAST_MODELS: Dict[str, Any] = {}


def draw_models(layout, context) -> None:  # pragma: no cover — bpy
    """The command in Model Workshop, with the numbers of the last offer (or
    of the last bring) when they are about the active graph."""
    box = layout.box()
    row = box.row()
    row.operator("em.bring_study_models", icon="IMPORT")
    line = ""
    try:
        em_tools = context.scene.em_tools
        active = em_tools.graphml_files[em_tools.active_file_index].name
    except Exception:  # noqa: BLE001
        active = ""
    if LAST.get("accepted") and LAST.get("active") == active:
        d, r = int(LAST.get("models_on_disk") or 0), int(LAST.get("models_only_in_room") or 0)
        line = f"{d} model{'s' if d != 1 else ''} on disk" + (f", {r} only in the room" if r else "")
    elif LAST_MODELS.get("line"):
        line = LAST_MODELS["line"]
    if line:
        sub = box.row()
        sub.scale_y = 0.7
        sub.label(text=line, icon="INFO")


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
