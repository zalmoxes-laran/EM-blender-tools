"""Regression · the ghost of a Cesium tileset (MICRO EMT-H, 28 Dec 2026).

Offline: the node is a small HTTP server of this process on 127.0.0.1, which
honours ``Range`` as the real one does and counts every byte it sends. Nothing
of the user's is opened, saved or deleted: each run works in a new temporary
folder.

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_ghost.py \\
        -- /tmp/emt-h/ghost.json

Three models: ``RM_tiles`` (a .3tz only, in Earth coordinates, its coarsest tile
with a KTX2 texture), ``RM_levels`` (meshes with levels, and a tileset),
``RM_static`` (one mesh, and a tileset). The cases (PASSA / DIFETTO / NP):

* GH8 (first) without an EPSG the ghost is not placed, and it says so;
* GH1 the first is a ghost: bytes sent for it, name, look, mark, place;
* GH2 the other two come as meshes, their tilesets are never asked for;
* GH3 a second Sync brings nothing;
* GH4 Files says it in words;
* GH5 the ghost is no proxy, no RM, no file, no upload, even named as a unit;
* GH6 «Download» of everything leaves the tilesets on the node;
* GH7 «More detail here» starts from the ghost, and its tiles stay ghosts;
* GH10 (EMT-J) the heights follow `ecef_heights` of the tileset and
  `vertical_reference` of the study;
* GH9 a real tileset, by ``EMT_H_REAL=<path of a .3tz>`` (read only); with
  ``EMT_J_PROXIES=<folder of glb>`` it must lie at the height of the proxies;
* GH11 (EMT-K) without the EGM2008 grid it arrives with the warning, with the
  grid it is corrected. In a Blender of its own (PROJ reads its folders once),
  whose PROJ has an empty user folder; the grid is then linked there. NP when
  the grid is found anyway, or is not on this computer at all.

Where Blender has no pyproj (5.3 has none), ``EMT_WHEELS=<folder of the unpacked
wheels>`` (``wheels/cp313`` and pyproj) stands for what the extension installs.

Exit 1 when a case is DIFETTO.
"""
import glob
import hashlib
import http.server
import importlib
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = tempfile.mkdtemp(prefix="emt-h-")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti.json")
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

#: GH11's own process: the folder that is PROJ's user folder there
GRIDLESS = os.environ.get("EMT_K_GRIDLESS", "")
try:
    import pyproj  # noqa: E402, F401
except ImportError:
    sys.path.append(os.environ.get("EMT_WHEELS") or SITE)

import s3dgraphy  # noqa: E402
from s3dgraphy import api  # noqa: E402
from s3dgraphy.graph import Graph  # noqa: E402
from s3dgraphy.multigraph.multigraph import multi_graph_manager  # noqa: E402
from s3dgraphy.nodes.representation_node import RepresentationModelNode  # noqa: E402
from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit  # noqa: E402

addon = importlib.import_module("emtools_wc")
addon.register()


def M(name):
    return importlib.import_module("emtools_wc." + name)


G = M("sync_manager.ghost")
ROOM = M("sync_manager.room")
SC = M("sync_manager.scene_check")
FS = M("sync_manager.file_states")
FL = M("sync_manager.files_list")
BD = M("sync_manager.blend_detail")
PF = M("sync_manager.project_files")
CMD = M("sync_manager.commands")
C = bpy.context
REAL = os.environ.get("EMT_H_REAL", "")
RESULTS = []


def case(code, title, ok, seen, np_reason=""):
    esito = "NP" if np_reason else ("PASSA" if ok else "DIFETTO")
    RESULTS.append({"case": code, "title": title, "esito": esito, "seen": seen,
                    **({"np": np_reason} if np_reason else {})})
    print(f"[EMT-H] {code} {esito}: {title}")
    print("        ", json.dumps(seen, default=str)[:1800])


