"""MICRO EMT-H · the ghost of a Cesium tileset, without Blender.

Real HTTP against a socket that honours ``Range`` as the node does: a ``.3tz``
built here (the 3D Tiles index sorted by MD5, last entry), read by parts by the
room client. Measured: the bytes read are a small part of the file, and the
tiles chosen are the coarsest level. The rule (meshes, else the ghost) is
measured on graphs of s3Dgraphy.
"""
import hashlib
import http.server
import importlib.util
import io
import json
import pathlib
import random
import struct
import sys
import threading
import zipfile

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent
_CHECKOUT = _REPO.parent / "s3Dgraphy" / "src"
if _CHECKOUT.is_dir():
    sys.path.insert(0, str(_CHECKOUT))

pytest.importorskip("s3dgraphy.resources.detail")
from s3dgraphy import api                                                # noqa: E402
from s3dgraphy.graph import Graph                                        # noqa: E402
from s3dgraphy.nodes.representation_node import RepresentationModelNode  # noqa: E402


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, _REPO / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


room = _load("_ghost_room", "sync_manager/room.py")
ghost = _load("_ghost_ghost", "sync_manager/ghost.py")
materialise = _load("_ghost_mat", "sync_manager/materialise.py")


# ── a tileset: one coarse tile, its children in nested tileset.json ──────────

def tileset_files(branches=40, leaves=30, leaf_bytes=2000, seed=7):
    rnd = random.Random(seed)
    box = {"box": [200, 0, 0, 250, 0, 0, 0, 50, 0, 0, 0, 50]}
    files = {"Data/a.glb": b"glTF coarsest " + rnd.randbytes(5000)}
    kids = []
    for b in range(branches):
        x = b * 10.0
        small = {"box": [x, 0, 0, 5, 0, 0, 0, 5, 0, 0, 0, 5]}
        kids.append({"boundingVolume": small, "geometricError": 5, "content": {"uri": f"Data/b{b}/tileset.json"}})
        files[f"Data/b{b}/t.glb"] = rnd.randbytes(leaf_bytes)
        files[f"Data/b{b}/tileset.json"] = json.dumps({"asset": {"version": "1.1"}, "root": {
            "boundingVolume": small, "geometricError": 5, "content": {"uri": "t.glb"},
            "children": [{"boundingVolume": small, "geometricError": 0, "content": {"uri": f"l{i}.glb"}}
                         for i in range(leaves)]}}).encode()
        for i in range(leaves):
            files[f"Data/b{b}/l{i}.glb"] = rnd.randbytes(leaf_bytes)
    # the root and its first child have no content: the coarsest level is below
    files["tileset.json"] = json.dumps({"asset": {"version": "1.1"}, "geometricError": 100, "root": {
        "boundingVolume": box, "geometricError": 100, "children": [
            {"boundingVolume": box, "geometricError": 50, "content": {"uri": "Data/a.glb"},
             "children": kids}]}}).encode()
    return files


def pack(files, *, index=True, method=zipfile.ZIP_STORED):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", method) as z:
        for name in sorted(files):
            z.writestr(name, files[name])
        if index:
            rows = [(hashlib.md5(i.filename.encode()).digest(), i.header_offset) for i in z.infolist()]
            rows.sort(key=lambda r: struct.unpack("<QQ", r[0]))
            z.writestr(zipfile.ZipInfo("@3dtilesIndex1@"), b"".join(d + struct.pack("<Q", o) for d, o in rows))
    return buf.getvalue()


