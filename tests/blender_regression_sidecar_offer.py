"""Regression · MICRO EMT-F, Blender follows EMStudio (`study_offer`).

E.D., 23 Dec 2026: in «With an app» EMStudio leads and EM Tools follows. The
study is loaded in EMStudio; Blender, which serves the sidecar, receives it.
This test is EMStudio's side played by a fake WebSocket client on a real
sidecar server:

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_sidecar_offer.py \\
        -- /tmp/emt-f/esiti_offer.json

Offline; nothing of the user's is opened or saved. The add-on of THIS working
copy (a symlink in the scratch folder, as the multigraph test does),
s3dgraphy from ``wheels/cp313``. The em.json is the multigraph file 5 of
``blender_regression_multigraph.py`` (two graphs, codes AAA and BBB, US1 in
both), built here; the "other study" is a copy of the same file under
another name.

Cases (each PASSA / DIFETTO, in the JSON):

* PREP   · the study prepared as «Write proxy files» leaves it: two proxies of
           AAA in ``proxies/AAA/``, their digests in the graph, saved; then
           US2.glb gets other bytes (its digest no longer matches).
* EMPTY  · rule 1. Empty Blender, ``request_snapshot`` → ``snapshot_unavailable``;
           ``study_offer`` (reason auto, graph AAA) → ``study_offer_result``
           accepted, both graphs loaded, AAA active, the proxies in the scene
           with their qualified names (US2 flagged), the snapshot arrived BY
           ITSELF, once, and it is AAA.
* SAME   · rule 2. The same path with graph BBB → only activated; the
           snapshot of BBB follows.
* OTHER  · rule 3. Another em.json → refused, the reason names the open file.
* GATE   · rule 4. ``em_sync_accept = nothing`` → refused with the reason.
* PANEL  · «Where you work» says the study and its numbers; with nothing
           loaded it says «Waiting for EMStudio…»; Model Workshop draws
           «Bring the models of this study», and the operator runs.
* WIRE   · the descriptor declares ``study_offer`` among what it receives.

In ``-b`` Blender's timers do not run while the script does, so the drain is
called by hand: the same function, another caller.

Exit 0 when every case is PASSA, 1 otherwise.
"""
import glob
import hashlib
import importlib
import json
import os
import shutil
import socket
import sys
import time
import traceback
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = os.environ.get("EMT_F_WORK", "/tmp/emt-f/offer")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti_offer.json")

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
from s3dgraphy import get_graph  # noqa: E402
from s3dgraphy.multigraph.multigraph import multi_graph_manager  # noqa: E402

addon = importlib.import_module("emtools_wc")
addon.register()


def M(name):
    return importlib.import_module("emtools_wc." + name)


C = bpy.context
SC = C.scene
EM = SC.em_tools
IMPORT = getattr(bpy.ops, "import")
ops = M("sync_manager.operators")
try:
    so = M("sync_manager.study_offer")
except ImportError:         # a build before EMT-F: the cases say what it does
    so = None
wire = M("sync_bridge.wire")
WsClient = M("sync_bridge.ws_client").WsClient

GA, GB = "emtc-scavo-A", "emtc-blocchi-B"
CA, CB = "AAA", "BBB"


# ── the study: file 5 of the multigraph test ─────────────────────────────────

def _section(gid, code, name, epoch, units):
    p = gid[-1]
    ep_id = f"{p}_ep"
    nodes = [{"id": ep_id, "node_type": "EpochNode", "name": epoch[0],
              "data": {"start_time": epoch[1], "end_time": epoch[2], "color": epoch[3]}}]
    edges = []
    for uname, udesc in units:
        uid = f"{p}_{uname.lower()}"
        nodes.append({"id": uid, "node_type": "US", "name": uname, "description": udesc,
                      "data": {}})
        edges.append({"id": f"{uid}_ep", "edge_type": "has_first_epoch",
                      "source": uid, "target": ep_id})
    return {"graph_id": gid, "name": name, "code": code, "nodes": nodes, "edges": edges}


