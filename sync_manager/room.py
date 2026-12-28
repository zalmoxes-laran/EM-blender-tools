"""The ROOM as seen from Blender: where the study lives, and where its bytes go.

Until now EMtools was only a **host**: it ran a socket and EMStudio connected to
it. A room (StratiGraph Server, run as a local FCN or as an institutional node) is the
other arrangement — a place that holds the graph AND the object store, that
several people reach at once, and that nobody's laptop has to stay awake for.

This module is what Blender needs to be a **client** of such a place:

* the address of the room and the token to speak to it — held **in memory only**;
* `put_asset`, which publishes bytes into the room's content-addressed store and
  returns the reference the graph will point at (STEP 2, DP-76).

**The token is never written to disk.** Same rule as the AI key: a token on disk
outlives the reason it was issued, gets copied into a backup, and is still valid
when the laptop is sold. It is pasted per session, and a Blender that quits
forgets it — which is the correct amount of memory for a credential.

Only the standard library: this runs inside Blender's Python, where a `pip
install` is somebody else's afternoon.
"""

from __future__ import annotations

import errno
import hashlib
import http.client
import json
import os
import shutil
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple


def _urlopen(request, timeout=None):
    """Every call to a node verifies TLS against what this computer trusts
    (s3Dgraphy's `room_import.trust`: the dev node behind Caddy included),
    with an access renewed before it runs out and said when it cannot be
    (`room_import.access`)."""
    from s3dgraphy.room_import.access import urlopen
    return urlopen(request, timeout=timeout)

#: The room this Blender is talking to, for the length of THIS session.
#: A module-level dict and not a Scene property on purpose: a Scene property is
#: saved inside the .blend, and the token must not be.
_session: Dict[str, Optional[str]] = {"base_url": None, "room_id": None,
                                      "token": None}

#: What we upload as, when the caller does not say. glTF-binary is the canonical
#: published form (what Heriverse/ATON read) — the .blend stays the workshop.
GLTF_MEDIA_TYPE = "model/gltf-binary"


#: The one error of a talk with a node — the SAME class the room importer
#: raises (s3Dgraphy, `room_import.errors`, moved there on 15 Oct 2026), so a
#: `status` read here is the one the node answered there.
from s3dgraphy.room_import.errors import RoomError  # noqa: E402


# ── the session ──────────────────────────────────────────────────────────────

def set_room(base_url: Optional[str], room_id: Optional[str],
             token: Optional[str] = None) -> None:
    """Point this Blender at a room. `token` stays in memory, never on disk."""
    _session["base_url"] = (base_url or "").rstrip("/") or None
    _session["room_id"] = (room_id or "").strip() or None
    if token is not None:
        _session["token"] = token.strip() or None
        if _session["token"] and _session["base_url"]:
            from s3dgraphy.room_import import access
            # a token that came another way is known by its node, so its
            # expiry can be said as one; a signed-in one is already known
            access.adopt(_session["base_url"], _session["token"])


def forget_token() -> None:
    """Drop the credential without leaving the room configured.

    Worth having as its own gesture: "I am done for today" should not require
    re-typing an address, and a token that outlives the session by accident is
    exactly what this module exists to prevent.
    """
    _session["token"] = None
    from s3dgraphy.room_import import access
    access.forget(_session["base_url"])


#: What the sentence of an expired access tells the person to do, here.
SIGN_IN_HINT = "sign in again (EM ▸ Mode ▸ Sign in again)"


def _follow(base: str, token: str) -> None:
    """After a renewal (s3Dgraphy's `access.ON_RENEWED`): the REST session and
    the per-graph rooms that held the old token of `base` carry the new one.
    Was `access._follow` in EM Tools' own copy of the module, which reached
    into these two; the copy moved to s3Dgraphy and the reach became a hook."""
    from s3dgraphy.room_import import access
    if _session.get("token") and access._lineage.get(_session["token"]) == base:
        _session["token"] = token
    try:
        from . import room_session
    except Exception:  # noqa: BLE001 — no bpy (the suite)
        return
    for where in room_session._where.values():
        if where.get("token") and access._lineage.get(where["token"]) == base:
            where["token"] = token


def register_access() -> None:
    """At the add-on's registration: EM Tools follows the renewals and says
    where to sign in again. Idempotent (a reload registers twice)."""
    from s3dgraphy.room_import import access
    access.SIGN_IN_HINT = SIGN_IN_HINT
    if _follow not in access.ON_RENEWED:
        access.ON_RENEWED.append(_follow)


def unregister_access() -> None:
    from s3dgraphy.room_import import access
    while _follow in access.ON_RENEWED:
        access.ON_RENEWED.remove(_follow)