class _Node(http.server.BaseHTTPRequestHandler):
    store: dict = {}
    sent = 0
    ranges = True

    def log_message(self, *_a):
        pass

    def do_GET(self):
        data = type(self).store.get(self.path.rsplit("/", 1)[-1].replace("%3A", ":"))
        if data is None:
            self.send_response(404)
            self.end_headers()
            return
        want = self.headers.get("Range") if type(self).ranges else None
        code, part, head = 200, data, None
        if want:
            first, last = want[len("bytes="):].split("-", 1)
            start, end = (max(0, len(data) - int(last)), len(data) - 1) if not first else \
                (int(first), min(int(last), len(data) - 1))
            if start >= len(data):
                self.send_response(416)
                self.end_headers()
                return
            code, part, head = 206, data[start:end + 1], f"bytes {start}-{end}/{len(data)}"
        self.send_response(code)
        self.send_header("Content-Length", str(len(part)))
        if head:
            self.send_header("Content-Range", head)
        self.end_headers()
        try:
            self.wfile.write(part)
            type(self).sent += len(part)
        except OSError:
            pass


@pytest.fixture()
def node():
    _Node.store, _Node.sent, _Node.ranges = {}, 0, True
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Node)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    room.set_room("http://%s:%s" % server.server_address, "r", token="t")
    try:
        yield _Node
    finally:
        server.shutdown()
        server.server_close()
        room.set_room(None, None)
        room.forget_token()


def put(node, data):
    ref = "sha256:" + hashlib.sha256(data).hexdigest()
    node.store[ref] = data
    return ref


def opened(source):
    return ghost.open_source(source, ranged=room.get_asset_range, get=room.get_asset)


# ── the reader ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("method", [zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED])
def test_a_3tz_is_read_by_parts_and_gives_its_coarsest_tile(node, method):
    files = tileset_files()
    data = pack(files, method=method)
    store = opened("room:3tz:" + put(node, data))
    tree, cut = ghost.light(store)
    assert cut == ["Data/a.glb"]
    assert store.read("Data/a.glb") == files["Data/a.glb"]
    assert not store.opened, "no nested tileset.json was opened for the coarsest level"
    assert store.whole == len(data) > 2_000_000
    assert store.read_bytes == node.sent, "what is said is what travelled"
    assert store.read_bytes < len(data) / 10, (store.read_bytes, len(data))
    assert "digest of the file not verified" in store.verdict()


def test_every_member_is_found_through_the_index(node):
    files = tileset_files(branches=60, leaves=80, leaf_bytes=20)       # > 2 blocks of the index
    store = opened("room:3tz:" + put(node, pack(files)))
    assert store._index[1] > 2 * ghost.BLOCK
    for name in random.Random(1).sample(sorted(files), 60):
        assert store.read(name) == files[name]
    assert store.read("Data/nowhere.glb") is None


def test_a_3tz_without_its_index_is_read_through_the_directory(node):
    files = tileset_files()
    data = pack(files, index=False)
    store = opened("room:3tz:" + put(node, data))
    assert ghost.light(store)[1] == ["Data/a.glb"]
    assert store.read("Data/a.glb") == files["Data/a.glb"]
    assert store.read_bytes < len(data) / 5


def test_more_detail_opens_only_the_branches_asked(node):
    store = opened("room:3tz:" + put(node, pack(tileset_files())))
    _tree, cut = ghost.light(store)
    area = [98, -1, -1, 102, 1, 1]                     # branch 10 (x 95…105), its neighbours touch
    tree, plan = ghost.refine(store, cut, area, to="next")
    assert plan["drop"] == ["Data/a.glb"]
    assert len(plan["load"]) == 40 and all(i.endswith("/t.glb") for i in plan["load"])
    read = store.read_bytes
    _tree, plan = ghost.refine(store, plan["cut"], area, to="densest")
    assert sorted(plan["load"]) == sorted(f"Data/b10/l{i}.glb" for i in range(30))
    assert store.read_bytes == read, "the tree was already here"


def test_a_node_that_ignores_range_is_refused_before_its_body(node):
    ref = put(node, pack(tileset_files()))
    node.ranges = False
    with pytest.raises(room.RoomError, match="by parts"):
        room.get_asset_range(ref, 0, 10)


def test_a_missing_asset_keeps_its_status(node):
    with pytest.raises(room.RoomError) as exc:
        room.get_asset_range("sha256:" + "0" * 64, 0, 10)
    assert exc.value.status == 404


