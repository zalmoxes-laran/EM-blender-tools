"""DP-76, the consuming half: the geometry the room describes, IN THIS SCENE.

Until now the two halves were uneven. A model could go UP — export the mesh,
publish the bytes into the room's store, record the genesis (`promote_model`,
STEP 2) — but nothing came DOWN: joining a room adopted the document and left
the 3D behind, which the adopt operator said out loud and this module is the
answer to.

What it does is deliberately small: **it consumes what the graph already
references.** It creates no RM, hats nothing, invents no epoch. The graph
already says "this epoch has a model, and the model's bytes are that sha256";
this fetches those bytes and puts them in the scene, bound the way the graph
says. Authoring geometry is a different act with its own verbs
(`create_proxy_for_unit`, `import_geometry`) — and mixing the two would make
"look at what the room has" capable of changing the room.

Three rules, and each is a line somebody could have crossed:

* **resident only.** The list comes from `s3dgraphy.api.store_backed_geometry`,
  which excludes `reference` resources: their bytes are on somebody's NAS,
  outside StratiGraph Server, and a path from another machine is not something to hand a
  mesh importer. They are left exactly as they are, and counted in the report so
  the number on screen is not silently the smaller half;
* **the gate is the server's, and a refusal is a SENTENCE.** An embargoed asset
  answers 403 to a viewer. That is not an error to raise through the operator: it
  is one row skipped with a reason, the rest of the batch materialised, and a
  scene that is whole either way;
* **content-addressed, so re-running is free.** What is downloaded stays in the
  cache under its digest (MICRO EMT-I), and an object already carrying a
  digest is that digest's object. Nothing is re-downloaded and nothing is
  duplicated — the same reason the store deduplicates on the way up.

Blender-only steps (the import operator, the object properties) are isolated
behind `importer` / `fetch` parameters so the logic can be measured headless;
the rest of the module is plain Python.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import tempfile
from typing import Any, Callable, Dict, List, Optional

#: Where a materialised object records the bytes it came from. THE cache key:
#: the scene is content-addressed the same way the store is, so "is this already
#: here?" is a digest comparison and never a name comparison (a name is
#: somebody's choice and changes; a digest is the file).
PROP_DIGEST = "em_asset_sha256"
#: …and the graph nodes it belongs to, so a later pass can find them again.
PROP_RESOURCE = "em_resource_id"
PROP_CARRIER = "em_rm_node_id"
PROP_BIND = "em_bound_to"

#: media type → the extension the importer dispatches on. The bytes arrive with
#: no name at all (they are addressed by their content), so the suffix of the
#: temporary file is what tells Blender which importer to use.
_SUFFIX_BY_MEDIA = {
    "model/gltf-binary": ".glb",
    "model/gltf+json": ".gltf",
    "model/obj": ".obj",
    "model/stl": ".stl",
    "application/x-ply": ".ply",
}


def _suffix_for(record: Dict[str, Any]) -> str:
    """The extension to give the downloaded bytes.

    The media type first (it is what the uploader declared), then the url's own
    suffix, then `.glb` — the canonical published form, and the one a room's
    store is overwhelmingly full of.
    """
    media = str(record.get("media_type") or "").split(";")[0].strip().lower()
    if media in _SUFFIX_BY_MEDIA:
        return _SUFFIX_BY_MEDIA[media]
    for source in (record.get("url"), record.get("name")):
        text = str(source or "")
        if "." in text.rsplit("/", 1)[-1]:
            suffix = "." + text.rsplit(".", 1)[-1].split("?")[0].lower()
            if 2 <= len(suffix) <= 6:
                return suffix
    return ".glb"


class LibraryTooOld(RuntimeError):
    """The s3dgraphy in THIS Blender predates the consuming half of DP-76.

    Worth its own type and its own sentence. The addon ships s3dgraphy as a
    wheel, and a wheel is a copy: a Blender enabled before the library grew
    `geometry_summary` raises `ImportError` deep inside a button press, which
    reads as "the addon is broken" rather than "this copy is older than the
    feature". Measured the first time this smoke ran against a real extension —
    the version STRING was even the same (1.6.0.dev14 on both sides), so nothing
    but the missing function could have told them apart.
    """


def plan(graph: Any) -> Dict[str, Any]:
    """What could be materialised, and what could not — read only.

    Straight from the library (`geometry_summary`): the resident records with
    their binds, plus the geometry that lives elsewhere. A panel shows both
    numbers, because "3 models" when the study describes seven is a true
    sentence that misleads.
    """
    try:
        from s3dgraphy.api import geometry_summary
    except ImportError as exc:                # the wheel is older than the feature
        raise LibraryTooOld(
            "this Blender's s3dgraphy has no `geometry_summary`: it predates "
            "DP-76's consuming half. Refresh the addon's bundled wheel "
            "(wheels/cp3xx/s3dgraphy-*.whl) and re-enable the extension"
        ) from exc

    # R1 · the residence follows the ORIGIN (reality-based → a linked library,
    # source-based and proxies → resident), read off the geometry axis or the
    # RB/ SB/ folders; a model with no declared origin as before
    try:
        from .residence import apply_to_summary
    except ImportError:              # loaded by path, outside the package (the suite)
        import importlib.util
        import os
        spec = importlib.util.spec_from_file_location(
            "_em_residence", os.path.join(os.path.dirname(__file__), "residence.py"))
        residence = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(residence)
        apply_to_summary = residence.apply_to_summary
    # EMT-H · meshes when there are some, else the ghost of the tileset
    return _ghost().choose(graph, apply_to_summary(
        graph, superseded_out(graph, geometry_summary(graph))))


def _ghost():
    """`sync_manager/ghost.py`, also outside the package (the suite)."""
    try:
        from . import ghost
        return ghost
    except ImportError:
        import importlib.util
        import sys
        if "_em_ghost" not in sys.modules:
            spec = importlib.util.spec_from_file_location(
                "_em_ghost", os.path.join(os.path.dirname(__file__), "ghost.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            sys.modules["_em_ghost"] = module
        return sys.modules["_em_ghost"]


def ghosts_in_scene(objects: Any = None) -> Dict[str, Any]:
    """The tileset's resource → a ghost of it in the scene. Apart from
    `scene_digests` on purpose: a ghost is not those bytes."""
    if objects is None:                     # pragma: no cover — needs bpy
        import bpy  # type: ignore
        objects = bpy.data.objects
    G = _ghost()
    return {str(o.get(G.PROP_OF)): o for o in objects if G.is_ghost(o)}


def superseded_out(graph: Any, summary: Dict[str, Any]) -> Dict[str, Any]:
    """P2 · a resource with a newer revision is not owed to the scene.

    A model sent again by «Sync the scene…» becomes a revision of its resource
    (``new ──was_revision_of──▶ old``) and the old one stays in the graph, as
    it was and citable. Its bytes are history, not something the scene is
    missing: without this the next check listed the old revision as «missing»
    beside the new one that the scene holds.

    Since 13 Oct 2026 the version owed is the one IN USE — the one cited
    (`resource_governance.in_use`) — and not the newest: «Use» on an older
    version moves the citation back, and the scene gets those bytes."""
    edges = getattr(graph, "edges", None) or []
    members = ({e.edge_target for e in edges
                if getattr(e, "edge_type", "") == "was_revision_of"}
               | {e.edge_source for e in edges
                  if getattr(e, "edge_type", "") == "was_revision_of"})
    try:
        from .. import resource_governance as governance
    except ImportError:              # loaded by path, outside the package (the suite)
        import resource_governance as governance
    used = {}
    for rid in members:
        if rid not in used and graph.find_node_by_id(rid) is not None:
            try:
                chain = governance.chain_of(graph, rid)
                pick = governance.in_use(graph, rid)
            except Exception:  # noqa: BLE001 — a fork: as before, the newest
                chain, pick = [rid], rid
            for m in chain:
                used[m] = pick
    old = {m for m, pick in used.items() if m != pick}
    # MICRO una verità · a model as it lives in the .blend (an RM's datablock)
    # is in the .blend already: its bytes in the store are not owed to the
    # scene (13 Oct 2026: 2f69bffb, «US 2» sent as a revision of the LOD2
    # datablock, would have come back as one more object)
    for rid in {r.get("resource_id") for r in summary.get("resident") or []}:
        try:
            if rid and governance.datablock_object(graph, rid):
                old.add(rid)
        except Exception:  # noqa: BLE001 — a record read as before
            pass
    out = dict(summary)
    out["resident"] = [r for r in summary.get("resident") or []
                       if r.get("resource_id") not in old]
    out["superseded"] = len(summary.get("resident") or []) - len(out["resident"])
    return out


def scene_digests(objects: Any = None) -> Dict[str, Any]:
    """Digest → the first object in the scene carrying it.

    The cache, read from the scene itself rather than kept in a side table: a
    .blend that was saved and reopened must still know what it holds, and a
    remembered map would not survive the file.
    """
    if objects is None:                     # pragma: no cover — needs bpy
        import bpy  # type: ignore
        objects = bpy.data.objects
    out: Dict[str, Any] = {}
    for obj in objects:
        try:
            digest = obj.get(PROP_DIGEST)
        except Exception:                   # noqa: BLE001 — an odd object is not a cache hit
            continue
        if digest and _full(digest) not in out:
            out[_full(digest)] = obj
    return out


def _full(digest: Any) -> str:
    """`sha256:<hex>`, with or without the prefix as written (13 Oct 2026: a
    revision written without it missed the cache and came in twice)."""
    text = str(digest or "").strip()
    bare = text[7:] if text.lower().startswith("sha256:") else text
    return f"sha256:{bare.lower()}" if bare else ""


def _default_fetch(checksum: str, ext: str = ""):
    """MICRO EMT-I · `(path, media type)`: the file in the cache, downloaded
    into it the first time. It stays there: a scene closed without saving
    finds it again."""
    from .asset_versions import bring_file
    path, media, came = bring_file(checksum, ext)
    said = _SUFFIX_BY_MEDIA.get(media.split(";")[0].strip().lower())
    if came and said and not path.lower().endswith(said):
        # the room knows what it is better than the record did: the name in
        # the cache is what the next import will go by
        named = os.path.splitext(path)[0] + said
        os.replace(path, named)
        path = named
    return path, media


#: what the importers dispatch on, read off a file that has its own name
_IMPORTABLE = tuple(_SUFFIX_BY_MEDIA.values()) + (
    ".fbx", ".dae", ".usd", ".usda", ".usdc", ".usdz")


@contextlib.contextmanager
def importable(data: Any, suffix: str):
    """The path to hand to an importer. `data` is bytes (written aside, and
    removed after) or the path of a file that stays where it is; a file whose
    name does not say what it is (`<hex>` in the cache) is copied aside under
    `suffix`."""
    if not isinstance(data, (bytes, bytearray)) \
            and os.path.splitext(data)[1].lower() in _IMPORTABLE:
        yield data
        return
    handle, path = tempfile.mkstemp(suffix=suffix)
    try:
        with os.fdopen(handle, "wb") as out:
            if isinstance(data, (bytes, bytearray)):
                out.write(data)
            else:
                with open(data, "rb") as held:
                    shutil.copyfileobj(held, out)
        yield path
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass                            # a temp file that stays is not a failure


def _default_importer(path: str):
    from ..shelf_tool.operators import _import_mesh
    return _import_mesh(path)


def _bind_objects(objects: List[Any], record: Dict[str, Any]) -> List[str]:
    """Give the imported objects the graph's own bindings, on the object side.

    Epochs go into `EM_ep_belong_ob` — the RM Manager / epoch manager convention
    the rest of the addon reads, so a materialised model behaves like one that
    was hatted by hand. Everything else (a unit, a document) is recorded as a
    property rather than acted on: renaming an imported mesh to a unit's proxy
    name would make it look like a PROXY, which is a different thing —
    geometry-without-material authored in this scene, not a published model.
    """
    epochs = [b for b in record.get("bind") or []
              if str(b.get("node_type") or "") in ("EpochNode", "epoch")]
    others = [b for b in record.get("bind") or [] if b not in epochs]
    names = [str(b.get("name") or b.get("id")) for b in epochs]
    written: List[str] = []
    for obj in objects:
        try:
            obj[PROP_DIGEST] = record["checksum"]
            obj[PROP_RESOURCE] = record["resource_id"]
            # P2 · the mesh as its bytes made it: what «Sync the scene…»
            # compares to know the model changed here
            try:
                from .scene_sync import record_fingerprint
                record_fingerprint(obj)
            except Exception:  # noqa: BLE001 — outside Blender (the suite)
                pass
            obj[PROP_CARRIER] = record["node_id"]
            if others:
                obj[PROP_BIND] = ",".join(str(b.get("id")) for b in others)
            if names and hasattr(obj, "EM_ep_belong_ob"):
                obj.EM_ep_belong_ob.clear()
                for name in names:
                    obj.EM_ep_belong_ob.add().epoch = name
                written = list(names)
        except Exception as exc:            # noqa: BLE001 — a binding that fails is SAID
            print(f"[em] could not bind {getattr(obj, 'name', '?')}: {exc}")
    # What is REPORTED is what was written, not what was intended. Measured in a
    # background Blender with the addon unregistered: `EM_ep_belong_ob` does not
    # exist there, so the epochs were named in the report while nothing on the
    # object carried them — a small lie, and exactly the kind that makes somebody
    # trust a binding that is not there.
    if names and not written:
        print(f"[em] epoch binding unavailable on this build "
              f"(EM_ep_belong_ob absent): {', '.join(names)} recorded in the "
              f"graph, not on the object")
    return written


def materialise(graph: Any, *,
                records: Optional[List[Dict[str, Any]]] = None,
                fetch: Optional[Callable[[str], Any]] = None,
                importer: Optional[Callable[[str], List[Any]]] = None,
                objects: Any = None,
                limit: Optional[int] = None,
                bring_ghost: Optional[Callable[[Any, Dict[str, Any]], Dict[str, Any]]] = None
                ) -> Dict[str, Any]:
    """Fetch and import the store-backed geometry of `graph`.

    Returns a report — never raises for one bad row, because a batch that stops
    at the first embargoed file leaves a half-materialised scene and no idea
    which half:

    ``materialised`` ``[{checksum, node_id, objects, epochs}]`` — arrived now
    ``reused``       already in the scene under that digest (nothing fetched)
    ``skipped``      ``[{checksum, node_id, reason}]`` — the honest ones: an
                     embargo (403), an asset the room does not have (404), a
                     format Blender has no importer for
    ``failed``       everything else, with the sentence the room gave
    ``elsewhere``    the count of geometry that is NOT in the store (reference)

    `fetch(checksum)` gives `(bytes or the path of a file, media type)`; the
    default keeps the file in the cache (MICRO EMT-I).

    `fetch` / `importer` / `objects` exist so this can be measured headless: the
    Blender-only steps are the two boundaries, and the logic between them is
    plain Python.
    """
    importer = importer or _default_importer
    summary = plan(graph)
    todo = records if records is not None else summary["resident"]
    # A2 · the versions of an asset are meshes of ONE object, built into that
    # asset's library by «Check the scene against the room» (asset_versions):
    # importing each as an object of its own would undo exactly that
    versions = [r for r in todo if r.get("asset_id")]
    todo = [r for r in todo if not r.get("asset_id")]
    if limit is not None:
        todo = todo[:limit]
    known = scene_digests(objects)
    ghosts = ghosts_in_scene(objects)

    report: Dict[str, Any] = {
        "materialised": [], "reused": [], "skipped": [], "failed": [],
        "elsewhere": summary["counts"]["elsewhere"],
        "considered": len(todo),
        "versions": len(versions),
        #: EMT-H · the rows of `materialised` that are a tileset's footprint
        "ghosts": [],
        "tilesets_left": len(summary.get("tilesets_left") or []),
    }

    for record in todo:
        if record.get("ghost"):
            _one_ghost(graph, record, ghosts, report,
                       bring_ghost or _ghost().bring)
            continue
        checksum = _full(record.get("checksum"))
        if not checksum:
            report["skipped"].append({**_row(record),
                                      "reason": "no checksum: nothing to fetch by"})
            continue
        hit = known.get(checksum)
        if hit is not None:
            # THE CACHE. Content-addressed, so this is not an optimisation with a
            # correctness risk: the bytes are the same bytes, by definition.
            report["reused"].append({**_row(record),
                                     "object": getattr(hit, "name", str(hit))})
            continue
        try:
            data, media = (fetch(checksum) if fetch
                           else _default_fetch(checksum, _suffix_for(record)))
        except Exception as exc:            # noqa: BLE001 — a refusal is a row, not a crash
            status = getattr(exc, "status", None)
            reason = _refusal(status, exc)
            bucket = "skipped" if status in (401, 403, 404) else "failed"
            report[bucket].append({**_row(record), "reason": reason})
            continue

        try:
            suffix = _suffix_for({**record, "media_type": media or record.get("media_type")})
            with importable(data, suffix) as path:
                objects_made = importer(path) or []
        except Exception as exc:            # noqa: BLE001
            report["failed"].append({**_row(record),
                                     "reason": f"import failed: {exc}"})
            continue

        if not objects_made:
            report["skipped"].append({
                **_row(record),
                "reason": "Blender has no importer for these bytes "
                          f"({media or record.get('media_type') or 'unknown type'})"})
            continue

        epochs = _bind_objects(objects_made, record)
        known[checksum] = objects_made[0]   # a second row with the same bytes reuses
        intended = [str(b.get("name") or b.get("id")) for b in record.get("bind") or []
                    if str(b.get("node_type") or "") in ("EpochNode", "epoch")]
        report["materialised"].append({
            **_row(record),
            "objects": [getattr(o, "name", str(o)) for o in objects_made],
            "epochs": epochs,
            # said apart, because "the graph binds it to Fase I" and "the object
            # now carries Fase I" are two different facts
            **({"epochs_not_written": intended} if intended and not epochs else {}),
        })

    return report


def _one_ghost(graph, record, ghosts, report, bring) -> None:
    """EMT-H · a tileset alone: its coarsest level, read by parts."""
    here = ghosts.get(str(record.get("resource_id")))
    if here is not None:
        report["reused"].append({**_row(record), "ghost": True,
                                 "object": getattr(here, "name", str(here))})
        return
    try:
        got = bring(graph, record)
    except Exception as exc:                # noqa: BLE001 — a refusal is a row, not a crash
        status = getattr(exc, "status", None)
        soft = status in (401, 403, 404) or isinstance(exc, _ghost().GhostError)
        reason = _refusal(status, exc)
        _ghost().REFUSED[str(record.get("resource_id"))] = reason      # its card in Files says it
        report["skipped" if soft else "failed"].append({**_row(record), "reason": reason})
        return
    _ghost().REFUSED.pop(str(record.get("resource_id")), None)
    row = {**_row(record), "epochs": [], "ghost": True, **got}
    report["materialised"].append(row)
    report["ghosts"].append(row)
    ghosts[str(record.get("resource_id"))] = got["objects"][0]


def _row(record: Dict[str, Any]) -> Dict[str, Any]:
    return {"checksum": str(record.get("checksum") or ""),
            "node_id": str(record.get("node_id") or ""),
            "name": str(record.get("name") or ""),
            "kind": str(record.get("kind") or "")}


def _refusal(status: Optional[int], exc: Exception) -> str:
    """The room said no — in words, and with the right word.

    403 is the one that matters: it is not a failure, it is the **embargo gate**
    doing its job (StratiGraph Server serves an embargoed asset to editor+ only). Saying
    "could not fetch" there would send somebody looking for a network problem
    that does not exist.
    """
    if status == 403:
        return ("embargoed, or this token may not have it: the room served 403. "
                "An editor of the study can materialise it")
    if status == 401:
        return "the room did not accept the token (401) — join again"
    if status == 404:
        return "the room's store does not have these bytes (404)"
    return str(exc)


def summarise(report: Dict[str, Any]) -> str:
    """One line for the status bar. Counts first, and the skips are NOT hidden
    among them: a skipped row is the thing the user has to know about."""
    ghosts = len(report.get("ghosts") or [])
    parts = [f"{len(report['materialised']) - ghosts} materialised"]
    if ghosts:
        parts.append(f"{ghosts} tileset preview(s) (coarsest level; read in part, digest not verified)")
    if report["reused"]:
        parts.append(f"{len(report['reused'])} already here")
    if report["skipped"]:
        parts.append(f"{len(report['skipped'])} skipped")
    if report["failed"]:
        parts.append(f"{len(report['failed'])} failed")
    if report.get("elsewhere"):
        parts.append(f"{report['elsewhere']} outside the store (not fetchable)")
    if report.get("versions"):
        parts.append(f"{report['versions']} asset version(s) left to «Check the "
                     f"scene» (one object per asset)")
    return " · ".join(parts)


# ── the operator ─────────────────────────────────────────────────────────────
#
# An ACTION, not a side effect of joining. Same principle as the command channel
# (`em_accept_commands`, off by default): something that changes your scene is
# something you ask for. The toggle below lets somebody who wants it at adoption
# time say so once — which is a decision they made, not one made for them.

def _operator_classes():
    import bpy  # type: ignore

    class EM_OT_materialise_geometry(bpy.types.Operator):
        """Fetch the room's geometry into this scene.

        Only what lives in the room's store (resident) and only what this token
        may have: an embargoed model is skipped with a reason, not half-imported.
        Running it twice changes nothing — an object already carrying a digest is
        that digest's object."""

        bl_idname = "em.materialise_geometry"
        bl_label = "Materialise geometry from the store"
        bl_options = {"REGISTER", "UNDO"}

        @classmethod
        def poll(cls, context):
            from . import operators as ops
            return bool(getattr(ops.current_session(context), "joined", False))

        def execute(self, context):
            from ..functions import is_graph_available

            ok, graph = is_graph_available(context)
            if not ok or graph is None:
                self.report({"ERROR"},
                            "no graph in this session: adopt the room's document first")
                return {"CANCELLED"}
            try:
                from . import room_counts
                # EMT-I · the sums first; the versions are not brought here
                sums = room_counts.sums([r for r in room_counts.scene_rows(context, graph)
                                         if not r["asset"]])
                self.report({"INFO"}, sums["line"])
                if sums["refusal"]:
                    self.report({"ERROR"}, f"Nothing downloaded: {sums['refusal']}")
                    return {"CANCELLED"}
                for row in _ghost().settle_heights(graph):      # EMT-K · the grid has come
                    self.report({"INFO"}, _ghost().settled_line(row))
                report = materialise(graph)
            except Exception as exc:        # noqa: BLE001 — the reason is the user's
                self.report({"ERROR"}, f"could not materialise: {exc}")
                return {"CANCELLED"}
            for row in report["ghosts"]:
                self.report({"INFO"}, f"{row['name'] or row['node_id']}: "
                                      f"{_ghost().SAID} — {row['check']}")
                if row.get("warning"):
                    self.report({"WARNING"}, f"{row['name'] or row['node_id']}: {row['warning']}")
            if report["ghosts"]:
                from . import file_states
                file_states.check_soon()    # the row in Files says it too
            for row in report["skipped"]:
                self.report({"WARNING"}, f"{row['name'] or row['node_id']}: {row['reason']}")
            for row in report["failed"]:
                self.report({"WARNING"}, f"{row['name'] or row['node_id']}: {row['reason']}")
            self.report({"INFO"}, summarise(report))
            return {"FINISHED"}

    return (EM_OT_materialise_geometry,)


_CLASSES: tuple = ()


def register():
    import bpy  # type: ignore

    global _CLASSES
    _CLASSES = _operator_classes()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    # C5 · `em_materialise_on_adopt` non sta più qui: è diventata una
    # preferenza dell'add-on (`EMToolsMappingPreferences.materialise_on_adopt`)
    # perché è una di quelle che non cambiano quasi mai, e il pannello serve a
    # ciò che si guarda ogni sessione. La legge `operators._preferenza`.


def unregister():
    import bpy  # type: ignore

    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:                   # noqa: BLE001 — unregistering must not fail
            pass
