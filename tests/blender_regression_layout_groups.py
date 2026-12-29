"""Regression · MICRO EMT-L: the layout groups, and all a file holds that EM
Tools does not draw, survive an opening and a save (29 Dec 2026).

EM Tools draws no layout: it must leave it as it is. A project of two graphs,
each with its arrangement and its layout groups (one inside the other, one
closed), written with the api of the bundled s3dgraphy:

    "/Applications/Blender 530.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_layout_groups.py \\
        -- /tmp/emt-l/layout_groups.json

Offline; nothing of the user's is opened or saved. Scratch: ``$EMT_L_WORK``.

* LG1 «Save em.json»; LG2 «Save em.json As…»; LG3 one graph's row taken off the
  scene, then Save; LG4 its row reloaded, then Save: layouts and groups equal;
* LG5 a grouped node removed: it leaves its group, the rest stays;
* LG6 a room's document adopted, then a copy saved: the layout is in the copy;
* LG7 the snapshot for EMStudio carries the groups;
* LG8 the keys nobody here knows, the colour schemes, the vocabularies and the
  list of the imported notes stay in the file.

Exit 1 when a case is DIFETTO.
"""
import copy
import glob
import importlib
import json
import os
import shutil
import sys
import time
import traceback
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = os.path.join(os.environ.get("EMT_L_WORK", "/tmp/emt-l/run"), "layout")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti.json")

shutil.rmtree(WORK, ignore_errors=True)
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

importlib.import_module("emtools_wc").register()


def M(name):
    return importlib.import_module("emtools_wc." + name)


C = bpy.context
SC = C.scene
EM = SC.em_tools
IMPORT = getattr(bpy.ops, "import")
RESULTS = []


def case(cid, title):
    """``fn() → (problems, seen)``; the outcome in RESULTS."""
    def wrap(fn):
        t0 = time.time()
        try:
            issues, seen = fn()
        except Exception as exc:  # noqa: BLE001
            issues, seen = [f"the case stopped: {exc!r}"], {"traceback": traceback.format_exc()[-1500:]}
        RESULTS.append({"id": cid, "titolo": title, "esito": "DIFETTO" if issues else "PASSA",
                        "problemi": issues, "visto": seen, "secondi": round(time.time() - t0, 1)})
        print(f"[EMT-L] {cid}: {RESULTS[-1]['esito']} · {'; '.join(issues)[:400]}")
        return fn
    return wrap


def finish():
    doc = {"meta": {"blender": bpy.app.version_string, "s3dgraphy": s3dgraphy.__version__,
                    "from": s3dgraphy.__file__}, "cases": RESULTS}
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, default=str)
    bad = [r["id"] for r in RESULTS if r["esito"] != "PASSA"]
    print(f"[EMT-L] {len(RESULTS) - len(bad)} PASSA, {len(bad)} DIFETTO {bad} → {OUT}")
    sys.stdout.flush()
    os._exit(1 if bad else 0)


def reset():
    while len(EM.graphml_files):
        EM.graphml_files.remove(0)
    multi_graph_manager.graphs.clear()
    M("graph_origins").forget_all()


def load(path):
    reset()
    return IMPORT.em_emjson(filepath=path)


def activate(gid):
    bpy.ops.em.graph_activate(index=next(i for i, r in enumerate(EM.graphml_files) if r.name == gid))


