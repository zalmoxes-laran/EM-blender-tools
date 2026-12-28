"""Regression · the cache of the room (MICRO EMT-E, E.D. 22 Dec 2026: «a function
to keep always»).

Offline: no node, no bucket, no network. The node is a FAKE held in this
process (a dict of digests → bytes): the transport of the room importer
(``room_import.node.upload_asset``), the probe ``file_states.node_probe``, the
GET and HEAD of the room client (``room._urlopen``) and the GET of
«Download the package» (``scene_package._urlopen``) read and write it. The
bucket is a LOCAL object store (a folder), registered with s3Dgraphy's
``register_store`` and named by ``EM_OBJECT_STORE``. The operators run as they
are, through ``bpy.ops``: only the doors to the outside are replaced.

One line, from anywhere (nothing of the user's is opened or saved):

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_room_cache.py \\
        -- /tmp/emt-e/cache.json

The graph (built here, by s3Dgraphy's constructors, with edges the connections
datamodel allows — ``has_linked_resource`` from a unit, an RM, a document):

* **US1 — proxy**: its file on the disk, the node does not have it (and
  **US2 — proxy**, the same, for the upload to the room);
* **an RM** (``RM_ep1``) whose asset has a master (on the disk) and two
  versions, **LOD0** (web: on the disk AND on the node) and **LOD1**
  (realtime: only on the node);
* **a reality-based model** (the 3D file of document D.05, the RB survey):
  only on the node.

The cases (PASSA / DIFETTO / NP):

* RC1 ``build_rows`` says «only on the disk» (``on_disk``), «only in the room»
  (``on_node``) and «in both» (``both``), one row per asset, the versions in
  the card;
* RC2 «Keep on this computer» brings LOD1 and the RB model into the cache
  (``em_cache/files/<hex[:2]>/<hex>``): their state becomes ``both``;
* RC3 «Upload to the bucket» puts the proxy's file in the bucket under its
  own id, bytes read back;
* RC4 «Free local copies» (after «Verify bytes») moves the proxy's disk copy
  into ``.em_freed/<stamp>/``: it is not on the disk any more;
* RC5 «Upload to the room» sends a second proxy's file (US2), and only it, to
  the transport; it becomes ``both`` (its bytes are kept in the cache);
* RC6 the cache is never freed: US2, promoted to the bucket and verified,
  is read by the resolver from the cache; «Free local copies» leaves the
  cache copy (and the project's file) where they are;
* RC7 «Download the package» writes ``<stem>-package-<sha12>.blend`` in the
  folder asked (its digest checked), unpacked by a background Blender;
* RC8 Files and Project storage are drawn in Exchange;
* RC9 (MICRO EMT-I, before RC2) the sums in one line before «Download»; on a
  disk almost full nothing is asked of the node, and less is proposed;
* RC10 Sync brings a model; the .blend is closed WITHOUT saving and opened
  again: the model comes back from the cache, no byte asked of the node; on a
  disk almost full Sync downloads nothing and says why;
* RC11 at the opening of the .blend of a room: «N here · M changed · K only
  online», from the graph or, when it is not in memory, from what the file
  remembers; with no network what is not here is missing;
* RC12 a model with three levels on a small disk: nothing by default, only the
  lightest when asked for less, each level asked of the node once; the sums of
  «Compose a .blend from the graph» and of «Bring the models of this study».

Exit 1 when a case is DIFETTO.
"""
import glob
import hashlib
import importlib
import io
import json
import os
import shutil
import sys
import time
import traceback
import types
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = os.environ.get("EMT_E_WORK", "/tmp/emt-e/run-cache")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti.json")

shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
SITE = os.path.join(WORK, "site")
PKG = os.path.join(WORK, "pkg")
os.makedirs(SITE)
os.makedirs(PKG)
for pattern in ("s3dgraphy-*.whl", "dtcstamp-*.whl"):
    for whl in glob.glob(os.path.join(REPO, "wheels", "cp313", pattern)):
        with zipfile.ZipFile(whl) as z:
            z.extractall(SITE)
sys.path.insert(0, SITE)
for name in [n for n in sys.modules if n == "s3dgraphy" or n.startswith("s3dgraphy.")]:
    del sys.modules[name]
os.symlink(REPO, os.path.join(PKG, "emtools_wc"))
sys.path.insert(0, PKG)

import s3dgraphy  # noqa: E402
from s3dgraphy import api  # noqa: E402
from s3dgraphy.multigraph.multigraph import multi_graph_manager  # noqa: E402
from s3dgraphy.nodes.document_node import DocumentNode  # noqa: E402
from s3dgraphy.nodes.representation_node import RepresentationModelNode  # noqa: E402
from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit  # noqa: E402
from s3dgraphy.resources import object_store  # noqa: E402

