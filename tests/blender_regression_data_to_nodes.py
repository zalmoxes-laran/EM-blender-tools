"""Regression · MICRO EMT-L: what an older em.json keeps in ``node.data`` (authors,
dates, licences, notes, the area of an extractor…) is shown as before, saved as
nodes and relations, and moved once only (29 Dec 2026, s3dgraphy 1.6.0.dev253).

    "/Applications/Blender 530.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_data_to_nodes.py \\
        -- /tmp/emt-l/data_to_nodes.json

Offline; nothing of the user's is opened or saved. Scratch: ``$EMT_L_WORK``.
``$EMT_L_REAL=<em.json>``: DN9 on a copy of a real file too (NP without it).

* DN1 the older file opened: the interface shows the values of the file;
* DN2 saved: no movable key is left in ``node.data``, every value is there;
* DN3 opened again: nothing moves, a second save writes the same graphs;
* DN4 Dataset info (HDT-O) writes authors and date as nodes, and takes them away;
* DN5 «New document» writes its date as a property;
* DN6 a room's document is read AS IT IS, and the interface shows it all the same;
* DN7 the reason beside a value: shown, saved, not taken for a value;
* DN8 RDF, out with the operator and back with the importer: ``is_after``,
  ``has_same_time``, ``changed_from``, the coordinates, the type of a USD.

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
WORK = os.path.join(os.environ.get("EMT_L_WORK", "/tmp/emt-l/run"), "data")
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


from s3dgraphy import data_to_nodes as D2N  # noqa: E402

GID = "emtl-old"
OLD = os.path.join(WORK, "study", "vecchio.em.json")
REASON = "1400 — Set by the office: to be checked."


def node(nid, kind, name, description="", **data):
    return {"id": nid, "node_type": kind, "name": name, "description": description, "data": data}


def edge(a, kind, b):
    return {"id": f"{a}__{kind}__{b}", "source": a, "edge_type": kind, "target": b}


def old_study():
    nodes = [
        node("ep", "EpochNode", "Roman", start_time=-100, end_time=200, color="#CC3322"),
        node("us1", "US", "US1", "a wall", my_own_key="kept as it is"),
        node("us2", "US", "US2", "a floor"),
        node("study", "study", "Trench 16", hdto_role="study",
             authors="Maria Rossi; Anna Bianchi", date="2016"),
        node("d1", "document", "D.01", "a plan", absolute_time_start="1901", author="Carlo Verdi"),
        node("d2", "document", "D.02", "a letter", date="1955-03-02"),
        node("x1", "extractor", "D.01.01", "read on the plan", note="the edge is worn", area_m2=12.5),
        node("p1", "property", "height", REASON, value="1400"),
        node("photos", "resource", "photos.zip", url="photos.zip"),
        node("model", "resource", "wall.glb", url="wall.glb"),
        node("acq", "dtc_acquisition", "Campaign", dtc_kind="photographic_campaign",
             operator="Maria Rossi", camera="Nikon D800", date_first="2016-05-01",
             date_last="2016-05-03", license="CC-BY-4.0", rights_holder="CNR ISPC"),
        node("step", "dtc_process", "Photogrammetry", dtc_kind="photogrammetry",
             tool="Metashape 2.1", performed_at="2016-06-01", notes="two chunks",
             operator="Anna Bianchi"),
        node("story", "narrative", "The wall", license="CC-BY-NC-4.0"),
        node("emb", "embargo", "Embargo", until_date="2030-01-01"),
    ]
    edges = [edge("us1", "has_first_epoch", "ep"), edge("us2", "has_first_epoch", "ep"),
             edge("us1", "is_after", "us2"), edge("us1", "has_property", "p1"),
             edge("p1", "has_data_provenance", "x1"), edge("x1", "extracted_from", "d1"),
             edge("us1", "has_linked_resource", "model"),
             edge("acq", "dtc_had_output", "photos"), edge("step", "dtc_had_input", "photos"),
             edge("step", "dtc_had_output", "model"), edge("model", "dtc_derived_from", "photos")]
    return {"header": {"format": "em.json", "version": "1.0", "schema_version": 2},
            "active_graph_id": GID,
            "graphs": {GID: {"graph_id": GID, "name": "Old", "nodes": nodes, "edges": edges}}}


#: what the interface showed of this file before (EM Tools with dev250)
SHOWN = {"authors": "Maria Rossi; Anna Bianchi", "date": "2016", "D.01": "1901",
         "tool": "Metashape 2.1"}


def shown():
    """Read from the interface: the panel's fields, the lists, the card."""
    g = get_graph(GID)
    bpy.ops.em.graph_info_refresh()
    p = SC.em_graph_info
    card = M("provenance_card").card(g, "model")
    return {"authors": p.study_authors, "date": p.study_date,
            "D.01": next(r.absolute_time_start for r in EM.em_sources_list if r.name == "D.01"),
            "tool": card["steps"][0]["tool"] if card["steps"] else ""}