def room() -> Dict[str, Optional[str]]:
    """The room configuration, WITHOUT the token.

    The token is deliberately absent from anything that can be printed, logged
    or sent in a `host_info`: a credential that travels in a status message is a
    credential that ends up in somebody's screenshot.
    """
    return {"base_url": _session["base_url"], "room_id": _session["room_id"],
            "has_token": bool(_session["token"])}


def is_configured() -> bool:
    return bool(_session["base_url"] and _session["room_id"])


#: base → the public base that node declares ("" when it declares none)
_PUBLIC: Dict[str, str] = {}


def public_base(timeout: float = 5.0) -> str:
    """The address the node DECLARES as the one another machine reaches
    (`GET /v1/node` → `public_base`, set with `EM_PUBLIC_BASE`). Asked once per
    node; any doubt is "" — the caller then uses the room's own base. Never a
    guess: a node that names no public address has none to give."""
    base = _session["base_url"]
    if not base:
        return ""
    if base not in _PUBLIC:
        found = ""
        try:
            request = urllib.request.Request(f"{base}/v1/node", method="GET")
            with _urlopen(request, timeout=timeout) as response:
                found = str((json.loads(response.read().decode("utf-8")) or {})
                            .get("public_base") or "").strip().rstrip("/")
        except Exception:  # noqa: BLE001 — an older node, or none answering
            found = ""
        _PUBLIC[base] = found
    return _PUBLIC[base]


def ws_url(path: str = "ws") -> str:
    """The room's WebSocket address (STEP 3 joins here).

    Derived from the same base as the REST calls rather than configured twice:
    two addresses that must agree are two addresses that will one day disagree.
    """
    if not is_configured():
        raise RoomError("no room configured: set the room address and id first")
    base = str(_session["base_url"])
    scheme = "wss" if base.startswith("https://") else "ws"
    rest = base.split("://", 1)[1] if "://" in base else base
    return f"{scheme}://{rest}/v1/rooms/{_session['room_id']}/{path}"


def _auth_headers() -> Dict[str, str]:
    token = _session["token"]
    if not token:
        raise RoomError("no token for this room: paste one for this session "
                        "(it is kept in memory only)")
    return {"Authorization": f"Bearer {token}"}


# ── the assets ───────────────────────────────────────────────────────────────

