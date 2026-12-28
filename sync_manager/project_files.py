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


def proxy_file(proxies_root: str, unit_name: str,
               code: Optional[str] = None) -> Optional[str]:
    """``<proxies>/<code>/<unit>.glb``, the file the graph's
    ``proxies/<code>/<unit>.glb`` names (MICRO-PX10, E.D. 4 Dec 2026: the
    proxies of a graph sit in a folder named by the graph's CODE, not by the
    em.json's file name, which breaks when the file is renamed; two graphs of
    one folder no longer write over each other's files). A graph with no code
    (or a code that cannot be a folder name): ``<proxies>/<unit>.glb``.
    None for a unit name that cannot be a file name (a separator in it): the
    url and the file would not meet."""
    name = str(unit_name or "")
    #: MICRO-PX11 · the names are cleaned at load and at save (a separator →
    #: «_»): one still holding one was not loaded here — no file for it
    if not name or name in (".", "..") or any(c in name for c in '/\\:*?"<>|'):
        return None
    folder = _code_folder(code)
    if folder:
        return os.path.join(proxies_root, folder, f"{name}.glb")
    return os.path.join(proxies_root, f"{name}.glb")


def _code_folder(code: Optional[str]) -> Optional[str]:
    try:
        from ..proxy_chain import code_folder
    except ImportError:          # loaded alone (the tests)
        from proxy_chain import code_folder  # type: ignore
    return code_folder(code)


def _stamp_safe(name: str) -> str:
    """The name dtcstamp gives a file's stamp and hints (``409171+409172.glb``
    → ``409171_409172.glb``; ``Muro di cinta.glb`` → ``Muro_di_cinta.glb``)."""
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in str(name))


def proxy_siblings(path: str) -> List[str]:
    """The files that travel with a proxy's glb: its stamp, its hints, the
    stamps of its previous bytes (``<glb>.prev-<hash>.stamp.json``) — named
    by the glb's name or by dtcstamp's safe spelling of it."""
    folder, name = os.path.split(path)
    heads = {name + ".", _stamp_safe(name) + "."}
    try:
        return sorted(os.path.join(folder, f) for f in os.listdir(folder)
                      if any(f.startswith(h) for h in heads))
    except OSError:
        return []


def move_proxy_files(src: str, dst: str) -> bool:
    """MICRO-PX10 · a proxy's glb moved from ``src`` to ``dst`` (another
    folder, the same name) with its stamp, hints and previous stamps: the
    bytes and the digests do not change, the hints learn the new place
    (``seen``, as dtcstamp writes it). False when ``dst`` is taken or ``src``
    is not there (nothing moved)."""
    if not os.path.isfile(src) or os.path.exists(dst):
        return False
    siblings = proxy_siblings(src)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.replace(src, dst)
    for sib in siblings:
        target = os.path.join(os.path.dirname(dst), os.path.basename(sib))
        if not os.path.exists(target):
            os.replace(sib, target)
    folder, name = os.path.split(dst)
    _hints_seen(os.path.join(folder, _stamp_safe(name) + ".hints.json"), dst)
    return True