addon = importlib.import_module("emtools_wc")
addon.register()


def M(name):
    return importlib.import_module("emtools_wc." + name)


FS = M("sync_manager.file_states")
FL = M("sync_manager.files_list")
ROOM = M("sync_manager.room")
AV = M("sync_manager.asset_versions")
SP = M("sync_manager.scene_package")
RC = M("sync_manager.room_counts")
SC = M("sync_manager.scene_check")
SYNC_OPS = M("sync_manager.operators")
from s3dgraphy.room_import import node as UP  # noqa: E402

RESULTS = []


def case(code, title, ok, seen, np_reason=""):
    esito = "NP" if np_reason else ("PASSA" if ok else "DIFETTO")
    RESULTS.append({"case": code, "title": title, "esito": esito, "seen": seen,
                    **({"np": np_reason} if np_reason else {})})
    print(f"[EMT-E] {code} {esito}: {title}")
    if esito == "DIFETTO":
        print("        ", json.dumps(seen, default=str)[:1500])


def sha_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ═════════════════════════════════════════════════════════════════════════════
# The working .blend (in WORK: the cache and the quarantine are beside it)
# ═════════════════════════════════════════════════════════════════════════════
BLEND = os.path.join(WORK, "study", "study.blend")
os.makedirs(os.path.dirname(BLEND))
bpy.ops.wm.save_as_mainfile(filepath=BLEND)
FILES = os.path.join(WORK, "study", "files")
os.makedirs(FILES)


def write(name, data):
    path = os.path.join(FILES, name)
    with open(path, "wb") as fh:
        fh.write(data)
    return path


B = {
    "proxy": b"glTF proxy US1 " + b"p" * 64,
    "proxy2": b"glTF proxy US2 " + b"q" * 64,
    "master": b"blend master RM_ep1 " + b"m" * 64,
    "lod0": b"glTF lod0 web RM_ep1 " + b"0" * 64,
    "lod1": b"glTF lod1 realtime RM_ep1 " + b"1" * 64,
    "rb": b"ply reality-based D.05 " + b"r" * 64,
}
H = {k: sha_hex(v) for k, v in B.items()}
PATH = {"proxy": write("US1_proxy.glb", B["proxy"]),
        "proxy2": write("US2_proxy.glb", B["proxy2"]),
        "master": write("RM_ep1_master.glb", B["master"]),
        "lod0": write("RM_ep1_lod0.glb", B["lod0"])}
#: LOD1 and the RB model are NOT on the disk: their path is where they would be
PATH["lod1"] = os.path.join(FILES, "RM_ep1_lod1.glb")
PATH["rb"] = os.path.join(FILES, "D05_survey.ply")

# ═════════════════════════════════════════════════════════════════════════════
# The fake node and the local bucket
# ═════════════════════════════════════════════════════════════════════════════
NODE = {H["lod0"]: B["lod0"], H["lod1"]: B["lod1"], H["rb"]: B["rb"]}
SENT = []        # what the transport received: (path, sha256)
BASE, ROOM_ID = "https://fake-node.invalid/em", "emte-room"
ROOM._session.update({"base_url": BASE, "room_id": ROOM_ID, "token": "t"})
FS.node_probe = lambda: (lambda hexd: hexd in NODE)
FS._personal = lambda base: False


def _upload_asset(base, room, path, sha256, media_type, token, *a, **k):
    with open(path, "rb") as fh:
        data = fh.read()
    hexd = sha_hex(data)
    SENT.append({"path": path, "sha256": hexd, "base": base, "room": room})
    already = hexd in NODE
    NODE[hexd] = data
    return {"sha256": hexd, "already": already, "created": not already}


UP.upload_asset = _upload_asset


GETS = []        # the digests whose BYTES were asked of the node


class _Answer(io.BytesIO):
    status = 200

    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data)), "Content-Type": ""}


def _node_get(request, timeout=None):
    url = request.full_url if hasattr(request, "full_url") else str(request)
    hexd = next((h for h in NODE if h in url), None)
    if hexd is None:
        raise OSError(f"fake node: nothing at {url}")
    if request.get_method() == "GET":
        GETS.append(hexd)
    return _Answer(NODE[hexd])


ROOM._urlopen = _node_get
OPS_SENT = []
SYNC_OPS.emit_op = lambda op, *a, **k: OPS_SENT.append(op)

BUCKET = os.path.join(WORK, "bucket")
os.makedirs(BUCKET)