def build_study(path):
    doc = {"header": {"format": "em.json", "version": "1.0", "schema_version": 2},
           "active_graph_id": GA, "graphs": {
               GA: _section(GA, CA, "Scavo A", ("Età romana", -100, 200, "#CC3322"),
                            [("US1", "Muro del grafo A"), ("US2", "Pavimento del grafo A")]),
               GB: _section(GB, CB, "Blocchi B", ("Età medievale", 800, 1100, "#2244CC"),
                            [("US1", "Blocco del grafo B"), ("US3", "Crollo del grafo B")]),
           }}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    return path


def reset_scene():
    """The scene as at start: no row, no graph, no object."""
    while len(EM.graphml_files):
        EM.graphml_files.remove(0)
    multi_graph_manager.graphs.clear()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    if so is not None:
        so.LAST.clear()
    try:
        M("optimizations")._proxy_name_cache.clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        from emtools_wc.object_cache import invalidate_object_cache
        invalidate_object_cache()
    except Exception:  # noqa: BLE001
        pass


def row_index(gid):
    return next((i for i, r in enumerate(EM.graphml_files) if r.name == gid), -1)


def cube(name, loc=(0, 0, 0)):
    import bmesh
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    SC.collection.objects.link(ob)
    ob.location = loc
    return ob


def sha(path):
    return "sha256:" + hashlib.sha256(open(path, "rb").read()).hexdigest()


class Rec:
    """A layout that RECORDS what it is asked to draw."""
    lines: list = []

    def __init__(self, depth=0):
        self.depth = depth
        self.enabled = self.alert = self.active = True
        self.scale_y = self.scale_x = 1.0

    def _sub(self, *a, **k):
        return Rec(self.depth + 1)
    row = column = box = split = _sub

    def separator(self, *a, **k):
        pass

    def label(self, text="", icon="NONE", **k):
        if text:
            Rec.lines.append("  " * self.depth + f"[{icon}] {text}")

    def operator(self, idname, text="", icon="NONE", **k):
        Rec.lines.append("  " * self.depth + f"<{idname}> {text}")

        class _Op:
            pass
        return _Op()

    def prop(self, *a, **k):
        pass

    def menu(self, *a, **k):
        pass


# ── the fake EMStudio ───────────────────────────────────────────────────────

RECEIVED = []


def port_free():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def drain():
    srv = ops._server
    end = time.time() + 5
    while srv.inbox.empty() and time.time() < end:
        time.sleep(0.05)
    ops._drain_inbox()


def wait_for(kind, within=5.0, after=0):
    end = time.time() + within
    while time.time() < end:
        for m in RECEIVED[after:]:
            if m.get("type") == kind:
                return m
        time.sleep(0.05)
    return None


def send(client, kind, payload=None):
    client.send(json.dumps(wire.envelope(kind, payload or {}, source="emstudio")))


def offer(client, path, gid, code, reason="auto"):
    mark = len(RECEIVED)
    send(client, "study_offer", {"path": path, "graph_id": gid, "graph_code": code,
                                 "reason": reason})
    drain()
    got = wait_for("study_offer_result", after=mark)
    return ((got or {}).get("payload") or {}), mark


# ── the cases ───────────────────────────────────────────────────────────────

RESULTS = []
STUDY = os.path.join(WORK, "studio", "omonimie.em.json")
OTHER = os.path.join(WORK, "altro", "altro.em.json")


def case(cid, title):
    def wrap(fn):
        t0 = time.time()
        try:
            issues, seen = fn()
        except Exception as exc:  # noqa: BLE001
            issues, seen = [f"the case stopped: {exc!r}"], {"traceback": traceback.format_exc()[-1500:]}
        res = {"id": cid, "titolo": title, "esito": "DIFETTO" if issues else "PASSA",
               "problemi": issues, "visto": seen, "secondi": round(time.time() - t0, 1)}
        RESULTS.append(res)
        print(f"[EMT-F] {cid}: {res['esito']} · {'; '.join(issues)[:300]}")
        return fn
    return wrap