def out(g, nid, kind):
    return [g.find_node_by_id(e.edge_target) for e in g.edges
            if e.edge_source == nid and e.edge_type == kind]


def facts(g):
    """Everything the older file said, read with the library's readers."""
    def n(i):
        return g.find_node_by_id(i)
    notes = [c.description for c in g.get_nodes_by_type("comment")]
    return {
        "study": (D2N.author_name(g, n("study")), str(D2N.date_of(g, n("study")))),
        "d1": (D2N.author_name(g, n("d1")), str(D2N.date_of(g, n("d1")))),
        "d2": str(D2N.date_of(g, n("d2"))),
        "note": "the edge is worn" in notes,
        "area": [str(p.value) for p in g.get_nodes_by_type("property")
                 if "area" in (p.name, p.property_type)],
        "acq": (D2N.author_name(g, n("acq")), n("acq").data.get("act_start"), n("acq").data.get("act_end"),
                [x.name for x in out(g, "acq", "has_license")],
                [x.name for x in out(g, "acq", "dtc_happened_on_device")], D2N.rights_holders(g, "acq")),
        "step": (D2N.author_name(g, n("step")), D2N.software_name(n("step").data),
                 n("step").data.get("date"), "two chunks" in (n("step").description or "")),
        "story": [x.name for x in out(g, "story", "has_license")],
        "embargo": n("emb").data.get("embargo_end"),
        "own key": n("us1").data.get("my_own_key"),
    }


WANT = {"study": ("Maria Rossi; Anna Bianchi", "2016"), "d1": ("Carlo Verdi", "1901"),
        "d2": "1955-03-02", "note": True, "area": ["12.5"],
        "acq": ("Maria Rossi", "2016-05-01", "2016-05-03", ["CC-BY-4.0"], ["Nikon D800"], ["CNR ISPC"]),
        "step": ("Anna Bianchi", "Metashape 2.1", "2016-06-01", True),
        "story": ["CC-BY-NC-4.0"], "embargo": "2030-01-01", "own key": "kept as it is"}


def unlike(got, want):
    return [f"{k}: {got.get(k)!r}, not {v!r}" for k, v in want.items() if got.get(k) != v]


def left_in_data(path):
    """The movable keys still in ``node.data`` of the file."""
    return sorted({f"{n['node_type']}.{k}" for sec in read(path)["graphs"].values()
                   for n in sec.get("nodes") or [] for k in (n.get("data") or {})
                   if D2N.movable(n["node_type"], k)})


def moved():
    return {g: dict(getattr(o, "moved_from_data", {}).get("moved") or {})
            for g, o in multi_graph_manager.graphs.items()
            if getattr(o, "moved_from_data", {}).get("moved")}


def rewritten(a, b):
    """What two saves of the same graphs do not say alike."""
    return [json.loads(x) for gid in a for i in (0, 1) for x in set(a[gid][i]) ^ set(b[gid][i])]


