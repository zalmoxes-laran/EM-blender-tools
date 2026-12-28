"""R1/R2 · where the files of the active graph are, said with ONE resolver.

EMtools does not resolve a file by itself any more: it asks s3dgraphy
(``api.resolve_files``) with what it knows — the project's standard tree (C1,
found from the em.json or the .blend), the DosCo folder, the folders of the
graph and of the .blend, the cache beside the .blend, and the room's HEAD when
this graph is in a room — and shows the STATE with the sign of the common list
(``state_symbols``). EMStudio (through its bridge) and StratiField ask the same
function, so the same files give the same state in the three.

The gestures on a file are here too: «Find here…» relinks a missing one,
«Upload to the room» sends one that is on the disk, «Open where it is» shows
it in the file manager. The resolution runs by itself at the entry in a room,
after every sync and when a .blend is opened (`check_soon`), and again with ↻
— never at a redraw: it touches the disk and, in a room, the node.
"""

import os
import time
from typing import Any, Callable, Dict, List, Optional


#: the last resolution of the active graph, for the panel (session state)
ULTIMI: Dict[str, Any] = {"graph_id": "", "results": [], "filter": ""}


def project_root(context) -> Optional[str]:  # pragma: no cover — bpy
    """The EM project of the active graph: from its em.json/GraphML, else from
    the .blend."""
    import bpy  # type: ignore
    from s3dgraphy.project_tree import find_project_root
    from .bring import _active_entry
    entry = _active_entry(context)
    for raw in (getattr(entry, "graphml_path", "") if entry is not None else "",
                bpy.data.filepath):
        if raw:
            root = find_project_root(bpy.path.abspath(raw))
            if root:
                return root
    # Q8 · a copied .blend reaches its project only through a linked library
    try:
        from ..em_setup.resource_utils import project_roots
        roots = project_roots(entry)
    except Exception:  # noqa: BLE001
        roots = []
    return roots[0] if roots else None


def node_probe() -> Optional[Callable[[str], bool]]:  # pragma: no cover — network
    """``on_node(hex)`` for the room this Blender is in, or None outside a room."""
    from . import room as room_cfg
    from s3dgraphy.room_import.node import has_asset
    where = room_cfg.room()
    if not (where.get("base_url") and where.get("room_id") and where.get("has_token")):
        return None
    token = room_cfg._session.get("token")

    def on_node(hexd: str) -> bool:
        return has_asset(where["base_url"], where["room_id"], hexd, token, timeout=10)
    return on_node


def resolve_active(context, graph) -> List[Dict[str, Any]]:  # pragma: no cover — bpy
    """The state of every resource of ``graph``, remembered for the panel."""
    from s3dgraphy import api
    from s3dgraphy.room_import.node import sha256_of_file
    from .asset_versions import cache_dirs
    from .bring import base_dirs
    root = project_root(context)
    kw = dict(project_root=root, base_dirs=base_dirs(context), cache_dirs=cache_dirs(root),
              on_node=node_probe(), hasher=sha256_of_file)
    try:
        # MICRO-CONSOLIDA-2 · a file here whose sha256 is not the registered
        # one is said «modified after its stamp» (s3dgraphy ≥ dev81)
        results = api.resolve_files(graph, verify=True, **kw)
    except TypeError:
        results = api.resolve_files(graph, **kw)
    ULTIMI.update({"graph_id": str(getattr(graph, "graph_id", "")),
                   "results": results,
                   # MICRO-BLEND-OFFICINA-1 · when: «Check against the graph»
                   # with the room as source says how old its answer is
                   "at": time.strftime("%Y-%m-%d %H:%M"),
                   # R2 · the row says the file and its document, not «Link to D.32»
                   "described": {r["id"]: describe(graph, r["id"], r) for r in results},
                   "models": model_states(graph, results)})
    try:                                   # the Storage list is rebuilt with the results
        from . import files_list
        rows = files_list.build_rows(graph, results, ULTIMI["described"])
        ULTIMI["assets"] = {x["id"]: x["members"] for x in rows if x.get("members")}
        files_list.fill(context, rows)
    except Exception as exc:  # noqa: BLE001 — the old rows still say something
        ULTIMI["list_error"] = str(exc)
    try:                                   # EMT-I · here / changed / only online
        from . import room_counts
        room_counts.at_opening(context, graph)
    except Exception as exc:  # noqa: BLE001 — Files says each one anyway
        print(f"[files] not counted: {exc}")
    return results


