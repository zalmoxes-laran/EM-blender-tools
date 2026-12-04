"""Proxies and models as files of the EM project (E.D., 23 Oct 2026): where
they go, their names, and the fallbacks (bpy-free)."""

import os
import pathlib
import sys

_REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "sync_manager"))

import project_files as pf  # noqa: E402


def test_the_standard_tree_wins(tmp_path):
    root = tmp_path / "Tempio"
    where = pf.project_folders(str(root), str(root / "EM" / "x.em.json"))
    assert where["proxies"] == os.path.join(str(root), "EM", "proxies")
    assert where["models"] == os.path.join(str(root), "RM")
    assert where["standard"] is True


def test_without_a_tree_beside_the_emjson(tmp_path):
    where = pf.project_folders(None, str(tmp_path / "a" / "x.em.json"))
    assert where["proxies"] == os.path.join(str(tmp_path / "a"), "proxies")
    assert where["models"] == os.path.join(str(tmp_path / "a"), "RM")
    assert where["standard"] is False


def test_never_saved_has_no_place():
    assert pf.project_folders(None, "") is None
    # MICRO-PX8 · a path written on Windows is no place on a Mac (and back)
    if os.sep == "/":
        assert pf.project_folders(None, r"C:\Users\U\OneDrive - CNR\06_EM\Basilica.em.json") is None
    assert pf.project_folders(None, None) is None


def test_the_proxy_file_is_the_url_the_graph_writes(tmp_path):
    path = pf.proxy_file(str(tmp_path), "US004")
    assert path == os.path.join(str(tmp_path), "US004.glb")
    # the graph's url, relative to the EM folder, names the same file
    assert pf.relative_url(os.path.dirname(str(tmp_path)), path).endswith(
        os.path.basename(str(tmp_path)) + "/US004.glb")
    assert pf.proxy_file(str(tmp_path), "a/b") is None
    assert pf.proxy_file(str(tmp_path), "") is None


def test_a_model_goes_in_its_container_folder(tmp_path):
    rm = str(tmp_path / "RM")
    assert pf.model_folder(rm, "Survey 2015") == os.path.join(rm, "Survey 2015")
    assert pf.model_folder(rm, "Reconstruction: 2nd c. AD/ver") == \
        os.path.join(rm, "Reconstruction_ 2nd c. AD_ver")
    assert pf.model_folder(rm, "") == os.path.join(rm, pf.NO_CONTAINER)
    assert pf.model_folder(rm, None) == os.path.join(rm, pf.NO_CONTAINER)


def test_object_and_unit_meet_as_the_old_exporter_did():
    units = ["US1", "US12", "USV100"]
    assert pf.unit_for_object("US1", units) == "US1"
    assert pf.unit_for_object("TM.US12", units) == "US12"
    assert pf.unit_for_object("US1.001", units) is None
    assert pf.unit_for_object("Cube", units) is None
    assert pf.unit_for_object("A.B.USV100", units) == "USV100"


def test_the_graph_code_wins_and_spaces_at_the_ends_are_read_away():
    """MICRO-PX8 · the Basilica: ``A4`` is also a model of 3.7 M vertices,
    ``BSL.A4`` its proxy; 43 proxies are named ``BSL.408994 ``."""
    units = ["A4", "408994", "Cn3", "1"]
    assert pf.unit_for_object("BSL.A4", units, "BSL") == "A4"
    assert pf.unit_for_object("BSL.408994 ", units, "BSL") == "408994"
    assert pf.unit_for_object(" 408994", units) == "408994"
    assert pf.unit_for_object("Cube", units, "BSL") is None
    model, proxy, spaced, other = object(), object(), object(), object()
    by_name = {"A4": model, "BSL.A4": proxy, "BSL.408994 ": spaced,
               "Plane.1": other}
    assert pf.object_for_unit("A4", by_name, "BSL") is proxy
    assert pf.object_for_unit("A4", {"A4": model}, "BSL") is model
    assert pf.object_for_unit("408994", by_name, "BSL") is spaced
    assert pf.object_for_unit("Cn3", by_name, "BSL") is None
    # without a code the exact name still comes first (the old exporter)
    assert pf.object_for_unit("A4", by_name) is model


def test_what_blender_tells_emstudio_after_writing():
    """MICRO-PX8 · «Send to EMStudio»: the graph, the em.json, per unit its id,
    url, digest and size; a row without a unit id or url is not sent."""
    p = pf.sent_payload("g1", "/p/EM/x.em.json", "/p/EM/proxies", [
        {"unit_id": "u1", "unit_name": "USM487", "url": "proxies/USM487.glb",
         "checksum": "sha256:ab", "size_bytes": 12},
        {"unit_id": "", "unit_name": "x", "url": "proxies/x.glb"}])
    assert pf.SENT_FRAME == "proxies_sent"
    assert p["graph_id"] == "g1" and p["emjson"] == "/p/EM/x.em.json"
    assert p["items"] == [{"unit_id": "u1", "unit_name": "USM487", "url": "proxies/USM487.glb",
                           "checksum": "sha256:ab", "size_bytes": 12}]


# ── MICRO-PX9 · writing the proxies in a hurry ───────────────────────────────

def _glb(doc, binary=b"\x00\x01\x02\x03"):
    import json
    import struct
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * ((4 - (len(text) & 3)) & 3)
    body = struct.pack("<I", len(text)) + b"JSON" + text
    body += struct.pack("<I", len(binary)) + b"BIN\x00" + binary
    return b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body


def test_the_scene_name_is_put_back_and_nothing_else_changes():
    doc = {"asset": {"generator": "Khronos glTF Blender I/O v5.2.39", "version": "2.0"},
           "scene": 0, "scenes": [{"name": "Scene", "nodes": [0]}],
           "nodes": [{"mesh": 0, "name": "BSL.12349", "scale": [0.38788720965385437] * 3}]}
    original = _glb(doc)
    exported = _glb({**doc, "scenes": [{"name": "EM proxy export", "nodes": [0]}]})
    assert exported != original
    assert pf.glb_scene_named(exported, "Scene") == original
    assert pf.glb_scene_named(original, "Scene") is original     # already so: untouched
    assert pf.glb_scene_named(b"not a glb", "Scene") == b"not a glb"


def test_a_proxy_with_the_same_bytes_is_not_written_again(tmp_path):
    p = tmp_path / "US1.glb"
    assert pf.same_bytes_on_disk(str(p), b"abc") is False       # nothing there
    p.write_bytes(b"abc")
    assert pf.same_bytes_on_disk(str(p), b"abc") is True
    assert pf.same_bytes_on_disk(str(p), b"abd") is False
    assert pf.same_bytes_on_disk(str(p), b"abcd") is False
    assert pf.sha256_of_bytes(b"abc") == (
        "sha256:ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


def test_the_progress_says_how_many_how_long_and_how_to_stop():
    assert pf.duration_words(45) == "45 s"
    assert pf.duration_words(125) == "2 min 05 s"
    assert pf.duration_words(3780) == "1 h 03 min"
    line = pf.progress_line(100, 1911, 10.0)
    assert line.startswith("Writing proxy files 100/1911 (5 %)")
    assert "about 3 min 01 s left" in line
    assert "Esc stops" in line and "resumes" in line
    assert "left" not in pf.progress_line(0, 1911, 0.0)
    assert "left" not in pf.progress_line(1911, 1911, 20.0)