def manifest_of(files, entry="tileset.json"):
    return {"format": "em-tree-members", "version": 1, "entry_point": entry, "members": [
        {"path": p, "digest": "sha256:" + hashlib.sha256(b).hexdigest(), "size_bytes": len(b)}
        for p, b in sorted(files.items())]}


def test_a_folder_on_the_node_is_read_file_by_file_each_verified(node):
    files = tileset_files()
    for b in files.values():
        put(node, b)
    store = opened("room:tree:" + put(node, json.dumps(manifest_of(files)).encode()))
    assert ghost.light(store)[1] == ["Data/a.glb"]
    assert store.read("Data/a.glb") == files["Data/a.glb"]
    assert store.checked == 2 and not store.unchecked
    assert "each verified" in store.verdict()
    assert store.requests == 3


def test_a_tile_that_is_not_the_declared_one_is_refused(node):
    files = tileset_files()
    store = opened("room:3tz:" + put(node, pack(files)))
    store.digests = {"Data/a.glb": "sha256:" + "1" * 64}
    with pytest.raises(ghost.GhostError, match="not the ones the tileset declares"):
        store.read("Data/a.glb")


def test_a_coarsest_level_too_heavy_is_not_brought(node):
    store = opened("room:3tz:" + put(node, pack(tileset_files())))
    store.ceiling = store.read_bytes + 100
    with pytest.raises(ghost.GhostError, match="Download"):
        ghost.light(store)


def test_a_uri_outside_the_tileset_is_refused(tmp_path, node):
    store = opened("room:3tz:" + put(node, pack(tileset_files())))
    store.keep = str(tmp_path / "keep")
    for bad in ("../x.glb", "/etc/passwd", "a/../../x", "C:\\x.glb", "http://h/x.glb"):
        with pytest.raises(ghost.GhostError, match="outside"):
            store.read(bad)
    store.read("Data/a.glb")
    assert (tmp_path / "keep" / "Data" / "a.glb").is_file()


# ── the rule ─────────────────────────────────────────────────────────────────

def res(g, rid, name, owner=None, **data):
    api.add_resource(g, resource_id=rid, name=name, kind="3d_model",
                     files=[{"url": data.pop("url"), "checksum": "sha256:" + hashlib.sha256(rid.encode()).hexdigest()}])
    g.find_node_by_id(rid).data.update({"residency": "resident", "url_type": "3d_model", **data})
    if owner:
        g.add_edge(f"{owner}>{rid}", owner, rid, "has_linked_resource")


def graph():
    g = Graph("g")
    for rm in ("RM_tiles", "RM_both"):
        g.add_node(RepresentationModelNode(rm, name=rm, type="RM", description=""))
    res(g, "t1", "tiles", "RM_tiles", url="RB/t1.3tz", media_type=ghost.MEDIA_3TZ)
    res(g, "t2", "tiles", "RM_both", url="RB/t2.3tz", media_type=ghost.MEDIA_3TZ)
    res(g, "m2", "mesh", "RM_both", url="m2.glb", media_type="model/gltf-binary")
    return g


def test_a_tileset_alone_is_a_ghost_and_beside_a_mesh_is_left():
    plan = materialise.plan(graph())
    by = {r["resource_id"]: r for r in plan["resident"]}
    assert set(by) == {"t1", "m2"}
    assert by["t1"]["ghost"] and by["t1"]["ghost_source"].startswith("room:3tz:sha256:")
    # reality-based (RB/): not sent to a library, which would fetch it whole
    assert "asset_id" not in by["t1"] and by["t1"]["residence"] == "resident"
    assert not by["m2"].get("ghost")
    assert [r["resource_id"] for r in plan["tilesets_left"]] == ["t2"]


def test_a_graph_without_tilesets_is_listed_as_before():
    g = Graph("g")
    res(g, "m", "mesh", url="m.glb", media_type="model/gltf-binary")
    plan = materialise.plan(g)
    assert [r["resource_id"] for r in plan["resident"]] == ["m"] and plan["tilesets_left"] == []