def run(code, title, fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        case(code, title, False, {"exception": repr(exc), "tb": traceback.format_exc()[-1500:]})


# ── the node ─────────────────────────────────────────────────────────────────
NODE = {}         # digest → bytes, or the path of a file read by parts
SENT = {}         # digest → bytes sent
ASKED = {}        # digest → requests
OTHER = []        # what is not a GET (an upload would be here)


class Node(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def do_GET(self):
        ref = self.path.rsplit("/", 1)[-1].replace("%3A", ":").split(":")[-1]
        data = NODE.get(ref)
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        size = os.path.getsize(data) if isinstance(data, str) else len(data)
        start, end, code = 0, size - 1, 200
        want = self.headers.get("Range")
        if want:
            a, b = want[len("bytes="):].split("-", 1)
            start, end = ((int(a), min(int(b or size), size - 1)) if a
                          else (max(0, size - int(b)), size - 1))
            code = 206
        if isinstance(data, str):
            with open(data, "rb") as fh:
                fh.seek(start)
                part = fh.read(end - start + 1)
        else:
            part = data[start:end + 1]
        SENT[ref] = SENT.get(ref, 0) + len(part)
        ASKED[ref] = ASKED.get(ref, 0) + 1
        self.send_response(code)
        self.send_header("Content-Length", str(len(part)))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        self.wfile.write(part)

    def _write(self):
        OTHER.append((self.command, self.path))
        self.send_response(500)
        self.end_headers()

    do_PUT = do_POST = do_PATCH = do_DELETE = _write


SERVER = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Node)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
ROOM._session.update({"base_url": "http://127.0.0.1:%d" % SERVER.server_address[1],
                      "room_id": "emth-room", "token": "t"})
FS.node_probe = lambda: (lambda hexd: hexd in NODE)
FS._personal = lambda base: False


def held(data):
    hexd = hashlib.sha256(data).hexdigest()
    NODE[hexd] = data
    return hexd


# ── the files ────────────────────────────────────────────────────────────────
BLEND = os.path.join(WORK, "study", "study.blend")
os.makedirs(os.path.dirname(BLEND))
for obj in list(bpy.data.objects):        # the factory scene's cube, camera, light
    bpy.data.objects.remove(obj)


def glb(name, size):
    bpy.ops.mesh.primitive_cube_add(size=size)
    obj = C.object
    obj.name = name
    path = os.path.join(WORK, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True)
    bpy.data.objects.remove(obj)
    with open(path, "rb") as fh:
        return fh.read()


def with_ktx2(data):
    """The same glb, REQUIRING a KTX2 texture, as Templu Mare's tiles do."""
    n = struct.unpack("<I", data[12:16])[0]
    js, binc = json.loads(data[20:20 + n]), data[28 + n:]
    js["bufferViews"].append({"buffer": 0, "byteOffset": len(binc), "byteLength": 16})
    binc += b"\xabKTX 20\xbb" + b"\0" * 7
    binc += b"\0" * (-len(binc) % 4)
    js["buffers"][0]["byteLength"] = len(binc)
    js.update(images=[{"bufferView": len(js["bufferViews"]) - 1, "mimeType": "image/ktx2"}],
              textures=[{"extensions": {"KHR_texture_basisu": {"source": 0}}}],
              materials=[{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}}],
              extensionsUsed=["KHR_texture_basisu"], extensionsRequired=["KHR_texture_basisu"])
    js["meshes"][0]["primitives"][0]["material"] = 0
    text = json.dumps(js).encode()
    text += b" " * (-len(text) % 4)
    return (struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binc))
            + struct.pack("<I4s", len(text), b"JSON") + text
            + struct.pack("<I4s", len(binc), b"BIN\0") + binc)


#: a point of Templu Mare, in EPSG:4978, and the scene's origin in EPSG:3844
EARTH = (4127535.0, 1734172.0, 4528177.0)
GEOREF = {"epsg": "3844", "shift_x": 327372.0, "shift_y": 448682.0, "shift_z": 0.0}


