"""MICRO-PX10 (E.D., 4 Dec 2026): the proxies in folders by the graph's code,
the flat ones moved the first time, the code changed with its two effects,
and a space at the ends of a name read as a typo (bpy-free)."""

import json
import os
import pathlib
import sys

_REPO = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO / "sync_manager"))
sys.path.insert(0, str(_REPO))

import project_files as pf  # noqa: E402
import proxy_chain as pc  # noqa: E402


def test_the_url_and_the_file_carry_the_code(tmp_path):
    assert pc.proxy_url("USM487", "BSL") == "proxies/BSL/USM487.glb"
    assert pc.proxy_url("USM487") == "proxies/USM487.glb"
    assert pc.proxy_url("USM487", None) == "proxies/USM487.glb"
    # a code that cannot be a folder: no sub-folder
    assert pc.proxy_url("US1", "A/B") == "proxies/US1.glb"
    root = str(tmp_path / "proxies")
    path = pf.proxy_file(root, "USM487", "BSL")
    assert path == os.path.join(root, "BSL", "USM487.glb")
    # the url the graph writes names that file
    assert pf.relative_url(str(tmp_path), path) == pc.proxy_url("USM487", "BSL")
    assert pf.proxy_file(root, "USM487") == os.path.join(root, "USM487.glb")


def _proxy(folder, name, data=b"glb-bytes"):
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".glb")
    with open(path, "wb") as fh:
        fh.write(data)
    with open(path + ".stamp.json", "w") as fh:
        json.dump({"stamp": 1, "self": {"digest": "sha256:x"}}, fh)
    with open(path + ".hints.json", "w") as fh:
        json.dump({"hints": 1, "digest": "sha256:x",
                   "seen": [{"locator": path, "kind": "local"}]}, fh)
    return path


def test_a_flat_proxy_moves_with_its_stamp_and_hints(tmp_path):
    root = tmp_path / "proxies"
    src = _proxy(str(root), "USM487")
    dst = pf.proxy_file(str(root), "USM487", "BSL")
    assert pf.move_proxy_files(src, dst) is True
    assert not os.path.exists(src) and not os.path.exists(src + ".stamp.json")
    assert open(dst, "rb").read() == b"glb-bytes"
    assert json.load(open(dst + ".stamp.json"))["self"]["digest"] == "sha256:x"
    seen = [x["locator"] for x in json.load(open(dst + ".hints.json"))["seen"]]
    assert os.path.abspath(dst) in seen and src in seen
    # never over a file that is there
    again = _proxy(str(root), "USM487", b"other")
    assert pf.move_proxy_files(again, dst) is False
    assert open(dst, "rb").read() == b"glb-bytes"


def test_changing_the_code_plans_the_moves(tmp_path):
    root = tmp_path / "proxies"
    _proxy(str(root / "BSL"), "US1")
    _proxy(str(root), "US2")                    # flat, not migrated yet
    _proxy(str(root / "BSX"), "US3")            # taken at the destination
    urls = ["proxies/BSL/US1.glb", "proxies/US2.glb", "proxies/BSL/US3.glb",
            "proxies/BSL/US4.glb", "RM/x/model.glb", "proxies/OTHER/US5.glb"]
    plan = pf.recode_plan(str(root), "BSL", "BSX", urls)
    by = {p["url"]: p for p in plan}
    assert set(by) == {"proxies/BSL/US1.glb", "proxies/US2.glb",
                       "proxies/BSL/US3.glb", "proxies/BSL/US4.glb"}
    assert by["proxies/BSL/US1.glb"]["state"] == "move"
    assert by["proxies/BSL/US1.glb"]["new_url"] == "proxies/BSX/US1.glb"
    assert by["proxies/US2.glb"]["state"] == "move"
    assert by["proxies/BSL/US4.glb"]["state"] == "missing"
    _proxy(str(root / "BSX"), "US3")
    plan = pf.recode_plan(str(root), "BSL", "BSX", urls)
    assert {p["url"]: p for p in plan}["proxies/BSL/US3.glb"]["state"] == "taken"
    done = pf.apply_recode(plan)
    assert sorted(done["moved"]) == ["proxies/BSL/US1.glb", "proxies/US2.glb"]
    assert done["missing"] == ["proxies/BSL/US4.glb"]
    assert done["taken"] == ["proxies/BSL/US3.glb"]
    assert os.path.isfile(root / "BSX" / "US1.glb")
    assert os.path.isfile(root / "BSX" / "US2.glb.stamp.json")


def test_the_old_folder_left_empty_goes(tmp_path):
    root = tmp_path / "proxies"
    _proxy(str(root / "OLD"), "US1")
    pf.apply_recode(pf.recode_plan(str(root), "OLD", "NEW", ["proxies/OLD/US1.glb"]))
    assert not os.path.exists(root / "OLD")
    assert os.path.isfile(root / "NEW" / "US1.glb")


def test_what_a_code_can_be():
    assert pf.valid_code("BSL") is None
    assert pf.valid_code("GT16") is None
    assert pf.valid_code("") and pf.valid_code("   ")
    assert pf.valid_code("BSL ")              # a space at the end
    assert pf.valid_code("A/B") and pf.valid_code("A:B")


def test_the_objects_prefix_follows():
    names = ["BSL.US1", "BSL.USM487", "BSX.US2", "Tileset", "BSLX.US3", "BSL.US2"]
    got = dict(pf.renamed_prefix(names, "BSL", "BSX"))
    assert got == {"BSL.US1": "BSX.US1", "BSL.USM487": "BSX.USM487"}   # BSX.US2 taken
    assert pf.renamed_prefix(names, "BSL", "BSL") == []


def test_spaces_at_the_ends_are_a_typo_inside_they_stay():
    names = ["BSL.408994 ", " BSL.BG139", "Muro di cinta", "US1", "US1 ", "US 2 "]
    got = dict(pf.trimmed_names(names))
    assert got == {"BSL.408994 ": "BSL.408994", " BSL.BG139": "BSL.BG139",
                   "US 2 ": "US 2"}
    # «US1 » would become «US1», which is there: left as it is
    assert "US1 " not in got
    assert "Muro di cinta" not in got


def test_the_previous_stamps_and_the_safe_names_travel_too(tmp_path):
    root = tmp_path / "proxies"
    root.mkdir()
    src = root / "409171+409172.glb"
    src.write_bytes(b"g")
    for side in ("409171_409172.glb.stamp.json", "409171_409172.glb.hints.json",
                 "409171+409172.glb.prev-0a1b.stamp.json"):
        (root / side).write_text("{}")
    (root / "409171.glb").write_bytes(b"other")          # not a sibling
    dst = pf.proxy_file(str(root), "409171+409172", "BSL")
    assert pf.move_proxy_files(str(src), dst)
    moved = sorted(os.listdir(root / "BSL"))
    assert moved == ["409171+409172.glb", "409171+409172.glb.prev-0a1b.stamp.json",
                     "409171_409172.glb.hints.json", "409171_409172.glb.stamp.json"]
    assert sorted(os.listdir(root)) == ["409171.glb", "BSL"]


def test_a_url_named_twice_is_planned_once(tmp_path):
    root = tmp_path / "proxies"
    _proxy(str(root / "A"), "US1")
    plan = pf.recode_plan(str(root), "A", "B", ["proxies/A/US1.glb", "proxies/A/US1.glb"])
    assert len(plan) == 1