def test_materialise_never_fetches_a_tileset_whole():
    fetched, brought, objects = [], [], []

    def fetch(ref):
        fetched.append(ref)
        return b"x", "model/gltf-binary"

    def bring(_g, record):
        brought.append(record["resource_id"])
        objects.append({ghost.PROP_GHOST: ghost.SAID, ghost.PROP_OF: record["resource_id"]})
        return {"objects": ["RM_tiles·preview"], "check": "read in part", "read": 1, "whole": 9}

    g = graph()
    report = materialise.materialise(g, fetch=fetch, importer=lambda p: [type("O", (dict,), {"name": "m"})()],
                                     objects=[], bring_ghost=bring)
    assert brought == ["t1"] and fetched == ["sha256:" + hashlib.sha256(b"m2").hexdigest()]
    assert len(report["materialised"]) == 2 and len(report["ghosts"]) == 1
    assert "1 materialised" in materialise.summarise(report) and "1 tileset preview(s)" in materialise.summarise(report)
    again = materialise.materialise(g, fetch=fetch, importer=lambda p: [], objects=objects, bring_ghost=bring)
    assert brought == ["t1"] and any(r.get("ghost") for r in again["reused"])


def test_a_refused_ghost_is_a_row_with_its_reason():
    def bring(_g, _r):
        raise room.RoomError("no", status=403)
    report = materialise.materialise(graph(), fetch=lambda r: (_ for _ in ()).throw(room.RoomError("x", status=404)),
                                     importer=lambda p: [], objects=[], bring_ghost=bring)
    assert any("embargoed" in r["reason"] for r in report["skipped"])


def test_only_the_entry_point_on_the_node_is_said(node):
    assert ghost.source_of({"packaging": "directory", "url": "x/tileset.json", "checksum": "sha256:1"}) == ""
    with pytest.raises(ghost.GhostError, match="list of its files"):
        opened("")


def test_the_card_says_it_in_words():
    o = {ghost.PROP_GHOST: ghost.SAID, ghost.PROP_OF: "t1", ghost.PROP_CHECK: "read in part, digest of the file not verified"}
    said = ghost.lines([o, o, {}], ["t1"])
    assert said == ["In the scene: Tileset preview (coarsest level)",
                    "read in part, digest of the file not verified"]
    assert ghost.lines([o], ["other"]) == []
    o[ghost.PROP_CHECK] += "; heights: orthometric, as the study's"
    assert ghost.lines([o], ["t1"])[2:] == ["heights: orthometric, as the study's"], "a line of its own"


# ── the place ────────────────────────────────────────────────────────────────

def test_a_local_tileset_stays_where_it_is(node):
    store = opened("room:3tz:" + put(node, pack(tileset_files())))
    ghost.place(store, {"epsg": None})
    assert store.transform is None


def test_a_geocentric_tileset_wants_an_epsg_and_lands_in_the_scene(node):
    files = tileset_files()
    doc = json.loads(files["tileset.json"])
    doc["root"]["transform"] = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 4127535.0, 1734172.0, 4528177.0, 1]
    files["tileset.json"] = json.dumps(doc).encode()
    store = opened("room:3tz:" + put(node, pack(files)))
    with pytest.raises(ghost.GhostError, match="no EPSG"):
        ghost.place(store, {"epsg": None})
    pytest.importorskip("pyproj")
    ghost.place(store, {"epsg": "3844", "shift_x": 327372, "shift_y": 448682, "shift_z": 0}, "EPSG:1645")
    tree, cut = ghost.light(store)
    box = tree["nodes"][cut[0]]["aabb"]
    centre = [(box[i] + box[i + 3]) / 2 for i in range(3)]
    assert all(abs(v) < 1000 for v in centre), centre


# ── the heights (MICRO EMT-J): what EMStudio declares, as EMStudio reads it ──