def tileset(coarse, fine, seed):
    """A .3tz of some MB: one coarse tile, 8 finer, ballast nobody asks for."""
    def box(x, half):
        return {"box": [x, 0, 0, half, 0, 0, 0, half, 0, 0, 0, half]}
    files = {"Data/a.glb": coarse}
    kids = []
    for i in range(8):
        files[f"Data/f{i}.glb"] = fine
        files[f"Data/ballast{i}.glb"] = hashlib.sha256(b"%d-%d" % (seed, i)).digest() * 16384
        x = i * 5.0 - 17.5
        kids.append({"boundingVolume": box(0, 2.5), "geometricError": 0, "content": {"uri": f"Data/f{i}.glb"},
                     "transform": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, 0, 0, 1]})
    files["tileset.json"] = json.dumps({"asset": {"version": "1.1"}, "geometricError": 90, "root": {
        "transform": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, *EARTH, 1],
        "boundingVolume": box(0, 20), "geometricError": 50, "refine": "REPLACE",
        "content": {"uri": "Data/a.glb"}, "children": kids}}).encode()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in sorted(files):
            z.writestr(name, files[name])
        idx = sorted(((hashlib.md5(i.filename.encode()).digest(), i.header_offset) for i in z.infolist()),
                     key=lambda r: struct.unpack("<QQ", r[0]))
        z.writestr("@3dtilesIndex1@", b"".join(d + struct.pack("<Q", o) for d, o in idx))
    return buf.getvalue()


COARSE, FINE = with_ktx2(glb("coarse", 40)), glb("fine", 5)
TILES = {k: held(tileset(COARSE, FINE, i)) for i, k in enumerate(("tiles", "levels", "static"))}
MESH = {k: held(glb(k, s)) for k, s in (("lod0", 3), ("lod1", 2), ("static", 4))}
bpy.ops.wm.save_as_mainfile(filepath=BLEND)

# ── the graph ────────────────────────────────────────────────────────────────
GID = "emth"
g = Graph(GID)


def res(rid, name, owner, hexd, url, media):
    api.add_resource(g, resource_id=rid, name=name, kind="3d_model",
                     files=[{"url": url, "checksum": "sha256:" + hexd}])
    g.find_node_by_id(rid).data.update({"residency": "resident", "url_type": "3d_model",
                                        "media_type": media})
    g.add_edge(f"{owner}_has_linked_resource_{rid}", owner, rid, "has_linked_resource")


for rm in ("RM_tiles", "RM_levels", "RM_static"):
    g.add_node(RepresentationModelNode(rm, name=rm, type="RM", description=""))
for k in TILES:
    res(f"{k}_3tz", f"{k} tileset", f"RM_{k}", TILES[k], f"RB/cesium/{k}.3tz", G.MEDIA_3TZ)
res("levels_mesh", "levels mesh", "RM_levels", MESH["lod0"], "RM/levels.glb", "model/gltf-binary")
api.add_version(g, "levels_mesh", level="lod1", use=["web"], residency="resident",
                files=[{"path": "levels_lod1.glb", "url": "RM/levels_lod1.glb",
                        "checksum": "sha256:" + MESH["lod1"]}])
res("static_mesh", "static mesh", "RM_static", MESH["static"], "RM/static.glb", "model/gltf-binary")
g.add_node(StratigraphicUnit("US1", "US1", "a unit"))
multi_graph_manager.graphs[GID] = g
entry = C.scene.em_tools.graphml_files.add()
entry.name = GID
C.scene.em_tools.active_file_index = 0
GEO = M("georef_manager.graph_sync").get_geo_node(g)


def ghosts():
    C.view_layer.update()
    return [o for o in bpy.data.objects if G.is_ghost(o)]


#: EARTH is 457.197 m above the ellipsoid, 412.6 above the EGM2008 geoid
ELLIPSOIDAL, ORTHOMETRIC = 457.2, 412.6


def see_through(mat):
    nodes = mat.node_tree.nodes if mat.node_tree else ()
    return (mat.surface_render_method == "BLENDED" or mat.diffuse_color[3] < 1
            or any(n.type == "BSDF_TRANSPARENT" for n in nodes))


def span(objs):
    pts = [o.matrix_world @ v.co for o in objs if o.type == "MESH" for v in o.data.vertices]
    return [[round(f(p[i] for p in pts), 2) for i in range(3)] for f in (min, max)]


def size_of(ref):
    return os.path.getsize(NODE[ref]) if isinstance(NODE[ref], str) else len(NODE[ref])