def read(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def write(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    return path


def as_a_room(gid):
    """The row of ``gid`` as `join_room` leaves it."""
    row = next(r for r in EM.graphml_files if r.name == gid)
    row.origin_kind, row.origin_room, row.origin_node = "ROOM", "room-l", "http://node.invalid"
    row.graphml_path = ""


from s3dgraphy import layout_groups as LG  # noqa: E402
from s3dgraphy.container import Container, save_container_file  # noqa: E402
from s3dgraphy.graph import Graph  # noqa: E402
from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit  # noqa: E402

GA, GB = "emtl-A", "emtl-B"
STUDY = os.path.join(WORK, "study", "gruppi.em.json")


def build():
    graphs, layouts = {}, {}
    for gid in (GA, GB):
        g = Graph(gid, name=f"Study {gid[-1]}")
        ids = [f"{gid[-1]}_us{i}" for i in range(1, 6)]
        for i, nid in enumerate(ids, 1):
            g.add_node(StratigraphicUnit(nid, name=f"US{i}", description=f"unit {i}"))
        LG.create(g, "BLOCCHI", ids[:2], group_id=f"{gid[-1]}_lg1")
        LG.create(g, "Rotti", ids[2:4], group_id=f"{gid[-1]}_lg2", parent=f"{gid[-1]}_lg1")
        LG.create(g, "Vuoto", [], group_id=f"{gid[-1]}_lg3")
        graphs[gid] = g
        layouts[gid] = {
            "positions": {n: {"x": 10.5 * i, "y": 20 * i, "w": 90, "h": 30}
                          for i, n in enumerate(ids + [f"{gid[-1]}_lg1", f"{gid[-1]}_lg2"])},
            "folded_groups": {f"{gid[-1]}_lg2": True},
            "group_spaces": {f"{gid[-1]}_lg2": {ids[2]: {"x": 1, "y": 2}}},
            "canvas": {"width": 800, "height": 600}, "future_key": {"kept": gid}}
    os.makedirs(os.path.dirname(STUDY), exist_ok=True)
    save_container_file(Container(graphs=graphs, layouts=layouts, active_graph_id=GA), STUDY)
    doc = read(STUDY)
    # what this version does not know, or does not show
    doc["future_section"] = {"written": "by a later version"}
    doc["presentation"] = {"schemes": {"mine": {"name": "Mine", "rules": []}}, "future": 1}
    doc["vocabularies"] = {"embed": True}
    doc["imported_notes"] = ["note-1", "note-2"]
    unit = next(n for n in doc["graphs"][GA]["nodes"] if n["id"] == "A_us1")
    unit.setdefault("data", {})["future_field"] = {"n": 1}
    return write(STUDY, doc)


def layouts_of(path):
    doc = read(path)
    return {gid: sec.get("layout") for gid, sec in doc["graphs"].items()
            if gid in (GA, GB)}


def differences(path, want):
    got, out = layouts_of(path), []
    for gid, layout in want.items():
        for key in sorted(set(layout) | set(got.get(gid) or {})):
            a, b = layout.get(key), (got.get(gid) or {}).get(key)
            if a != b:
                out.append(f"{gid}.{key}: {json.dumps(a)[:120]} → {json.dumps(b)[:120]}")
    return out


def fresh(name):
    path = os.path.join(WORK, name, "gruppi.em.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    shutil.copyfile(STUDY, path)
    load(path)
    activate(GA)
    return path


build()
WANT = layouts_of(STUDY)


@case("LG1", "Save em.json keeps layouts and groups")
def lg1():
    path = fresh("lg1")
    said = str(bpy.ops.export.em_save())
    problems = differences(path, WANT)
    if len((WANT[GA] or {}).get("groups") or []) != 3:
        problems.append("the study has no groups to lose")
    return problems, {"save": said, "groups": layouts_of(path)[GA].get("groups")}


@case("LG2", "Save As… keeps layouts and groups")
def lg2():
    fresh("lg2")
    out = os.path.join(WORK, "lg2", "copia.em.json")
    said = str(bpy.ops.export.em_saveas(filepath=out))
    return differences(out, WANT), {"save": said}


@case("LG3", "a graph of the file not open here keeps its own")
def lg3():
    path = fresh("lg3")
    i = next(i for i, r in enumerate(EM.graphml_files) if r.name == GB)
    EM.graphml_files.remove(i)
    multi_graph_manager.graphs.pop(GB, None)
    activate(GA)
    said = str(bpy.ops.export.em_save())
    return differences(path, WANT), {"save": said}


@case("LG4", "a row reloaded, then Save")
def lg4():
    path = fresh("lg4")
    i = next(i for i, r in enumerate(EM.graphml_files) if r.name == GB)
    said = [str(IMPORT.em_emjson(filepath=path, file_index=i))]
    activate(GA)
    said.append(str(bpy.ops.export.em_save()))
    return differences(path, WANT), {"said": said}


@case("LG5", "a node removed here leaves its group, the rest stays")
def lg5():
    path = fresh("lg5")
    get_graph(GA).remove_node("A_us3")
    said = str(bpy.ops.export.em_save())
    want = copy.deepcopy(WANT)
    for r in want[GA]["groups"]:
        r["members"] = [m for m in r["members"] if m != "A_us3"]
    return differences(path, want), {"save": said}


@case("LG6", "a room's document, then a copy on the disk")
def lg6():
    reset()
    note = M("sync_manager.operators")._adopt_snapshot(read(STUDY), C)
    for gid in (GA, GB):
        as_a_room(gid)
    problems, saved = [], {}
    for gid in (GA, GB):
        activate(gid)
        out = os.path.join(WORK, "lg6", f"{gid}.em.json")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        saved[gid] = str(bpy.ops.export.em_saveas(filepath=out))
        problems += differences(out, {gid: WANT[gid]})
        if set(read(out)["graphs"]) != {gid}:
            problems.append(f"the copy of {gid} holds {sorted(read(out)['graphs'])}")
    return problems, {"adopted": note, "save": saved}


@case("LG7", "the snapshot for EMStudio carries the groups")
def lg7():
    fresh("lg7")
    doc = M("emjson_support").graph_to_emjson_dict(get_graph(GA))
    got = (doc.get("layout") or {}).get("groups")
    return ([] if got == WANT[GA]["groups"] else [f"groups in the snapshot: {got}"]), {}


@case("LG8", "what nobody here knows, or shows, stays in the file")
def lg8():
    path = fresh("lg8")
    said = str(bpy.ops.export.em_save())
    a, b, problems = read(STUDY), read(path), []
    for key in ("future_section", "imported_notes", "presentation"):
        if a[key] != b.get(key):
            problems.append(f"{key}: {json.dumps(a[key])} → {json.dumps(b.get(key))}")
    node = next(n for n in b["graphs"][GA]["nodes"] if n["id"] == "A_us1")
    if (node.get("data") or {}).get("future_field") != {"n": 1}:
        problems.append(f"an undeclared key of node.data: {node.get('data')}")
    if set(a["header"]) - set(b["header"]):
        problems.append(f"header lost {set(a['header']) - set(b['header'])}")
    return problems, {"save": said, "vocabularies": b.get("vocabularies"), "keys": sorted(b)}


finish()
