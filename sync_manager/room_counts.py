"""MICRO EMT-I · the counts before a download, and what is here at the opening.

E.D., 28 Dec 2026: who enters a room pays the download once; opening a .blend,
Blender knows what is here and what is only online; before downloading it does
the sums. One row per file BLENDER NEEDS (`needs`: the meshes `materialise` and
the libraries would bring, a tileset as its ghost), never the whole room; from
the rows, one line:

    This room: 9.1 GB · already here: 8.8 GB · to download: 0.3 GB · free on
    the disk: 192 GB

and, when the disk does not hold it, no download but a smaller one proposed
(`AMOUNTS`). «Already here» is in the scene, in a library of versions, or a
file of this computer (`asset_versions.file_here`): what the download itself
looks at before it asks the room.

The rows, the sums and the sentences are plain Python
(`tests/test_room_counts.py`); reading the scene is below, apart.
"""

import json
import os
from typing import Any, Callable, Dict, Iterable, List, Optional

#: kept free on the disk (`room.RESERVE`, the same number: the suite checks)
RESERVE = 10 ** 9
#: what a ghost weighs before it is read (measured on Templu Mare: 0.23 MB)
GHOST_BYTES = 10 ** 6

#: how much to download, from everything down
AMOUNTS = (("ALL", "Everything", "All the files Blender needs"),
           ("LIGHT", "Light levels", "Of a model with levels of detail only the lightest; "
                                     "the rest as it is"),
           ("PROXIES", "Proxies and tileset previews",
            "Only the proxies, and the coarsest level of the tilesets"))
_LABEL = {k: label for k, label, _ in AMOUNTS}

#: the rows as the .blend remembers them (a room's graph is not in the file)
PROP_NEEDS = "em_room_needs"
#: the line of the opening, for the panels (session state)
OPENED: Dict[str, Any] = {}


def human(n: float) -> str:
    """Decimal, as the disk's own window says it."""
    n = float(n or 0)
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.1f} MB"
    return f"{n / 1e3:.0f} kB" if n >= 1e3 else f"{n:.0f} B"