def select(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    C.view_layer.objects.active = obj


def gh8():
    rep = SC.check_scene(C, g, download=True)
    why = [r["reason"] for r in rep["fetch"]["skipped"] + rep["fetch"]["failed"]]
    case("GH8", "senza EPSG il fantasma non si piazza, e si dice",
         not ghosts() and any("no EPSG" in w for w in why), {"why": why})


def gh1():
    GEO.data.update(GEOREF)
    rep = SC.check_scene(C, g, download=True)
    gg = ghosts()
    ref = TILES["tiles"]
    # the bytes counted by the node, GH8's refused attempt included
    seen = {"names": [o.name for o in gg], "sent": SENT.get(ref), "requests": ASKED.get(ref),
            "whole": size_of(ref), "span": span(gg),
            "marks": [(o.get(G.PROP_GHOST), o.get(G.PROP_CHECK)) for o in gg],
            "materials": [(m.name, m.surface_render_method, see_through(m)) for o in gg for m in o.data.materials],
            "tally": SC.counts_line(rep), "sentences": SC.sentences(rep)}
    lo, hi = seen["span"]
    ok = (len(gg) == 1 and gg[0].name.endswith(G.SUFFIX) and gg[0].get(G.PROP_GHOST) == G.SAID
          and "not verified" in gg[0][G.PROP_CHECK] and "KTX2" in gg[0][G.PROP_CHECK]
          and "heights: ellipsoidal (not declared) → orthometric (EGM2008, −44." in gg[0][G.PROP_CHECK]
          and 0 < seen["sent"] < seen["whole"] / 10
          and all(abs(v) < 200 for v in lo[:2] + hi[:2]) and abs((lo[2] + hi[2]) / 2 - ORTHOMETRIC) < 0.5
          and all(38 < b - a < 75 for a, b in zip(lo, hi))
          and gg[0].color[3] == 1.0 and not any(see for *_x, see in seen["materials"]))
    case("GH1", "solo tileset: arriva l'anteprima, letta in parte, al suo posto e opaca", ok, seen)


def gh2():
    meshes = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and not G.is_ghost(o))
    seen = {"objects": meshes, "tilesets asked": {k: ASKED.get(TILES[k], 0) for k in ("levels", "static")},
            "libraries": glob.glob(os.path.join(WORK, "study", "em_cache", "**", "*.blend"), recursive=True)}
    ok = (len(meshes) == 2 and seen["tilesets asked"] == {"levels": 0, "static": 0}
          and len(seen["libraries"]) == 1)
    case("GH2", "mesh con livelli e mesh statica: come oggi, i loro tileset mai chiesti", ok, seen)


def gh3():
    before, n = dict(SENT), len(bpy.data.objects)
    rep = SC.check_scene(C, g, download=True)
    case("GH3", "un secondo Sync non porta nulla",
         SENT == before and len(bpy.data.objects) == n and not rep["only_here"],
         {"objects": n, "only_here": rep["only_here"], "tally": SC.counts_line(rep)})


def gh4():
    FS.resolve_active(C, g)
    tags = {i.id: i.tag for i in C.window_manager.em_files}
    card = G.lines(C.scene.objects, ["tiles_3tz"])
    case("GH4", "Files lo dice a parole",
         any(G.SAID in x for x in card) and any("not verified" in x for x in card)
         and [v for v in tags.values() if "preview" in v] == ["tileset preview in the scene"],
         {"card": card, "tags": tags})


def gh5():
    o = ghosts()[0]
    name = o.name
    o.name = "US1"                          # the worst case: named as a unit
    select(o)
    no = os.path.join(WORK, "no.glb")
    seen = {"proxy_targets": [len(PF.proxy_targets(C, g, selected_only=s)) for s in (True, False)],
            "rm_candidate": M("rm_manager.containers").is_rm_candidate(o),
            "models_to_send": [str(x) for x in (*M("sync_manager.scene_sync").read_models(C, g),
                                                *M("sync_manager.bring").scene_models(C, g))]}
    for what, fn in (("export_proxy_glb", lambda: PF.export_proxy_glb(C, o, no)),
                     ("export_gltf", lambda: CMD._export_gltf(o, C)),
                     ("make_proxy", lambda: M("sync_manager.proxy_hook").make_proxy(C, g, o, "US1"))):
        try:
            seen[what] = str(fn())
        except Exception as exc:  # noqa: BLE001
            seen[what] = f"refused: {exc}"
    seen["promote"] = CMD.promote_model("US1", {"object": o.name}, C, g)
    seen["uploads"] = list(OTHER)
    o.name = name
    ok = (seen["proxy_targets"] == [0, 0] and not seen["rm_candidate"]
          and not any("US1" in x for x in seen["models_to_send"])
          and seen["export_proxy_glb"].startswith("refused") and seen["export_gltf"].startswith("refused")
          and "'ok': False" in seen["make_proxy"] and not seen["promote"]["ok"]
          and not OTHER and not os.path.exists(no))
    case("GH5", "mai un proxy, un RM, un file, un invio", ok, seen)


