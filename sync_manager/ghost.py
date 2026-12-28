"""MICRO EMT-H · the ghost of a Cesium tileset (E.D., 28 Dec 2026, RP1).

MICRO EMT-J (E.D., 28 Dec 2026): for the person it is a «Tileset preview
(coarsest level)», a model that looks like the others; «ghost» stays in the
code only (the mark ``em_ghost``, which keeps it out of every export). Its
heights follow what is declared in EMStudio: see :func:`heights_rule`.

MICRO EMT-K (E.D., 28 Dec 2026): without the EGM2008 grid on this computer the
preview arrives all the same, with the heights of the file, and says that they
are uncertain (``em_height_uncertain``); when the grid is there,
:func:`settle_heights` moves it to the right height and the warning goes.

When Blender takes a representation from the room and finds ONLY a 3D Tiles
tileset, it brings the coarsest level there is — «un ingombro, un fantasma» —
and nothing else. When there are meshes (levels of detail, or one static mesh)
those are used, as before. A tileset is never downloaded whole unless the
person asks for it («Download» on its row in Files).

THE RULE is :func:`choose`, over the records `materialise.plan` lists: per HAT
(the RM, or the container with its members: s3Dgraphy's criterion for two
resources being alternatives of each other), a mesh wins and the tileset is
left; without one, a single tileset record stays, marked ``ghost``.

READING BY PARTS. The node serves ``Range`` on an asset (`room.get_asset_range`).
Two stores answer ``read(path)`` and ``size_of(path)``:

* :class:`Archive` — a ``.3tz``: the tail of the zip, the 3D Tiles index
  (24-byte records sorted by MD5: a digest is uniform, so its place is guessed
  and one block is read, not the whole index), then the member alone;
* :class:`Folder` — a tileset served as single files: the list the room
  importer writes (``members_manifest``), then each file by its own digest.

`detail.read_tileset` would read every nested ``tileset.json`` (377 of them,
58 MB, in TempluMare_2013): :func:`settle` puts a placeholder where one is and
opens only those the plan actually reaches. `detail.light_set` chooses the
tiles; «More detail here» uses the same stores with `detail.refine`.

THE DIGEST. What is read by parts cannot be checked against the sha256 of the
whole file: the object, the row in Files and the log say so. When the tileset
declares a digest per file, each file read is checked.

THE GHOST IS NOT THE MODEL. It carries none of the properties that bind an
object to the graph (`em_asset_sha256`, `em_resource_id`, `em_rm_node_id`,
epochs), only ``em_ghost*``; and every road out (exports, proxies, versions,
publication, upload) asks :func:`is_ghost`.

Pure but for the last section; measured by ``tests/test_ghost.py`` and
``tests/blender_regression_ghost.py``.
"""

import hashlib
import json
import os
import posixpath
import struct
import zlib
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

#: on the object: what it is, in words. THE mark every export looks for.
PROP_GHOST = "em_ghost"
PROP_OF = "em_ghost_of"            # the tileset's resource
PROP_SHA = "em_ghost_sha256"       # the digest that names the tileset (not verified)
PROP_CHECK = "em_ghost_check"      # what was read, and what could be verified

#: EMT-K · its heights were to be converted and the grid was not here: True,
#: the sentence, and where it stands ([lon, lat, height of its centre, of its
#: top], as written in the file), from which it is corrected without its bytes
PROP_UNCERTAIN = "em_height_uncertain"
PROP_WARNING = "em_height_warning"
PROP_AT = "em_height_at"

SAID = "Tileset preview (coarsest level)"
SAID_DETAIL = "Tileset preview (finer level)"
PROP_PLAIN = "em_ghost_untextured"
SAID_PLAIN = "texture in KTX2, which Blender does not read: shape only"
SUFFIX = "·preview"

#: tileset's resource → why its preview was refused, for its card in Files
REFUSED: Dict[str, str] = {}

#: a tileset whose coarsest level alone weighs more than this is not a
#: footprint any more (one level only, or tiles of hundreds of MB): it is not
#: brought by itself
CEILING = 100 * 1024 * 1024

MEDIA_3TZ = "application/vnd.maxar.archive.3tz+zip"
INDEX_NAME = "@3dtilesIndex1@"
SOURCE = "room:"
SRC_3TZ, SRC_TREE = SOURCE + "3tz:", SOURCE + "tree:"

TAIL = 66 * 1024                   # the zip's last records, comment included
FIRST = 32 * 1024                  # the first bytes asked of a member
BLOCK = 2048                       # records of the index read at a time (48 KB)
#: in place of a nested tileset.json that has not been opened
STUB = "#not-opened"


class GhostError(RuntimeError):
    """The ghost cannot be brought; the sentence is for the person."""


class NoGrid(GhostError):
    """The EGM2008 grid is not on this computer."""


def _detail():
    from s3dgraphy.resources import detail
    return detail


def human(n: float) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return ""


def is_ghost(obj: Any) -> bool:
    """The object is (a tile of) a tileset brought by parts, never a model."""
    try:
        return bool(obj is not None and obj.get(PROP_GHOST))
    except Exception:  # noqa: BLE001 — an object that cannot be read is not one
        return False


def refusal(obj: Any) -> str:
    return (f"{getattr(obj, 'name', '?')} is a tileset preview, not the model: it is never "
            f"exported, sent or registered")


def refuse(obj: Any) -> None:
    if is_ghost(obj):
        raise RuntimeError(refusal(obj))


# ── the rule ─────────────────────────────────────────────────────────────────

_ARCHIVES = (".zip", ".7z", ".rar", ".tar", ".gz", ".tgz")
_CLOUDS = (".las", ".laz", ".e57", ".copc")


def _data(node: Any) -> Dict[str, Any]:
    d = getattr(node, "data", None)
    return d if isinstance(d, dict) else {}


def _full(digest: Any) -> str:
    text = str(digest or "").strip().lower()
    bare = text[7:] if text.startswith("sha256:") else text
    return f"sha256:{bare}" if bare else ""


def is_tileset(data: Dict[str, Any]) -> bool:
    from s3dgraphy.resources.alternatives import is_tileset as declared
    return bool(declared(data or {}))


def _is_mesh(data: Dict[str, Any]) -> bool:
    """Something a mesh importer takes. Undeclared is a mesh, as before (a
    room's address has no extension); an archive or a cloud is not."""
    if is_tileset(data):
        return False
    url = str(data.get("url") or "").split("?")[0].lower()
    media = str(data.get("media_type") or "").lower()
    return not (url.endswith(_ARCHIVES + _CLOUDS) or media in ("application/zip", "application/vnd.las",
                                                              "application/vnd.laszip")
                or data.get("packaging") == "archive" or data.get("url_type") == "point_cloud"
                and not url.endswith(".ply"))