@case("PREP", "The study as «Write proxy files» leaves it, US2.glb with other bytes")
def prep():
    issues, seen = [], {}
    reset_scene()
    build_study(STUDY)
    build_study(OTHER)
    seen["load"] = str(IMPORT.em_emjson(filepath=STUDY))
    bpy.ops.em.graph_activate(index=row_index(GA))
    a1, a2 = cube(f"{CA}.US1", (0, 0, 0)), cube(f"{CA}.US2", (2, 0, 0))
    for o in C.view_layer.objects:
        o.select_set(False)
    a1.select_set(True)
    a2.select_set(True)
    seen["write"] = str(bpy.ops.em.proxies_write_files(which="ALL"))
    seen["save"] = str(bpy.ops.export.em_save())
    folder = os.path.join(os.path.dirname(STUDY), "proxies", CA)
    seen["files"] = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
    for u in ("US1", "US2"):
        if f"{u}.glb" not in seen["files"]:
            issues.append(f"proxies/{CA}/{u}.glb not written")
    text = open(STUDY, encoding="utf-8").read()
    seen["digests_saved"] = [u for u in ("US1", "US2")
                             if os.path.isfile(os.path.join(folder, f"{u}.glb"))
                             and sha(os.path.join(folder, f"{u}.glb")) in text]
    if seen["digests_saved"] != ["US1", "US2"]:
        issues.append(f"digests in the saved em.json: {seen['digests_saved']}")
    # US2 gets other bytes (a valid glb: US1's) — its digest no longer matches
    if os.path.isfile(os.path.join(folder, "US1.glb")):
        shutil.copyfile(os.path.join(folder, "US1.glb"), os.path.join(folder, "US2.glb"))
    reset_scene()
    seen["empty_after"] = (len(EM.graphml_files), len(bpy.data.objects))
    if seen["empty_after"] != (0, 0):
        issues.append(f"the scene is not empty: {seen['empty_after']}")
    return issues, seen


PORT = port_free()
ops._start(PORT)
CLIENT = WsClient(f"ws://127.0.0.1:{PORT}/",
                  on_message=lambda raw: RECEIVED.append(json.loads(raw)))
CLIENT.connect(timeout=5)
_end = time.time() + 5
while ops.client_count() < 1 and time.time() < _end:
    time.sleep(0.05)