def gh6():
    before = {k: SENT.get(v, 0) for k, v in TILES.items()}
    r = bpy.ops.em.files_keep(resource_id="")
    after = {k: SENT.get(v, 0) for k, v in TILES.items()}
    case("GH6", "«Download» di tutto lascia i tileset sul nodo", before == after,
         {"op": str(r), "sent": after})


def gh7():
    o = ghosts()[0]
    select(o)
    lo, hi = span([o])
    before = SENT[TILES["tiles"]]
    got = BD.do_more(C, [*lo, *hi], "next")
    gg = ghosts()
    seen = {"loaded": got["loaded"], "dropped": got["dropped"], "ghosts": len(gg),
            "sent": SENT[TILES["tiles"]] - before, "span": span(gg), "was": [lo, hi],
            "said": sorted({x.get(G.PROP_GHOST) for x in gg})}
    ok = (got["loaded"] == 8 and got["dropped"] == 1 and len(gg) == 8 and seen["sent"] < 200000
          and all(x.get(G.PROP_OF) == "tiles_3tz" for x in gg)
          and not PF.proxy_targets(C, g, selected_only=False))
    case("GH7", "«More detail here» parte dal fantasma; i suoi tile restano fuori", ok, seen)


def gh10():
    tiles = g.find_node_by_id("tiles_3tz").data
    seen = {}
    for has, wants, z in (("orthometric", None, ELLIPSOIDAL), ("ellipsoidal", "orthometric", ORTHOMETRIC),
                          ("ellipsoidal", "ellipsoidal", ELLIPSOIDAL),
                          ("orthometric", "ellipsoidal", 2 * ELLIPSOIDAL - ORTHOMETRIC)):
        for o in ghosts():
            bpy.data.objects.remove(o)
        tiles["ecef_heights"] = has
        GEO.data["vertical_reference"] = wants
        SC.check_scene(C, g, download=True)
        gg = ghosts()
        lo, hi = span(gg)
        seen[f"{has} in {wants}"] = {"z": (lo[2] + hi[2]) / 2, "wanted": z, "said": gg[0][G.PROP_CHECK]}
    tiles.pop("ecef_heights")
    GEO.data.pop("vertical_reference")
    case("GH10", "le quote seguono le due dichiarazioni di EMStudio",
         all(abs(v["z"] - v["wanted"]) < 0.5 and "heights: " in v["said"] for v in seen.values()), seen)