def source_of(data: Dict[str, Any]) -> str:
    """How the room serves this tileset by parts: ``room:3tz:<digest>``,
    ``room:tree:<digest of its list of files>``, or "" when it does not."""
    url = str(data.get("url") or "").split("?")[0].lower()
    if data.get("media_type") == MEDIA_3TZ or url.endswith(".3tz"):
        return SRC_3TZ + _full(data.get("checksum")) if data.get("checksum") else ""
    if data.get("members_manifest"):
        return SRC_TREE + _full(data["members_manifest"])
    return ""


def _preference(data: Dict[str, Any]) -> Tuple[int, int]:
    src = source_of(data)
    return (0 if src.startswith(SRC_3TZ) else 1 if src else 2, 0 if data.get("preferred") else 1)


def choose(graph: Any, summary: Dict[str, Any]) -> Dict[str, Any]:
    """The rule, over `geometry_summary`'s records. → the summary with, in
    ``resident``, no tileset but the ones to show as a ghost (``ghost: True``,
    ``ghost_source``), and in ``tilesets_left`` the others, each with why."""
    rows = list(summary.get("resident") or [])
    out = dict(summary)
    out["tilesets_left"] = []

    def data_of(r):
        return _data(graph.find_node_by_id(r.get("resource_id")))

    if not any(is_tileset(data_of(r)) for r in rows):
        return out
    from s3dgraphy.resources.versions import asset_of
    edges = getattr(graph, "edges", None) or []
    container: Dict[str, str] = {}
    members: Dict[str, List[str]] = {}
    hatted, parent = {}, {}
    for e in edges:
        if e.edge_type == "dtc_derived_from":
            parent.setdefault(e.edge_source, e.edge_target)
        elif e.edge_type == "has_linked_resource":
            hatted.setdefault(e.edge_target, e.edge_source)
            hat = graph.find_node_by_id(e.edge_source)
            if getattr(hat, "node_type", "") == "RepresentationModelNodeGroup":
                container.setdefault(e.edge_target, e.edge_source)
        elif e.edge_type == "is_in_representation_model_group":
            members.setdefault(e.edge_target, []).append(e.edge_source)

    def key_of(r):
        if r.get("kind") != "resource":
            return str(r.get("node_id"))
        try:
            asset = asset_of(graph, r["resource_id"])
        except Exception:  # noqa: BLE001 — a fork in the revisions: itself
            asset = r["resource_id"]
        if is_tileset(data_of(r)):
            # a packaging of a tileset, with no model of its own, is the one it
            # derives from (Templu Mare: TempluMare.3tz from TempluMare/)
            seen = set()
            while asset not in hatted and asset in parent and asset not in seen:
                seen.add(asset)
                asset = asset_of(graph, parent[asset])
            if seen:
                return container.get(asset) or hatted.get(asset, asset)
        return container.get(asset, asset)

    keyed = [(key_of(r), r, data_of(r)) for r in rows]
    with_mesh = {k for k, _r, d in keyed if _is_mesh(d)}

    def in_blend(key: str, rid: str) -> bool:
        """The model of this hat lives in the .blend itself."""
        try:
            from .. import resource_governance as governance
        except ImportError:          # loaded by path, outside the package (the suite)
            return False
        ids = {asset_of(graph, rid)} | {e.edge_target for e in edges
                                       if e.edge_type == "has_linked_resource" and e.edge_source == key}
        return any(governance.datablock_object(graph, i) for i in ids)

    def has_mesh(key: str, rid: str, seen=()) -> bool:
        if key in with_mesh:
            return True
        try:
            if in_blend(key, rid):
                return True
        except Exception:  # noqa: BLE001 — a record read as without
            pass
        return any(has_mesh(m, rid, (*seen, key)) for m in members.get(key, []) if m not in seen)

    best: Dict[str, Any] = {}
    for k, r, d in keyed:
        if is_tileset(d) and (k not in best or _preference(d) < _preference(best[k][1])):
            best[k] = (r, d)
    kept = []
    for k, r, d in keyed:
        if not is_tileset(d):
            # beside a tileset with no mesh, its zip is the tileset again
            if _is_mesh(d) or k not in best:
                kept.append(r)
            else:
                out["tilesets_left"].append({**r, "why": "an archive of the tileset"})
            continue
        if has_mesh(k, r["resource_id"]):
            out["tilesets_left"].append({**r, "why": "there are meshes: they are used"})
        elif best[k][0] is not r:
            out["tilesets_left"].append({**r, "why": "another packaging of the same tileset"})
        else:
            row = {x: v for x, v in r.items() if x != "asset_id"}
            row.update(ghost=True, residence="resident", ghost_source=source_of(d),
                       ghost_digests=_digests_beside(rows, data_of, d))
            kept.append(row)
    out["resident"] = kept
    return out


def _digests_beside(rows, data_of, data) -> str:
    """The list of files (with a digest each) of the SAME content served as a
    folder, when the room has it: then the tiles of a .3tz can be checked."""
    want = data.get("content_digest") or {}
    if not isinstance(want, dict) or not want.get("digest") or int(want.get("files") or 0) > 20000:
        return ""
    for r in rows:
        d = data_of(r)
        cd = d.get("content_digest")
        if d.get("members_manifest") and isinstance(cd, dict) and cd.get("digest") == want["digest"]:
            return _full(d["members_manifest"])
    return ""


# ── reading by parts ─────────────────────────────────────────────────────────

def _clean(path: str) -> str:
    """A path inside the tileset, or a refusal: a uri of a downloaded file
    never names a place outside the cache."""
    p = posixpath.normpath(str(path or "").replace("\\", "/"))
    if not p or p.startswith(("/", "../")) or p in ("..", ".") or ":" in p.split("/")[0]:
        raise GhostError(f"the tileset names a file outside itself: {path!r}")
    return p


