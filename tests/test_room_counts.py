"""MICRO EMT-I · the sums before a download, and the download that goes on.

Without Blender. The sums: a room of known weights and a disk of known free
space. The download: real HTTP against a socket that breaks halfway, with and
without ``Range``.
"""
import hashlib
import http.server
import importlib.util
import pathlib
import random
import sys
import threading
import types

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent
_CHECKOUT = _REPO.parent / "s3Dgraphy" / "src"
if _CHECKOUT.is_dir():
    sys.path.insert(0, str(_CHECKOUT))
pytest.importorskip("s3dgraphy")


def _load(name, relative):
    spec = importlib.util.spec_from_file_location(name, _REPO / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


room = _load("_counts_room", "sync_manager/room.py")
RC = _load("_counts_counts", "sync_manager/room_counts.py")
MAT = _load("_counts_mat", "sync_manager/materialise.py")
GB = 10 ** 9


def sha(name):
    return "sha256:" + hashlib.sha256(name.encode()).hexdigest()


# ── the sums ────────────────────────────────────────────────────────────────

class _Graph:
    """Weights on the nodes, as `data.size_bytes` says them."""

    def __init__(self, sizes, edges=()):
        self.sizes = sizes
        self.edges = [types.SimpleNamespace(edge_source=a, edge_target=b, edge_type="was_revision_of")
                      for a, b in edges]

    def find_node_by_id(self, i):
        return types.SimpleNamespace(data={"size_bytes": self.sizes.get(i)})


LEVELS = [{"id": "m", "master": True, "level": "master", "checksum": sha("m"), "size_bytes": 6 * GB},
          {"id": "l1", "level": "lod1", "checksum": sha("l1"), "size_bytes": 2 * GB},
          {"id": "l2", "level": "lod2", "checksum": sha("l2"), "size_bytes": GB // 2},
          {"id": "nas", "level": "lod3", "checksum": sha("nas"), "residency": "reference"}]


def a_room():
    """A model with three levels (8.5 GB), a static mesh (1 GB), two proxies
    (100 MB each) and a tileset that weighs 6.6 GB and comes as a ghost."""
    def r(i, kind="RM", **more):
        return {"resource_id": i, "checksum": sha(i), "name": i, "kind": kind, **more}
    summary = {"resident": [r("m", asset_id="m"), r("l1", asset_id="m"), r("static"),
                            r("p1", "proxy"), r("p2", "proxy"), r("tiles", ghost=True)]}
    graph = _Graph({"static": GB, "p1": GB // 10, "p2": GB // 10, "tiles": 66 * GB // 10})
    return RC.needs(graph, summary, lambda g, a: LEVELS)


def test_the_rows_are_what_blender_needs_not_the_whole_room():
    rows = a_room()
    assert [r["rid"] for r in rows] == ["m", "l1", "l2", "static", "p1", "p2", "tiles"]
    ghost = rows[-1]
    assert ghost["kind"] == "ghost" and ghost["size"] == RC.GHOST_BYTES, "never the tileset's 6.6 GB"


def test_the_line_says_total_here_to_download_and_free(tmp_path):
    kept = tmp_path / "x.glb"
    kept.write_bytes(b"0" * 1000)
    rows = RC.mark(a_room(), held=[sha("m")[7:]], ghosts=["tiles"],
                   file_here=lambda s: str(kept) if s == sha("p1") else "")
    assert [r["where"] for r in rows] == ["scene", "", "", "", "disk", "", "scene"]
    c = RC.tally(rows, 192 * GB)
    # the file here is weighed on the disk: 1000 bytes, not the graph's 100 MB
    assert c["todo"] == 2 * GB + GB // 2 + GB + GB // 10 and c["fits"]
    assert RC.line(c) == ("This room: 9.6 GB · already here: 6.0 GB · to download: 3.6 GB · "
                          "free on the disk: 192.0 GB")


def test_a_disk_almost_full_downloads_nothing_and_proposes_less():
    rows = RC.mark(a_room())
    # everything: 9.7 GB, and 8.5 again in the library
    assert not RC.tally(rows, 15 * GB)["fits"], "the library of the versions is counted too"
    assert RC.tally(rows, 20 * GB)["fits"] and RC.refusal(rows, 20 * GB) == ""
    # light: lod2 (0.5, twice) + static 1 + proxies 0.2, and 1 GB kept free
    assert RC.proposal(rows, 4 * GB) == "LIGHT"
    assert {r["rid"] for r in RC.pick(rows, "LIGHT")} == {"l2", "static", "p1", "p2", "tiles"}
    said = RC.refusal(rows, 4 * GB)
    assert "not enough space" in said and "«Light levels»: 1.7 GB" in said
    assert RC.proposal(rows, 13 * GB // 10) == "PROXIES"
    assert {r["rid"] for r in RC.pick(rows, "PROXIES")} == {"p1", "p2", "tiles"}
    assert RC.proposal(rows, GB) == "" and "Free some space first" in RC.refusal(rows, GB)
    assert RC.refusal(rows, 4 * GB, "LIGHT") == ""


def test_a_model_with_a_level_here_is_light_already():
    rows = RC.mark(a_room(), held=[sha("l1")])
    assert "l2" not in {r["rid"] for r in RC.pick(rows, "LIGHT")}


def test_nothing_to_download_always_fits():
    rows = RC.mark(a_room(), held=[r["sha"] for r in a_room()], ghosts=["tiles"])
    assert RC.refusal(rows, 0) == ""


def test_a_size_nobody_declares_is_asked_once_and_else_said():
    rows = RC.mark([{**r, "size": None} for r in a_room()[:3]])
    asked = []

    def ask(s):
        asked.append(s)
        raise OSError("offline")
    RC.weigh(rows, ask)
    assert len(asked) == 1, "a node that does not answer is not asked file by file"
    assert "3 file(s) of unknown size" in RC.line(RC.tally(rows, GB))
    RC.weigh(rows, lambda s: 5)
    assert [r["size"] for r in rows] == [5, 5, 5]


def test_the_reserve_is_one_number():
    assert RC.RESERVE == room.RESERVE


# ── the opening ─────────────────────────────────────────────────────────────

def test_the_opening_here_changed_online_and_offline_missing():
    graph = _Graph({}, edges=[("static", "static_old")])
    summary = {"resident": [{"resource_id": i, "checksum": sha(i), "name": i, "kind": "RM"}
                            for i in ("a", "static", "b", "c")]}
    rows = RC.needs(graph, summary, None)
    rows = RC.unpack(RC.pack(rows))                    # as the .blend remembers them
    # the scene holds «a», and the version BEFORE the one «static» is now
    RC.mark(rows, held=[sha("a")], older=[("a", ""), ("static_old", "")])
    c = RC.opening(rows, lambda h: h == sha("b")[7:])
    assert RC.opening_line(c) == "1 here · 1 changed · 1 only online · 1 missing"
    assert RC.opening_line(RC.opening(rows, None)) == \
        "1 here · 1 changed · 0 only online · 2 missing (room not connected)"

    def unreachable(_h):
        raise OSError("no network")
    assert RC.opening(rows, unreachable)["missing"] == 2
    assert RC.unpack("not json") == [] and RC.unpack('[["x"]]') == []


# ── the download ────────────────────────────────────────────────────────────

BODY = random.Random(3).randbytes(3_000_000)
REF = "sha256:" + hashlib.sha256(BODY).hexdigest()


class _Node(http.server.BaseHTTPRequestHandler):
    body, cuts, ranges, asked = BODY, [], True, []

    def log_message(self, *_a):
        pass

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()

    def do_GET(self):
        cls = type(self)
        want = self.headers.get("Range")
        cls.asked.append(want)
        start = int(want[len("bytes="):-1]) if want and cls.ranges else 0
        if want and cls.ranges and start >= len(cls.body):
            self.send_response(416)
            self.end_headers()
            return
        part = cls.body[start:]
        self.send_response(206 if want and cls.ranges else 200)
        self.send_header("Content-Length", str(len(part)))
        self.send_header("Content-Type", "model/gltf-binary")
        if want and cls.ranges:
            self.send_header("Content-Range", f"bytes {start}-{len(cls.body) - 1}/{len(cls.body)}")
        self.end_headers()
        # a cut: these many bytes, then the line falls
        self.wfile.write(part[:cls.cuts.pop(0)] if cls.cuts else part)


@pytest.fixture()
def node():
    _Node.body, _Node.cuts, _Node.ranges, _Node.asked = BODY, [], True, []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Node)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    room.set_room(f"http://127.0.0.1:{server.server_address[1]}", "r", "t")
    yield _Node
    server.shutdown()
    room.set_room(None, None, "")


def left(folder):
    return sorted(p.name for p in folder.iterdir())


def test_a_download_cut_halfway_goes_on_from_there(node, tmp_path):
    node.cuts = [1_200_000]
    dest = tmp_path / "files" / "x.glb"
    path, media = room.download_asset(REF, str(dest))
    assert dest.read_bytes() == BODY and path == str(dest) and media == "model/gltf-binary"
    assert node.asked == [None, "bytes=1200000-"]
    assert left(dest.parent) == ["x.glb"], "no part left"


def test_a_download_that_gives_up_keeps_its_part_for_the_next_one(node, tmp_path):
    node.cuts = [500_000, 0]
    dest = tmp_path / "x.glb"
    with pytest.raises(room.RoomError, match="goes on from there"):
        room.download_asset(REF, str(dest))
    assert left(tmp_path) == [f".part-{REF[7:]}"], "half a file never has the file's name"
    from s3dgraphy.resources.locate import in_cache
    assert in_cache([str(tmp_path)], REF[7:]) is None, "…nor does the resolver take it for one"
    room.download_asset(REF, str(dest))
    assert node.asked[-1] == "bytes=500000-" and dest.read_bytes() == BODY


def test_a_node_without_range_starts_again(node, tmp_path):
    node.ranges, node.cuts = False, [700_000]
    dest = tmp_path / "x.glb"
    room.download_asset(REF, str(dest))
    assert dest.read_bytes() == BODY and node.asked == [None, "bytes=700000-"]


@pytest.mark.parametrize("old", [b"other bytes", b"z" * len(BODY)])
def test_a_wrong_part_from_another_time_is_thrown_away(node, tmp_path, old):
    (tmp_path / f".part-{REF[7:]}").write_bytes(old)
    dest = tmp_path / "x.glb"
    room.download_asset(REF, str(dest))
    assert dest.read_bytes() == BODY and node.asked[-1] is None


def test_the_digest_is_verified_on_the_whole_file(node, tmp_path):
    node.body = BODY[:-1] + b"?"
    with pytest.raises(room.RoomError, match="does not hash"):
        room.download_asset(REF, str(tmp_path / "x.glb"))
    assert left(tmp_path) == []


def test_a_file_the_disk_does_not_hold_is_not_begun(node, tmp_path, monkeypatch):
    monkeypatch.setattr(room, "disk_free", lambda p: room.RESERVE + len(BODY) - 1)
    with pytest.raises(room.NoSpace, match="not enough space"):
        room.download_asset(REF, str(tmp_path / "x.glb"))
    assert left(tmp_path) == []
    monkeypatch.setattr(room, "disk_free", lambda p: room.RESERVE + len(BODY))
    room.download_asset(REF, str(tmp_path / "x.glb"))


def test_the_size_is_asked_without_the_bytes(node):
    room._SIZES.clear()
    assert room.asset_size(REF) == len(BODY) and node.asked == []


def test_the_free_space_is_that_of_a_folder_not_made_yet(tmp_path):
    assert room.disk_free(str(tmp_path / "a" / "b")) > 0


# ── the file handed to the importer ─────────────────────────────────────────

def test_a_file_of_the_cache_is_read_in_place_and_stays(tmp_path):
    kept, bare = tmp_path / "ab.glb", tmp_path / "ab"
    kept.write_bytes(b"glTF")
    bare.write_bytes(b"glTF")
    with MAT.importable(str(kept), ".obj") as path:
        assert path == str(kept)
    for data in (str(bare), b"glTF"):
        with MAT.importable(data, ".glb") as path:
            assert path.endswith(".glb") and pathlib.Path(path).read_bytes() == b"glTF"
            aside = pathlib.Path(path)
        assert not aside.exists()
    assert kept.exists() and bare.exists(), "only what was written aside is removed"