def _digest(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if not text or text.startswith("sha256:") else "sha256:" + text


# ── the rows ────────────────────────────────────────────────────────────────

def needs(graph: Any, summary: Dict[str, Any],
          versions: Callable[[Any, str], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """The files Blender needs of a graph: one row per digest, ``{sha, size,
    name, kind, asset, level, rid, prior}`` (``prior``: the resources it is a
    revision of). ``summary`` is `materialise.plan`'s;
    ``versions(graph, asset)`` the versions that are meshes."""
    out: List[Dict[str, Any]] = []
    seen = set()
    before = {e.edge_source: e.edge_target for e in getattr(graph, "edges", None) or []
              if getattr(e, "edge_type", "") == "was_revision_of"}

    def prior(rid):
        chain: List[str] = []
        while rid in before and before[rid] not in chain:
            rid = before[rid]
            chain.append(rid)
        return chain

    def add(sha, rid, name, kind, asset="", level="", size=None):
        sha = _digest(sha)
        if not sha or sha in seen:
            return
        seen.add(sha)
        if size is None and kind != "ghost":
            data = getattr(graph.find_node_by_id(rid), "data", None)
            size = data.get("size_bytes") if isinstance(data, dict) else None
        out.append({"sha": sha, "rid": str(rid or ""), "name": str(name or ""), "kind": kind,
                    "prior": prior(rid), "asset": asset, "level": str(level or ""),
                    "size": GHOST_BYTES if kind == "ghost" else int(size) if size else None})

    assets = set()
    for r in summary.get("resident") or []:
        asset = str(r.get("asset_id") or "")
        if not asset:
            add(r.get("checksum"), r.get("resource_id"), r.get("name"),
                "ghost" if r.get("ghost") else "proxy" if r.get("kind") == "proxy" else "model")
        elif asset not in assets:
            assets.add(asset)
            for v in versions(graph, asset):
                level = v.get("level") or ("master" if v.get("master") else "")
                if level and str(v.get("residency") or "") != "reference":
                    add(v.get("checksum"), v.get("id"), r.get("name"), "model",
                        asset, level, v.get("size_bytes"))
    return out


def mark(rows: List[Dict[str, Any]], *, held: Iterable[str] = (), ghosts: Iterable[str] = (),
         older: Iterable[tuple] = (), file_here: Callable[[str], str] = lambda sha: ""
         ) -> List[Dict[str, Any]]:
    """Each row's ``where``: ``scene`` (its digest is in the scene or in its
    library; a ghost by its resource), ``disk`` (a file here, with its size),
    or ``""``; and ``changed``: the scene holds other bytes of the same
    resource, of one it revises, or of the same level (``older``:
    ``(resource or asset, level)``)."""
    held, ghosts, older = {_digest(h) for h in held}, set(ghosts), set(older)
    for r in rows:
        r["where"], r["changed"] = "", False
        if r["kind"] == "ghost":
            r["where"] = "scene" if r["rid"] in ghosts else ""
            continue
        if r["sha"] in held:
            r["where"] = "scene"
            continue
        r["changed"] = ((r["asset"], r["level"]) in older if r["asset"] else
                        any((i, "") in older for i in (r["rid"], *r["prior"])))
        path = file_here(r["sha"])
        if path:
            r["where"] = "disk"
            try:
                r["size"] = os.path.getsize(path)
            except OSError:
                pass
    return rows


def weigh(rows: List[Dict[str, Any]], ask: Optional[Callable[[str], Optional[int]]]) -> None:
    """The sizes the graph does not declare, asked of the node (``ask(sha)``).
    A node that does not answer is asked once, not for every file."""
    for r in rows:
        if r["size"] is None and ask is not None:
            try:
                r["size"] = ask(r["sha"])
            except Exception as exc:  # noqa: BLE001 — unknown sizes are said as such
                print(f"[counts] sizes not read from the room: {exc}")
                return


# ── the sums ────────────────────────────────────────────────────────────────

def pick(rows: List[Dict[str, Any]], amount: str = "ALL") -> List[Dict[str, Any]]:
    """The rows still to download for an amount."""
    todo = [r for r in rows if not r["where"]]
    if amount == "PROXIES":
        return [r for r in todo if r["kind"] in ("proxy", "ghost")]
    if amount != "LIGHT":
        return todo
    by_asset: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        if r["asset"]:
            by_asset.setdefault(r["asset"], []).append(r)
    light = set()
    for levels in by_asset.values():
        if any(r["where"] for r in levels):
            continue                         # a level of it is here already
        known = all(r["size"] is not None for r in levels)
        # sizes unknown: `versions_of` goes from the master to the lightest
        light.add(id(min(levels, key=lambda r: r["size"]) if known else levels[-1]))
    return [r for r in todo if not r["asset"] or id(r) in light]


def tally(rows: List[Dict[str, Any]], free: int, amount: str = "ALL") -> Dict[str, Any]:
    """``{total, here, todo, files, ghosts, unknown, free, disk, fits}``;
    ``disk``: what the download writes — a version goes in the cache AND in
    the library of its asset (unless its row says ``library: False``)."""
    def size(rr):
        return sum(r["size"] or 0 for r in rr)
    todo = pick(rows, amount)
    disk = size(todo) + size(r for r in todo if r["asset"] and r.get("library", True))
    return {"total": size(rows), "here": size(r for r in rows if r["where"]), "todo": size(todo),
            "files": len(todo), "ghosts": sum(1 for r in todo if r["kind"] == "ghost"),
            "unknown": sum(1 for r in rows if r["size"] is None), "free": int(free), "disk": disk,
            "fits": not todo or disk + RESERVE <= free}


def line(c: Dict[str, Any], what: str = "This room") -> str:
    """The sums in one line."""
    out = (f"{what}: {human(c['total'])} · already here: {human(c['here'])} · "
           f"to download: {human(c['todo'])} · free on the disk: {human(c['free'])}")
    if c["ghosts"]:
        out += f" · {c['ghosts']} tileset(s) only as a preview (coarsest level)"
    if c["unknown"]:
        out += f" · {c['unknown']} file(s) of unknown size, not counted"
    return out


def proposal(rows: List[Dict[str, Any]], free: int) -> str:
    """The largest amount the disk holds that brings something, or ""."""
    return next((k for k, _l, _d in AMOUNTS
                 if pick(rows, k) and tally(rows, free, k)["fits"]), "")


def refusal(rows: List[Dict[str, Any]], free: int, amount: str = "ALL") -> str:
    """Why this amount is not downloaded, with the smaller one; "" when it fits."""
    c = tally(rows, free, amount)
    if c["fits"]:
        return ""
    less = proposal(rows, free)
    return (f"not enough space on the disk: {human(c['disk'])} to write, {human(free)} free, "
            f"{human(RESERVE)} kept free. "
            + (f"It would hold «{_LABEL[less]}»: {human(tally(rows, free, less)['todo'])}" if less
               else "Free some space first"))


# ── the opening ─────────────────────────────────────────────────────────────

def opening(rows: List[Dict[str, Any]], on_node: Optional[Callable[[str], bool]]) -> Dict[str, Any]:
    """What is here, changed, only online, missing. With no node to ask
    (``on_node`` None, or one that raises) what is not here is missing."""
    out = {"here": 0, "changed": 0, "online": 0, "missing": 0, "asked": on_node is not None}
    for r in rows:
        if r["changed"]:
            out["changed"] += 1
        elif r["where"]:
            out["here"] += 1
        else:
            there = False
            if out["asked"]:
                try:
                    there = bool(on_node(r["sha"].split(":")[-1]))
                except Exception:  # noqa: BLE001 — no network: nothing more is asked
                    out["asked"] = False
            out["online" if there else "missing"] += 1
    return out


def opening_line(c: Dict[str, Any]) -> str:
    text = f"{c['here']} here · {c['changed']} changed · {c['online']} only online"
    if c["missing"]:
        text += f" · {c['missing']} missing" + ("" if c["asked"] else " (room not connected)")
    return text


_KEPT = ("sha", "rid", "name", "kind", "asset", "level", "size", "prior")


def pack(rows: List[Dict[str, Any]]) -> str:
    return json.dumps([[r[k] for k in _KEPT] for r in rows], ensure_ascii=False, separators=(",", ":"))


def unpack(text: Any) -> List[Dict[str, Any]]:
    try:
        return [dict(zip(_KEPT, row, strict=True)) for row in json.loads(str(text or "[]"))]
    except (ValueError, TypeError):
        return []


# ── Blender ─────────────────────────────────────────────────────────────────

def _room_id(context) -> str:  # pragma: no cover — bpy
    from . import operators as ops
    from . import room
    return str(room.room().get("room_id") or ops.saved_room(context).get("room_id") or "")


def _library_digests(path: str, link: bool) -> Dict[str, str]:  # pragma: no cover — bpy
    """``{level: digest}`` of a library. Without ``link`` its meshes are not
    loaded: a level not linked yet is known by its name only (digest "")."""
    import bpy  # type: ignore
    from . import asset_versions as AV
    if link:
        return {lv: _digest(m.get(AV.PROP_DIGEST)) for lv, m in AV.linked_meshes(path).items()}
    out = {str(AV.level_of_mesh_name(n)): "" for n in
           (AV.library_mesh_names(path) if os.path.isfile(path) else []) if AV.level_of_mesh_name(n)}
    lib = AV._library_block(path)
    for m in bpy.data.meshes if lib is not None else []:
        if m.library == lib and m.get(AV.PROP_LEVEL):
            out[str(m[AV.PROP_LEVEL])] = _digest(m.get(AV.PROP_DIGEST))
    return out


def _mark_here(context, graph, rows, link=True) -> List[Dict[str, Any]]:  # pragma: no cover — bpy
    """The rows against this scene, its libraries and this computer's files."""
    from . import asset_versions as AV
    from .scene_check import scene_objects
    objects = scene_objects(context, graph)
    held = {_digest(o["digest"]) for o in objects if o.get("digest")}
    older = {(o["resource_id"], "") for o in objects if o.get("resource_id") and o.get("digest")}
    for asset in {r["asset"] for r in rows if r["asset"]}:
        path = AV.library_abspath(asset, _room_id(context))
        for level, digest in _library_digests(path, link).items():
            if digest:
                held.add(digest)
                older.add((asset, level))
            else:
                held |= {r["sha"] for r in rows if (r["asset"], r["level"]) == (asset, level)}
    return mark(rows, held=held, older=older, file_here=AV.file_here,
                ghosts={o["ghost_of"] for o in objects if o.get("ghost_of")})


def scene_rows(context, graph, summary=None, link=True) -> List[Dict[str, Any]]:  # pragma: no cover — bpy
    """The rows of «Sync the scene», marked (sizes as the graph says them)."""
    from .asset_versions import mesh_versions
    from .materialise import plan
    from .scene_check import keep_resident_from_before, scene_objects
    if summary is None:
        summary = plan(graph)
        keep_resident_from_before(summary, scene_objects(context, graph))
    return _mark_here(context, graph, needs(graph, summary, mesh_versions), link)


def free_here() -> int:  # pragma: no cover — bpy
    from .asset_versions import cache_folder
    from .room import disk_free
    return disk_free(cache_folder())


def sums(rows: List[Dict[str, Any]], amount: str = "ALL", what: str = "This room",
         free: Optional[int] = None) -> Dict[str, Any]:  # pragma: no cover — bpy
    """What a gesture says before it downloads: ``{rows, line, refusal,
    propose, wanted}`` (``wanted``: the digests to bring, None for all)."""
    from . import room
    weigh(rows, room.asset_size if room.is_configured() else None)
    free = free_here() if free is None else free
    said = line(tally(rows, free, amount), what)
    print(f"[counts] {said}")
    return {"rows": rows, "line": said, "refusal": refusal(rows, free, amount),
            "propose": proposal(rows, free), "files": len(pick(rows, amount)),
            "wanted": None if amount == "ALL" else {r["sha"] for r in pick(rows, amount)}}


def unsaved_note() -> str:  # pragma: no cover — bpy
    import bpy  # type: ignore
    return "" if bpy.data.filepath else ("This .blend was never saved: what comes is kept only "
                                         "until Blender closes. Save it first to keep it.")


def draw_sums(layout, s: Dict[str, Any]) -> None:  # pragma: no cover — bpy
    """The line, and the refusal with its proposal, in a dialog."""
    col = layout.column(align=True)
    from .where import wrap
    for i, text in enumerate(wrap(s["line"], 88)):
        col.label(text=text, icon="DISK_DRIVE" if i == 0 else "BLANK1")
    for i, text in enumerate(wrap(s["refusal"], 88) if s["refusal"] else []):
        col.label(text=text[:1].upper() + text[1:] if i == 0 else text,
                  icon="ERROR" if i == 0 else "BLANK1")
    note = unsaved_note()
    if note:
        for i, text in enumerate(wrap(note, 88)):
            col.label(text=text, icon="INFO" if i == 0 else "BLANK1")


def remember(context, rows) -> None:  # pragma: no cover — bpy
    """The rows in the .blend: a room's graph is not saved with it, and the
    next opening counts on these until the room is entered again."""
    context.scene[PROP_NEEDS] = pack(rows)


def at_opening(context, graph=None) -> str:  # pragma: no cover — bpy
    """The line of a .blend that works in a room, for the panels; "" for one
    that does not. It reads, and downloads nothing."""
    from . import file_states
    OPENED.clear()
    if not _room_id(context):
        return ""
    if graph is not None:
        rows = scene_rows(context, graph, link=False)
    else:
        rows = _mark_here(context, None, unpack(context.scene.get(PROP_NEEDS)), link=False)
    if not rows:
        return ""
    known = {_digest(r.get("sha256")).split(":")[-1]: r["state"] in ("on_node", "both")
             for r in (file_states.ULTIMI.get("results") or []) if r.get("sha256")}
    probe = file_states.node_probe()
    c = opening(rows, probe and (lambda h: known[h] if h in known else probe(h)))
    OPENED.update(c, line=opening_line(c))
    print(f"[files] {OPENED['line']}")
    return OPENED["line"]


def draw_opened(layout) -> None:  # pragma: no cover — bpy
    if OPENED.get("line"):
        layout.label(text=OPENED["line"], icon="ERROR" if OPENED["missing"] else "FILE_3D")