def no_id(n):
    """An author with no iD: the conversion leaves ``orcid`` out, the constructor
    of s3dgraphy (dev253) writes «noorcid» at the next reading. The same thing."""
    if n["node_type"] == "author" and (n.get("data") or {}).get("orcid") == "noorcid":
        return {**n, "data": {k: v for k, v in n["data"].items() if k != "orcid"}}
    return n


def graphs_in(path):
    return {gid: (sorted(json.dumps(no_id(n), sort_keys=True) for n in s.get("nodes") or []),
                  sorted(json.dumps(e, sort_keys=True) for e in s.get("edges") or []))
            for gid, s in read(path)["graphs"].items()}


write(OLD, old_study())


@case("DN1", "the older file: the interface shows its values")
def dn1():
    said = str(load(OLD))
    got = shown()
    return unlike(got, SHOWN) + ([] if moved() else ["nothing was moved at the opening"]), \
        {"load": said, "shown": got, "moved": {str(k): v for m in moved().values() for k, v in m.items()}}


@case("DN2", "saved: the new form only, nothing lost")
def dn2():
    problems = unlike(facts(get_graph(GID)), WANT)
    said = str(bpy.ops.export.em_save())
    left = left_in_data(OLD)
    if left:
        problems.append(f"still in node.data: {left}")
    return problems, {"save": said}


@case("DN3", "opened again: nothing moves, and the same graphs are written")
def dn3():
    before = graphs_in(OLD)
    load(OLD)
    problems = unlike(facts(get_graph(GID)), WANT) + unlike(shown(), SHOWN)
    if moved():
        problems.append(f"moved again: {moved()}")
    bpy.ops.export.em_save()
    other = rewritten(before, graphs_in(OLD))
    if other:
        problems.append(f"the second save wrote other nodes or edges: {json.dumps(other)[:900]}")
    return problems, {}


@case("DN4", "Dataset info writes authors and date as nodes")
def dn4():
    problems, g, p = [], get_graph(GID), SC.em_graph_info

    def has(authors, date, what):
        s = g.find_node_by_id("study")
        old = [k for k in ("author", "authors", "date") if k in s.data]
        got = (D2N.author_name(g, s) or "", str(D2N.date_of(g, s) or ""))
        if got != (authors, date) or old:
            problems.append(f"{what}: {got}, in data {old}")

    bpy.ops.em.graph_info_refresh()
    count = (len(g.nodes), len(g.edges))
    bpy.ops.em.graph_info_apply()
    has("Maria Rossi; Anna Bianchi", "2016", "applied unchanged")
    p.study_title = p.study_title
    bpy.ops.em.graph_info_apply()
    seen = {"before": count, "after two applies": (len(g.nodes), len(g.edges))}
    p.study_authors, p.study_date = "Maria Rossi; Luca Neri", "2017"
    bpy.ops.em.graph_info_apply()
    has("Maria Rossi; Luca Neri", "2017", "changed")
    if len([a for a in g.get_nodes_by_type("author") if a.name == "Maria Rossi"]) != 1:
        problems.append("Maria Rossi is two authors")
    p.study_authors = p.study_date = ""
    bpy.ops.em.graph_info_apply()
    has("", "", "emptied")
    if D2N.date_of(g, g.find_node_by_id("d1")) != "1901" or \
            D2N.author_name(g, g.find_node_by_id("acq")) != "Maria Rossi":
        problems.append("another node lost its author or its date")
    return problems, seen


@case("DN5", "a new document: its date is a property")
def dn5():
    said = str(bpy.ops.docmanager.create_document(doc_name="D.77", doc_description="new", doc_date="1933")) \
        if hasattr(bpy.types, "DOCMANAGER_OT_create_document") else create_document()
    g = get_graph(GID)
    d = next(n for n in g.nodes if n.name == "D.77")
    row = next(r.absolute_time_start for r in EM.em_sources_list if r.name == "D.77")
    problems = [] if (str(D2N.date_of(g, d)), row) == ("1933", "1933") else [f"{D2N.date_of(g, d)}, row {row}"]
    if "date" in d.data or "date" in d.attributes:
        problems.append("the date is in the node's data")
    return problems, {"said": said}