def counts(results: List[Dict[str, Any]]) -> Dict[str, int]:
    from s3dgraphy.resources.locate import summary
    return summary(results)


def sentence(results: List[Dict[str, Any]]) -> str:
    """One line for the scene check: how many files in each state."""
    from ..state_symbols import sign
    c = counts(results)
    parts = [f"{sign('file.' + k)[1].split(' ', 1)[0]} {n} {k.replace('_', ' ')}"
             for k, n in c.items() if n]
    return "Files: " + (", ".join(parts) if parts else "none in the graph")


# ── R2 · what a row SAYS of a file, and the sign beside a model ─────────────
# The rows said «Link to D.32»: the name the GraphML importer gives every link,
# the same for every file of every document. A row now says the FILE's name —
# the last segment of where it is, or of where the graph says it is — and the
# TITLE of the document it belongs to, as EMStudio does (`file-states.ts`
# describeFile, 8b7f2e2).

def last_segment(where: str) -> str:
    """``/DosCo/D.32.jpg``, ``C:\\x\\D.32.jpg``, ``https://h/x/P01%5Bext%5D.jpeg?v=2``
    → the last segment."""
    import re
    import urllib.parse
    s = re.sub(r"[?#].*$", "", str(where or "").strip())
    s = re.sub(r"[\\/]+$", "", s)
    seg = re.split(r"[\\/]", s)[-1] if s else ""
    try:
        return urllib.parse.unquote(seg)
    except Exception:  # noqa: BLE001
        return seg


def _edges(graph) -> List[Any]:
    return [e for e in (getattr(graph, "edges", None) or [])
            if not ((getattr(e, "attributes", None) or {}).get("removed"))]


def _data(node) -> Dict[str, Any]:
    data = getattr(node, "data", None)
    return data if isinstance(data, dict) else {}


def _owner(graph, rid: str, seen=None):
    """The node that links a resource (a document, an extractor, a model) —
    through its set when it is one file of a set."""
    seen = seen if seen is not None else set()
    if rid in seen:
        return None
    seen.add(rid)
    edges = _edges(graph)
    link = next((e for e in edges if e.edge_target == rid
                 and e.edge_type == "has_linked_resource"), None)
    if link is not None:
        return graph.find_node_by_id(link.edge_source)
    owner_set = next((e for e in edges if e.edge_target == rid
                      and e.edge_type == "has_file"), None)
    return _owner(graph, owner_set.edge_source, seen) if owner_set is not None else None


