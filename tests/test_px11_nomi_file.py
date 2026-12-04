"""MICRO-PX11 (E.D., 4 Dec 2026 evening): the names that become files — a
separator a file name cannot hold becomes «_» (= and + stay), the space at
the end is always the error (the name without it wins), a cleaned name is not
a revision (bpy-free)."""

import json
import pathlib
import struct
import sys

_REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "sync_manager"))
sys.path.insert(0, str(_REPO))

import project_files as pf  # noqa: E402


def test_file_safe_and_clean_name():
    assert pf.file_safe("30395/30389") == "30395_30389"
    assert pf.file_safe('a\\b:c*d?e"f<g>h|i') == "a_b_c_d_e_f_g_h_i"
    assert pf.file_safe("409165=409163bis") == "409165=409163bis"
    assert pf.file_safe("409171+409172") == "409171+409172"
    assert pf.clean_name(" 1/2 ") == "1_2"
    assert pf.only_cleaned("BSL.409029 ", "BSL.409029")
    assert not pf.only_cleaned("BSL.409029", "BSL.409030")


def test_the_unit_plan():
    got = pf.unit_renames(["30395/30389", "409029", "409029 ", "US2 ", "A/B", "A_B",
                           "Muro di cinta"])
    assert got["rename"] == [("30395/30389", "30395_30389"), ("US2 ", "US2")]
    assert got["merge"] == [("409029 ", "409029")]
    assert got["kept"] == [("A/B", "A_B")]


def test_a_proxy_file_needs_a_clean_name(tmp_path):
    assert pf.proxy_file(str(tmp_path), "30395/30389", "BSL") is None
    assert pf.proxy_file(str(tmp_path), "a:b", "BSL") is None
    assert pf.proxy_file(str(tmp_path), "30395_30389", "BSL").endswith("BSL/30395_30389.glb")
    assert pf.proxy_file(str(tmp_path), "409171+409172", "BSL").endswith("409171+409172.glb")


def test_the_objects_plan():
    units = ["30395_30389", "409029", "408994"]
    objs = ["BSL.409029", "BSL.409029 ", "BSL.408994 ", "BSL.30395/30389", "Body|Mesh",
            "Muro di cinta "]
    got = pf.proxy_objects_cleaned(objs, units, "BSL")
    assert got["remove"] == [("BSL.409029 ", "BSL.409029")]
    assert dict(got["rename"]) == {"BSL.408994 ": "BSL.408994",
                                   "BSL.30395/30389": "BSL.30395_30389",
                                   "Muro di cinta ": "Muro di cinta"}
    # an object that is no unit's proxy keeps its separator
    assert "Body|Mesh" not in dict(got["rename"])


def _glb(doc, binary=b"\x00\x01\x02\x03"):
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * ((4 - (len(text) & 3)) & 3)
    rest = struct.pack("<I", len(binary)) + b"BIN\x00" + binary
    head = struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + len(rest))
    return head + struct.pack("<I", len(text)) + b"JSON" + text + rest


def test_a_glb_that_differs_by_a_cleaned_name_only():
    doc = {"asset": {"version": "2.0"}, "scenes": [{"name": "Scene", "nodes": [0]}],
           "nodes": [{"name": "BSL.409029 ", "mesh": 0}],
           "meshes": [{"name": "Cylinder.229", "primitives": []}]}
    old = _glb(doc)
    doc2 = json.loads(json.dumps(doc))
    doc2["nodes"][0]["name"] = "BSL.409029"
    assert pf.glb_same_but_names(old, _glb(doc2))
    # a separator too
    doc3 = json.loads(json.dumps(doc))
    doc3["nodes"][0]["name"] = "BSL.30395/30389"
    doc4 = json.loads(json.dumps(doc))
    doc4["nodes"][0]["name"] = "BSL.30395_30389"
    assert pf.glb_same_but_names(_glb(doc3), _glb(doc4))
    # other geometry: a revision
    assert not pf.glb_same_but_names(old, _glb(doc2, b"\x09\x01\x02\x03"))
    # another name: a revision
    doc5 = json.loads(json.dumps(doc))
    doc5["nodes"][0]["name"] = "BSL.409030"
    assert not pf.glb_same_but_names(old, _glb(doc5))
    # the same bytes are not «renamed» (nothing to overwrite)
    assert not pf.glb_same_but_names(old, old)
    assert not pf.glb_same_but_names(b"not a glb", old)