def content_id(data: bytes) -> str:
    """`sha256:<hex>` — the name the bytes will have in the store, computed HERE.

    Computed on this side as well as on the server's so the graph can record a
    checksum the uploader verified, not one it was told. The two must agree, and
    :func:`put_asset` says so out loud when they do not.
    """
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def put_asset(data: bytes, media_type: str = GLTF_MEDIA_TYPE,
              timeout: float = 60.0) -> Dict[str, Any]:
    """Publish bytes into the room's store; return `{ref, url, sha256, …}`.

    The store is content-addressed, so this is idempotent by construction:
    uploading the same model twice is one object, and the second answer says
    `created: false` rather than inventing a second asset.
    """
    if not is_configured():
        raise RoomError("no room configured: set the room address and id first")
    local = content_id(data)
    base, room_id = _session["base_url"], _session["room_id"]
    # X2 · asked first: bytes the room already holds are not sent again, and the
    # answer says so (`already`) — «uploaded 66 (0 B)» counted as uploads models
    # that never travelled
    if _room_has(local):
        _keep_here(local, data, media_type)
        return {"ref": local, "sha256": local, "size": len(data),
                "media_type": media_type, "created": False, "already": True,
                "author": None, "url": asset_url(local)}
    url = (f"{base}/v1/rooms/{urllib.parse.quote(str(room_id))}/asset"
           f"?media_type={urllib.parse.quote(media_type)}")
    request = urllib.request.Request(url, data=data, method="PUT",
                                     headers={"Content-Type": media_type,
                                              **_auth_headers()})
    try:
        with _urlopen(request, timeout=timeout) as response:
            info = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:                     # noqa: PERF203
        detail = exc.read().decode("utf-8", "replace")[:200]
        raise RoomError(f"the room refused the upload ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise RoomError(f"could not reach the room at {base}: {exc.reason}") from exc

    if info.get("ref") != local:
        # the store names an object by its content: a disagreement means the
        # bytes that arrived are not the bytes we sent, and publishing a
        # checksum we cannot stand behind is worse than failing
        raise RoomError(f"the room stored a different digest ({info.get('ref')}) "
                        f"than the bytes we sent ({local})")
    info["url"] = asset_url(info["ref"])
    info["already"] = not info.get("created", True)
    _keep_here(local, data, media_type)
    return info


def _keep_here(ref: str, data: bytes, media_type: str) -> None:
    """MICRO-CACHE-E-RIGA · bytes sent from here stay here: the cache keeps
    them by their digest (`asset_versions.keep_sent`), so the files say
    «Here and on the node» and offer no Download of what was just sent."""
    try:
        from .asset_versions import keep_sent
    except ImportError:          # loaded by path, outside the package (the suite)
        return
    keep_sent(ref, data=data, ext=".glb" if media_type == GLTF_MEDIA_TYPE else "")


def _room_has(ref: str, timeout: float = 30.0) -> bool:
    """`HEAD` of the asset: True when the room holds it. Any doubt is False —
    the PUT that follows is idempotent, so asking wrong costs one upload."""
    request = urllib.request.Request(asset_url(ref), method="HEAD",
                                     headers=_auth_headers())
    try:
        with _urlopen(request, timeout=timeout):
            return True
    except RoomError:
        raise                    # an access that ran out: said, not guessed
    except Exception:  # noqa: BLE001 — 404, or a node that does not answer HEAD
        return False


def asset_url(ref: str) -> str:
    """The fetchable address of a stored asset — what the ResourceNode records."""
    if not is_configured():
        raise RoomError("no room configured: set the room address and id first")
    return (f"{_session['base_url']}/v1/rooms/"
            f"{urllib.parse.quote(str(_session['room_id']))}/asset/"
            f"{urllib.parse.quote(ref, safe=':')}")


def get_asset(ref: str, timeout: float = 60.0) -> Tuple[bytes, str]:
    """Fetch a stored asset; returns `(bytes, media_type)`, digest verified.

    The whole asset in memory: for the small ones (a list of files, a tile). A
    model goes to the disk as it comes: :func:`download_asset`.

    Verified on arrival for the same reason the upload is: a content address you
    do not check is just a URL with a long name.
    """
    request = urllib.request.Request(asset_url(ref), method="GET",
                                     headers=_auth_headers())
    try:
        with _urlopen(request, timeout=timeout) as response:
            data = response.read()
            media = response.headers.get("Content-Type") or "application/octet-stream"
    except urllib.error.HTTPError as exc:
        raise _no_asset(exc, ref) from exc
    except urllib.error.URLError as exc:
        raise RoomError(f"could not reach the room: {exc.reason}") from exc
    if content_id(data) != ref:
        raise RoomError(f"the asset {ref} does not hash to its own reference — "
                        f"do not use these bytes")
    return data, media


#: what a download never eats: the disk keeps at least this much free
RESERVE = 10 ** 9
_BLOCK = 1 << 20

#: digest → size, as the node said it (the bytes of a digest never change)
_SIZES: Dict[str, int] = {}


class NoSpace(RoomError):
    """The disk does not hold this file: nothing of it was written."""


def disk_free(path: str) -> int:
    """The free bytes of the disk where `path` is, or will be."""
    folder = os.path.abspath(path or ".")
    while not os.path.isdir(folder) and os.path.dirname(folder) != folder:
        folder = os.path.dirname(folder)
    return shutil.disk_usage(folder).free


def asset_size(ref: str, timeout: float = 20.0) -> Optional[int]:
    """The size of a stored asset (`HEAD`), remembered. None when the node does
    not say it; a node that does not answer at all RAISES."""
    if ref not in _SIZES:
        request = urllib.request.Request(asset_url(ref), method="HEAD",
                                         headers=_auth_headers())
        try:
            with _urlopen(request, timeout=timeout) as response:
                said = str(response.headers.get("Content-Length") or "")
        except urllib.error.HTTPError:
            return None
        except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
            raise RoomError(f"could not reach the room: {exc}") from exc
        if not said.isdigit():
            return None
        _SIZES[ref] = int(said)
    return _SIZES[ref]


def file_id(path: str) -> str:
    """`sha256:<hex>` of a file, read by blocks."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(_BLOCK), b""):
            h.update(block)
    return f"sha256:{h.hexdigest()}"


def part_path(ref: str, dest: str) -> str:
    """Where the bytes of a download wait until they are whole: beside `dest`,
    `.part-<hex>`. Not `<hex>.glb.part`: the resolver takes every
    `<hex>.<anything>` of the cache for the file itself."""
    return os.path.join(os.path.dirname(dest), f".part-{ref.split(':')[-1]}")


def _size_of(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _drop(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def download_asset(ref: str, dest: str, timeout: float = 600.0,
                   attempts: int = 4) -> Tuple[str, str]:
    """A stored asset into the file `dest`, block by block; returns
    `(dest, media_type)`.

    The bytes wait in :func:`part_path`. A connection that falls goes on from
    there (HTTP `Range`), in this call or at the next one; a node that ignores
    `Range` answers 200, and the file starts again. The digest is verified on
    the WHOLE file at the end, and only then does it take its name. A file the
    disk does not hold (:data:`RESERVE` kept free) is refused before writing.
    ``timeout`` is long: the node reads a big file whole before its first byte.
    """
    part, media = part_path(ref, dest), ""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    older = _size_of(part) > 0               # bytes of another time, not checked yet
    while True:
        have = _size_of(part)
        request = urllib.request.Request(asset_url(ref), method="GET", headers={
            **_auth_headers(), **({"Range": f"bytes={have}-"} if have else {})})
        try:
            with _urlopen(request, timeout=timeout) as response:
                media = response.headers.get("Content-Type") or "application/octet-stream"
                span = str(response.headers.get("Content-Range") or "")
                goes_on = bool(have) and response.status == 206 \
                    and span.startswith(f"bytes {have}-")
                if response.status == 206 and not goes_on:
                    raise RoomError(f"the room answered {ref} with other bytes than asked ({span})")
                start = have if goes_on else 0
                said = str(response.headers.get("Content-Length") or "")
                total = start + int(said) if said.isdigit() else None
                # what restarts from zero gives its old bytes back
                room_left = disk_free(dest) + (have - start) - RESERVE
                if total is not None and total - start > room_left:
                    raise NoSpace(f"not enough space on the disk: {(total - start) / 1e9:.2f} GB to "
                                  f"write, {disk_free(dest) / 1e9:.2f} GB free "
                                  f"({RESERVE / 1e9:.0f} GB are kept free)")
                with open(part, "ab" if goes_on else "wb") as fh:
                    for block in iter(lambda: response.read(_BLOCK), b""):
                        fh.write(block)
            if total is not None and _size_of(part) < total:
                raise ConnectionError(f"{_size_of(part)} of {total} bytes arrived")
        except urllib.error.HTTPError as exc:
            if not (exc.code == 416 and have):
                raise _no_asset(exc, ref) from exc
            # nothing after `have`: the part is whole, or it is not this file
        except RoomError:
            raise
        except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
            if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT):
                _drop(part)
                raise NoSpace("the disk filled up during the download: what had "
                              "arrived of this file was removed") from exc
            attempts -= 1
            now = _size_of(part)
            if attempts > 0 and now > have:
                continue                     # it moved: go on from there
            raise RoomError(
                (f"the download stopped at {now / 1e6:.1f} MB ({exc}): the next one "
                 f"goes on from there") if now else
                f"could not reach the room: {getattr(exc, 'reason', exc)}") from exc
        if file_id(part) == ref:
            os.replace(part, dest)
            return dest, media
        _drop(part)
        if not older:
            raise RoomError(f"the asset {ref} does not hash to its own reference — "
                            f"do not use these bytes")
        older = False                        # the old part was wrong: once more, from zero


def _no_asset(exc: urllib.error.HTTPError, ref: str) -> RoomError:
    # The status travels with the sentence: 403 here is the EMBARGO GATE,
    # not a missing file, and the consumer (materialise.py) has to be able
    # to say so. Same words as before for 404 and the rest.
    if exc.code == 403:
        message = (f"the room will not serve {ref} to this token (403): "
                   f"an embargo, or a role below editor")
    elif exc.code == 401:
        message = f"the room did not accept the token (401) for {ref}"
    else:
        message = f"the room has no asset {ref} ({exc.code})"
    return RoomError(message, status=exc.code)


def get_asset_range(ref: str, start: int, length: int,
                    timeout: float = 60.0) -> Tuple[bytes, int]:
    """`length` bytes of a stored asset from `start` — or its last `-start`
    bytes when `start` is negative. Returns `(bytes, size of the whole asset)`.

    HTTP `Range`, the one interval the node reads (`_byte_range`). The digest
    names the WHOLE file, so nothing here can verify it: whoever reads by parts
    says so (`ghost.py`). A node that ignores `Range` answers 200 with
    everything: that answer is refused BEFORE its body is read — reading by
    parts exists not to download the file whole.
    """
    span = f"bytes={start}-{start + length - 1}" if start >= 0 else f"bytes={start}"
    request = urllib.request.Request(asset_url(ref), method="GET",
                                     headers={**_auth_headers(), "Range": span})
    try:
        with _urlopen(request, timeout=timeout) as response:
            said = str(response.headers.get("Content-Range") or "")
            if response.status != 206 or "/" not in said:
                raise RoomError(f"this node does not serve {ref} by parts "
                                f"(HTTP {response.status} to a Range)")
            data = response.read()
    except urllib.error.HTTPError as exc:
        raise _no_asset(exc, ref) from exc
    except urllib.error.URLError as exc:
        raise RoomError(f"could not reach the room: {exc.reason}") from exc
    total = said.rsplit("/", 1)[-1]
    return data, int(total) if total.isdigit() else 0


# ── the .blend safety archive (opaque snapshots, on demand) ──────────────────
#
# A DIFFERENT thing from `put_asset` above, and the difference is the whole
# design. An asset is PUBLISHED: content-addressed, citable, served under the
# rights the graph declares — the glTF of record. A `.blend` snapshot is KEPT:
# opaque, in the room's backup namespace, readable only by the person who kept
# it, cited by nothing.
#
# What this is NOT: it is not versioning of the shared data (em.json and the
# glTF are already content-addressed — the version IS the hash and the history
# IS the DTC), and it is not a save hook. Somebody decides "keep this one".

#: What an opaque snapshot is stored as. Generic on purpose.
BLEND_MEDIA_TYPE = "application/x-blender"


def _room_path(path: str) -> str:
    if not is_configured():
        raise RoomError("no room configured: set the room address and id first")
    return (f"{_session['base_url']}/v1/rooms/"
            f"{urllib.parse.quote(str(_session['room_id']))}/{path}")


def _room_json(url: str, *, method: str = "GET", data: Optional[bytes] = None,
               content_type: Optional[str] = None,
               timeout: float = 120.0) -> Any:
    """One JSON call to the room, with the sentence a user can act on.

    The timeout is generous because a `.blend` is not a thumbnail: a snapshot of
    a reconstruction phase is hundreds of megabytes, and an upload that gave up
    at 60 s would be a backup that silently never happened.
    """
    headers = dict(_auth_headers())
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(url, data=data, method=method,
                                     headers=headers)
    try:
        with _urlopen(request, timeout=timeout) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RoomError(f"the room refused ({exc.code}): {detail}",
                        status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise RoomError(f"could not reach the room: {exc.reason}") from exc
    return json.loads(body.decode("utf-8")) if body else None


def put_blend_backup(data: bytes, *, label: str = "", filename: str = "",
                     timeout: float = 600.0) -> Dict[str, Any]:
    """Keep these bytes as an opaque snapshot; return the room's record.

    Idempotent by content, and the answer says so: archiving an unchanged
    `.blend` returns `created: false` and does **not** make a second snapshot.
    The digest is computed here as well, and a disagreement is an error rather
    than a shrug — a backup you cannot verify is a copy you hope exists.
    """
    local = hashlib.sha256(data).hexdigest()
    query = urllib.parse.urlencode({"label": label, "filename": filename})
    record = _room_json(f"{_room_path('blend-backup')}?{query}", method="PUT",
                        data=data, content_type=BLEND_MEDIA_TYPE,
                        timeout=timeout)
    if not isinstance(record, dict) or record.get("sha256") != local:
        raise RoomError(f"the room stored a different digest "
                        f"({(record or {}).get('sha256')}) than the bytes we "
                        f"sent ({local})")
    return record


def list_blend_backups(timeout: float = 30.0) -> List[Dict[str, Any]]:
    """The snapshots THIS identity kept in this room, newest first.

    Only your own — the room's register is per author. Being an editor is what
    let you archive; somebody else's work in progress is not yours to read.
    """
    answer = _room_json(_room_path("blend-backups"), timeout=timeout)
    return list(answer or [])


def get_blend_backup(sha256: str, timeout: float = 600.0) -> bytes:
    """The exact bytes back, digest verified on arrival."""
    wanted = str(sha256).strip().lower()
    url = _room_path(f"blend-backup/{urllib.parse.quote(wanted)}")
    request = urllib.request.Request(url, method="GET", headers=_auth_headers())
    try:
        with _urlopen(request, timeout=timeout) as response:
            data = response.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise RoomError(f"no snapshot {wanted[:12]}… kept by you in this "
                            f"room", status=404) from exc
        raise RoomError(f"the room refused ({exc.code})", status=exc.code) from exc
    except urllib.error.URLError as exc:
        raise RoomError(f"could not reach the room: {exc.reason}") from exc
    got = hashlib.sha256(data).hexdigest()
    if got != wanted:
        # The name IS the content: a mismatch means these are not the bytes that
        # were kept, and restoring them over anything would be the actual damage.
        raise RoomError(f"the restored bytes hash to {got[:12]}…, not "
                        f"{wanted[:12]}… — refusing to hand back a snapshot "
                        f"that does not verify")
    return data