class _Store:
    """What the two stores share: the counters, the copy in the cache."""
    root = "tileset.json"

    def __init__(self) -> None:
        self.read_bytes = self.requests = self.checked = self.unchecked = 0
        self.whole = 0                       # bytes of the tileset, when known
        self.ceiling: Optional[int] = None
        self.keep = ""                       # a folder: files read stay here
        self.opened: set = set()             # nested tileset.json to open
        self.digests: Dict[str, str] = {}
        self._mem: Dict[str, Optional[bytes]] = {}
        #: the root's transform in the SCENE's frame, when the file's is not
        self.transform: Optional[List[float]] = None
        self.frame: Optional[Dict[str, Any]] = None        # `frame_of` its resource
        self.placed: Any = None              # what it was worked out from
        self.ecef_heights: Any = None        # `ecef_heights_of` its resource
        self.heights = ""                    # how its heights were read, in words
        self.uncertain: Optional[Dict[str, Any]] = None    # `{text, at}`: not converted, no grid

    def _kept(self, path: str) -> str:
        return os.path.join(self.keep, *path.split("/")) if self.keep else ""

    def is_here(self, path: str) -> bool:
        return path in self._mem or bool(self.keep) and os.path.isfile(self._kept(path))

    def _room_for(self, more: int) -> None:
        if self.ceiling is not None and self.read_bytes + more > self.ceiling:
            raise GhostError(f"the coarsest level of this tileset weighs more than {human(self.ceiling)}: it is "
                             f"not brought by itself. «Download» on its row in Files takes the whole tileset")

    def read(self, path: str) -> Optional[bytes]:
        path = _clean(path)
        if path in self._mem:
            return self._mem[path]
        want = self.digests.get(path)
        data = None
        if self.keep and os.path.isfile(self._kept(path)):
            with open(self._kept(path), "rb") as fh:
                data = fh.read()
            if want and _full(hashlib.sha256(data).hexdigest()) != want:
                data = None                  # not the tileset's bytes: read again
        if data is None:
            data = self._fetch(path)
            if data is not None:
                if want and _full(hashlib.sha256(data).hexdigest()) != want:
                    raise GhostError(f"{path}: the bytes are not the ones the tileset declares")
                if want:
                    self.checked += 1
                else:
                    self.unchecked += 1
                if self.keep:
                    dest = self._kept(path)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with open(dest + ".part", "wb") as fh:
                        fh.write(data)
                    os.replace(dest + ".part", dest)
        if path.lower().endswith(".json") or not self.keep:
            self._mem[path] = data
        return data

    def _fetch(self, path: str) -> Optional[bytes]:
        raise NotImplementedError

    def size_of(self, path: str) -> Optional[int]:
        raise NotImplementedError

    def verdict(self) -> str:
        """What was read, what could be checked, how the heights were read."""
        heights = f"; {self.heights}" if self.heights else ""
        of = f" of {human(self.whole)}" if self.whole else ""
        said = f"read in part ({human(self.read_bytes)}{of})"
        if self.checked and not self.unchecked:
            return f"{said}, digest of the whole not verified; {self.checked} file(s) read, each verified{heights}"
        return f"{said}, digest of the file not verified{heights}"


_LFH = struct.Struct("<4sHHHHHIIIHH")
_CDH = struct.Struct("<4sHHHHHHIIIHHHHHII")


def _zip64(extra: bytes, values: List[int]) -> List[int]:
    """The sizes/offset that did not fit 32 bits, from the zip64 extra field."""
    pos = 0
    while pos + 4 <= len(extra):
        tag, ln = struct.unpack_from("<HH", extra, pos)
        if tag == 1:
            at = pos + 4
            for i, v in enumerate(values):
                if v == 0xFFFFFFFF and at + 8 <= pos + 4 + ln:
                    values[i] = struct.unpack_from("<Q", extra, at)[0]
                    at += 8
            break
        pos += 4 + ln
    return values