def create_document():
    """The operator that has ``doc_date``, by its class."""
    ops = M("document_manager.operators")
    cls = next(c for c in vars(ops).values() if isinstance(c, type)
               and "doc_date" in getattr(c, "__annotations__", {}) and "doc_type" in c.__annotations__)
    group, name = cls.bl_idname.split(".")
    return str(getattr(getattr(bpy.ops, group), name)(
        "EXEC_DEFAULT", doc_name="D.77", doc_description="new", doc_date="1933"))


@case("DN6", "a room's document is read as it is, and shown all the same")
def dn6():
    reset()
    doc = old_study()
    note = M("sync_manager.operators")._adopt_snapshot(doc, C)
    as_a_room(GID)
    activate(GID)
    g = get_graph(GID)
    problems = unlike(shown(), SHOWN)
    ids = {n["id"] for n in doc["graphs"][GID]["nodes"]}
    # what the library makes at every reading (the graph's own node…) is not a conversion
    made = [n.node_id for n in g.nodes if n.node_id not in ids
            and n.node_type in ("author", "license", "comment", "property", "dtc_device")]
    if made or moved():
        problems.append(f"converted here, not in the room: {made or moved()}")
    if g.find_node_by_id("study").data.get("authors") != "Maria Rossi; Anna Bianchi":
        problems.append("the room's node was changed")
    return problems, {"adopted": note}


@case("DN7", "the reason beside a value")
def dn7():
    path = write(os.path.join(WORK, "reason", "vecchio.em.json"), old_study())
    load(path)
    problems, g = [], get_graph(GID)
    p = g.find_node_by_id("p1")
    rows = {"all": next(r.description for r in EM.em_properties_list if r.id_node == "p1")}
    M("functions").create_derived_lists(next(u for u in EM.stratigraphy.units if u.name == "US1"))
    rows["of the unit"] = next(r.description for r in EM.em_v_properties_list if r.id_node == "p1")
    rows["with its sign"] = M("vocabulary_labels").list_text(p, "en")
    for where, text in rows.items():
        if "1400" not in text or "to be checked" not in text or text.count("1400") != 1:
            problems.append(f"{where}: {text!r}")
    bpy.ops.export.em_save()
    saved = next(n for n in read(path)["graphs"][GID]["nodes"] if n["id"] == "p1")
    if (saved["data"].get("value"), saved["description"]) != ("1400", REASON):
        problems.append(f"saved as {saved}")
    # from the peer: a bare number that disagrees is an old copy, the value wins
    made = M("sync_manager.operators")._node_from_payload(node("p9", "property", "height", "1300", value="1400"))
    if str(made.value) != "1400":
        problems.append(f"an old copy became the value: {made.value}")
    made = M("sync_manager.operators")._node_from_payload(node("p8", "property", "height", REASON, value="1400"))
    if (str(made.value), made.description) != ("1400", REASON):
        problems.append(f"from the peer: {made.value!r}, {made.description!r}")
    return problems, rows