def describe(graph, rid: str, row: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """``{file: "D.32.jpg", doc: "D.32 · <title>", doc_id}`` of one resource:
    the file's own name, and the document (or model) it belongs to."""
    node = graph.find_node_by_id(rid) if graph is not None else None
    data = _data(node)
    # every address the graph keeps, the resolver's path first; a store
    # address ends in the digest (`/asset/sha256:…`), which names no file
    wheres = [(row or {}).get("path"), data.get("url"), data.get("filename"),
              data.get("path"), data.get("locator"), getattr(node, "url", None)]
    wheres += [a.get("locator") for a in (data.get("addresses") or []) if isinstance(a, dict)]
    segment = next((seg for seg in (last_segment(w) for w in wheres if isinstance(w, str) and w)
                    if seg and not seg.lower().startswith("sha256:")), "")
    name = str(getattr(node, "name", "") or (row or {}).get("name") or "")
    file = (segment
            or (name if name and not name.startswith("Link to ") else "")
            or name or rid)
    owner = _owner(graph, rid) if node is not None else None
    doc = ""
    if owner is not None:
        title = str(_data(owner).get("title") or getattr(owner, "description", "") or "").strip()
        oname = str(getattr(owner, "name", "") or owner.node_id)
        doc = f"{oname} · {title}" if title and title != oname else oname
    return {"file": file, "doc": doc,
            "doc_id": getattr(owner, "node_id", None) if owner is not None else None}


#: R2 · for a model, the place its bytes can best be had: one file of it on the
#: disk is enough to work, one on the node is a «Keep» away
BEST_FIRST = ("both", "on_disk", "on_node", "reference_only", "empty_copy", "missing")


def best_state(states) -> Optional[str]:
    """The best of the states of a model's files, or None when it has none."""
    found = [s for s in states if s in BEST_FIRST]
    return min(found, key=BEST_FIRST.index) if found else None


def model_states(graph, results: List[Dict[str, Any]]) -> Dict[str, str]:
    """``{model node id: state}`` — the state of the files each model links
    (``has_linked_resource``), as the one resolver said them."""
    by_id = {r["id"]: r["state"] for r in results}
    linked: Dict[str, List[str]] = {}
    for e in _edges(graph):
        if e.edge_type == "has_linked_resource" and e.edge_target in by_id:
            linked.setdefault(e.edge_source, []).append(by_id[e.edge_target])
    out = {}
    for model_id, states in linked.items():
        node = graph.find_node_by_id(model_id)
        if node is not None and getattr(node, "node_type", "") in (
                "representation_model", "representation_model_doc",
                "representation_model_sf"):
            best = best_state(states)
            if best:
                out[model_id] = best
    return out


def model_state(item_node_id: str, obj=None) -> Optional[str]:
    """The sign beside one model of the RM list: its model's files, or the
    resource its object is bound to (`em_resource_id`, `em_asset_sha256`) —
    from the last «Check files»; None before it, or for a model the graph
    gives no file."""
    states = []
    if item_node_id and item_node_id in (ULTIMI.get("models") or {}):
        states.append(ULTIMI["models"][item_node_id])
    if obj is not None:
        rid = str(obj.get("em_resource_id") or "")
        sha = str(obj.get("em_asset_sha256") or "").lower()
        if sha and not sha.startswith("sha256:"):
            sha = "sha256:" + sha
        for r in ULTIMI.get("results") or []:
            if (rid and r["id"] == rid) or (sha and r.get("sha256") == sha):
                states.append(r["state"])
    return best_state(states)


def relink(graph, resource_id: str, path: str) -> None:  # pragma: no cover — bpy
    """«Find here…»: the resource now points at ``path`` (a new locator, the
    digest written if the graph had none). The node keeps its id."""
    from s3dgraphy import api
    from s3dgraphy.room_import.node import sha256_of_file
    node = graph.find_node_by_id(resource_id)
    if node is None:
        raise ValueError(f"no resource {resource_id}")
    api.set_field(node, "data.url", path)
    if not (node.data or {}).get("checksum") and os.path.isfile(path):
        api.set_field(node, "data.checksum", "sha256:" + sha256_of_file(path))


def _personal(base: str) -> bool:
    """N2 · is the node a personal one (its health says `profile`)?"""
    from s3dgraphy.tools.node_finder import probe
    return probe(base, timeout=2).get("profile") == "personal"


def _send(where, path, sha256, media_type=""):
    """The bytes at `path` into the room's store, through the room importer's
    doors (s3Dgraphy `room_import.node`: HEAD first, the streamed PUT, the
    resumable door; on a personal node BY REFERENCE, N2 — no byte is copied,
    the project's folders keep it). The media type, when the caller does not
    say it, from the file's name — as the importer sends it."""
    from s3dgraphy.room_import import inventory
    from s3dgraphy.room_import.node import asset_reference, upload_asset
    from . import room as room_cfg
    from .asset_versions import keep_sent
    token = room_cfg._session.get("token")
    media_type = media_type or inventory.media_type_for(path)
    if _personal(where["base_url"]):
        out = asset_reference(where["base_url"], token, where["room_id"], path,
                              sha256 or None, media_type)
        out["already"] = not out.get("created", True)
        return out
    out = upload_asset(where["base_url"], where["room_id"], path, sha256 or None,
                       media_type, token)
    # MICRO-CACHE-E-RIGA · what was sent from here is kept here, by its
    # digest, before the states are read again: «Here and on the node»
    keep_sent(out.get("sha256") or sha256, path=path)
    return out


def _operator_classes():  # pragma: no cover — bpy
    import bpy  # type: ignore
    from .ghost import is_tileset
    from .room_counts import AMOUNTS

    def _graph(context):
        from ..functions import is_graph_available
        ok, graph = is_graph_available(context)
        return graph if ok else None

    class EM_OT_files_check(bpy.types.Operator):
        """Say where each file of the graph is: on the disk, on the node, both,
        only a reference, missing, an empty copy (one resolver for every tool)"""
        bl_idname = "em.files_check"
        bl_label = "Check the files again"

        def execute(self, context):
            graph = _graph(context)
            if graph is None:
                self.report({"ERROR"}, "no graph loaded")
                return {"CANCELLED"}
            results = resolve_active(context, graph)
            self.report({"INFO"}, sentence(results))
            return {"FINISHED"}

    class EM_OT_files_filter(bpy.types.Operator):
        """Show only the files in this state (again: all)"""
        bl_idname = "em.files_filter"
        bl_label = "Filter files"
        state: bpy.props.StringProperty()  # type: ignore

        def execute(self, context):
            ULTIMI["filter"] = "" if ULTIMI.get("filter") == self.state else self.state
            return {"FINISHED"}

    class EM_OT_files_find_here(bpy.types.Operator):
        """Find here…: point a missing file at where it is on this computer"""
        bl_idname = "em.files_find_here"
        bl_label = "Find here…"
        resource_id: bpy.props.StringProperty()  # type: ignore
        filepath: bpy.props.StringProperty(subtype="FILE_PATH")  # type: ignore

        def invoke(self, context, event):
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}

        def execute(self, context):
            graph = _graph(context)
            if graph is None or not self.filepath:
                return {"CANCELLED"}
            relink(graph, self.resource_id, bpy.path.abspath(self.filepath))
            resolve_active(context, graph)
            return {"FINISHED"}

    def _store_url(graph):
        from .commands import _store_url as store_url_of
        return lambda digest: store_url_of(graph, digest)

    class EM_OT_files_upload(bpy.types.Operator):
        """Upload to the room: send this file's bytes to the room's store, and
        record them on its resource (a model in the .blend: «Send a web
        version»)"""
        bl_idname = "em.files_upload"
        bl_label = "Upload to the room"
        resource_id: bpy.props.StringProperty()  # type: ignore

        def execute(self, context):
            from . import room as room_cfg
            from . import web_version
            from .scene_sync import _section, emit_delta
            graph = _graph(context)
            row = next((r for r in ULTIMI["results"] if r["id"] == self.resource_id), None)
            where = room_cfg.room()
            if graph is None or row is None:
                self.report({"ERROR"}, "nothing on the disk to upload")
                return {"CANCELLED"}
            # MICRO-RM-WEB · a model in the .blend is never sent as its .blend
            refusal = web_version.upload_refusal(graph, row["id"])
            if refusal:
                self.report({"ERROR"}, refusal)
                return {"CANCELLED"}
            if not where.get("room_id"):
                self.report({"ERROR"}, "not in a room: «Bring into a room» first")
                return {"CANCELLED"}
            before = _section(graph)
            try:
                out = web_version.upload_row(
                    graph, row, store_url=_store_url(graph),
                    upload=lambda r: _send(where, r["path"], r.get("sha256")))
            except Exception as exc:  # noqa: BLE001 — the reason is the user's
                self.report({"ERROR"}, f"upload failed: {exc}")
                return {"CANCELLED"}
            if not out["ok"]:
                self.report({"ERROR"}, out["error"])
                return {"CANCELLED"}
            # what was sent is said in the graph, and the room hears it
            emit_delta(graph, before, [row["id"]])
            self.report({"INFO"}, "already in the room" if out.get("already")
                        else f"uploaded {os.path.basename(row['path'])}")
            resolve_active(context, graph)
            return {"FINISHED"}

    class EM_OT_files_send_web_version(bpy.types.Operator):
        """Send a web version: the model as it lives in the .blend, exported as
        a glb («Prepare for a use…», for the web), sent to the room's store and
        cited by the graph as a distribution version of the model"""
        bl_idname = "em.files_send_web_version"
        bl_label = "Send a web version"
        resource_id: bpy.props.StringProperty()  # type: ignore

        def execute(self, context):
            from . import room as room_cfg
            from . import web_version
            from .asset_versions import PREPARED
            from .scene_sync import _section, emit_delta
            graph = _graph(context)
            where = room_cfg.room()
            if graph is None:
                self.report({"ERROR"}, "no graph loaded")
                return {"CANCELLED"}
            if not where.get("room_id"):
                self.report({"ERROR"}, "not in a room: «Bring into a room» first")
                return {"CANCELLED"}

            def prepare(name):
                obj = bpy.data.objects.get(name)
                if obj is None or obj.type != "MESH":
                    raise RuntimeError(f"{name} is not a mesh of this .blend")
                PREPARED.clear()
                # the version is of THIS row's asset. Measured 13 Oct: the same
                # object is RM and RMSF, `master_of` resolved the RMSF datablock
                # first and the version came out «of another model». The asset
                # the object shows (`em_asset_id`) is read first: say it.
                from .asset_versions import PROP_ASSET
                obj[PROP_ASSET] = self.resource_id
                # …and the model it is prepared FOR is the one that cites this
                # asset. Measured 13 Oct, after Reload Scripts: the object still
                # named the RMSF (`em_rm_node_id`), which the room's graph does
                # not have → «is in no loaded graph».
                citing = [e.edge_source for e in graph.edges
                          if e.edge_type == "has_linked_resource"
                          and e.edge_target == self.resource_id
                          and getattr(graph.find_node_by_id(e.edge_source), "node_type", "")
                          in ("representation_model", "representation_model_sf",
                              "representation_model_doc")]
                if citing and obj.get("em_rm_node_id") not in citing:
                    obj["em_rm_node_id"] = citing[0]
                with context.temp_override(active_object=obj, object=obj,
                                           selected_objects=[obj]):
                    done = bpy.ops.em.asset_prepare_for_use("EXEC_DEFAULT", use={"web"})
                if done != {"FINISHED"}:
                    raise RuntimeError(f"{name}: the web version was not made")
                return dict(PREPARED)

            before = _section(graph)
            try:
                out = web_version.send_web_version(
                    graph, self.resource_id, prepare=prepare, store_url=_store_url(graph),
                    upload=lambda f: _send(where, f["url"], f.get("checksum"),
                                           f.get("media_type") or web_version.GLB_MEDIA))
            except Exception as exc:  # noqa: BLE001 — the reason is the user's
                self.report({"ERROR"}, f"web version not sent: {exc}")
                return {"CANCELLED"}
            if not out["ok"]:
                self.report({"ERROR"}, out["error"])
                return {"CANCELLED"}
            # the version, its step and — when the room lacks them — the RM,
            # its epoch and its datablock (MICRO RM e aggancio)
            emit_delta(graph, before, [out["rm_id"]] if out["rm_id"] else [])
            self.report({"INFO"}, web_version.said(out, graph))
            resolve_active(context, graph)
            return {"FINISHED"}

    class EM_OT_files_open_where(bpy.types.Operator):
        """Open where it is: the folder of this file"""
        bl_idname = "em.files_open_where"
        bl_label = "Open where it is"
        path: bpy.props.StringProperty()  # type: ignore

        def execute(self, context):
            folder = self.path if os.path.isdir(self.path) else os.path.dirname(self.path)
            bpy.ops.wm.path_open(filepath=folder)
            return {"FINISHED"}

    class EM_OT_files_keep(bpy.types.Operator):
        """Keep on this computer: copy the node's bytes of these files into the
        cache (named by their sha256, checked) — to work offline from a room"""
        bl_idname = "em.files_keep"
        bl_label = "Keep on this computer"
        resource_id: bpy.props.StringProperty(default="")  # type: ignore

        amount: bpy.props.EnumProperty(  # type: ignore
            name="Download", items=AMOUNTS, default="ALL",
            description="How much to download: less, when the disk does not hold everything")

        def _rows(self, graph):
            """The files to ask for → ``(rows of Files, tilesets left)``."""
            rows = [r for r in ULTIMI["results"] if r["state"] == "on_node" and r.get("sha256")
                    and (not self.resource_id or r["id"] == self.resource_id)]
            if self.resource_id:
                return rows, 0
            # EMT-H · a tileset is taken whole only when its own row asks
            whole = [r for r in rows if not is_tileset(_data(graph.find_node_by_id(r["id"])))]
            return whole, len(rows) - len(whole)

        def _sums(self, context, graph):
            """MICRO EMT-I · the sums of this download: every file of the
            study but the whole tilesets, or the one asked for."""
            from . import room_counts
            asked = {r["id"] for r in self._rows(graph)[0]}
            models = {r["sha"]: r for r in room_counts.scene_rows(context, graph)}
            rows, seen = [], set()
            for r in ULTIMI["results"]:
                sha, data = r.get("sha256") or "", _data(graph.find_node_by_id(r["id"]))
                if not sha or sha in seen or not (r["id"] in asked or (
                        not self.resource_id and r["state"] in ("both", "on_disk")
                        and not is_tileset(data))):
                    continue
                seen.add(sha)
                known, path = models.get(sha) or {}, r.get("path") or ""
                rows.append({"sha": sha, "kind": known.get("kind") or "document",
                             # a version kept as a file: no library is written
                             "asset": known.get("asset") or "", "library": False,
                             "where": "" if r["id"] in asked else "disk",
                             "size": os.path.getsize(path) if os.path.isfile(path)
                             else data.get("size_bytes")})
            return room_counts.sums(rows, self.amount,
                                    "This file" if self.resource_id else "This room")

        def invoke(self, context, event):
            graph = _graph(context)
            if graph is None or not self._rows(graph)[0]:
                return self.execute(context)
            self.amount = "ALL"
            self.said = self._sums(context, graph)
            if self.said["refusal"] and self.said["propose"]:
                self.amount = self.said["propose"]
            return context.window_manager.invoke_props_dialog(
                self, width=560, title="Download", confirm_text="Download")

        def draw(self, context):
            from .room_counts import draw_sums
            draw_sums(self.layout, self.said)
            if not self.resource_id:
                self.layout.prop(self, "amount")

        def execute(self, context):
            from . import room as room_cfg
            from .asset_versions import bring_file
            graph = _graph(context)
            if graph is None or not room_cfg.room().get("room_id"):
                self.report({"ERROR"}, "not in a room: nothing to keep from")
                return {"CANCELLED"}
            rows, left = self._rows(graph)
            if left:
                self.report({"INFO"}, f"{left} tileset(s) not downloaded whole: "
                                      f"«Download» on a tileset's own row takes it")
            sums = self._sums(context, graph)
            self.report({"INFO"}, sums["line"])
            if sums["refusal"]:
                self.report({"ERROR"}, f"Nothing downloaded: {sums['refusal']}")
                return {"CANCELLED"}
            kept = 0
            for r in rows:
                if sums["wanted"] is not None and r["sha256"] not in sums["wanted"]:
                    continue
                ext = os.path.splitext(r.get("name") or "")[1]
                try:
                    kept += bring_file(r["sha256"], ext if ext[1:].isalnum() else "")[2]
                except Exception as exc:  # noqa: BLE001 — one file never stops the others
                    self.report({"WARNING"}, f"{r.get('name')}: {exc}")
            resolve_active(context, graph)
            self.report({"INFO"}, f"kept {kept} file(s) on this computer")
            return {"FINISHED"}

    class EM_OT_new_em_project(bpy.types.Operator):
        """New EM project…: the standard tree (EM/ with DosCo/ and proxies/, RB/,
        SB/, RM/, README.md, LICENCE.md) in a new folder"""
        bl_idname = "em.new_em_project"
        bl_label = "New EM project…"
        directory: bpy.props.StringProperty(subtype="DIR_PATH")  # type: ignore
        name: bpy.props.StringProperty(name="Name", default="New EM project")  # type: ignore

        def invoke(self, context, event):
            context.window_manager.fileselect_add(self)
            return {"RUNNING_MODAL"}

        def execute(self, context):
            from s3dgraphy import api
            try:
                out = api.create_em_project(bpy.path.abspath(self.directory), self.name)
            except FileExistsError as exc:
                self.report({"ERROR"}, str(exc))
                return {"CANCELLED"}
            self.report({"INFO"}, f"{out['root']}: made {', '.join(out['made'])}")
            return {"FINISHED"}

    class EM_OT_reorder_em_project(bpy.types.Operator):
        """Reorder by the EM standard…: a PREVIEW of what would move into the
        standard tree; nothing moves without your yes, nothing is overwritten"""
        bl_idname = "em.reorder_em_project"
        bl_label = "Reorder by the EM standard…"
        directory: bpy.props.StringProperty(subtype="DIR_PATH")  # type: ignore

        def invoke(self, context, event):
            root = project_root(context) or (os.path.dirname(bpy.data.filepath)
                                             if bpy.data.filepath else "")
            self.directory = root
            PREVIEW["plan"] = []
            if root:
                from s3dgraphy import api
                PREVIEW["plan"] = api.em_project_reorder_plan(root)
            return context.window_manager.invoke_props_dialog(self, width=520)

        def draw(self, context):
            col = self.layout.column()
            col.label(text=f"Project: {self.directory or '—'}", icon="FILE_FOLDER")
            plan = PREVIEW.get("plan") or []
            if not plan:
                col.label(text="Already in the standard tree: nothing to do.", icon="CHECKMARK")
            for step in plan[:24]:
                col.label(text=(f"make {step['to']}/" if step["action"] == "mkdir"
                                else f"{step['from']} → {step['to']}"),
                          icon="NEWFOLDER" if step["action"] == "mkdir" else "FORWARD")
            col.label(text="OK moves these; nothing is overwritten.", icon="INFO")

        def execute(self, context):
            from s3dgraphy.project_tree import apply_plan
            plan = PREVIEW.get("plan") or []
            if not plan or not self.directory:
                return {"CANCELLED"}
            done = apply_plan(self.directory, plan, confirmed=True)
            self.report({"INFO"}, "; ".join(done[:6]))
            return {"FINISHED"}

    return (EM_OT_files_check, EM_OT_files_filter, EM_OT_files_find_here,
            EM_OT_files_upload, EM_OT_files_send_web_version,
            EM_OT_files_open_where, EM_OT_files_keep, EM_OT_new_em_project, EM_OT_reorder_em_project)