class LocalStore(object_store.ObjectStore):
    """A bucket in a folder: the five operations, nothing else."""
    name = "emte_local"
    PUTS = []

    def locator(self, key):
        return f"s3://emte-bucket/{key}"

    def key_of(self, locator):
        p = "s3://emte-bucket/"
        text = str(locator or "")
        return text[len(p):] if text.startswith(p) else None

    def key_for(self, resource_id, filename):
        return f"em/{resource_id}/{filename}"

    def _p(self, key):
        return os.path.join(BUCKET, *key.split("/"))

    def stat(self, key):
        p = self._p(key)
        return {"size": os.path.getsize(p), "etag": ""} if os.path.isfile(p) else None

    def sha256(self, key):
        with open(self._p(key), "rb") as fh:
            return sha_hex(fh.read())

    def put(self, path, key):
        LocalStore.PUTS.append({"path": path, "key": key})
        os.makedirs(os.path.dirname(self._p(key)), exist_ok=True)
        shutil.copyfile(path, self._p(key))

    def delete(self, key):
        os.remove(self._p(key))


object_store.register_store("emte_local", lambda cfg: LocalStore())
os.environ.update({"EM_OBJECT_STORE": "emte_local", "S3_ENDPOINT": "http://bucket.invalid",
                   "S3_BUCKET": "emte-bucket"})

# ═════════════════════════════════════════════════════════════════════════════
# The graph, active in the scene
# ═════════════════════════════════════════════════════════════════════════════
GID = "emte-cache"
g = s3dgraphy.Graph(GID) if hasattr(s3dgraphy, "Graph") else None
if g is None:
    from s3dgraphy.graph import Graph
    g = Graph(GID)
g.add_node(StratigraphicUnit("US1", "US1", "the unit of the proxy"))
api.add_resource(g, resource_id="US1_proxy", name="US 1 — proxy", kind="3d_model",
                 files=[{"url": PATH["proxy"], "checksum": "sha256:" + H["proxy"]}])
g.add_edge("US1_has_linked_resource_US1_proxy", "US1", "US1_proxy", "has_linked_resource")
g.add_node(StratigraphicUnit("US2", "US2", "the unit of the second proxy"))
api.add_resource(g, resource_id="US2_proxy", name="US 2 — proxy", kind="3d_model",
                 files=[{"url": PATH["proxy2"], "checksum": "sha256:" + H["proxy2"]}])
g.add_edge("US2_has_linked_resource_US2_proxy", "US2", "US2_proxy", "has_linked_resource")
g.add_node(RepresentationModelNode("RM_ep1", name="RM epoch 1", type="RM", description=""))
api.add_resource(g, resource_id="RM_ep1_master", name="RM epoch 1 — model", kind="3d_model",
                 tier="master",
                 files=[{"url": PATH["master"], "checksum": "sha256:" + H["master"]}])
g.add_edge("RM_ep1_has_linked_resource_master", "RM_ep1", "RM_ep1_master",
           "has_linked_resource")
V = {}
for lv, use in (("lod0", "web"), ("lod1", "realtime")):
    V[lv] = api.add_version(g, "RM_ep1_master", level=lv, use=[use], residency="resident",
                            files=[{"path": os.path.basename(PATH[lv]), "url": PATH[lv],
                                    "checksum": "sha256:" + H[lv],
                                    "size_bytes": len(B[lv])}])["version_id"]
g.add_node(DocumentNode("D05", "D.05", "Reality-based survey of the area (RB)"))
api.add_resource(g, resource_id="D05_rb", name="D.05 — reality-based survey", kind="3d_model",
                 files=[{"url": PATH["rb"], "checksum": "sha256:" + H["rb"]}])
g.add_edge("D05_has_linked_resource_D05_rb", "D05", "D05_rb", "has_linked_resource")
multi_graph_manager.graphs[GID] = g
EM = bpy.context.scene.em_tools
entry = EM.graphml_files.add()
entry.name = GID
EM.active_file_index = 0
C = bpy.context


def states():
    return {r["id"]: r["state"] for r in FS.ULTIMI["results"]}


def rows():
    return FL.build_rows(g, FS.ULTIMI["results"], FS.ULTIMI.get("described"))