def over_the_ground(gg):
    """The proxies of EMT_J_PROXIES (read and removed again) on the preview:
    their span, and how far each base is above the surface straight under or
    over its centre (median, and how many meet it)."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    before = set(bpy.data.objects)
    for path in sorted(glob.glob(os.path.join(os.environ.get("EMT_J_PROXIES") or "/nowhere", "*.glb"))):
        bpy.ops.import_scene.gltf(filepath=path)
    C.view_layer.update()
    new = [o for o in bpy.data.objects if o not in before]
    if not new:
        return None
    verts, faces = [], []
    for o in (o for o in gg if o.type == "MESH"):
        n = len(verts)
        verts += [o.matrix_world @ v.co for v in o.data.vertices]
        faces += [[n + i for i in f.vertices] for f in o.data.polygons]
    ground, gaps = BVHTree.FromPolygons(verts, faces), []
    for o in (o for o in new if o.type == "MESH"):
        lo, hi = span([o])
        hit = ground.ray_cast(Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 2000)), Vector((0, 0, -1)))[0]
        if hit is not None:
            gaps.append(round(lo[2] - hit.z, 2))
    got = {"span": span(new), "met": len(gaps), "median": sorted(gaps)[len(gaps) // 2] if gaps else None,
           "gaps": sorted(gaps)}
    for o in new:
        bpy.data.objects.remove(o)
    return got


def gh9():
    if not os.path.isfile(REAL):
        case("GH9", "un tileset vero", True, {}, "EMT_H_REAL non dato")
        return
    ref = hashlib.sha256(REAL.encode()).hexdigest()       # the whole is never read: any id
    NODE[ref] = REAL
    g.add_node(RepresentationModelNode("RM_real", name="RM_real", type="RM", description=""))
    res("real_3tz", "real tileset", "RM_real", ref, "RB/cesium/real.3tz", G.MEDIA_3TZ)
    GEO.data["datum_operation"] = "EPSG:1645"
    t = time.time()
    rep = SC.check_scene(C, g, download=True)
    gg = [o for o in ghosts() if o.get(G.PROP_OF) == "real_3tz"]
    seen = {"file": os.path.basename(REAL), "whole": size_of(ref), "sent": SENT.get(ref),
            "requests": ASKED.get(ref), "seconds": round(time.time() - t, 2),
            "why_not": rep.get("why_not"), "objects": [o.name for o in gg]}
    if gg:
        seen.update(span=span(gg), faces=sum(len(o.data.polygons) for o in gg if o.type == "MESH"),
                    check=[o.get(G.PROP_CHECK) for o in gg], proxies=over_the_ground(gg))
    case("GH9", "un tileset vero: pochi KB, vicino all'origine della scena",
         bool(gg) and seen["sent"] < 2_000_000
         and all(abs(v) < 500 for v in seen["span"][0][:2] + seen["span"][1][:2])
         # EMT-J · at the height of the proxies, not 44 m above
         and (not seen["proxies"] or seen["proxies"]["met"] > 0 and abs(seen["proxies"]["median"]) < 2)
         and ("TempluMare_2013" not in REAL or abs(seen["span"][0][2] - 490.0) < 0.5), seen)


def middle(objs):
    lo, hi = span(objs)
    return (lo[2] + hi[2]) / 2


def gh11():
    """The parent: the case in a Blender of its own, its rows taken as they are."""
    from pyproj import datadir
    real = next((p for p in (os.path.join(d, G.GRID) for d in G._grid_folders()) if os.path.isfile(p)), "")
    folder, out = os.path.join(WORK, "proj-user"), os.path.join(WORK, "gh11.json")
    os.makedirs(folder)
    env = {k: v for k, v in os.environ.items() if k not in ("PROJ_DATA", "PROJ_LIB", "PROJ_NETWORK")}
    env.update(PROJ_USER_WRITABLE_DIRECTORY=folder, EMT_K_GRIDLESS=folder, EMT_K_GRID=real,
               EMT_WHEELS=os.path.dirname(os.path.dirname(datadir.__file__)))
    got = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python", os.path.abspath(__file__),
                          "--", out], env=env, capture_output=True, text=True, timeout=300)
    if not os.path.isfile(out):
        raise RuntimeError(got.stdout[-1500:] + got.stderr[-500:])
    with open(out) as fh:
        for r in json.load(fh)["cases"]:
            case(r["case"], r["title"], r["esito"] == "PASSA", r["seen"], r.get("np", ""))


def gh11_here():
    title = "senza griglia arriva con l'avviso, con la griglia si corregge"
    real, link = os.environ.get("EMT_K_GRID", ""), os.path.join(GRIDLESS, G.GRID)
    try:
        G.geoid_undulation(22.79, 45.52)
        return case("GH11", title, True, {}, "la griglia si trova lo stesso su questo computer")
    except G.NoGrid:
        pass
    if not real:
        return case("GH11", title, True, {}, "la griglia non c'è su questo computer: manca la seconda metà")
    GEO.data.update(GEOREF)
    seen, ok = {}, {}

    def files():
        FS.resolve_active(C, g)
        return next(i.tag for i in C.window_manager.em_files if i.id == "tiles_3tz")

    def look(key):
        gg = ghosts()
        seen[key] = {"n": len(gg), "z": middle(gg), "uncertain": [bool(o.get(G.PROP_UNCERTAIN)) for o in gg],
                     "check": gg[0].get(G.PROP_CHECK), "card": G.lines(C.scene.objects, ["tiles_3tz"]), "tag": files()}
        return seen[key]

    def right(s, z, uncertain):
        warned = any(x.startswith("Height uncertain: ") for x in s["card"])
        return (abs(s["z"] - z) < 0.5 and all(u is uncertain for u in s["uncertain"]) and warned is uncertain
                and ("height uncertain" in s["tag"]) is uncertain
                and ("not converted" in s["check"]) is uncertain)
    # 1 · no grid: it arrives, as the file has it, and says so; again at the next Sync
    rep = SC.check_scene(C, g, download=True)
    said = [x for x in SC.sentences(rep) if "Height uncertain" in x]
    ok["arriva"] = right(look("senza griglia"), ELLIPSOIDAL, True) and len(said) == 1
    SC.check_scene(C, g, download=True)
    ok["resta"] = right(look("altro Sync senza"), ELLIPSOIDAL, True)
    # 2 · the .blend is opened again elsewhere (no store in memory), the grid comes, Sync
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    G._STORES.clear()
    os.symlink(real, link)
    before, was = (dict(SENT), dict(ASKED)), ghosts()[0]
    rep = SC.check_scene(C, g, download=True)
    ok["si corregge"] = (right(look("con la griglia"), ORTHOMETRIC, False) and (SENT, ASKED) == before
                         and ghosts() == [was] and len(rep["heights_corrected"]) == 1)
    here = span(ghosts())
    SC.check_scene(C, g, download=True)
    ok["una volta sola"] = span(ghosts()) == here
    # 3 · as if it had come with the grid from the start
    bpy.data.objects.remove(was)
    SC.check_scene(C, g, download=True)
    seen["da capo"] = {"mossa": here, "nuova": span(ghosts())}
    ok["come da capo"] = all(abs(a - b) < 0.02 for p, q in zip(here, span(ghosts())) for a, b in zip(p, q))
    # 4 · converted tiles, and no grid here: finer ones are refused, as before
    os.unlink(link)
    G._STORES.clear()
    select(ghosts()[0])
    try:
        BD.do_more(C, [*here[0], *here[1]], "next")
        seen["rifiuto"] = "no refusal"
    except G.GhostError as exc:
        seen["rifiuto"] = str(exc)
    ok["mai due quote"] = "converted heights" in seen["rifiuto"] and len(ghosts()) == 1
    # 5 · «More detail here», first without the grid and then with it
    for o in ghosts():
        bpy.data.objects.remove(o)
    SC.check_scene(C, g, download=True)
    select(ghosts()[0])
    lo, hi = span(ghosts())
    half = [lo[0], lo[1], lo[2], (lo[0] + hi[0]) / 2, hi[1], hi[2]]
    BD.do_more(C, half, "next")
    ok["dettaglio senza"] = right(look("dettaglio senza"), ELLIPSOIDAL, True) and len(ghosts()) > 1
    for o in ghosts():
        bpy.data.objects.remove(o)
    BD.put_state(C, BD.empty_state())       # else it still names the finer tiles just removed
    SC.check_scene(C, g, download=True)
    os.symlink(real, link)
    select(ghosts()[0])
    lo, hi = span(ghosts())
    BD.do_more(C, [*lo, *hi], "next")
    ok["dettaglio con"] = right(look("dettaglio con"), ORTHOMETRIC, False) and len(ghosts()) == 8
    seen["ok"] = ok
    case("GH11", title, all(ok.values()), seen)


META = {"started": time.strftime("%Y-%m-%d %H:%M:%S"), "blender": bpy.app.version_string,
        "s3dgraphy": getattr(s3dgraphy, "__version__", "?"), "work": WORK}
for code, fn in (("GH11", gh11_here),) if GRIDLESS else (("GH8", gh8), ("GH1", gh1), ("GH2", gh2), ("GH3", gh3), ("GH4", gh4), ("GH5", gh5),
                 ("GH6", gh6), ("GH7", gh7), ("GH10", gh10),
                 ("GH9", gh9), ("GH11", gh11)):
    run(code, fn.__name__, fn)
SERVER.shutdown()
tally = {}
for r in RESULTS:
    tally[r["esito"]] = tally.get(r["esito"], 0) + 1
META["tally"] = tally
os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(OUT, "w") as fh:
    json.dump({"meta": META, "cases": RESULTS}, fh, indent=1, default=str)
print("[EMT-H] tally:", tally, "→", OUT)
sys.exit(1 if tally.get("DIFETTO") else 0)