#: the reorder's preview between invoke and the yes
PREVIEW: Dict[str, Any] = {"plan": []}


def draw(layout, context) -> None:  # pragma: no cover — bpy
    """Files: the list says itself (MICRO tre pannelli, 13 Oct 2026) — no
    «Check files» to press, no counters as buttons: the check runs by itself
    (`check_soon`), ↻ runs it again."""
    from . import files_list
    files_list.draw(layout, context, ULTIMI.get("results") or [])


def check_soon(delay: float = 0.5) -> None:  # pragma: no cover — bpy
    """Check the files of the active graph in a moment, by itself: at the
    entry in a room, when a .blend is opened (after every sync `check_scene`
    does it). It touches the disk and, in a room, the node: never at a
    redraw."""
    import bpy  # type: ignore
    if bpy.app.timers.is_registered(_check_now):
        bpy.app.timers.unregister(_check_now)
    bpy.app.timers.register(_check_now, first_interval=delay)


def _check_now():  # pragma: no cover — bpy
    import bpy  # type: ignore
    try:
        from ..functions import is_graph_available
        context = bpy.context
        ok, graph = is_graph_available(context)
        if ok and graph is not None:
            resolve_active(context, graph)
            # …and Project storage's archives, when there is a room to ask
            from . import backups, scene_package
            backups._refresh(None)
            scene_package._refresh(None)
        else:
            # MICRO EMT-I · a room's graph is not in the .blend: what the file
            # remembers of it says what is here
            from . import room_counts
            room_counts.at_opening(context)
        for window in getattr(context.window_manager, "windows", []):
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    except Exception as exc:  # noqa: BLE001 — the ↻ is there
        print(f"[files] not checked by itself: {exc}")
    return None