@case("EMPTY", "Rule 1: empty Blender, the study arrives, the snapshot leaves by itself")
def empty():
    issues, seen = [], {"clients": ops.client_count()}
    send(CLIENT, "request_snapshot")
    drain()
    un = wait_for("snapshot_unavailable")
    seen["unavailable"] = ((un or {}).get("payload") or {}).get("reason")
    if seen["unavailable"] != "no_graph_loaded":
        issues.append(f"request_snapshot answered {seen['unavailable']!r}")
    if wait_for("snapshot", 0.3):
        issues.append("a snapshot with no graph")
    res, mark = offer(CLIENT, STUDY, GA, CA)
    seen["result"] = res
    if not res.get("accepted"):
        issues.append(f"not accepted: {res.get('reason')}")
    missing_keys = {"accepted", "reason", "path", "loaded_graphs", "active", "proxies_loaded",
                    "proxies_missing", "models_on_disk", "models_only_in_room"} - set(res)
    if missing_keys:
        issues.append(f"keys missing in the result: {sorted(missing_keys)}")
    if sorted(res.get("loaded_graphs") or []) != sorted([GA, GB]):
        issues.append(f"loaded_graphs {res.get('loaded_graphs')}")
    if res.get("active") != GA:
        issues.append(f"active {res.get('active')!r}")
    if res.get("proxies_loaded") != 2 or res.get("proxies_missing") != 0:
        issues.append(f"proxies loaded {res.get('proxies_loaded')}, missing "
                      f"{res.get('proxies_missing')}")
    if res.get("proxies_digest_differs") != ["US2"]:
        issues.append(f"digest flagged for {res.get('proxies_digest_differs')}")
    if (res.get("models_on_disk"), res.get("models_only_in_room")) != (0, 0):
        issues.append(f"models {res.get('models_on_disk')}/{res.get('models_only_in_room')}")
    snap = wait_for("snapshot", after=mark)
    doc = ((snap or {}).get("payload") or {}).get("doc") or {}
    seen["snapshot_graph"] = (doc.get("graph") or {}).get("graph_id")
    if seen["snapshot_graph"] != GA:
        issues.append(f"snapshot by itself: {seen['snapshot_graph']!r}")
    order = [m.get("type") for m in RECEIVED[mark:]]
    seen["order"] = order
    if order.count("snapshot") != 1:
        issues.append(f"snapshots after the offer: {order.count('snapshot')}")
    if "study_offer_result" in order and "snapshot" in order and \
            order.index("snapshot") < order.index("study_offer_result"):
        issues.append("the snapshot left before the result")
    host = ((snap or {}).get("payload") or {}).get("host") or {}
    seen["scene_proxies"] = host.get("scene_proxies")
    if sorted(host.get("scene_proxies") or []) != ["A_us1", "A_us2"]:
        issues.append(f"the snapshot's scene_proxies {host.get('scene_proxies')}")
    objs = {o.name: o for o in bpy.data.objects}
    seen["objects"] = sorted(objs)
    for name in (f"{CA}.US1", f"{CA}.US2"):
        o = objs.get(name)
        if o is None:
            issues.append(f"{name} not in the scene")
        elif "Proxy" not in [c.name for c in o.users_collection]:
            issues.append(f"{name} not in «Proxy»")
    # placed where it was written: AAA.US1 was a unit cube at the origin
    u1 = objs.get(f"{CA}.US1")
    if u1 is not None:
        ws = [u1.matrix_world @ v.co for v in u1.data.vertices]
        box = [round(min(w[i] for w in ws), 3) for i in range(3)] + \
              [round(max(w[i] for w in ws), 3) for i in range(3)]
        seen["us1_box"] = box
        if box != [-0.5, -0.5, -0.5, 0.5, 0.5, 0.5]:
            issues.append(f"AAA.US1 came back at {box}")
    icons = {u.name: u.icon for u in EM.stratigraphy.units}
    seen["unit_icons"] = icons
    if icons.get("US1") != "LINKED":
        issues.append(f"US1's icon {icons.get('US1')!r}")
    if ops.ULTIMO_MESSAGGIO.get("tipo") != "study_offer":
        issues.append(f"the panel's last inbound {ops.ULTIMO_MESSAGGIO}")
    # a later request_snapshot gets the snapshot (the branch of always)
    mark = len(RECEIVED)
    send(CLIENT, "request_snapshot")
    drain()
    if wait_for("snapshot", after=mark) is None:
        issues.append("a later request_snapshot was not answered")
    return issues, seen


@case("SAME", "Rule 2: the same study, another graph — only activated")
def same():
    issues, seen = [], {}
    n_objects = len(bpy.data.objects)
    res, mark = offer(CLIENT, STUDY, GB, CB, reason="asked")
    seen["result"] = res
    if not res.get("accepted") or res.get("active") != GB:
        issues.append(f"accepted {res.get('accepted')}, active {res.get('active')!r}: "
                      f"{res.get('reason')}")
    if "same study" not in str(res.get("reason")):
        issues.append(f"reason {res.get('reason')!r}")
    if len(EM.graphml_files) != 2:
        issues.append(f"rows {len(EM.graphml_files)}: the file was loaded again")
    if EM.graphml_files[EM.active_file_index].name != GB:
        issues.append("BBB is not the active row")
    snap = wait_for("snapshot", after=mark)
    seen["snapshot_graph"] = ((((snap or {}).get("payload") or {}).get("doc") or {})
                              .get("graph") or {}).get("graph_id")
    if seen["snapshot_graph"] != GB:
        issues.append(f"snapshot after activation: {seen['snapshot_graph']!r}")
    if len(bpy.data.objects) != n_objects:
        issues.append(f"objects {n_objects} → {len(bpy.data.objects)}")
    return issues, seen