#: metres on the ground at Templu Mare: east, north, up → EPSG:4978
def _enu(lon=22.7896, lat=45.5177, h=534.0):
    import math
    from pyproj import Transformer
    o = Transformer.from_crs(4979, 4978, always_xy=True).transform(lon, lat, h)
    a, b = math.radians(lon), math.radians(lat)
    return [-math.sin(a), math.cos(a), 0, 0, -math.sin(b) * math.cos(a), -math.sin(b) * math.sin(a), math.cos(b), 0,
            math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b), 0, *o, 1]


VOLUME = {"box": [5, -3, 2, 60, 0, 0, 0, 50, 0, 0, 0, 12]}
SCENE = {"epsg": "3844", "shift_x": 327372.56, "shift_y": 448682.65, "shift_z": 0}


class _Root:
    """The least `place` asks of a store."""
    root, placed, transform, heights = "tileset.json", None, None, ""

    def __init__(self, transform, volume=VOLUME):
        self.doc = json.dumps({"root": {"transform": transform, "boundingVolume": volume}}).encode()

    def read(self, _path):
        return self.doc


@pytest.fixture
def grid():
    pytest.importorskip("pyproj")
    try:
        return ghost.geoid_undulation(22.7896, 45.5177)
    except ghost.GhostError as exc:
        pytest.skip(str(exc))