def run(code, title, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        case(code, title, False, {"exception": repr(exc), "tb": traceback.format_exc()[-1500:]})


# ── RC1 · build_rows: only on the disk, only in the room, in both ─────────────
def rc1():
    FS.resolve_active(C, g)
    st = states()
    rr = rows()
    by = {r["id"]: r for r in rr}
    rm = next((r for r in rr if r.get("asset_id") and r.get("members")), {})
    members = {m["id"]: m["state"] for m in rm.get("members", [])}
    seen = {"states": st, "rows": [(r["id"], r["file"], r["state"], r.get("versions"))
                                   for r in rr], "members": members,
            "summary": FL.summary_line(FL.row_counts(rr), in_room=True)}
    ok = (st.get("US1_proxy") == "on_disk" and st.get("US2_proxy") == "on_disk"
          and st.get(V["lod0"]) == "both" and st.get(V["lod1"]) == "on_node"
          and st.get("D05_rb") == "on_node" and st.get("RM_ep1_master") == "on_disk"
          and by.get("US1_proxy", {}).get("state") == "on_disk"
          and by.get("D05_rb", {}).get("state") == "on_node"
          # the RM is ONE row (master + its two versions), its card lists the three
          and len([r for r in rr if r.get("asset_id") == rm.get("asset_id")]) == 1
          and members == {"RM_ep1_master": "on_disk", V["lod0"]: "both",
                          V["lod1"]: "on_node"}
          and by.get("US1_proxy", {}).get("what") == "proxy"
          and by.get("D05_rb", {}).get("what") == "document"
          and rm.get("what") == "rm")
    case("RC1", "build_rows distingue solo sul disco / solo nella stanza / in tutti e due "
         "(proxy, RM con LOD0 e LOD1, modello reality-based)", ok, seen)


# ── RC2 · Keep on this computer ───────────────────────────────────────────────
def rc2():
    r = bpy.ops.em.files_keep(resource_id="")
    st = states()
    cache = os.path.join(AV.cache_folder(), AV.CACHE_DIR, "files")
    kept = {k: glob.glob(os.path.join(cache, H[k][:2], H[k] + "*")) for k in ("lod1", "rb")}
    on = {k: len(p) == 1 and open(p[0], "rb").read() == B[k] for k, p in kept.items()}
    kept = {k: p[0] if p else "" for k, p in kept.items()}
    seen = {"op": str(r), "states": st, "kept": kept, "bytes_ok": on}
    ok = (r == {"FINISHED"} and all(on.values())
          and st.get(V["lod1"]) == "both" and st.get("D05_rb") == "both"
          and all(p.startswith(os.path.join(os.path.dirname(BLEND), "em_cache"))
                  for p in kept.values()))
    case("RC2", "«Keep on this computer»: LOD1 e il modello RB da solo nella stanza a "
         "in tutti e due, nella cache accanto al .blend", ok, seen)


# ── RC3 · Upload to the bucket ───────────────────────────────────────────────
def rc3():
    LocalStore.PUTS.clear()
    r = bpy.ops.em.files_bucket_promote(resource_id="US1_proxy")
    key = "em/US1_proxy/US1_proxy.glb"
    in_bucket = os.path.join(BUCKET, "em", "US1_proxy", "US1_proxy.glb")
    node = g.find_node_by_id("US1_proxy")
    seen = {"op": str(r), "puts": LocalStore.PUTS, "url": (node.data or {}).get("url")}
    ok = (r == {"FINISHED"} and len(LocalStore.PUTS) == 1
          and os.path.samefile(LocalStore.PUTS[0]["path"], PATH["proxy"])
          and LocalStore.PUTS[0]["key"] == key
          and open(in_bucket, "rb").read() == B["proxy"]
          and (node.data or {}).get("url") == f"s3://emte-bucket/{key}")
    case("RC3", "«Upload to the bucket» passa al bucket il file del proxy, sotto il suo id",
         ok, seen)


# ── RC4 · Free local copies ──────────────────────────────────────────────────
def rc4():
    check = bpy.ops.em.files_bucket_check(deep=True)
    aligned = {k: v["state"] for k, v in (FS.ULTIMI.get("bucket") or {}).items()}
    before = states().get("US1_proxy")
    r = bpy.ops.em.files_free_local("EXEC_DEFAULT", confirm_masters=True, permanent=False)
    freed = glob.glob(os.path.join(os.path.dirname(BLEND), ".em_freed", "*", "US1_proxy.glb"))
    after = states().get("US1_proxy")
    seen = {"check": str(check), "aligned": aligned, "op": str(r), "freed": freed,
            "before": before, "after": after,
            "master_still_here": os.path.isfile(PATH["master"])}
    ok = (check == {"FINISHED"} and aligned.get("US1_proxy") == "aligned"
          and r == {"FINISHED"} and not os.path.exists(PATH["proxy"])
          and len(freed) == 1 and open(freed[0], "rb").read() == B["proxy"]
          and before == "on_disk" and after not in ("on_disk", "both")
          # what the bucket does not hold is never freed
          and os.path.isfile(PATH["master"]) and os.path.isfile(PATH["lod0"]))
    case("RC4", "«Free local copies»: la copia del proxy, verificata nel bucket, lascia il "
         "disco (in .em_freed accanto al .blend); il resto resta", ok, seen)


# ── RC5 · Upload to the room ─────────────────────────────────────────────────
def rc5():
    SENT.clear()
    r = bpy.ops.em.files_upload(resource_id="US2_proxy")
    st = states()
    seen = {"op": str(r), "sent": SENT, "states": st, "ops": len(OPS_SENT)}
    ok = (r == {"FINISHED"} and len(SENT) == 1
          and os.path.samefile(SENT[0]["path"], PATH["proxy2"])
          and SENT[0]["sha256"] == H["proxy2"] and SENT[0]["room"] == ROOM_ID
          and st.get("US2_proxy") == "both" and st.get("US1_proxy") != "both")
    case("RC5", "«Upload to the room» passa al trasporto il file del proxy US2 e solo quello; "
         "diventa in tutti e due", ok, seen)


# ── RC6 · the cache is never freed ───────────────────────────────────────────
def rc6():
    st = states()
    path2 = next((r.get("path") for r in FS.ULTIMI["results"] if r["id"] == "US2_proxy"), "")
    cache = os.path.join(AV.cache_folder(), AV.CACHE_DIR)
    promote = bpy.ops.em.files_bucket_promote(resource_id="US2_proxy")
    check = bpy.ops.em.files_bucket_check(deep=True)
    aligned = (FS.ULTIMI.get("bucket") or {}).get("US2_proxy", {})
    r = _cancelled_ok(lambda: bpy.ops.em.files_free_local(
        "EXEC_DEFAULT", confirm_masters=True, permanent=False))
    cached = glob.glob(os.path.join(cache, "files", H["proxy2"][:2], H["proxy2"] + "*"))
    seen = {"state": st.get("US2_proxy"), "resolver_path": path2, "promote": str(promote),
            "check": str(check), "aligned": {k: aligned.get(k) for k in ("state", "path")},
            "free": str(r), "cached": cached, "project_file": os.path.isfile(PATH["proxy2"])}
    ok = (st.get("US2_proxy") == "both" and len(cached) == 1
          and os.path.isfile(PATH["proxy2"]) and promote == {"FINISHED"})
    case("RC6", "la cache non si libera mai: dopo «Upload to the room» la copia nella cache "
         "e il file del progetto restano anche dopo «Free local copies»", ok, seen)


# ── RC7 · Download the package ───────────────────────────────────────────────
def rc7():
    pkg_src = os.path.join(WORK, "package-src.blend")
    bpy.ops.wm.save_as_mainfile(filepath=pkg_src, copy=True)
    data = open(pkg_src, "rb").read()
    hexd = sha_hex(data)
    NODE[hexd] = data
    SP._urlopen = _node_get
    SP._listing[:] = [{"sha256": hexd, "filename": "study.blend", "label": "emte",
                       "size": len(data)}]
    folder = os.path.join(WORK, "another-computer")
    os.makedirs(folder)
    r = bpy.ops.em.scene_package_download(sha256=hexd, folder=folder, open_it=False)
    target = os.path.join(folder, SP.package_name("study.blend", hexd))
    seen = {"op": str(r), "target": target, "listing": os.listdir(folder)}
    ok = (r == {"FINISHED"} and os.path.isfile(target)
          # (and the .blend1 the background Blender leaves when it saves)
          and sorted(x for x in os.listdir(folder) if not x.endswith(".blend1"))
          == [os.path.basename(target)]
          and os.path.basename(target) == f"study-package-{hexd[:12]}.blend")
    # the digest is checked: other bytes under that name are refused
    NODE[hexd] = data + b"x"
    os.remove(target)
    r2 = _cancelled_ok(lambda: bpy.ops.em.scene_package_download(
        sha256=hexd, folder=folder, open_it=False))
    seen["tampered"] = {"op": str(r2), "listing": os.listdir(folder)}
    ok = ok and "CANCELLED" in r2 and not os.path.exists(target)
    NODE[hexd] = data
    case("RC7", "«Download the package» scrive il pacchetto nella cartella chiesta "
         "(digest verificato)", ok, seen)


def _cancelled_ok(fn):
    try:
        return fn()
    except RuntimeError as exc:      # an operator that CANCELLED with an ERROR report
        return {"CANCELLED", str(exc)[:200]}


# ── RC8 · Files and Project storage are drawn in Exchange ────────────────────
def rc8():
    T = bpy.types
    parents = {n: getattr(getattr(T, n, None), "bl_parent_id", None)
               for n in ("EM_PT_resources", "EM_PT_project_storage", "EM_PT_shelf",
                         "VIEW3D_PT_em_publication_deck", "EM_PT_exchange_exports")}

    class Rec:
        lines = []

        def __getattr__(self, name):
            def call(*a, **k):
                if name in ("label", "operator", "prop", "menu"):
                    Rec.lines.append((name, k.get("text") or (a[0] if a else "")))
                return Rec()
            return call

        def __setattr__(self, name, value):
            pass

    drawn = {}
    for n in ("EM_PT_resources", "EM_PT_project_storage"):
        Rec.lines = []

        class _P:
            layout = Rec()
        try:
            getattr(T, n).draw(_P(), C)
            drawn[n] = len(Rec.lines)
        except Exception as exc:  # noqa: BLE001
            drawn[n] = f"!! {exc!r}"
    ws = getattr(T, "EM_PT_ws_exchange", None)
    seen = {"parents": parents, "drawn": drawn,
            "exchange": getattr(ws, "bl_label", None),
            "delivery_gone": not hasattr(T, "EM_PT_ws_delivery")}
    ok = (ws is not None and ws.bl_label == "Exchange"
          and all(p == "EM_PT_ws_exchange" for p in parents.values())
          and all(isinstance(v, int) and v > 0 for v in drawn.values())
          and seen["delivery_gone"])
    case("RC8", "Files e Project storage sono disegnati in Exchange", ok, seen)


# ── RC9 · the sums before the download ───────────────────────────────────────
def rc9():
    GETS.clear()
    real = RC.free_here
    files = os.path.join(AV.cache_folder(), AV.CACHE_DIR, "files")
    RC.free_here = lambda: 10 ** 9 + 10            # 10 bytes more than the reserve
    try:
        r = _cancelled_ok(lambda: bpy.ops.em.files_keep(resource_id=""))
    finally:
        RC.free_here = real
    model = types.SimpleNamespace(resource_id="", amount="ALL")

    cls = next(c for c in FS._CLASSES if c.__name__ == "EM_OT_files_keep")
    model._rows = lambda graph: cls._rows(model, graph)
    s = cls._sums(model, C, g)
    want = {"here": sum(len(B[k]) for k in ("proxy", "proxy2", "master", "lod0")),
            "todo": sum(len(B[k]) for k in ("lod1", "rb"))}
    said = (f"This room: {RC.human(want['here'] + want['todo'])} · already here: "
            f"{RC.human(want['here'])} · to download: {RC.human(want['todo'])} · free on the disk: ")
    # the dialogs of «Download» and of «Sync the scene…» are drawn with it
    drawn = []

    class Rec:
        def __getattr__(self, name):
            def call(*a, **k):
                drawn.append(k.get("text") or (a[-1] if a else name))
                return Rec()
            return call
    model.layout, model.said = Rec(), s
    cls.draw(model, C)
    sync = next(c for c in SC._CLASSES if c.__name__ == "EM_OT_scene_check")
    sync.draw(types.SimpleNamespace(layout=Rec(), _sums={**s, "refusal": "not enough space"}), C)
    seen = {"op": str(r), "gets": list(GETS), "line": s["line"], "want": said, "drawn": drawn}
    ok = (drawn.count("amount") == 2 and "Not enough space" in drawn
          and "CANCELLED" in r and "not enough space" in str(r) and not GETS
          and not os.path.isdir(files) and s["line"].startswith(said) and not s["refusal"])
    case("RC9", "prima di «Download» il conto in una riga; col disco quasi pieno non si chiede "
         "niente al nodo e lo si dice", ok, seen)


# ── RC10 · what was downloaded outlives «close without saving» ───────────────
def list_graph():
    em = bpy.context.scene.em_tools
    em.graphml_files.clear()
    em.graphml_files.add().name = GID
    em.active_file_index = 0


def add_model(rid, size):
    """An RM whose glb (a cube) only the node holds. → its digest"""
    bpy.ops.mesh.primitive_cube_add(size=size)
    obj, path = bpy.context.object, os.path.join(WORK, rid + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True)
    bpy.data.objects.remove(obj)
    with open(path, "rb") as fh:
        data = fh.read()
    hexd = sha_hex(data)
    NODE[hexd] = data
    if g.find_node_by_id("RM_cube") is None:
        g.add_node(RepresentationModelNode("RM_cube", name="RM cube", type="RM", description=""))
    api.add_resource(g, resource_id=rid, name=rid, kind="3d_model",
                     files=[{"url": f"RM/{rid}.glb", "checksum": "sha256:" + hexd}])
    g.find_node_by_id(rid).data["residency"] = "resident"
    g.add_edge(f"RM_cube_has_{rid}", "RM_cube", rid, "has_linked_resource")
    return hexd


def cubes():
    return [o.name for o in bpy.data.objects if str(o.get("em_resource_id") or "").startswith("cube")]


def rc10():
    # the models of the cases above are not glTF: this case has its own
    for n in [n for n in g.nodes if n.node_id not in ("US1", "US2", "D05", "RM_ep1")]:
        n.data["residency"] = "reference"
    SYNC_OPS.current_session = lambda context=None: types.SimpleNamespace(seated=True, joined=True)
    hexd = add_model("cube_a", 1.0)
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    GETS.clear()
    real = RC.free_here
    RC.free_here = lambda: 10 ** 9
    full = SC.check_scene(bpy.context, g, download=True)
    RC.free_here = real
    none = {"gets": list(GETS), "cubes": cubes(), "why": full["no_room"]}
    first = SC.check_scene(bpy.context, g, download=True)
    came, asked = cubes(), list(GETS)
    kept = glob.glob(os.path.join(os.path.dirname(BLEND), "em_cache", "files", hexd[:2], hexd + "*"))
    bpy.ops.wm.open_mainfile(filepath=BLEND)          # closed without saving
    list_graph()
    gone = cubes()
    GETS.clear()
    SC.check_scene(bpy.context, g, download=True)
    seen = {"full_disk": none, "line": first["count"]["line"], "came": came, "asked": asked,
            "kept": kept, "after_reopening": gone, "back": cubes(), "asked_again": list(GETS)}
    ok = (not none["gets"] and not none["cubes"] and "not enough space" in none["why"]
          and first["count"]["line"].startswith("This room: ") and len(came) == 1
          and asked == [hexd] and len(kept) == 1 and gone == [] and len(cubes()) == 1 and not GETS)
    case("RC10", "chiudere senza salvare non fa riscaricare: il modello torna dalla cache, zero "
         "byte chiesti al nodo; col disco pieno Sync non scarica e dice perché", ok, seen)


# ── RC11 · the line at the opening ───────────────────────────────────────────
def rc11():
    add_model("cube_b", 2.0)
    SC.check_scene(bpy.context, g, download=False)    # the file remembers the study's files
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    seen = {}

    def opened(what, listed):
        bpy.ops.wm.open_mainfile(filepath=BLEND)
        if listed:
            list_graph()
        before = len(GETS)
        FS._check_now()                               # what the opening does by itself
        seen[what] = RC.OPENED.get("line")
        assert len(GETS) == before, "the opening downloads nothing"
    opened("no graph in memory", False)
    probe = FS.node_probe
    FS.node_probe = lambda: None
    opened("offline", False)
    FS.node_probe = probe
    # the room has a newer version of the model the scene holds
    add_model("cube_a2", 3.0)
    g.add_edge("cube_a2_rev", "cube_a2", "cube_a", "was_revision_of")
    opened("with the graph", True)

    class Rec:
        lines = []

        def label(self, text="", icon=""):
            Rec.lines.append(text)
    RC.draw_opened(Rec())
    seen["drawn"] = Rec.lines
    # a .blend that works in no room says nothing
    room_id, ROOM._session["room_id"] = ROOM._session["room_id"], None
    seen["no room"] = RC.at_opening(bpy.context, g)
    ROOM._session["room_id"] = room_id
    ok = (seen["no graph in memory"] == "1 here · 0 changed · 1 only online"
          and seen["offline"] == "1 here · 0 changed · 0 only online · 1 missing (room not connected)"
          and seen["with the graph"] == "0 here · 1 changed · 1 only online"
          and seen["drawn"] == [seen["with the graph"]] and seen["no room"] == "")
    case("RC11", "all'apertura del .blend: qui, cambiati, solo online; senza rete mancanti", ok, seen)


# ── RC12 · the levels of a model, a composition, the models of the study ─────
def rc12():
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    list_graph()
    for i in ("cube_a", "cube_a2", "cube_b"):
        g.find_node_by_id(i).data["residency"] = "reference"
    g.add_node(RepresentationModelNode("RM_levels", name="RM levels", type="RM", description=""))
    digest = {"master": add_model("cube_m", 4.0)}
    g.edges[:] = [e for e in g.edges if e.edge_target != "cube_m"]
    g.add_edge("RM_levels_has_cube_m", "RM_levels", "cube_m", "has_linked_resource")
    for level, size in (("lod1", 5.0), ("lod2", 6.0)):
        # the bytes of a cube, not a resource of their own: a version of cube_m
        digest[level] = add_model("tmp_" + level, size)
        g.find_node_by_id("tmp_" + level).data["residency"] = "reference"
        api.add_version(g, "cube_m", level=level, use=["web"], residency="resident",
                        files=[{"path": f"{level}.glb", "url": f"RM/{level}.glb",
                                "checksum": "sha256:" + digest[level]}])
    for level, size in (("master", 9000), ("lod1", 5000), ("lod2", 1000)):
        node = next(n for n in g.nodes if (getattr(n, "data", None) or {}).get("checksum")
                    == "sha256:" + digest[level] and n.data.get("residency") == "resident")
        node.data["size_bytes"] = size
    GETS.clear()
    real = RC.free_here
    RC.free_here = lambda: 10 ** 9 + 4000        # lod2 twice (cache, library), no more
    full = SC.check_scene(bpy.context, g, download=True)
    before = list(GETS)
    light = SC.check_scene(bpy.context, g, download=True, amount="LIGHT")
    RC.free_here = real
    lib = light["libraries"]
    seen = {"refusal": full["count"]["refusal"], "propose": full["count"]["propose"],
            "before": before, "gets": list(GETS), "levels": lib["fetched_levels"],
            "why_not": lib["why_not"], "digest": digest}
    ok = (seen["propose"] == "LIGHT" and "«Light levels»: 1 kB" in seen["refusal"] and not before
          and seen["gets"] == [digest["lod2"]] and lib["fetched_levels"] == ["RM levels@lod2"])
    everything = SC.check_scene(bpy.context, g, download=True)
    seen["all"] = {"line": everything["count"]["line"], "gets": list(GETS),
                   "levels": everything["libraries"]["fetched_levels"]}
    ok = ok and sorted(GETS) == sorted(digest.values())      # each one, once
    # the library lost: its files are still in the cache
    lib_path = AV.library_abspath("cube_m", ROOM_ID)
    bpy.ops.wm.open_mainfile(filepath=BLEND)
    list_graph()
    os.remove(lib_path)
    GETS.clear()
    again = SC.check_scene(bpy.context, g, download=True)
    seen["library lost"] = {"gets": list(GETS), "levels": again["libraries"]["fetched_levels"]}
    ok = ok and not GETS and len(again["libraries"]["fetched_levels"]) == 3
    # a composition: one file here, one to fetch
    BC, SO = M("sync_manager.blend_compose"), M("sync_manager.study_offer")
    to = os.path.join(WORK, "project", "em_cache", "files", digest["lod1"][:2], digest["lod1"] + ".glb")
    source = {"how": "fetch", "file": to, "fetch": [{"sha256": digest["lod1"], "to": to}]}
    plan = {"project_folder": os.path.join(WORK, "project"), "fetch": source["fetch"],
            "items": [{"source": {"file": PATH["lod0"]}}, {"source": source}]}
    ROOM._SIZES.clear()
    here, there = RC.human(len(B["lod0"])), RC.human(len(NODE[digest["lod1"]]))
    models = {"on_disk": [{"file": PATH["lod0"]}], "only_in_room": [{"source": source}]}
    seen["compose"], seen["models"] = BC.plan_sums(plan)["line"], SO.models_sums(models)["line"]
    want = f"already here: {here} · to download: {there} · "
    got = BC.fetch_files(plan["fetch"])
    seen["fetched"], seen["again"] = got, BC.plan_sums(plan)["line"]
    ok = (ok and want in seen["compose"] and want in seen["models"] and got["fetched"] == 1
          and "to download: 0 B" in seen["again"])
    case("RC12", "poco spazio: si propone «Light levels» e arriva solo il livello leggero; persa la "
         "libreria si rifà dalla cache; il conto di «Compose» e di «Bring the models»", ok, seen)


META = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "blender": bpy.app.version_string,
        "s3dgraphy": getattr(s3dgraphy, "__version__", "?")}
for code, title, fn in (("RC1", "build_rows", rc1), ("RC9", "sums", rc9), ("RC2", "keep", rc2),
                        ("RC3", "upload bucket", rc3), ("RC4", "free local", rc4),
                        ("RC5", "upload room", rc5), ("RC6", "cache protected", rc6),
                        ("RC7", "download package", rc7), ("RC8", "Exchange", rc8),
                        ("RC10", "closed without saving", rc10), ("RC11", "opening", rc11),
                        ("RC12", "levels", rc12)):
    run(code, title, fn)
META["ended"] = time.strftime("%Y-%m-%d %H:%M:%S")
tally = {}
for r in RESULTS:
    tally[r["esito"]] = tally.get(r["esito"], 0) + 1
META["tally"] = tally
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as fh:
    json.dump({"meta": META, "cases": RESULTS}, fh, indent=1, default=str)
print("[EMT-E] tally:", tally, "→", OUT)
sys.exit(1 if tally.get("DIFETTO") else 0)
