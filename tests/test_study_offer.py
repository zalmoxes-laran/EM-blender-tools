"""MICRO EMT-F · Blender follows EMStudio: the pure halves of `study_offer`.

The four rules of an offer (empty Blender, the same study, another study, the
gate at `nothing`), the proxies found in ``proxies/<code>/`` beside the
em.json (a digest that does not match is brought and flagged), the models
split by «Compose a .blend from the graph»'s plan, and the panel's lines. The
Blender half is ``tests/blender_regression_sidecar_offer.py``.
"""
import hashlib
import importlib.util
import os
import pathlib
import sys
import types

_REPO = pathlib.Path(__file__).resolve().parent.parent


def _load(name):
    pkg = types.ModuleType("_so")
    pkg.__path__ = [str(_REPO / "sync_manager")]
    sys.modules.setdefault("_so", pkg)
    spec = importlib.util.spec_from_file_location(f"_so.{name}",
                                                  _REPO / "sync_manager" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m


so = _load("study_offer")
where = _load("where")


def _offer(path, gid="g-A", code="AAA", reason="auto"):
    return {"path": str(path), "graph_id": gid, "graph_code": code, "reason": reason}


def _emjson(tmp_path, name="studio.em.json"):
    p = tmp_path / name
    p.write_text("{}", encoding="utf-8")
    return p


# ── the four rules ───────────────────────────────────────────────────────────

def test_rule1_empty_blender_loads(tmp_path):
    p = _emjson(tmp_path)
    for gate in ("selection", "everything"):
        v = so.decide(_offer(p), gate=gate, open_paths=[])
        assert v["action"] == so.LOAD, (gate, v)


def test_rule2_same_study_only_activates(tmp_path):
    p = _emjson(tmp_path)
    v = so.decide(_offer(p, gid="g-B"), gate="everything", open_paths=[str(p), str(p)],
                  loaded_ids=["g-A", "g-B"])
    assert v["action"] == so.ACTIVATE, v


def test_rule2_same_study_spelled_differently(tmp_path):
    p = _emjson(tmp_path)
    other_spelling = str(tmp_path / "." / "studio.em.json")
    v = so.decide(_offer(p), gate="everything", open_paths=[other_spelling],
                  loaded_ids=["g-A"])
    assert v["action"] == so.ACTIVATE, v


def test_rule2_same_study_listed_but_not_in_memory_loads_again(tmp_path):
    p = _emjson(tmp_path)
    v = so.decide(_offer(p), gate="everything", open_paths=[str(p)], loaded_ids=[])
    assert v["action"] == so.LOAD, v


def test_rule3_another_study_is_refused_by_name(tmp_path):
    p = _emjson(tmp_path)
    other = _emjson(tmp_path, "altro.em.json")
    v = so.decide(_offer(p), gate="everything", open_paths=[str(other)], loaded_ids=["x"])
    assert v["action"] == so.REFUSE
    assert v["reason"] == "Blender has another study open: altro.em.json"


def test_rule3_same_and_another_is_still_refused(tmp_path):
    p = _emjson(tmp_path)
    other = _emjson(tmp_path, "altro.em.json")
    v = so.decide(_offer(p), gate="everything", open_paths=[str(p), str(other)],
                  loaded_ids=["g-A"])
    assert v["action"] == so.REFUSE and "altro.em.json" in v["reason"]


def test_rule4_gate_nothing_refuses_with_the_reason(tmp_path):
    p = _emjson(tmp_path)
    v = so.decide(_offer(p), gate="nothing", open_paths=[])
    assert v["action"] == so.REFUSE
    assert "accepts nothing from EMStudio" in v["reason"]


def test_an_unsaved_or_foreign_path_is_refused(tmp_path):
    assert so.decide(_offer(""), gate="everything", open_paths=[])["action"] == so.REFUSE
    rel = so.decide(_offer("studio.em.json"), gate="everything", open_paths=[])
    assert rel["action"] == so.REFUSE and "not a path on this computer" in rel["reason"]
    gone = so.decide(_offer(tmp_path / "nope.em.json"), gate="everything", open_paths=[])
    assert gone["action"] == so.REFUSE and "save the study in EMStudio first" in gone["reason"]


def test_the_result_has_every_key_of_the_contract(tmp_path):
    r = so.empty_result(_offer(tmp_path / "a.em.json"))
    assert set(r) == {"accepted", "reason", "path", "loaded_graphs", "active",
                      "proxies_loaded", "proxies_missing", "models_on_disk",
                      "models_only_in_room"}
    assert r["accepted"] is False


# ── the proxies from their files ─────────────────────────────────────────────

def _glb(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return "sha256:" + hashlib.sha256(payload).hexdigest()


def test_proxies_found_in_the_code_folder(tmp_path):
    em = _emjson(tmp_path)
    d1 = _glb(tmp_path / "proxies" / "AAA" / "US1.glb", b"glTF-one")
    _glb(tmp_path / "proxies" / "AAA" / "US2.glb", b"glTF-two")
    _glb(tmp_path / "proxies" / "AAA" / "nobody.glb", b"x")
    (tmp_path / "proxies" / "AAA" / "US1.glb.stamp.json").write_text("{}")
    _glb(tmp_path / "proxies" / "BBB" / "US1.glb", b"other graph")
    units = {"US1": "A_us1", "US2": "A_us2", "US3": "A_us3"}
    expected = {"US1": d1, "US2": "sha256:" + "0" * 64, "US3": "sha256:" + "1" * 64}
    got = so.find_proxies(str(em), "AAA", units, expected)
    by = {i["unit"]: i for i in got["items"]}
    assert set(by) == {"US1", "US2"}
    assert by["US1"]["state"] == so.PROXY_OK and by["US1"]["unit_id"] == "A_us1"
    assert by["US1"]["object"] == "AAA.US1"
    # a digest that does not match: brought all the same, flagged
    assert by["US2"]["state"] == so.PROXY_DIGEST_DIFFERS
    assert got["missing"] == ["US3"]
    assert got["orphans"] == ["nobody.glb"]
    assert got["folder"] == str(tmp_path / "proxies" / "AAA")


def test_proxies_of_a_graph_without_code_are_beside(tmp_path):
    em = _emjson(tmp_path)
    _glb(tmp_path / "proxies" / "US1.glb", b"bare")
    got = so.find_proxies(str(em), None, {"US1": "u1"}, {})
    assert [(i["unit"], i["object"], i["state"]) for i in got["items"]] == \
        [("US1", "US1", so.PROXY_NO_DIGEST)]


def test_a_unit_with_a_separator_meets_its_file_safe_name(tmp_path):
    em = _emjson(tmp_path)
    _glb(tmp_path / "proxies" / "BSL" / "30395_30389.glb", b"glb")
    got = so.find_proxies(str(em), "BSL", {"30395/30389": "n1"}, {})
    assert [i["unit"] for i in got["items"]] == ["30395/30389"]


def test_no_proxy_folder_is_an_empty_answer(tmp_path):
    em = _emjson(tmp_path)
    got = so.find_proxies(str(em), "AAA", {"US1": "u"}, {"US1": "sha256:" + "a" * 64})
    assert got["items"] == [] and got["missing"] == ["US1"]


def test_proxy_folders_beside_and_in_the_tree(tmp_path):
    em = tmp_path / "Proj" / "EM" / "s.em.json"
    em.parent.mkdir(parents=True)
    em.write_text("{}")
    # the em.json in the tree: the two candidates are the same folder
    assert so.proxy_folders(str(em), "AAA", str(tmp_path / "Proj")) == \
        [str(tmp_path / "Proj" / "EM" / "proxies" / "AAA")]


# ── the models ───────────────────────────────────────────────────────────────

def test_models_split_by_where_their_bytes_are(tmp_path):
    proj = tmp_path / "P"
    em_dir = proj / "EM"
    on_disk = em_dir / "RM" / "wall.glb"
    on_disk.parent.mkdir(parents=True)
    on_disk.write_bytes(b"m")
    cached = proj / "em_cache" / "files" / "ab" / ("ab" + "c" * 62 + ".glb")
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b"c")
    beside_blend = tmp_path / "blend"
    other = proj / "em_cache" / "files" / "dd" / ("dd" + "e" * 62 + ".glb")
    (beside_blend / os.path.relpath(other, proj)).parent.mkdir(parents=True)
    (beside_blend / os.path.relpath(other, proj)).write_bytes(b"x")
    plan = {"project_folder": str(proj), "items": [
        {"name": "wall", "kind": "model", "source": {"how": "import", "file": str(on_disk)}},
        {"name": "cached", "kind": "model",
         "source": {"how": "fetch", "file": str(cached), "fetch": [{"to": str(cached)}]}},
        {"name": "by-blend", "kind": "model",
         "source": {"how": "fetch", "file": str(other), "fetch": [{"to": str(other)}]}},
        {"name": "far", "kind": "model",
         "source": {"how": "fetch", "file": str(proj / "em_cache" / "files" / "ff" / "x.glb"),
                    "fetch": [{"to": "x"}]}},
        {"name": "tiles", "kind": "tileset", "source": {"how": "import", "file": "t"}},
    ], "missing": [{"name": "ghost", "say_it": "nessuna risorsa 3D"}]}
    got = so.classify_models(plan, cache_bases=[str(beside_blend)])
    assert [i["name"] for i in got["on_disk"]] == ["wall", "cached", "by-blend"]
    assert got["on_disk"][2]["file"].startswith(str(beside_blend))
    assert [i["name"] for i in got["only_in_room"]] == ["far"]
    assert [m["name"] for m in got["missing"]] == ["ghost"]
    assert [i["name"] for i in got["tilesets"]] == ["tiles"]
    assert so.models_line(got) == "3 models on disk, 1 only in the room"


# ── the panel ────────────────────────────────────────────────────────────────

def test_offer_line_names_the_study_and_the_numbers():
    line = so.offer_line({"path": "/x/TempluMare_v14.em.json", "loaded_graphs": ["a", "b"],
                          "proxies_loaded": 12, "proxies_missing": 1,
                          "models_on_disk": 3, "models_only_in_room": 2})
    assert line == ("From EMStudio: TempluMare_v14.em.json · 2 graphs · 12 proxies "
                    "(1 missing) · 3 models on disk, 2 only in the room")


def test_where_waits_for_emstudio_with_no_study():
    s = {"place": where.PLACE_EMSTUDIO, "clients": 1, "study_loaded": False}
    z = where.zones(s)
    assert z["message"]["text"] == "Waiting for EMStudio: open a study there and it arrives here"
    c = where.chip(s, z)
    assert c["line"]["text"] == z["message"]["text"] and c["action"] is None


def test_where_says_the_study_that_arrived():
    s = {"place": where.PLACE_EMSTUDIO, "clients": 1, "study_loaded": True,
         "offer_line": "From EMStudio: s.em.json · 1 graph · 0 proxies · 0 models on disk"}
    c = where.chip(s)
    assert c["line"]["text"].startswith("From EMStudio: s.em.json")


def test_where_says_nothing_new_without_emstudio():
    for s in ({"place": where.PLACE_HERE},
              {"place": where.PLACE_EMSTUDIO, "clients": 0, "study_loaded": False},
              {"place": where.PLACE_EMSTUDIO, "clients": 1, "study_loaded": True}):
        assert where.chip(s)["line"] is None, s