@case("DN8", "RDF, out and back")
def dn8():
    reset()
    nodes = [node("ep", "EpochNode", "Roman", start_time=-100, end_time=200),
             node("us1", "US", "US1", "x"), node("us2", "US", "US2", "x"), node("us3", "US", "US3", "x"),
             node("sf1", "SF", "SF1", "a block"), node("sf1b", "SF", "SF1b", "the block, moved"),
             node("usd", "USD", "USD1", "documented"),
             node("geo", "geo_position", "geo_position", epsg=3844, shift_x=500100.0, shift_y=460200.0,
                  shift_z=100.0),
             node("fp", "property", "footprint", property_type="footprint",
                  value="<http://www.opengis.net/def/crs/EPSG/0/3844> POLYGON Z ((500100 460200 0, "
                        "500110 460200 0, 500110 460207 0, 500100 460200 0))"),
             node("loc", "LocationNodeGroup", "Site")]
    edges = [edge(u, "has_first_epoch", "ep") for u in ("us1", "us2", "us3", "sf1", "sf1b", "usd")]
    edges += [edge("us1", "is_after", "us2"), edge("us2", "has_same_time", "us3"),
              edge("sf1b", "changed_from", "sf1"), edge("loc", "has_property", "fp")]
    path = write(os.path.join(WORK, "rdf", "rdf.em.json"), {
        "header": {"format": "em.json", "version": "1.0", "schema_version": 2}, "active_graph_id": "emtl-rdf",
        "graphs": {"emtl-rdf": {"graph_id": "emtl-rdf", "name": "Rdf", "nodes": nodes, "edges": edges}}})
    IMPORT.em_emjson(filepath=path)
    ttl = os.path.join(WORK, "rdf", "rdf.ttl")
    SC.rdf_export_path, SC.rdf_base_uri, SC.rdf_mode = ttl, "https://example.org/em/", "round_trip"
    said = str(bpy.ops.export.rdf())
    from s3dgraphy import api
    back = next(iter(api.ttl_to_container(ttl)[0].graphs.values()))
    here = get_graph("emtl-rdf")
    kinds = ("is_after", "has_same_time", "changed_from")

    def triples(g):
        return sorted((e.edge_source, e.edge_type, e.edge_target) for e in g.edges if e.edge_type in kinds)

    def places(g):
        d = next(n for n in g.nodes if n.node_type == "geo_position").data
        return {"geo": [float(d[k]) for k in ("epsg", "shift_x", "shift_y", "shift_z")],
                "footprint": g.find_node_by_id("fp").value}
    problems = []
    if triples(back) != triples(here) or len(triples(here)) != 3:
        problems.append(f"relations: {triples(here)} → {triples(back)}")
    if places(back) != places(here):
        problems.append(f"coordinates: {places(here)} → {places(back)}")
    import rdflib
    store = rdflib.Graph().parse(ttl)
    subject = next(s for s in set(store.subjects()) if str(s).endswith("/usd"))
    types = sorted(str(t).rsplit("/", 1)[-1].rsplit("#", 1)[-1] for t in store.objects(subject, rdflib.RDF.type))
    if "VirtualSU" in types or "A8_Stratigraphic_Unit" not in types:
        problems.append(f"a USD is {types}")
    return problems, {"export": said, "places": places(back), "usd": types}


REAL = os.environ.get("EMT_L_REAL", "")
if REAL and os.path.isfile(REAL):
    @case("DN9", "a real older file: opened, saved, opened again")
    def dn9():
        path = os.path.join(WORK, "real", os.path.basename(REAL))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        shutil.copyfile(REAL, path)
        load(path)
        seen = {"moved": {str(k): v for m in moved().values() for k, v in m.items()},
                "noted": sum(len(o.moved_from_data["noted"]) for o in multi_graph_manager.graphs.values()
                             if getattr(o, "moved_from_data", None))}
        problems = [] if seen["moved"] else ["nothing to move in it"]
        want = {n["id"]: n["data"]["absolute_time_start"] for s in read(REAL)["graphs"].values()
                for n in s["nodes"] if n["node_type"] == "document" and (n.get("data") or {}).get("absolute_time_start")}
        rows = {r.id_node: r.absolute_time_start for r in EM.em_sources_list}
        problems += [f"{i}: {rows[i]!r}, not {v!r}" for i, v in want.items() if i in rows and rows[i] != str(v)]
        seen["dates"] = f"{len([i for i in want if i in rows])} of {len(want)} documents in the list"
        bpy.ops.export.em_save(georef="KEEP")
        if left_in_data(path):
            problems.append(f"still in node.data: {left_in_data(path)}")
        first = graphs_in(path)
        load(path)
        if moved():
            problems.append(f"moved again: {moved()}")
        bpy.ops.export.em_save(georef="KEEP")
        other = rewritten(first, graphs_in(path))
        if other:
            problems.append(f"the second save wrote other nodes or edges: {json.dumps(other)[:900]}")
        return problems, seen


finish()