def _hints_seen(hints_path: str, path: str) -> None:
    """The hints of a moved proxy say where its bytes are now."""
    import json
    import time
    if not os.path.isfile(hints_path):
        return
    try:
        with open(hints_path, encoding="utf-8") as fh:
            hints = json.load(fh)
        seen = hints.setdefault("seen", [])
        where = os.path.abspath(path)
        if not any(isinstance(x, dict) and x.get("locator") == where for x in seen):
            seen.append({"locator": where, "kind": "local", "scope": "private",
                         "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        with open(hints_path, "w", encoding="utf-8") as fh:
            json.dump(hints, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    except (OSError, ValueError):
        pass                    # a hint is a hint: the move stands


def recode_plan(proxies_root: str, old: Optional[str], new: str,
                urls: Iterable[str]) -> List[Dict[str, str]]:
    """MICRO-PX10 · what changing a graph's code from ``old`` to ``new`` does
    to its proxy files: each url of the graph under ``proxies/<old>/`` — and
    each flat ``proxies/<unit>.glb`` of the graph, not migrated yet — goes to
    ``proxies/<new>/<unit>.glb``. → ``[{url, new_url, src, dst, state}]``,
    ``state`` ``move`` (the file is there), ``missing`` (only the url
    changes) or ``taken`` (a file is already at the destination: nothing moves,
    the url stays)."""
    folder_new = _code_folder(new)
    folder_old = _code_folder(old)
    base = os.path.dirname(proxies_root)
    out = []
    seen = set()
    for url in urls:
        url = str(url or "")
        if url in seen:          # a revision names the same file as the current
            continue
        seen.add(url)
        parts = url.split("/")
        if not url.endswith(".glb") or parts[0] != PROXIES_BESIDE:
            continue
        if len(parts) == 3 and folder_old and parts[1] == folder_old:
            name = parts[2]
        elif len(parts) == 2:
            name = parts[1]
        else:
            continue
        new_url = (f"{PROXIES_BESIDE}/{folder_new}/{name}" if folder_new
                   else f"{PROXIES_BESIDE}/{name}")
        if new_url == url:
            continue
        src = os.path.join(base, *url.split("/"))
        dst = os.path.join(base, *new_url.split("/"))
        state = ("taken" if os.path.exists(dst) else
                 "move" if os.path.isfile(src) else "missing")
        out.append({"url": url, "new_url": new_url, "src": src, "dst": dst,
                    "state": state})
    return out


def apply_recode(plan: List[Dict[str, str]]) -> Dict[str, List[str]]:
    """The moves of :func:`recode_plan` done. → ``{moved, missing, taken}``
    (urls); the caller rewrites the graph's urls of ``moved`` and ``missing``."""
    out: Dict[str, List[str]] = {"moved": [], "missing": [], "taken": []}
    for step in plan:
        if step["state"] == "move" and move_proxy_files(step["src"], step["dst"]):
            out["moved"].append(step["url"])
        elif step["state"] == "missing":
            out["missing"].append(step["url"])
        else:
            out["taken"].append(step["url"])
    try:                         # the old code's folder, left empty, goes
        for step in plan:
            folder = os.path.dirname(step["src"])
            if os.path.basename(os.path.dirname(folder)) == PROXIES_BESIDE \
                    and os.path.isdir(folder) and not os.listdir(folder):
                os.rmdir(folder)
    except OSError:
        pass
    return out


def valid_code(code: str) -> Optional[str]:
    """MICRO-PX10 · why ``code`` cannot be a graph's code, or None. It names a
    folder (``proxies/<code>/``) and prefixes the objects (``<code>.US1``):
    not empty, no spaces at its ends, nothing a file system refuses."""
    text = str(code or "")
    if not text.strip():
        return "the code is empty"
    if text != text.strip():
        return "the code begins or ends with a space"
    if _code_folder(text) is None:
        return 'the code holds a character a folder name cannot have (/ \\ : * ? " < > |)'
    return None


def renamed_prefix(names: Iterable[str], old: str, new: str) -> List[tuple]:
    """``[(name, new name)]``: the objects named ``<old>.<rest>`` become
    ``<new>.<rest>``; a new name already taken by another object is left out
    (said by the caller)."""
    names = list(names)
    taken = set(names)
    out = []
    if not old or not new or old == new:
        return out
    for name in names:
        if name.startswith(old + "."):
            target = new + name[len(old):]
            if target not in taken:
                out.append((name, target))
    return out


# ── MICRO-PX10 · a space at the ends of a name is a typo ─────────────────────

def trimmed_names(names: Iterable[str]) -> List[tuple]:
    """``[(name, trimmed)]`` for the names with spaces at their ends (E.D.,
    4 Dec 2026: spaces INSIDE a name are allowed by design; a space at the
    end — or at the beginning — is a typo and goes by itself). A trimmed name
    another name already has is left out: two things would become one."""
    names = list(names)
    taken = set(names)
    out = []
    for name in names:
        if not isinstance(name, str):
            continue
        clean = name.strip()
        if clean != name and clean and clean not in taken:
            out.append((name, clean))
            taken.add(clean)
    return out


# ── MICRO-PX11 · the names that become files ─────────────────────────────────

#: the characters a file name cannot hold; a unit's name becomes a file
#: (``proxies/<code>/<unit>.glb``): each becomes ``_`` (E.D., 4 Dec 2026 —
#: what EMStudio and dtcstamp already did). ``=`` and ``+`` stay. The same
#: rule as s3Dgraphy's ``names`` and EMStudio's ``proxy-association.ts``.
FILE_SEPARATORS = '/\\:*?"<>|'


def file_safe(name: str) -> str:
    """``30395/30389`` → ``30395_30389`` (a non-string unchanged)."""
    if not isinstance(name, str):
        return name
    return "".join("_" if c in FILE_SEPARATORS else c for c in name)


def clean_name(name: str) -> str:
    """The name a unit must have: no space at its ends, no separator."""
    return file_safe(name.strip()) if isinstance(name, str) else name


def only_cleaned(a: str, b: str) -> bool:
    """``a`` and ``b`` differ only by the cleaning of a name: «a cleaned name
    is not a revision» (E.D., 4 Dec 2026)."""
    return isinstance(a, str) and isinstance(b, str) and clean_name(a) == clean_name(b)


def unit_renames(names: Iterable[str]) -> Dict[str, Any]:
    """The plan for a list of unit names (s3Dgraphy's ``names.trim_unit_names``
    without a graph): → ``{"rename": [(old, new)], "merge": [(typo, twin)],
    "kept": [(old, clash)]}``. First the spaces at the ends — trimmed, or the
    name goes into its twin without them («the space at the end is always the
    error») —, then the separators, unless the cleaned name is taken."""
    names = [n for n in names if isinstance(n, str)]
    now = {n: n for n in names}                 # original → current
    taken = set(names)
    out: Dict[str, Any] = {"rename": [], "merge": [], "kept": []}
    gone = set()
    for n in names:
        clean = n.strip()
        if clean == n or not clean:
            continue
        if clean in taken and now.get(clean) == clean:
            out["merge"].append((n, clean))
            gone.add(n)
            continue
        if clean in taken:
            continue
        taken.discard(n)
        taken.add(clean)
        now[n] = clean
    for n in names:
        if n in gone:
            continue
        cur = now[n]
        clean = file_safe(cur)
        if clean == cur or not clean.strip("_"):
            continue
        if clean in taken:
            out["kept"].append((n, clean))
            continue
        taken.discard(cur)
        taken.add(clean)
        now[n] = clean
    out["rename"] = [(n, now[n]) for n in names if n not in gone and now[n] != n]
    return out


def glb_same_but_names(old: bytes, new: bytes) -> bool:
    """MICRO-PX11 · the two glb are the same file but for the cleaning of the
    names they carry (a node «BSL.409029 » now «BSL.409029»): the binary
    chunk byte for byte, the JSON equal once every ``name`` is cleaned. Such
    a glb is OVERWRITTEN, not revised (E.D., 4 Dec 2026, «un nome ripulito
    non è una revisione»)."""
    import json
    import struct

    def parts(data):
        if len(data) < 20 or data[:4] != b"glTF" or data[16:20] != b"JSON":
            return None
        n = struct.unpack_from("<I", data, 12)[0]
        return json.loads(data[20:20 + n].decode("utf-8")), data[20 + n:]

    def cleaned(x):
        if isinstance(x, dict):
            return {k: (clean_name(v) if k == "name" else cleaned(v)) for k, v in x.items()}
        if isinstance(x, list):
            return [cleaned(v) for v in x]
        return x

    try:
        a, b = parts(old), parts(new)
    except (ValueError, UnicodeDecodeError):
        return False
    if a is None or b is None or a[1] != b[1] or a[0] == b[0]:
        return False
    return cleaned(a[0]) == cleaned(b[0])


def proxy_objects_cleaned(object_names: Iterable[str], unit_names: Iterable[str],
                          code: Optional[str] = None) -> Dict[str, List[tuple]]:
    """MICRO-PX10 + PX11 · what happens to the objects' names: → ``{"rename":
    [(old, new)], "remove": [(typo, twin)], "kept": [(old, why)]}``.

    - a space at an end goes; when the name without it is another object's,
      that one is the proxy and the spaced object leaves the scene
      (``BSL.409029 `` beside ``BSL.409029``: E.D., «vince il nome senza
      spazio»);
    - a separator becomes ``_`` only for an object that is, so cleaned, the
      proxy of a unit (``<code>.<unit>`` or ``<prefix>.<unit>``): the object
      follows its unit (``BSL.30395/30389`` → ``BSL.30395_30389``); any other
      object of the scene keeps its name (an FBX's ``Body|Mesh``)."""
    names = list(object_names)
    units = [u for u in unit_names if u]
    taken = set(names)
    out: Dict[str, List[tuple]] = {"rename": [], "remove": [], "kept": []}
    for n in names:
        clean = n.strip()
        if clean == n or not clean:
            continue
        if clean in taken:
            out["remove"].append((n, clean))
            continue
        taken.discard(n)
        taken.add(clean)
        out["rename"].append((n, clean))
    current = dict(out["rename"])
    removed = {t for t, _ in out["remove"]}
    for n in names:
        if n in removed:
            continue
        cur = current.get(n, n)
        clean = file_safe(cur)
        if clean == cur:
            continue
        if not unit_for_object(clean, units, code):
            continue
        if clean in taken:
            out["kept"].append((n, f"{clean!r} is another object's"))
            continue
        taken.discard(cur)
        taken.add(clean)
        current[n] = clean
    out["rename"] = [(n, current[n]) for n in names if n in current and current[n] != n]
    return out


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
    from .ghost import is_ghost
    pool = (list(context.selected_objects) if selected_only
            else [o for o in bpy.data.objects if o.type == "MESH"])
    pool = [o for o in pool if not is_ghost(o)]     # EMT-H · never a proxy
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
    from .ghost import refuse
    refuse(obj)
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
                        size: Optional[int] = None,
                        code: Optional[str] = "",
                        overwrite: bool = False) -> Dict[str, Any]:  # pragma: no cover — s3dgraphy
    """The unit's proxy resource names these bytes: url ``proxies/<unit>.glb``
    and their checksum. A resource with no bytes yet takes them; the same
    bytes change nothing; other bytes make a REVISION (``replace_file``), the
    way a resource changes in this ecosystem. → ``{resource_id, state}``.

    MICRO-PX11 · ``overwrite``: the new bytes differ from the old only by a
    cleaned name (:func:`glb_same_but_names`) — the resource takes them in
    place, no revision (state ``renamed``)."""
    from s3dgraphy import api
    from s3dgraphy.room_import.node import sha256_of_file
    from ..proxy_chain import ensure_unit_proxy, migrate_old_proxies, proxy_url
    if migrate:     # MICRO-PX8 · a batch migrates once (write_proxies), not per proxy
        migrate_old_proxies(graph)
    from ..proxy_chain import graph_code
    if code == "":
        code = graph_code(graph)
    got = ensure_unit_proxy(graph, unit_id, unit_name, code=code)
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
    url = proxy_url(unit_name, code)
    old = str(data.get("checksum") or "")
    if old == digest:
        #: MICRO-PX10 · the same bytes in their new folder (proxies/<code>/):
        #: the url follows, the digest stays — not a revision
        if str(data.get("url") or getattr(node, "url", "") or "") != url:
            data["url"] = url
            if hasattr(node, "url"):
                node.url = url
            return {"resource_id": rid, "state": "moved"}
        return {"resource_id": rid, "state": "unchanged"}
    if not old or overwrite:
        data.update(url=url, checksum=digest, media_type="model/gltf-binary")
        if hasattr(node, "url"):
            node.url = url
        try:
            node.set_measures(size_bytes=size)
        except Exception:  # noqa: BLE001
            data["size_bytes"] = size
        return {"resource_id": rid, "state": "renamed" if old else "registered"}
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
        #: MICRO-PX10 · the proxies go to proxies/<code>/
        self.code = _code(graph)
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
        self.out = {"written": [], "revised": [], "renamed": [], "unchanged": [], "skipped": [],
                    "moved": [], "code": self.code or "",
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
        path = proxy_file(self.where["proxies"], unit, self.code)
        if path is None:
            out["failed"].append(f"{unit}: not a file name (a separator: load or save "
                                 f"the graph and it becomes «_»)")
            return
        #: MICRO-PX10 · a glb still in the flat proxies/ (written before the
        #: folders by code: the Basilica's ~1,820) moves under its code the
        #: first time, with its stamp and hints: the same bytes, the same
        #: digest — then it is «already there» below
        flat = proxy_file(self.where["proxies"], unit)
        if flat != path and not os.path.exists(path) and os.path.isfile(flat):
            try:
                if move_proxy_files(flat, path):
                    out["moved"].append(unit)
            except OSError as exc:
                out["failed"].append(f"{unit}: not moved under {self.code}/ ({exc})")
                return
        try:
            data = self.export_bytes(context, obj)
            digest = sha256_of_bytes(data)
            same = same_bytes_on_disk(path, data)
            #: MICRO-PX11 · «a cleaned name is not a revision» (E.D., 4 Dec
            #: 2026): bytes that differ from the file's only by a name cleaned
            #: (the node «BSL.409029 » now «BSL.409029») OVERWRITE it — no
            #: revision in the graph, no previous stamp kept, the stamp written
            #: again
            renamed = False
            if not same and os.path.isfile(path):
                with open(path, "rb") as fh:
                    renamed = glb_same_but_names(fh.read(), data)
            if renamed:
                _drop_stamp(path)
            if not same:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as fh:
                    fh.write(data)
            reg = register_proxy_file(self.graph, unit_id, unit, path, migrate=False,
                                      digest=digest, size=len(data), code=self.code,
                                      overwrite=renamed)
        except Exception as exc:  # noqa: BLE001 — said per proxy
            out["failed"].append(f"{unit}: {exc}")
            return
        out["written"].append(unit)
        out["files"].append({"unit_id": unit_id, "unit_name": unit,
                             "url": relative_url(os.path.dirname(self.where["proxies"]), path),
                             "checksum": digest, "size_bytes": len(data)})
        if reg["state"] == "revised":
            out["revised"].append(unit)
        elif reg["state"] == "renamed" or renamed:
            out["renamed"].append(unit)
        elif reg["state"] in ("unchanged", "moved"):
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


def _drop_stamp(path: str) -> None:  # pragma: no cover — dtcstamp
    """MICRO-PX11 · the stamp beside ``path`` removed: the glb is overwritten
    for a cleaned name, and its stamp is written again — not kept as a
    previous one (``.prev-…``, which a revision keeps)."""
    try:
        from .. import birth_stamp as BS
        target = BS.stamp_path_for(path)
    except Exception:  # noqa: BLE001
        target = path + ".stamp.json"
    for t in {target, path + ".stamp.json"}:
        try:
            if os.path.isfile(t):
                os.remove(t)
        except OSError:
            pass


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


# ── MICRO-PX10 · the graph's code, changed (rarely, and for serious reasons) ──

CODE_WORDS = ("The graph's code is a name chosen once, and changed only for "
              "serious reasons.")


def set_study_code(graph, code: str) -> Optional[str]:  # pragma: no cover — s3dgraphy
    """The study's code becomes ``code`` (the user's: no longer a proposal);
    a graph without a study gets one (``propose_study_code``). The GraphML
    header's code in memory (``attributes['graph_code']``) follows. → the
    previous code."""
    from s3dgraphy import hdto
    old = hdto.study_code(graph)
    study = hdto._role_node(graph, "study")
    if study is None:
        hdto.propose_study_code(graph)
        study = hdto._role_node(graph, "study")
    if study is None:
        raise RuntimeError("the graph has no study to hold its code")
    data = hdto._data(study)
    data["code"] = code
    data.pop("code_proposed", None)
    attrs = getattr(graph, "attributes", None)
    if isinstance(attrs, dict):
        attrs["graph_code"] = code
    return old


def proxy_urls_of(graph) -> List[str]:  # pragma: no cover — s3dgraphy
    """The urls of the graph's ``proxy_model`` resources."""
    out = []
    for n in graph.nodes:
        if getattr(n, "node_type", None) != "resource":
            continue
        d = n.data if isinstance(getattr(n, "data", None), dict) else {}
        if d.get("url_type") == "proxy_model":
            url = d.get("url") or getattr(n, "url", "") or ""
            if url:
                out.append(str(url))
    return out


def rewrite_proxy_urls(graph, mapping: Dict[str, str]) -> int:  # pragma: no cover — s3dgraphy
    """Each ``proxy_model`` resource whose url is a key of ``mapping`` names
    the value (the digest stays: the same bytes in another folder)."""
    n_done = 0
    for n in graph.nodes:
        if getattr(n, "node_type", None) != "resource":
            continue
        d = n.data if isinstance(getattr(n, "data", None), dict) else None
        if d is None or d.get("url_type") != "proxy_model":
            continue
        url = str(d.get("url") or getattr(n, "url", "") or "")
        if url in mapping:
            d["url"] = mapping[url]
            if hasattr(n, "url"):
                n.url = mapping[url]
            n_done += 1
    return n_done


def trim_object_names(objects, unit_names: Iterable[str] = (),
                      code: Optional[str] = None) -> List[tuple]:  # pragma: no cover — bpy
    """MICRO-PX10 + PX11 · the objects' names cleaned
    (:func:`proxy_objects_cleaned`): a space at an end goes (43 ``BSL.xxx ``
    of the Basilica); a spaced object whose name without the space another
    object has leaves the scene — the one without it is the proxy (removed
    for good only when the .blend is saved); a proxy's separator becomes
    ``_`` with its unit's. An object with children is not removed (they
    would jump): kept and said. → ``[(old, new)]`` of the renamed (a removed
    one has new ``None``)."""
    bpy = _bpy()
    by_name = {o.name: o for o in objects}
    plan = proxy_objects_cleaned(list(by_name), unit_names, code)
    done = []
    for typo, twin in plan["remove"]:
        obj = by_name[typo]
        if obj.children:
            print(f"[EM names] {typo!r} kept: {twin!r} is the proxy, but {typo!r} has "
                  f"{len(obj.children)} child object(s)")
            continue
        bpy.data.objects.remove(obj, do_unlink=True)
        done.append((typo, None))
        print(f"[EM names] the object {typo!r} left the scene: {twin!r} is the proxy "
              f"(the space at the end is the error; gone for good when the .blend is saved)")
    renamed = []
    for old, new in plan["rename"]:
        obj = by_name[old]
        obj.name = new
        if obj.name == new:
            renamed.append((old, new))
        else:                     # Blender gave another name: put it back
            obj.name = old
    for old, why in plan["kept"]:
        print(f"[EM names] the object {old!r} keeps its name: {why}")
    if renamed:
        print(f"[EM names] {len(renamed)} object name(s) cleaned (a space at an end, or a "
              f"separator a file cannot hold → «_»): "
              + ", ".join(f"{o!r} → {n!r}" for o, n in renamed[:8])
              + (" …" if len(renamed) > 8 else ""))
    return done + renamed


def _merge_unit(graph, twin, typo) -> Dict[str, int]:  # pragma: no cover — s3dgraphy
    """The unit ``typo`` goes into its ``twin`` (s3Dgraphy's
    ``names._merge_into``, for a wheel without it)."""
    moved = dropped = 0
    have = {(e.edge_source, e.edge_target, e.edge_type) for e in graph.edges
            if twin.node_id in (e.edge_source, e.edge_target)}
    keep = []
    for e in graph.edges:
        if typo.node_id not in (e.edge_source, e.edge_target):
            keep.append(e)
            continue
        src = twin.node_id if e.edge_source == typo.node_id else e.edge_source
        dst = twin.node_id if e.edge_target == typo.node_id else e.edge_target
        if src == dst or (src, dst, e.edge_type) in have:
            dropped += 1
            continue
        e.edge_source, e.edge_target = src, dst
        have.add((src, dst, e.edge_type))
        keep.append(e)
        moved += 1
    graph.edges = keep
    if not getattr(twin, "description", "") and getattr(typo, "description", ""):
        twin.description = typo.description
    graph.nodes = [n for n in graph.nodes if n is not typo]
    try:
        graph.invalidate_indices()
    except AttributeError:
        pass
    return {"moved": moved, "dropped": dropped}


def trim_graph_unit_names(graph) -> Dict[str, List[tuple]]:  # pragma: no cover — s3dgraphy
    """MICRO-PX10 + PX11 · the names of the graph's units cleaned —
    s3Dgraphy's ``names.trim_unit_names`` when the bundled wheel has the PX11
    one (``file_safe``), else here with the same rule. → ``{"renamed":
    [(old, new)], "merged": [(typo id, typo name, twin id)], "kept": [(old,
    clash)]}``."""
    try:
        from s3dgraphy import names as N
        if hasattr(N, "file_safe"):
            got = N.trim_unit_names(graph)
            return {"renamed": [(c["old"], c["new"]) for c in got["trimmed"]],
                    "merged": [(c["id"], c["old"], c["into"]) for c in got.get("merged", [])],
                    "kept": [(c["old"], c["clash"]) for c in got["kept"]]}
    except ImportError:
        pass
    try:
        from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
    except ImportError:
        return {"renamed": [], "merged": [], "kept": []}
    units = [n for n in graph.nodes if isinstance(n, StratigraphicNode)
             and isinstance(getattr(n, "name", None), str)]
    plan = unit_renames([n.name for n in units])
    by_name: Dict[str, Any] = {}
    for n in units:
        by_name.setdefault(n.name, n)
    merged = []
    for typo_name, twin_name in plan["merge"]:
        typo, twin = by_name.get(typo_name), by_name.get(twin_name)
        if typo is None or twin is None or typo is twin:
            continue
        got = _merge_unit(graph, twin, typo)
        merged.append((typo.node_id, typo_name, twin.node_id))
        print(f"[EM names] the unit {typo_name!r} went into its twin {twin_name!r}: "
              f"{got['moved']} relation(s) moved, {got['dropped']} already there")
    new_of = dict(plan["rename"])
    for n in units:
        if n.name in new_of and by_name.get(n.name) is n:
            n.name = new_of[n.name]
    return {"renamed": plan["rename"], "merged": merged, "kept": plan["kept"]}


def trim_names_here(context, graph, *, when: str) -> Dict[str, int]:  # pragma: no cover — bpy
    """MICRO-PX10 + PX11 · at load and at save (``when``): the units' names
    (the graph and the stratigraphic list) and the objects' names cleaned —
    spaces at the ends, separators a file cannot hold → ``_``, a spaced twin
    merged (a unit) or removed (an object) — said only in the log. Spaces
    inside a name stay."""
    units = {"renamed": [], "merged": [], "kept": []}
    objects = []
    try:
        if graph is not None:
            units = trim_graph_unit_names(graph)
            new_of = dict(units["renamed"])
            gone = {m[0] for m in units["merged"]}
            lst = getattr(getattr(context.scene.em_tools, "stratigraphy", None), "units", None)
            if lst is not None:
                for i in range(len(lst) - 1, -1, -1):
                    item = lst[i]
                    if getattr(item, "id_node", None) in gone:
                        lst.remove(i)
                    elif item.name in new_of:
                        item.name = new_of[item.name]
        unit_names = []
        if graph is not None:
            try:
                from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
                unit_names = [n.name for n in graph.nodes if isinstance(n, StratigraphicNode)]
            except ImportError:
                pass
        objects = trim_object_names(list(_bpy().data.objects), unit_names, _code(graph))
    except Exception as exc:  # noqa: BLE001 — never stops a load or a save
        print(f"[EM names] cleaning skipped at {when}: {exc}")
    if units["renamed"]:
        print(f"[EM names] at {when}: {len(units['renamed'])} unit name(s) cleaned (a space "
              f"at an end, or a separator → «_»): "
              + ", ".join(f"{o!r} → {n!r}" for o, n in units["renamed"][:8])
              + (" …" if len(units["renamed"]) > 8 else ""))
    for old, clash in units["kept"]:
        print(f"[EM names] at {when}: the unit {old!r} keeps its name: {clash!r} is another unit's")
    return {"units": len(units["renamed"]), "merged": len(units["merged"]),
            "objects": len(objects)}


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
            code = _code(graph) if graph is not None else None
            folder = (os.path.join(where["proxies"], _code_folder(code))
                      if _code_folder(code) else where["proxies"])
            col.label(text=f"Into {folder}", icon="FILE_FOLDER")
            if _code_folder(code):
                col.label(text=f"(the folder of the graph's code {code}: files still "
                               f"in proxies/ move there the first time)", icon="INFO")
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
                                  + (f"{len(out['renamed'])} overwritten for a cleaned name · "
                                     if out.get("renamed") else "")
                                  + (f"{len(out['moved'])} moved from proxies/ under "
                                     f"{out['code']}/ · " if out.get("moved") else "")
                                  + f"{out['stamped']} stamped · save the graph")
            if out.get("moved"):
                print(f"[EM proxies] {len(out['moved'])} proxy file(s) moved from the "
                      f"flat proxies/ under {out['code']}/ (bytes and digests unchanged)")
            if out.get("renamed"):
                print(f"[EM proxies] {len(out['renamed'])} proxy file(s) overwritten: their "
                      f"bytes differ only by a cleaned name (not a revision, the stamp "
                      f"written again)")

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


    class EM_OT_graph_code_change(bpy.types.Operator):
        """Change the graph's code: a name chosen once, changed only for
        serious reasons. Its proxy folder proxies/<old> becomes
        proxies/<new> and the objects <old>.<unit> become <new>.<unit>"""

        bl_idname = "em.graph_code_change"
        bl_label = "Change the graph's code…"
        bl_options = {"REGISTER", "UNDO"}

        new_code: bpy.props.StringProperty(name="New code")  # type: ignore
        #: the prefix the objects carry now: the graph's code, or another
        #: one (the code already changed in EMStudio: only the objects follow)
        old_prefix: bpy.props.StringProperty(name="Objects now named")  # type: ignore

        @classmethod
        def poll(cls, context):
            return _graph(context) is not None

        def invoke(self, context, event):
            graph = _graph(context)
            code = _code(graph) or ""
            self.new_code = code
            self.old_prefix = code
            return context.window_manager.invoke_props_dialog(
                self, width=520, title="Change the graph's code", confirm_text="Change")

        def _plan(self, context, graph):
            old = _code(graph) or ""
            new = self.new_code
            where = folders_here(context)
            plan = (recode_plan(where["proxies"], old, new, proxy_urls_of(graph))
                    if where is not None and not valid_code(new) else [])
            names = renamed_prefix((o.name for o in bpy.data.objects),
                                   self.old_prefix.strip(), new)
            clash = sum(1 for o in bpy.data.objects
                        if self.old_prefix.strip()
                        and o.name.startswith(self.old_prefix.strip() + ".")) - len(names)
            return old, plan, names, clash

        def draw(self, context):
            col = self.layout.column()
            col.label(text=CODE_WORDS, icon="ERROR")
            graph = _graph(context)
            col.prop(self, "new_code")
            col.prop(self, "old_prefix")
            why = valid_code(self.new_code)
            if why:
                col.label(text=why, icon="CANCEL")
                return
            old, plan, names, clash = self._plan(context, graph)
            col.separator()
            col.label(text="Changing it does two things, here, if you confirm:")
            moves = sum(1 for p in plan if p["state"] == "move")
            taken = sum(1 for p in plan if p["state"] == "taken")
            col.label(text=f"(a) the proxy files: {moves} move to proxies/{self.new_code}/ "
                           f"(digests unchanged), {len(plan) - moves - taken} url(s) only"
                           + (f", {taken} left (a file is already there)" if taken else ""),
                      icon="FILE_FOLDER")
            col.label(text=f"(b) the objects: {len(names)} named {self.old_prefix.strip() or '—'}.<unit> "
                           f"become {self.new_code}.<unit>"
                           + (f" ({clash} left: the new name is taken)" if clash > 0 else ""),
                      icon="OBJECT_DATA")
            col.label(text="Then save the graph (the em.json keeps the code). EMStudio, "
                           "if it has the file open, reads it at its next load.", icon="INFO")

        def execute(self, context):
            graph = _graph(context)
            why = valid_code(self.new_code)
            if why:
                self.report({"ERROR"}, why)
                return {"CANCELLED"}
            old, plan, names, clash = self._plan(context, graph)
            done = apply_recode(plan)
            mapping = {p["url"]: p["new_url"] for p in plan
                       if p["url"] in done["moved"] or p["url"] in done["missing"]}
            urls = rewrite_proxy_urls(graph, mapping)
            for name, target in names:
                obj = bpy.data.objects.get(name)
                if obj is not None:
                    obj.name = target
            previous = old
            if self.new_code != old:
                previous = set_study_code(graph, self.new_code)
                try:
                    row = context.scene.em_tools.graphml_files[context.scene.em_tools.active_file_index]
                    row.graph_code = self.new_code
                except (AttributeError, IndexError):
                    pass
            try:
                from .. import optimizations
                optimizations._proxy_name_cache.clear()
            except Exception:  # noqa: BLE001
                pass
            line = (f"graph code {previous or '—'} → {self.new_code}: "
                    f"{len(done['moved'])} proxy file(s) moved, {urls} url(s) in the graph, "
                    f"{len(names)} object(s) renamed"
                    + (f", {len(done['taken'])} left (destination taken)" if done["taken"] else "")
                    + " · save the graph")
            print(f"[EM code] {line}")
            self.report({"INFO"}, line)
            for area in context.screen.areas if context.screen else ():
                area.tag_redraw()
            return {"FINISHED"}

    return (EM_OT_proxies_write_files, EM_OT_proxies_send_to_emstudio,
            EM_OT_container_write_models, EM_OT_graph_code_change)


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