class Archive(_Store):
    """A ``.3tz`` read by ranges. ``ranged(start, length) → (bytes, total)``;
    a negative ``start`` is the tail of the file."""

    def __init__(self, ranged: Callable[[int, int], Tuple[bytes, int]]) -> None:
        super().__init__()
        self._ranged = ranged
        self._index: Optional[Tuple[int, int]] = None      # (offset, records)
        self._blocks: Dict[int, bytes] = {}
        self._dir: Optional[Dict[str, Tuple[int, int, int, int]]] = None
        self._heads: Dict[str, Optional[Dict[str, Any]]] = {}
        self._cd = (0, 0)
        self._open()

    def _get(self, start: int, length: int) -> bytes:
        if length <= 0:
            return b""
        self._room_for(length)
        data, total = self._ranged(start, length)
        self.read_bytes += len(data)
        self.requests += 1
        self.whole = total or self.whole
        if start >= 0 and len(data) != min(length, max(0, self.whole - start)):
            raise GhostError(f"the room answered {len(data)} bytes where {length} were asked")
        return data

    def _open(self) -> None:
        tail = self._get(-TAIL, TAIL)
        base = self.whole - len(tail)
        at = tail.rfind(b"PK\x05\x06")
        if at < 0 or at + 22 > len(tail):
            raise GhostError("not a .3tz: no end of a zip in its last bytes")
        size, offset = struct.unpack_from("<II", tail, at + 12)
        loc = tail.rfind(b"PK\x06\x07", 0, at)
        if loc >= 0:
            where = struct.unpack_from("<Q", tail, loc + 8)[0]
            end64 = tail[where - base:where - base + 56] if where >= base else self._get(where, 56)
            if end64[:4] == b"PK\x06\x06":
                size, offset = struct.unpack_from("<QQ", end64, 40)
        self._cd = (offset, size)
        # the 3D Tiles index is the LAST record of the central directory
        name = INDEX_NAME.encode()
        p = tail.rfind(name, 0, max(0, offset + size - base)) - _CDH.size
        if p < 0 or tail[p:p + 4] != b"PK\x01\x02":
            return                           # no index: the directory is read
        h = _CDH.unpack_from(tail, p)
        method, csize, usize, nlen, xlen, off = h[4], h[8], h[9], h[10], h[11], h[16]
        extra = tail[p + _CDH.size + nlen:p + _CDH.size + nlen + xlen]
        usize, csize, off = _zip64(extra, [usize, csize, off])
        if nlen != len(name) or method != 0 or csize % 24:
            return
        head = _LFH.unpack(self._get(off, _LFH.size))
        if head[0] != b"PK\x03\x04":
            return
        self._index = (off + _LFH.size + head[9] + head[10], csize // 24)

    def _block(self, b: int) -> bytes:
        if b not in self._blocks:
            start, n = self._index
            first = b * BLOCK
            self._blocks[b] = self._get(start + first * 24, (min(n, first + BLOCK) - first) * 24)
        return self._blocks[b]

    def _offsets(self, path: str) -> List[int]:
        """The members whose name has this MD5 (one, but for a collision)."""
        digest = hashlib.md5(path.encode("utf-8")).digest()
        want = struct.unpack("<QQ", digest)
        n = self._index[1]
        if not n:
            return []
        last = (n - 1) // BLOCK
        b = min(last, int(want[0] / 2 ** 64 * n) // BLOCK)

        def hits(raw):
            return [struct.unpack_from("<Q", raw, i + 16)[0]
                    for i in range(0, len(raw), 24) if raw[i:i + 16] == digest]
        for _step in range(6):
            raw = self._block(b)
            lo, hi = struct.unpack_from("<QQ", raw, 0), struct.unpack_from("<QQ", raw, len(raw) - 24)
            if lo < want < hi:
                return hits(raw)
            if want <= lo and b > 0:         # on the edge a twin may be next door
                got = hits(raw) + hits(self._block(b - 1))
                b -= 1
            elif want >= hi and b < last:
                got = hits(raw) + hits(self._block(b + 1))
                b += 1
            else:
                return hits(raw)
            if got:
                return got
        # not where a sorted index would have it: read it all, once
        return [o for i in range(last + 1) for o in hits(self._block(i))]

    def _directory(self) -> Dict[str, Tuple[int, int, int, int]]:
        """``{name: (offset, size, method, crc)}`` from the central directory:
        for an archive without its index, or headers that do not say sizes."""
        if self._dir is None:
            raw = self._get(*self._cd)
            self._dir, p = {}, 0
            while p + _CDH.size <= len(raw) and raw[p:p + 4] == b"PK\x01\x02":
                h = _CDH.unpack_from(raw, p)
                nlen, xlen, clen = h[10], h[11], h[12]
                name = raw[p + _CDH.size:p + _CDH.size + nlen].decode("utf-8", "replace")
                extra = raw[p + _CDH.size + nlen:p + _CDH.size + nlen + xlen]
                _u, csize, off = _zip64(extra, [h[9], h[8], h[16]])
                self._dir[name] = (off, csize, h[4], h[7])
                p += _CDH.size + nlen + xlen + clen
        return self._dir

    def _head(self, path: str, ask: int) -> Optional[Dict[str, Any]]:
        """Where a member's bytes are, with the first of them when ``ask``ed."""
        got = self._heads.get(path)
        if got is not None and (ask <= 512 or got["raw"]):
            return got
        if path in self._heads and got is None:
            return None
        found = None
        offsets = self._offsets(path) if self._index else \
            [self._directory()[path][0]] if path in self._directory() else []
        for off in offsets:
            raw = self._get(off, min(ask, self.whole - off))
            h = _LFH.unpack_from(raw, 0)
            if h[0] != b"PK\x03\x04":
                raise GhostError(f"{path}: the index points at no file of the archive")
            flags, method, crc, csize, usize, nlen, xlen = h[2], h[3], h[6], h[7], h[8], h[9], h[10]
            body = _LFH.size + nlen + xlen
            if body > len(raw):
                raw += self._get(off + len(raw), body - len(raw))
            if raw[_LFH.size:_LFH.size + nlen].decode("utf-8", "replace") != path:
                continue
            usize, csize = _zip64(raw[_LFH.size + nlen:body], [usize, csize])
            if flags & 8:                    # the sizes are after the bytes
                _o, csize, method, crc = self._directory()[path]
            found = {"at": off + body, "size": csize, "method": method, "crc": crc,
                     "raw": raw[body:body + csize] if ask > 512 else b""}
            break
        self._heads[path] = found
        return found

    def size_of(self, path: str) -> Optional[int]:
        h = self._head(_clean(path), 512)
        return h["size"] if h else None

    def _fetch(self, path: str) -> Optional[bytes]:
        h = self._head(path, FIRST)
        if h is None:
            return None
        raw = h.pop("raw")
        h["raw"] = b""
        data = raw + self._get(h["at"] + len(raw), h["size"] - len(raw))
        if h["method"] == 8:
            data = zlib.decompress(data, -15)
        elif h["method"] == 93:
            try:
                import zstandard  # type: ignore
            except ImportError:
                raise GhostError("the tiles are compressed with Zstandard, which this Blender cannot read")
            data = zstandard.ZstdDecompressor().decompress(data)
        elif h["method"] != 0:
            raise GhostError(f"{path}: compression {h['method']} is not one a .3tz allows")
        if zlib.crc32(data) != h["crc"]:
            raise GhostError(f"{path}: the bytes that arrived are damaged (CRC)")
        return data


class Folder(_Store):
    """A tileset served as single files: ``manifest`` is the list the room
    importer writes (``{entry_point, members: [{path, digest, size_bytes}]}``),
    ``get(digest) → (bytes, media)``."""

    def __init__(self, manifest: Dict[str, Any], get: Callable[[str], Any]) -> None:
        super().__init__()
        self._get = get
        self.root = str(manifest.get("entry_point") or "tileset.json")
        rows = [m for m in manifest.get("members") or [] if m.get("path") and m.get("digest")]
        self.digests = {posixpath.normpath(m["path"]): _full(m["digest"]) for m in rows}
        self._sizes = {posixpath.normpath(m["path"]): m.get("size_bytes") for m in rows}
        self.whole = sum(int(m.get("size_bytes") or 0) for m in rows)

    def size_of(self, path: str) -> Optional[int]:
        return self._sizes.get(_clean(path))

    def _fetch(self, path: str) -> Optional[bytes]:
        if path not in self.digests:
            return None
        self._room_for(int(self._sizes.get(path) or 0))
        data, _media = self._get(self.digests[path])
        self.read_bytes += len(data)
        self.requests += 1
        return data


def manifest_digests(data: bytes) -> Dict[str, str]:
    doc = json.loads(data.decode("utf-8"))
    return {posixpath.normpath(m["path"]): _full(m["digest"])
            for m in doc.get("members") or [] if m.get("path") and m.get("digest")}


def open_source(source: str, *, ranged=None, get=None) -> _Store:
    """The store of a ``room:…`` source; ``ranged(ref, start, length)`` and
    ``get(ref)`` are the room client's unless given."""
    if ranged is None or get is None:
        from . import room
        ranged, get = ranged or room.get_asset_range, get or room.get_asset
    if source.startswith(SRC_3TZ):
        ref = source[len(SRC_3TZ):]
        return Archive(lambda start, length: ranged(ref, start, length))
    if source.startswith(SRC_TREE):
        data, _media = get(source[len(SRC_TREE):])
        store = Folder(json.loads(data.decode("utf-8")), get)
        store.read_bytes += len(data)
        store.requests += 1
        return store
    raise GhostError("the room has only the tileset's entry point, not the list of its files: it cannot be read "
                     "by parts (bring it into the room as a .3tz)")


# ── the tree, opened only where it is needed ────────────────────────────────

def read_tree(store: _Store) -> Dict[str, Any]:
    def load_json(p: str):
        if p != store.root and p not in store.opened and not store.is_here(p):
            return {"root": {"content": {"uri": posixpath.basename(p) + STUB}}}
        b = store.read(p)
        doc = json.loads(b.decode("utf-8-sig")) if b else None
        if p == store.root and doc and store.transform and "root" in doc:
            doc["root"]["transform"] = store.transform
        return doc
    try:
        return _detail().read_tileset(load_json, store.root)
    except ValueError as exc:
        raise GhostError(str(exc)) from exc


def settle(store: _Store, plan: Callable[[Dict[str, Any]], Iterable[str]]) -> Dict[str, Any]:
    """The tree in which ``plan(tree)`` (the ids to load) names tiles only:
    each nested tileset.json it reaches is opened, and the plan asked again."""
    while True:
        tree = read_tree(store)
        ask = {i[:-len(STUB)] for i in plan(tree) if i.endswith(STUB)} - store.opened
        if not ask:
            return tree
        store.opened |= ask


def light(store: _Store) -> Tuple[Dict[str, Any], List[str]]:
    """→ ``(tree, ids)`` of the coarsest level."""
    ls = _detail().light_set
    tree = settle(store, ls)
    return tree, ls(tree)


def refine(store: _Store, cut, area, *, to: Any = "next", ignore_z: bool = False
           ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """«More detail here» over a room's tileset → ``(tree, plan)``."""
    D = _detail()

    def plan(tree):
        return D.refine(tree, cut, area, to=to, ignore_z=ignore_z)
    tree = settle(store, lambda t: plan(t)["load"])
    lost = [i for i in cut if i not in tree["nodes"]]
    if lost:
        raise GhostError("the cache of this tileset was emptied: delete its tiles and Sync, then ask again")
    return tree, plan(tree)


def weight(store: _Store, ids: List[str], sample: int = 48) -> int:
    """≈ the bytes of these tiles, from the sizes of the first ``sample``."""
    sizes = [store.size_of(i) or 0 for i in ids[:sample]]
    return int(sum(sizes) / len(sizes) * len(ids)) if sizes else 0


def lines(objects: Iterable[Any], resource_ids: Iterable[str]) -> List[str]:
    """What the card in Files says of the previews of these resources."""
    ids, out = set(resource_ids), []
    for o in objects:
        if is_ghost(o) and o.get(PROP_OF) in ids:
            text = f"In the scene: {o.get(PROP_GHOST)}"
            warning = str(o.get(PROP_WARNING) or "") if o.get(PROP_UNCERTAIN) else ""
            for line in (text, warning, *str(o.get(PROP_CHECK) or "").split("; ")):
                if warning and line.startswith(HEIGHTS_ARE):
                    continue                 # the warning says it already
                if line and line not in out:
                    out.append(line)
    return out or [f"No tileset preview: {REFUSED[i]}" for i in sorted(ids & set(REFUSED))]


def uncertain_in(objects: Iterable[Any]) -> Dict[str, Tuple[str, str]]:
    """The tileset's resource → ``(name of an object, the warning)``, for the
    previews whose heights could not be converted."""
    out: Dict[str, Tuple[str, str]] = {}
    for o in objects:
        if is_ghost(o) and o.get(PROP_UNCERTAIN):
            out.setdefault(str(o.get(PROP_OF) or ""), (str(getattr(o, "name", "?")), str(o.get(PROP_WARNING) or "")))
    return out


# ── a texture Blender cannot read ────────────────────────────────────────────

def without_ktx2(gltf_path: str) -> Tuple[str, bool]:
    """``(path to import, textures left out)``. Blender's glTF importer refuses
    a whole tile that REQUIRES ``KHR_texture_basisu`` (measured on Templu Mare
    2013 and 2015, Blender 5.2). Its geometry is readable: a second .gltf is
    written beside it, without those textures. Where a texture has a JPEG/PNG
    fallback, the fallback stays."""
    ext = "KHR_texture_basisu"
    with open(gltf_path, encoding="utf-8") as fh:
        js = json.load(fh)
    if ext not in (js.get("extensionsUsed") or []) + (js.get("extensionsRequired") or []):
        return gltf_path, False
    gone = set()
    for i, texture in enumerate(js.get("textures") or []):
        if (texture.get("extensions") or {}).pop(ext, None) is not None and texture.get("source") is None:
            gone.add(i)

    def strip(value):
        if isinstance(value, dict):
            for key in [k for k, v in value.items() if k.lower().endswith("texture")
                        and isinstance(v, dict) and v.get("index") in gone]:
                del value[key]
            for v in value.values():
                strip(v)
    for material in js.get("materials") or []:
        strip(material)
    for key in ("extensionsUsed", "extensionsRequired"):
        left = [e for e in js.pop(key, None) or [] if e != ext]
        if left:
            js[key] = left
    path = gltf_path[:-len(".gltf")] + ".plain.gltf"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(js, fh, separators=(",", ":"))
    return path, bool(gone)


# ── from the Earth to the scene ──────────────────────────────────────────────
#
# Measured on Templu Mare (28 Dec 2026): the root of both large tilesets is in
# geocentric coordinates (EPSG:4978), 4,100 km from the scene's origin. A 3D
# Tiles viewer wants that; Blender needs the CRS of the study minus its shift.

def is_geocentric(point) -> bool:
    return 6.3e6 < sum(float(v) ** 2 for v in point) ** 0.5 < 6.42e6


NO_PROJ = ("the tileset is in Earth coordinates (EPSG:4978) and this Blender has no PROJ to bring it into "
           "the scene's")
GRID = "us_nga_egm08_25.tif"
HEIGHTS = ("ellipsoidal", "orthometric")
HEIGHTS_ARE = "heights: "                   # how the part of the check on the heights begins
UNCERTAIN = "Height uncertain"


def _grid_folders() -> List[str]:
    """Where PROJ's grids are kept: the folders of the environment and of the
    system, and PROJ's own two (the user's is where EMStudio's grid is). PROJ
    looks in its own by itself, but remembers for the whole session that a grid
    was not there (measured, 3.7 and 3.8): one put there while Blender is open
    is found by its path."""
    env = [p for k in ("PROJ_DATA", "PROJ_LIB") for p in (os.environ.get(k) or "").split(os.pathsep) if p]
    try:
        from pyproj import datadir
        env += [datadir.get_user_data_dir(), *datadir.get_data_dir().split(os.pathsep)]
    except Exception:  # noqa: BLE001 — no pyproj, or no folder of its own
        pass
    return env + ["/opt/homebrew/share/proj", "/usr/local/share/proj", "/usr/share/proj"]


def geoid_undulation(lon: float, lat: float) -> Callable[[float, float], float]:
    """→ ``f(lon, lat)``: metres of the EGM2008 geoid above the ellipsoid, from
    the grid on this disk (never the network). The operation is tried at the
    given point: without its grid PROJ answers infinity, or a «ballpark» that
    changes nothing (EMStudio's ``em_gis._geoid_op``, the same caution)."""
    import math
    import warnings
    from pyproj import Transformer
    from pyproj.transformer import TransformerGroup
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")      # «best operation not available»: looked at below
        ops = [t for t in TransformerGroup("EPSG:4979", "EPSG:4326+3855", always_xy=True).transformers
               if "ballpark" not in (t.description or "").lower()]
    for folder in _grid_folders():
        path = os.path.join(folder, GRID)
        if os.path.isfile(path):
            ops.append(f'+proj=pipeline +step +proj=unitconvert +xy_in=deg +xy_out=rad +step +inv '
                       f'+proj=vgridshift +grids="{path}" +multiplier=1 '
                       f'+step +proj=unitconvert +xy_in=rad +xy_out=deg')
    for op in ops:
        try:
            op = Transformer.from_pipeline(op) if isinstance(op, str) else op
            if math.isfinite(op.transform(lon, lat, 0.0)[2]):
                return lambda x, y, op=op: -op.transform(x, y, 0.0)[2]
        except Exception:  # noqa: BLE001 — a grid PROJ cannot open
            continue
    raise NoGrid(f"its heights cannot be converted between ellipsoidal and orthometric: the EGM2008 grid "
                 f"({GRID}) is not on this computer")


def heights_rule(ecef_heights: Any, vertical_reference: Any) -> Tuple[str, str, int]:
    """→ ``(the tileset's heights, the study's, sign)``: what to add to a
    height is ``sign`` × the undulation. As EMStudio reads them: the tileset's
    ``data.ecef_heights`` (not declared = ellipsoidal, the 3D Tiles standard;
    another word is refused, `em_gis.normalise_ecef_heights`) and the study's
    ``data.vertical_reference`` (orthometric unless it says ellipsoidal,
    `georef.ts` ``verticalOf``)."""
    has = str(ecef_heights or "").strip().lower() or "ellipsoidal"
    if has not in HEIGHTS:
        raise GhostError(f"the tileset declares its heights as {ecef_heights!r}: neither «ellipsoidal» nor "
                         f"«orthometric»")
    wants = "ellipsoidal" if vertical_reference == "ellipsoidal" else "orthometric"
    return has, wants, 0 if has == wants else -1 if wants == "orthometric" else 1


def ecef_heights_of(graph, resource_id: str, frame_home: Optional[str] = None) -> Any:
    """``data.ecef_heights`` as EMStudio looks for it (``tilesetEcefHeights``):
    on the node that says the frame, the asset, the resource, then its model."""
    from s3dgraphy.resources.versions import asset_of
    ids = [frame_home, asset_of(graph, resource_id), resource_id]
    try:
        from s3dgraphy.resources.alternatives import hats_of
        ids += hats_of(graph, resource_id)
    except (ImportError, RuntimeError):
        pass
    for i in ids:
        said = _data(graph.find_node_by_id(i)).get("ecef_heights") if i else None
        if said:
            return said
    return None


def scene_projector(values: Dict[str, Any], datum_operation: Optional[str] = None, lift=None
                    ) -> Callable[[float, float, float], Tuple[float, float, float]]:
    """ECEF → the scene: its EPSG, minus the shift, turned by the azimuth
    (``georef_manager.graph_sync.scene_values``). ``lift(lon, lat)`` is added to
    the height (:func:`heights_rule`). ``datum_operation`` is the graph's
    (``EPSG:<code>``, GeoPositionNode); absent, PROJ's best."""
    import math
    try:
        from pyproj import CRS, Transformer
        from pyproj.enums import TransformDirection
    except ImportError as exc:
        raise GhostError(NO_PROJ) from exc
    crs = CRS.from_user_input(int(values["epsg"]))
    geodetic = Transformer.from_crs(4978, 4979, always_xy=True)
    shift = [float(values.get(k) or 0.0) for k in ("shift_x", "shift_y", "shift_z")]
    turn = math.radians(float(values.get("rotation") or 0.0))
    if datum_operation:
        code = str(datum_operation).rsplit(":", 1)[-1]
        op = Transformer.from_pipeline(f"urn:ogc:def:coordinateOperation:EPSG::{code}")
        way = (TransformDirection.INVERSE if "to WGS 84" in str(op.description)
               else TransformDirection.FORWARD)
        flat = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True)

        def grid(lon, lat):
            la, lo = op.transform(lat, lon, direction=way)
            return flat.transform(lo, la)
    else:
        grid = Transformer.from_crs(4326, crs, always_xy=True).transform

    def project(x, y, z):
        lon, lat, h = geodetic.transform(x, y, z)
        e, n = grid(lon, lat)
        e, n = e - shift[0], n - shift[1]
        c, s = math.cos(turn), math.sin(turn)
        out = (c * e - s * n, s * e + c * n, h + (lift(lon, lat) if lift else 0.0) - shift[2])
        if not all(math.isfinite(v) for v in out):
            raise GhostError(f"the tileset is outside the area of EPSG:{values['epsg']}")
        return out
    return project


def local_transform(transform: List[float], centre, project) -> List[float]:
    """``transform`` followed by ``project``, as the affine map that touches it
    at ``centre`` (on a site of hundreds of metres they differ by less than a
    centimetre). Column-major, in doubles: Blender's matrices are 32 bit and
    would lose half a metre on geocentric numbers."""
    c, step = [float(v) for v in centre], 50.0
    cols = []
    for i in range(3):
        a, b = list(c), list(c)
        a[i], b[i] = a[i] + step, b[i] - step
        cols.append([(p - q) / (2 * step) for p, q in zip(project(*a), project(*b))])
    at = project(*c)
    t = [at[k] - sum(cols[i][k] * c[i] for i in range(3)) for k in range(3)]
    return _detail().mat_mul([*cols[0], 0.0, *cols[1], 0.0, *cols[2], 0.0, *t, 1.0], transform)


def place(store: _Store, values: Dict[str, Any], datum_operation: Optional[str] = None,
          frame: Optional[Dict[str, Any]] = None, ecef_heights: Any = None,
          vertical_reference: Any = None) -> None:
    """The root's transform for this scene, when the file's coordinates are the
    Earth's. ``frame`` is the graph's reading of a file written with SHIFTED
    coordinates (`s3dgraphy.geometry.frame`). A tileset in local coordinates
    stays as it is. Earth coordinates: the heights by :func:`heights_rule`; in
    a shifted file they are the project's already."""
    if frame and str(frame.get("crs")) == "EPSG:4978":
        frame = None                         # EMStudio's word for «true Earth coordinates»
    known = json.dumps([values, datum_operation, frame, ecef_heights, vertical_reference],
                       sort_keys=True, default=str)
    if store.placed == known:
        return
    D = _detail()
    raw = store.read(store.root)
    root = (json.loads(raw.decode("utf-8-sig")) if raw else {}).get("root") or {}
    transform = [float(v) for v in root.get("transform") or D.IDENTITY]
    volume = root.get("boundingVolume") or {}
    box = D.volume_aabb(volume, transform)
    centre = [(box[i] + box[i + 3]) / 2 for i in range(3)] if box else D.apply(transform, (0, 0, 0))
    new, said, uncertain = None, "", None
    if is_geocentric(centre):
        if not values.get("epsg"):
            raise GhostError("the tileset is in Earth coordinates and the scene has no EPSG: set the "
                             "georeferencing (Georeferencing panel), then Sync")
        if frame:
            from s3dgraphy.geometry.frame import relocate_transform
            got = relocate_transform(transform, frame, bounding_volume=volume, target={
                "crs": f"EPSG:{values['epsg']}", "shift": [values.get(k) or 0.0 for k in (
                    "shift_x", "shift_y", "shift_z")]})
            if not got.get("ok") or values.get("rotation"):
                raise GhostError(got.get("error") or "a tileset with a shift of its own, in a scene with an "
                                                     "azimuth: not placed")
            new = list(got["transform"])
        else:
            lift, said, uncertain = _heights(transform, volume, centre, ecef_heights, vertical_reference)
            new = local_transform(transform, centre, scene_projector(values, datum_operation, lift))
    store.transform, store.heights, store.placed, store.uncertain = new, said, known, uncertain


def _heights(transform, volume, centre, ecef_heights, vertical_reference):
    """→ ``(lift for scene_projector, the sentence, None)``; without the grid
    ``(None, the sentence, {text, at})``: the heights of the file, as they are."""
    has, wants, sign = heights_rule(ecef_heights, vertical_reference)
    if not sign:
        return None, _as_the_study(has, ecef_heights), None
    try:
        from pyproj import Transformer
    except ImportError as exc:
        raise GhostError(NO_PROJ) from exc
    geodetic = Transformer.from_crs(4978, 4979, always_xy=True)
    lon, lat, h = geodetic.transform(*centre)
    from s3dgraphy.geometry.frame import volume_points
    apply = _detail().apply
    top = max([geodetic.transform(*apply(transform, p))[2] for p in volume_points(volume, 3)] or [h])
    try:
        undulation = geoid_undulation(lon, lat)
    except NoGrid:
        said = (f"{HEIGHTS_ARE}{has}{_declared(ecef_heights)}, not converted to {wants} (EGM2008 grid not found "
                f"on this computer): uncertain, it can be tens of metres off")
        text = (f"{UNCERTAIN}: {has} heights not converted to {wants} (EGM2008 grid not found on this computer). "
                f"It can be tens of metres off (about 44 m at Templu Mare).")
        return None, said, {"text": text, "at": [lon, lat, h, top]}
    said = _converted(has, ecef_heights, wants, sign * undulation(lon, lat), h, top)
    return (lambda x, y: sign * undulation(x, y)), said, None


def _declared(ecef_heights) -> str:
    return "" if ecef_heights else " (not declared)"


def _as_the_study(has, ecef_heights) -> str:
    return f"{HEIGHTS_ARE}{has}{_declared(ecef_heights)}, as the study's"


def _converted(has, ecef_heights, wants, by, h, top) -> str:
    said = f"{HEIGHTS_ARE}{has}{_declared(ecef_heights)} → {wants} (EGM2008, {by:+.1f} m)".replace("-", "−")
    if not ecef_heights and abs(by) > 2 and top + by < 0 <= h:
        # `em_gis`'s doubt: RealityScan can write the project's heights as they are
        said += ", so read it is all under the sea: they may be orthometric, to be declared in EMStudio"
    return said


def settled(at, ecef_heights: Any, vertical_reference: Any) -> Tuple[float, str]:
    """What a preview left at the heights of its file needs now, from what it
    carries (``PROP_AT``): ``(metres to add, the sentence)``. :class:`NoGrid`
    while the grid is not here."""
    has, wants, sign = heights_rule(ecef_heights, vertical_reference)
    if not sign:                             # declared in the meantime: it was right
        return 0.0, _as_the_study(has, ecef_heights)
    lon, lat, h, top = (float(v) for v in at)
    by = sign * geoid_undulation(lon, lat)(lon, lat)
    return by, _converted(has, ecef_heights, wants, by, h, top)


# ── Blender ──────────────────────────────────────────────────────────────────

#: the stores opened in this session, by source
_STORES: Dict[str, _Store] = {}


def cache_root(context) -> str:  # pragma: no cover — bpy
    from .asset_versions import cache_folder
    from .blend_detail import em_folder_of
    return em_folder_of(context) or cache_folder()


def _new_store(source: str) -> _Store:  # pragma: no cover — bpy
    import bpy  # type: ignore
    store = open_source(source)
    store.keep = os.path.join(cache_root(bpy.context), "em_cache", "local", "detail", "room",
                              source.rsplit(":", 1)[-1][:16])
    return store


def store_for(source: str) -> _Store:  # pragma: no cover — bpy
    """The store of a source, its files kept in ``em_cache/local/detail/room/``
    (cache: never stamped, cited or sent)."""
    if source not in _STORES:
        _STORES[source] = _new_store(source)
    _place_here(_STORES[source])
    return _STORES[source]


def _place_here(store: _Store) -> None:  # pragma: no cover — bpy
    """The store in the frame of the open scene: its EPSG and shift, else the
    active graph's; the datum operation and the vertical reference the graph
    declares."""
    import bpy  # type: ignore
    from ..georef_manager import graph_sync
    from .blend_detail import _graph
    graph = _graph(bpy.context)
    node, said = _geo_node(graph)
    georef = getattr(bpy.context.scene, "em_georef", None)
    values = graph_sync.scene_values(georef) if georef is not None else {}
    if not values.get("epsg"):
        values = (graph_sync.pull_from_geonode(graph) if node is not None else None) or {}
    place(store, values, said.get("datum_operation"), store.frame, store.ecef_heights,
          said.get("vertical_reference"))


def _geo_node(graph) -> Tuple[Any, Dict[str, Any]]:  # pragma: no cover — bpy
    """The graph's GeoPositionNode, and what it says."""
    from ..georef_manager import graph_sync
    node = graph_sync.get_geo_node(graph) if graph is not None else None
    return node, _data(node)


def settle_heights(graph, source: str = "") -> List[Dict[str, Any]]:  # pragma: no cover — bpy
    """EMT-K · the previews left at the heights of their file go to the right
    height, when it can be known now (the grid is here, or EMStudio declared
    there is nothing to convert), and lose the warning. They are moved, not
    read again: nothing is asked of the room or of the cache. The others are
    not touched. → ``[{resource, name, source, by}]``."""
    import bpy  # type: ignore
    from mathutils import Matrix
    from s3dgraphy.geometry.frame import frame_of
    todo: Dict[Tuple[str, str], List[Any]] = {}
    for o in bpy.data.objects:
        if is_ghost(o) and o.get(PROP_UNCERTAIN) and o.get(PROP_AT) and not o.library:
            key = (str(o.get(PROP_OF) or ""), str(o.get("em_detail_source") or ""))
            if not source or key[1] == source:
                todo.setdefault(key, []).append(o)
    if not todo or graph is None:
        return []
    vertical = _geo_node(graph)[1].get("vertical_reference")
    out = []
    for (rid, src), objs in todo.items():
        if graph.find_node_by_id(rid) is None:
            continue                         # of another graph: its declarations are not here
        try:
            _frame, home = frame_of(graph, rid)
            by, said = settled(list(objs[0][PROP_AT]), ecef_heights_of(graph, rid, home), vertical)
        except NoGrid:
            continue
        except Exception as exc:  # noqa: BLE001 — it stays marked
            print(f"[tileset preview] {objs[0].name}: its height was not corrected: {exc}")
            continue
        bpy.context.view_layer.update()
        for o in objs:
            if o.parent is None:
                o.location.z += by
            elif o.parent not in objs:
                o.matrix_world = Matrix.Translation((0, 0, by)) @ o.matrix_world
            for prop in (PROP_UNCERTAIN, PROP_WARNING, PROP_AT):
                if prop in o:
                    del o[prop]
            parts = [p for p in str(o.get(PROP_CHECK) or "").split("; ") if p and not p.startswith(HEIGHTS_ARE)]
            o[PROP_CHECK] = "; ".join([*parts, said])
        bpy.context.view_layer.update()
        if src in _STORES:
            _STORES[src].placed = None       # the tiles still to come: placed again, with the grid
        out.append({"resource": rid, "name": objs[0].name, "source": src, "by": by})
        print(f"[tileset preview] {objs[0].name}: height corrected, {said}")
    if out:
        from .windows import note_transition
        for r in out:
            note_transition(settled_line(r))
    return out


def settled_line(row: Dict[str, Any]) -> str:
    return f"{row['name']}: height corrected ({row['by']:+.1f} m), no longer uncertain".replace("-", "−")


def same_heights(source: str) -> None:  # pragma: no cover — bpy
    """Refuses to put tiles at heights not converted beside those of the same
    tileset that are already right (the .blend came from a computer that has
    the grid)."""
    import bpy  # type: ignore
    store = store_for(source)
    if store.uncertain:
        store.placed = None                  # the grid may have come since
        store = store_for(source)
    if store.uncertain and any(
            is_ghost(o) and o.get("em_detail_source") == source and not o.get(PROP_UNCERTAIN)
            for o in bpy.data.objects):
        raise GhostError(f"the tiles in the scene have converted heights, and the EGM2008 grid ({GRID}) is not on "
                         f"this computer: finer tiles would be tens of metres off beside them")


def mark(obj, resource: str, source: str, check: str, said: str = SAID,
         uncertain: Optional[Dict[str, Any]] = None) -> None:
    obj[PROP_GHOST] = said
    obj[PROP_OF] = resource
    obj[PROP_SHA] = source.split(":", 2)[-1]
    obj[PROP_CHECK] = check
    if uncertain:
        obj[PROP_UNCERTAIN] = True
        obj[PROP_WARNING] = uncertain["text"]
        obj[PROP_AT] = uncertain["at"]


def bring(graph, record: Dict[str, Any]) -> Dict[str, Any]:  # pragma: no cover — bpy
    """The ghost of one record of :func:`choose`, in the scene. → ``{objects,
    tiles, read, whole, requests, check}``."""
    import bpy  # type: ignore
    from . import blend_detail as BD
    from . import room
    D, context, source = _detail(), bpy.context, record.get("ghost_source") or ""
    if not source:
        open_source(source)                  # says why it cannot be read by parts
    from s3dgraphy.geometry.frame import frame_of
    rid = str(record.get("resource_id") or "")
    if source not in _STORES:
        _STORES[source] = _new_store(source)
    _STORES[source].frame, home = frame_of(graph, rid)
    _STORES[source].ecef_heights = ecef_heights_of(graph, rid, home)
    if _STORES[source].uncertain:
        _STORES[source].placed = None        # the grid may have come since
    store = store_for(source)
    if record.get("ghost_digests") and not store.digests:
        try:
            store.digests = manifest_digests(room.get_asset(record["ghost_digests"])[0])
        except room.RoomError:               # not there: said as not verified
            pass
    before = (store.read_bytes, store.requests)
    store.ceiling = store.read_bytes + CEILING
    try:
        tree, cut = light(store)
        if not cut:
            raise GhostError("the tileset has no tile to show")
        for tid in cut:
            if store.read(tid) is None:
                raise GhostError(f"{tid} is not in the tileset")
    finally:
        store.ceiling = None
    doc = getattr(BD.document_for_resource(graph, graph.find_node_by_id(rid)), "node_id", "") or ""
    area = tree["nodes"][tree["root"]]["aabb"] or [0, 0, 0, 0, 0, 0]
    recipe = BD.room_recipe(graph, source, document=doc, resource=rid, area=area, level=0)
    made = BD.load_tiles(context, source, cut, D.cache_folder(cache_root(context), recipe),
                         recipe=recipe["key"], document=doc)
    names = []
    check = store.verdict()
    if any(bpy.data.objects[n].get(PROP_PLAIN) for v in made.values() for n in v):
        check += "; " + SAID_PLAIN
    for obj in [bpy.data.objects[n] for v in made.values() for n in v]:
        mark(obj, rid, source, check, uncertain=store.uncertain)
        obj.name = f"{record.get('name') or rid}{SUFFIX}"
        names.append(obj.name)
    if not names:
        raise GhostError("Blender made nothing of the tileset's coarsest tiles")
    if not BD.get_state(context)["kind"]:
        BD.put_state(context, BD.state_of_source(source))     # «More detail here» starts here
    print(f"[tileset preview] {record.get('name') or rid}: {SAID} — {len(cut)} tile(s), {check}")
    return {"objects": names, "tiles": len(cut), "read": store.read_bytes - before[0],
            "requests": store.requests - before[1], "whole": store.whole, "check": check,
            "warning": (store.uncertain or {}).get("text", "")}