@pytest.fixture
def em_gis(grid, monkeypatch):
    path = _REPO.parent / "EMStudio" / "tools" / "em_gis.py"
    if not path.is_file():
        pytest.skip("no EMStudio checkout beside this one")
    monkeypatch.setattr(sys, "dont_write_bytecode", True)          # read only
    monkeypatch.syspath_prepend(str(path.parent))
    spec = importlib.util.spec_from_file_location("_emstudio_em_gis", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("tiles, study, sign, words", [
    ("ellipsoidal", "orthometric", -1, "heights: ellipsoidal → orthometric (EGM2008, −44."),
    (None, None, -1, "heights: ellipsoidal (not declared) → orthometric (EGM2008, −44."),
    ("orthometric", "orthometric", 0, "heights: orthometric, as the study's"),
    ("ellipsoidal", "ellipsoidal", 0, "heights: ellipsoidal, as the study's"),
    ("orthometric", "ellipsoidal", 1, "heights: orthometric → ellipsoidal (EGM2008, +44."),
])
def test_the_heights_are_those_of_emstudio(em_gis, tiles, study, sign, words):
    from s3dgraphy.geometry.frame import volume_points
    from s3dgraphy.resources.detail import apply
    root = _Root(_enu())
    ghost.place(root, SCENE, "EPSG:1645", None, tiles, study)
    ref = em_gis.relocate_true_ecef(_enu(), VOLUME, {"crs": "EPSG:3844", "shift": [327372.56, 448682.65, 0]},
                                    datum_operation="EPSG:1645", ecef_heights=tiles)
    assert ref["ok"], ref
    und = ref["geoid"]["undulation_m"]
    assert 44 < und < 45
    # EMStudio's road always ends orthometric: for an ellipsoidal study its
    # answer is taken there with its own undulation
    more = und if study == "ellipsoidal" else 0.0
    for p in [(5, -3, 2), *volume_points(VOLUME, 3)]:
        mine, theirs = apply(root.transform, p), apply(ref["transform"], p)
        assert abs(mine[2] - theirs[2] - more) < 0.01, (p, mine, theirs)
        assert abs(mine[0] - theirs[0]) < 0.01 and abs(mine[1] - theirs[1]) < 0.01
    assert root.heights.startswith(words), root.heights
    raw = ref["written"]["h"]
    assert abs(apply(root.transform, (5, -3, 2))[2] - (raw + sign * und)) < 0.01


def test_without_the_grid_the_heights_stay_and_the_warning_is_there(monkeypatch):
    """MICRO EMT-K (E.D., 28 Dec 2026): it arrives, and says it is uncertain;
    with the grid it goes where it would have gone, and the warning leaves."""
    transformer = pytest.importorskip("pyproj.transformer")

    class Nothing:
        transformers = []
    monkeypatch.setattr(transformer, "TransformerGroup", lambda *a, **k: Nothing)
    monkeypatch.setattr(ghost, "_grid_folders", lambda: [])
    from s3dgraphy.resources.detail import apply
    with pytest.raises(ghost.NoGrid):
        ghost.geoid_undulation(22.7896, 45.5177)
    asis, root = _Root(_enu()), _Root(_enu())
    ghost.place(asis, SCENE, "EPSG:1645", None, "orthometric")     # nothing to convert
    assert asis.transform and asis.uncertain is None
    ghost.place(root, SCENE, "EPSG:1645")
    assert root.transform == asis.transform, "the heights of the file, as they are"
    assert "uncertain" in root.heights and root.heights.startswith("heights: ellipsoidal (not declared), not conv")
    assert "; " not in root.heights and "; " not in root.uncertain["text"], "one part of the check"
    # the other refusals are as they were
    with pytest.raises(ghost.GhostError, match="neither"):
        ghost.place(_Root(_enu()), SCENE, "EPSG:1645", None, "geoid")
    with pytest.raises(ghost.GhostError, match="no EPSG"):
        ghost.place(_Root(_enu()), {"epsg": None})

    class Obj(dict):
        name = "tiles·preview"
    o = Obj()
    ghost.mark(o, "t1", "room:3tz:x", "read in part; " + root.heights, uncertain=root.uncertain)
    said = ghost.lines([o], ["t1"])
    assert said[1].startswith("Height uncertain: ellipsoidal heights not converted to orthometric (EGM2008 grid not")
    assert said[2:] == ["read in part"], "said once"
    assert ghost.uncertain_in([o, Obj()]) == {"t1": ("tiles·preview", said[1])}
    with pytest.raises(ghost.NoGrid):
        ghost.settled(o[ghost.PROP_AT], None, None)
    assert ghost.settled(o[ghost.PROP_AT], "orthometric", None) == (0.0, "heights: orthometric, as the study's")

    monkeypatch.undo()
    try:
        by, words = ghost.settled(o[ghost.PROP_AT], None, None)
    except ghost.NoGrid as exc:
        pytest.skip(str(exc))
    root.placed = None
    ghost.place(root, SCENE, "EPSG:1645")
    assert root.uncertain is None and root.heights == words
    for p in [(5, -3, 2), (65, 47, 14), (-55, -53, -10)]:
        assert abs(apply(asis.transform, p)[2] + by - apply(root.transform, p)[2]) < 0.01, "moved = placed again"
    p = Obj()
    ghost.mark(p, "t1", "room:3tz:x", root.heights, uncertain=root.uncertain)
    assert not ghost.uncertain_in([p]) and ghost.PROP_UNCERTAIN not in p


def test_a_grid_put_there_while_the_session_is_open_is_found(monkeypatch, tmp_path):
    """PROJ remembers that a grid was not in its folder: it is looked for by path."""
    datadir = pytest.importorskip("pyproj.datadir")
    monkeypatch.setattr(datadir, "get_user_data_dir", lambda *a: str(tmp_path))
    assert str(tmp_path) in ghost._grid_folders()


def test_the_grid_is_found_in_another_folder(grid, monkeypatch, tmp_path):
    import os
    import pyproj
    import pyproj.transformer as transformer
    here = os.path.join(pyproj.datadir.get_user_data_dir(), ghost.GRID)
    if not os.path.isfile(here):
        pytest.skip("the grid is not in PROJ's user folder")
    folder = tmp_path / "with a space"
    folder.mkdir()
    (folder / ghost.GRID).symlink_to(here)

    class Nothing:
        transformers = []
    monkeypatch.setattr(transformer, "TransformerGroup", lambda *a, **k: Nothing)
    monkeypatch.setattr(ghost, "_grid_folders", lambda: [str(folder)])
    assert abs(ghost.geoid_undulation(22.7896, 45.5177)(22.7896, 45.5177) - grid(22.7896, 45.5177)) < 1e-6


def test_a_word_that_is_neither_is_refused_and_the_doubt_is_said(grid):
    with pytest.raises(ghost.GhostError, match="neither"):
        ghost.heights_rule("geoid", None)
    low = _Root(_enu(12.485, 41.892, 14.5), {"box": [0, 0, 0, 20, 0, 0, 0, 20, 0, 0, 0, 5]})
    rome = {"epsg": "6708", "shift_x": 291407, "shift_y": 4640813, "shift_z": 0}
    ghost.place(low, rome)
    assert "may be orthometric" in low.heights
    ghost.place(low, rome, None, None, "ellipsoidal")
    assert "may be orthometric" not in low.heights, "declared: no doubt"


def test_an_earth_frame_is_not_a_shift(grid):
    a, b = _Root(_enu()), _Root(_enu())
    ghost.place(a, SCENE, "EPSG:1645")
    ghost.place(b, SCENE, "EPSG:1645", {"crs": "EPSG:4978", "shift": [0, 0, 0]})
    assert a.transform == b.transform


def test_the_declaration_is_looked_for_where_emstudio_writes_it():
    g = graph()
    assert ghost.ecef_heights_of(g, "t1") is None
    g.find_node_by_id("RM_tiles").data["ecef_heights"] = "ellipsoidal"
    assert ghost.ecef_heights_of(g, "t1") == "ellipsoidal", "on the model"
    g.find_node_by_id("t1").data["ecef_heights"] = "orthometric"
    assert ghost.ecef_heights_of(g, "t1") == "orthometric", "the tileset's own comes first"


def test_the_affine_map_touches_the_projection():
    import math

    def bent(x, y, z):                       # a sphere's worth of curvature
        return x - 4e6, y + (x - 4e6) ** 2 / 1.28e7, z / 1.0
    m = ghost.local_transform([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 4e6, 0, 0, 1], (4e6, 0, 0), bent)
    from s3dgraphy.resources.detail import apply
    for p in ((0, 0, 0), (100, 50, 5), (-100, -80, 3)):
        assert math.dist(apply(m, p), bent(p[0] + 4e6, p[1], p[2])) < 0.002


def test_a_tile_with_ktx2_textures_keeps_its_shape(tmp_path):
    path = tmp_path / "a.gltf"
    ktx = {"KHR_texture_basisu": {"source": 0}}
    path.write_text(json.dumps({
        "extensionsUsed": ["KHR_texture_basisu", "KHR_materials_unlit"], "extensionsRequired": ["KHR_texture_basisu"],
        "textures": [{"extensions": dict(ktx)}, {"source": 1, "extensions": dict(ktx)}],
        "materials": [{"pbrMetallicRoughness": {"baseColorTexture": {"index": 0}, "roughnessFactor": 1}},
                      {"emissiveTexture": {"index": 1}}]}))
    out, plain = ghost.without_ktx2(str(path))
    js = json.loads(open(out).read())
    assert plain and "extensionsRequired" not in js and js["extensionsUsed"] == ["KHR_materials_unlit"]
    assert js["materials"] == [{"pbrMetallicRoughness": {"roughnessFactor": 1}}, {"emissiveTexture": {"index": 1}}]
    path.write_text("{}")
    assert ghost.without_ktx2(str(path)) == (str(path), False)


def test_another_packaging_follows_the_model_it_derives_from():
    g = graph()
    res(g, "t3", "tiles, archive", url="RB/t3.3tz", media_type=ghost.MEDIA_3TZ)
    g.add_edge("t3>t2", "t3", "t2", "dtc_derived_from")          # t2 has a mesh beside it
    plan = materialise.plan(g)
    assert "t3" not in {r["resource_id"] for r in plan["resident"]}
    assert {r["resource_id"] for r in plan["tilesets_left"]} == {"t2", "t3"}