@case("OTHER", "Rule 3: another study is refused, named")
def other():
    issues, seen = [], {}
    res, mark = offer(CLIENT, OTHER, GA, CA)
    seen["result"] = res
    if res.get("accepted"):
        issues.append("accepted another study")
    if res.get("reason") != "Blender has another study open: omonimie.em.json":
        issues.append(f"reason {res.get('reason')!r}")
    if wait_for("snapshot", 0.5, after=mark):
        issues.append("a snapshot after a refusal")
    if EM.graphml_files[EM.active_file_index].name != GB:
        issues.append("the active graph changed")
    return issues, seen


@case("GATE", "Rule 4: the gate at nothing refuses, with the reason")
def gate():
    issues, seen = [], {}
    SC.em_sync_accept = "nothing"
    try:
        res, _mark = offer(CLIENT, STUDY, GA, CA)
    finally:
        SC.em_sync_accept = "everything"
    seen["result"] = res
    if res.get("accepted") or "accepts nothing from EMStudio" not in str(res.get("reason")):
        issues.append(f"gate nothing: {res}")
    # selection accepts (rule 4): the same study, activated
    SC.em_sync_accept = "selection"
    try:
        res2, _mark = offer(CLIENT, STUDY, GA, CA)
    finally:
        SC.em_sync_accept = "everything"
    seen["selection"] = {k: res2.get(k) for k in ("accepted", "active", "reason")}
    if not res2.get("accepted") or res2.get("active") != GA:
        issues.append(f"gate selection: {seen['selection']}")
    return issues, seen


@case("PANEL", "Where you work and Model Workshop")
def panel():
    issues, seen = [], {}
    where = M("sync_manager.where")
    state = where.read_state(C)
    chip = where.chip(state)
    seen["place"] = state.get("place")
    seen["line"] = chip.get("line")
    if state.get("place") == where.PLACE_EMSTUDIO:
        text = (chip.get("line") or {}).get("text", "")
        if not text.startswith("From EMStudio: omonimie.em.json · 2 graphs · 2 proxies"):
            issues.append(f"the line after the offer: {text!r}")
    else:
        issues.append(f"place {state.get('place')!r}, not With EMStudio")
    # nothing loaded, EMStudio connected → waiting
    s2 = dict(state, study_loaded=False, offer_line="")
    waiting = where.chip(s2).get("line") or {}
    seen["waiting"] = waiting.get("text")
    if waiting.get("text") != "Waiting for EMStudio: open a study there and it arrives here":
        issues.append(f"waiting line {waiting}")
    Rec.lines = []

    class _P:
        layout = Rec()
    M("workstations").EM_PT_ws_model_workshop.draw(_P(), C)
    seen["model_workshop"] = list(Rec.lines)
    if not any("<em.bring_study_models>" in ln for ln in Rec.lines):
        issues.append("«Bring the models of this study» not drawn in Model Workshop")
    try:
        seen["bring"] = str(bpy.ops.em.bring_study_models())
    except RuntimeError as exc:
        seen["bring"] = str(exc)[:300]
    if seen["bring"] != "{'FINISHED'}":
        issues.append(f"bring_study_models: {seen['bring']}")
    return issues, seen


@case("WIRE", "The descriptor declares study_offer")
def wire_case():
    issues, seen = [], {}
    info = ops._host_info(C, None)
    rec = ((info.get("connector") or {}).get("vendor") or {}).get("receives") or []
    seen["receives"] = rec
    if "study_offer" not in rec:
        issues.append(f"receives {rec}")
    return issues, seen


CLIENT.close()
ops._stop()
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump({"meta": {"blender": bpy.app.version_string,
                        "s3dgraphy": getattr(s3dgraphy, "__version__", "?"),
                        "finished": time.strftime("%Y-%m-%d %H:%M:%S")},
               "casi": RESULTS}, fh, ensure_ascii=False, indent=1, default=str)
tally = {}
for r in RESULTS:
    tally[r["esito"]] = tally.get(r["esito"], 0) + 1
print(f"[EMT-F] {tally} → {OUT}")
sys.exit(0 if all(r["esito"] == "PASSA" for r in RESULTS) else 1)