def _on_load(_dummy=None):  # pragma: no cover — bpy
    from .room_counts import OPENED
    OPENED.clear()
    ULTIMI.update({"graph_id": "", "results": [], "bucket": {}, "moved": []})
    check_soon(1.0)


def filter_chips(c: Dict[str, int]) -> List[tuple]:
    """R2 · ``(state, icon, "● 3 on the disk")`` of each state present: a chip
    says its sign, its count and its word, so it reads as a filter."""
    from ..state_symbols import sign
    out = []
    for state, n in c.items():
        if n:
            icon, text, _ = sign("file." + state)
            glyph, _sp, label = text.partition(" ")
            out.append((state, icon, f"{glyph} {n} {label}"))
    return out


_CLASSES: tuple = ()


def register():  # pragma: no cover — bpy
    import bpy  # type: ignore
    global _CLASSES
    _CLASSES = _operator_classes()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    _on_load_persistent = bpy.app.handlers.persistent(_on_load)
    if _on_load_persistent not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(_on_load_persistent)


def unregister():  # pragma: no cover — bpy
    import bpy  # type: ignore
    for h in list(bpy.app.handlers.load_post):
        if getattr(h, "__name__", "") == "_on_load" and getattr(h, "__module__", "") == __name__:
            bpy.app.handlers.load_post.remove(h)
    if bpy.app.timers.is_registered(_check_now):
        bpy.app.timers.unregister(_check_now)
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:  # noqa: BLE001
            pass
