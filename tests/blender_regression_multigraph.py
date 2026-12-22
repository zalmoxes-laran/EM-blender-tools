"""Verifica multigrafo · come EM Tools gestisce un em.json con più grafi.

MICRO EMT-C (22 Dec 2026). Sola misura: nessuna correzione. Un caso per punto
del prompt (P1 apertura … P11 contraddizioni), ciascuno con un esito
OK / DIFETTO / NON GESTITO / NP, la prova (H headless, L layout registrato,
C lettura del codice) e quello che ha visto. Il metro sono le regole di E.D.
sul multigrafo (un em.json è un contenitore di 1..N grafi; ogni grafo ha i
suoi paradati; proxy in ``proxies/<codice>``, nomi qualificati dal codice;
``node.data`` da evitare).

Una riga, da dove si vuole (offline; nulla dell'utente è aperto o salvato):

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_multigraph.py \\
        -- /tmp/emt-c/esiti.json

Che cosa usa:
- l'add-on di QUESTA copia di lavoro (un link simbolico in una cartella di
  lavoro, come ``blender_regression_baseline_srs.py``), registrato a mano;
- s3dgraphy dal wheel in ``wheels/cp313`` (e dtcstamp), primo su ``sys.path``;
- i file di prova COPIATI nella cartella di lavoro (``$EMT_C_SRC``, default
  ``/tmp/emt-c/src``: due-saggi, paesaggio, TempluMare_v3.3, Basilica_test);
  quelli assenti danno NP. Il file 5 (omonimie: US1, D.01 in due grafi con
  epoche diverse) è costruito qui.

Cartella di lavoro: ``$EMT_C_WORK`` o ``/tmp/emt-c/run``. ``$EMT_C_ONLY=P1,P3``
limita i casi. Exit 0 sempre (è una misura: gli esiti sono nel JSON).
"""
import copy
import glob
import importlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import traceback
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = os.environ.get("EMT_C_WORK", "/tmp/emt-c/run")
SRC = os.environ.get("EMT_C_SRC", "/tmp/emt-c/src")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti.json")
ONLY = set(a.strip() for a in os.environ.get("EMT_C_ONLY", "").split(",") if a.strip())
LIMIT = int(os.environ.get("EMT_C_LIMIT", "300"))   # 5 minuti per caso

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


def git(*a):
    try:
        return subprocess.run(["git", "-C", REPO, *a], capture_output=True, text=True,
                              timeout=20).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


VERSION = json.load(open(os.path.join(REPO, "version.json")))
WHEEL = sorted(glob.glob(os.path.join(REPO, "wheels", "cp313", "s3dgraphy-*.whl")))
META = {
    "head": git("rev-parse", "HEAD"),
    "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
    "blender": bpy.app.version_string,
    "em_tools": f"{VERSION['major']}.{VERSION['minor']}.{VERSION['patch']}-"
                f"{VERSION.get('mode', '')}.{VERSION.get('dev_build', '')}",
    "s3dgraphy": getattr(s3dgraphy, "__version__", "?"),
    "wheel": os.path.basename(WHEEL[0]) if WHEEL else "",
    "started": time.strftime("%Y-%m-%d %H:%M:%S"),
}
print("[EMT-C] meta:", json.dumps(META))

C = bpy.context
SC = C.scene
EM = SC.em_tools
IMPORT = getattr(bpy.ops, "import")

# ═════════════════════════════════════════════════════════════════════════════
# Il file 5: due grafi con US1 e D.01 in tutti e due, epoche diverse
# ═════════════════════════════════════════════════════════════════════════════
GA, GB = "emtc-scavo-A", "emtc-blocchi-B"
CA, CB = "AAA", "BBB"
SHIFT_A, SHIFT_B = (1000.0, 2000.0, 10.0), (1010.0, 2005.0, 12.0)


def _section(gid, code, name, shift, epoch, units, doc_url, activity):
    p = gid[-1]
    ep_id = f"{p}_ep"
    nodes = [
        {"id": f"geo_{gid}", "node_type": "geo_position", "name": "geo_position",
         "data": {"epsg": 32633, "shift_x": shift[0], "shift_y": shift[1],
                  "shift_z": shift[2], "rotation": 0.0, "rotation_reference": "grid"}},
        {"id": ep_id, "node_type": "EpochNode", "name": epoch[0],
         "data": {"start_time": epoch[1], "end_time": epoch[2], "color": epoch[3]}},
        {"id": f"{p}_d01", "node_type": "document", "name": "D.01",
         "description": f"Documento D.01 del grafo {code}", "data": {"url": doc_url}},
        {"id": f"{p}_d01_01", "node_type": "extractor", "name": "D.01.01",
         "description": f"Estrattore D.01.01 del grafo {code}", "data": {}},
        {"id": f"{p}_prop", "node_type": "property", "name": "material",
         "description": f"materiale ({code})", "data": {"value": f"materiale {code}"}},
    ]
    edges = []
    for uname, udesc in units:
        uid = f"{p}_{uname.lower()}"
        nodes.append({"id": uid, "node_type": "US", "name": uname, "description": udesc,
                      "data": {}})
        edges.append({"id": f"{uid}_ep", "edge_type": "has_first_epoch",
                      "source": uid, "target": ep_id})
    u1 = f"{p}_us1"
    edges += [
        {"id": f"{u1}_prop", "edge_type": "has_property", "source": u1,
         "target": f"{p}_prop"},
        {"id": f"{p}_prop_prov", "edge_type": "has_data_provenance",
         "source": f"{p}_prop", "target": f"{p}_d01_01"},
        {"id": f"{p}_ex_doc", "edge_type": "extracted_from",
         "source": f"{p}_d01_01", "target": f"{p}_d01"},
    ]
    if len(units) > 1:
        edges.append({"id": f"{u1}_after", "edge_type": "is_after", "source": u1,
                      "target": f"{p}_{units[1][0].lower()}"})
    if activity:
        nodes.append({"id": f"{p}_act", "node_type": "ActivityNodeGroup",
                      "name": activity, "description": f"attività del grafo {code}",
                      "data": {}})
        edges.append({"id": f"{u1}_act", "edge_type": "is_in_activity", "source": u1,
                      "target": f"{p}_act"})
    return {"graph_id": gid, "name": name, "code": code, "nodes": nodes, "edges": edges}


def build_omonimie(path):
    header = json.load(open(os.path.join(SRC, "due-saggi.em.json")))["header"] \
        if os.path.exists(os.path.join(SRC, "due-saggi.em.json")) else \
        {"format": "em.json", "version": "1.0", "schema_version": 2}
    doc = {"header": header, "active_graph_id": GA, "graphs": {
        GA: _section(GA, CA, "Scavo A", SHIFT_A, ("Età romana", -100, 200, "#CC3322"),
                     [("US1", "Muro del grafo A"), ("US2", "Pavimento del grafo A")],
                     "A_D01.pdf", "Cantiere A"),
        GB: _section(GB, CB, "Blocchi B", SHIFT_B, ("Età medievale", 800, 1100, "#2244CC"),
                     [("US1", "Blocco del grafo B"), ("US3", "Crollo del grafo B")],
                     "B_D01.pdf", None),
    }}
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    return path


# ═════════════════════════════════════════════════════════════════════════════
# Attrezzi
# ═════════════════════════════════════════════════════════════════════════════
FILES = {
    "f1_due_saggi": "due-saggi.em.json",
    "f2_paesaggio": "paesaggio.em.json",
    "f3_templumare": "TempluMare_v3.3.em.json",
    "f4_basilica": "Basilica_test_emanuel.em.json",
}


def copy_of(key, sub):
    """Una copia fresca del file di prova `key` in WORK/sub; None se manca."""
    d = os.path.join(WORK, sub)
    os.makedirs(d, exist_ok=True)
    if key == "f5_omonimie":
        return build_omonimie(os.path.join(d, "omonimie.em.json"))
    src = os.path.join(SRC, FILES[key])
    if not os.path.exists(src):
        return None
    dst = os.path.join(d, FILES[key])
    shutil.copyfile(src, dst)
    return dst


def reset_scene():
    """La scena come all'avvio: nessuna riga, nessun grafo, nessun oggetto."""
    while len(EM.graphml_files):
        EM.graphml_files.remove(0)
    multi_graph_manager.graphs.clear()
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    if hasattr(SC, "rm_containers"):
        SC.rm_containers.clear()
    geo = getattr(SC, "em_georef", None)
    if geo is not None:            # la scena non è georiferita, come all'avvio
        for k, v in (("reference_graph", ""), ("epsg", ""), ("shift_x", 0.0),
                     ("shift_y", 0.0), ("shift_z", 0.0), ("rotation", 0.0),
                     ("graph_agreed", ""), ("shift_exact", ""), ("graph_note", ""),
                     ("last_conversion", "")):
            if hasattr(geo, k):
                setattr(geo, k, v)
    SC.activity_manager.activities.clear()
    if hasattr(SC, "doc_list"):
        SC.doc_list.clear()
    try:
        M("optimizations")._proxy_name_cache.clear()
    except Exception:  # noqa: BLE001
        pass
    try:
        from emtools_wc.object_cache import invalidate_object_cache
        invalidate_object_cache()
    except Exception:  # noqa: BLE001
        pass


def load(path):
    t0 = time.time()
    try:
        r = IMPORT.em_emjson(filepath=path)
    except RuntimeError as exc:
        r = {"ERROR": str(exc)[:300]}
    return r, round(time.time() - t0, 2)


def save():
    """«Save em.json» come dal bottone (execute: georef ASK)."""
    try:
        return str(bpy.ops.export.em_save())
    except RuntimeError as exc:
        return str(exc)[:300]


def rows():
    return [{"name": r.name, "graph_code": r.graph_code,
             "file": os.path.basename(r.graphml_path),
             "origin": r.origin_kind, "loaded": get_graph(r.name) is not None}
            for r in EM.graphml_files]


def row_index(gid):
    for i, r in enumerate(EM.graphml_files):
        if r.name == gid:
            return i
    return -1


def activate(gid):
    return bpy.ops.em.graph_activate(index=row_index(gid))


def lists_now():
    em = EM
    out = {
        "units": [(u.name, getattr(u, "id_node", "")) for u in em.stratigraphy.units],
        "epochs": [e.name for e in em.epochs.list],
        "sources": [(s.name, getattr(s, "id_node", "")) for s in em.em_sources_list],
        "properties": [(p.name, getattr(p, "id_node", "")) for p in em.em_properties_list],
        "extractors": [(x.name, getattr(x, "id_node", "")) for x in em.em_extractors_list],
        "combiners": [(x.name, getattr(x, "id_node", "")) for x in em.em_combiners_list],
        "activities": [a.name for a in SC.activity_manager.activities],
        "doc_list": [getattr(d, "name", "") for d in getattr(SC, "doc_list", [])],
    }
    return out


def node_ids(gid):
    g = get_graph(gid)
    return {n.node_id for n in g.nodes} if g else set()


def node_names(gid):
    g = get_graph(gid)
    return {n.name for n in g.nodes} if g else set()


class Rec:
    """Un layout che REGISTRA quello che gli si chiede di disegnare."""
    lines: list = []

    def __init__(self, depth=0):
        self.depth = depth
        self.enabled = self.alert = self.active = True
        self.scale_y = self.scale_x = 1.0
        self.alignment = "EXPAND"
        self.use_property_split = self.use_property_decorate = False
        self.operator_context = "INVOKE_DEFAULT"
        self.emboss = "NORMAL"
        self.ui_units_x = 0

    def _sub(self, *a, **k):
        return Rec(self.depth + 1)
    row = column = box = split = grid_flow = column_flow = _sub

    def panel(self, *a, **k):
        return Rec(self.depth + 1), Rec(self.depth + 1)
    panel_prop = panel

    def separator(self, *a, **k):
        pass
    separator_spacer = popover = context_pointer_set = template_icon = separator

    def label(self, text="", icon="NONE", **k):
        if text:
            Rec.lines.append("  " * self.depth + f"[{icon}] {text}")

    def operator(self, idname, text="", icon="NONE", **k):
        Rec.lines.append("  " * self.depth + f"<{idname}> {text}")

        class _Op:
            pass
        return _Op()

    def prop(self, data, name, text=None, **k):
        v = getattr(data, name, "?")
        if isinstance(v, (str, int, float, bool)) and v not in ("",):
            Rec.lines.append("  " * self.depth + f"{{{name}}} {text or ''}={v}")

    def template_list(self, *a, **k):
        Rec.lines.append("  " * self.depth + f"<list {a[0] if a else ''}:{a[3] if len(a) > 3 else ''}>")

    def menu(self, idname, text="", **k):
        Rec.lines.append("  " * self.depth + f"<menu {idname}> {text}")

    def prop_search(self, *a, **k):
        pass
    prop_enum = prop_search


def draw_tree():
    Rec.lines = []
    try:
        M("em_setup.graph_tree").draw_graph_tree(Rec(), C, EM)
    except Exception as exc:  # noqa: BLE001
        Rec.lines.append(f"!! draw failed: {exc!r}")
    return list(Rec.lines)


def emjson_graphs(path):
    doc = json.load(open(path, encoding="utf-8"))
    return doc.get("graphs", {}), doc


def study_members(sections):
    """I grafi di studio di un contenitore letto come dict: non lo shelf, non
    le periodizzazioni (membri speciali con il loro marcatore)."""
    from s3dgraphy.container import is_shelf_member, is_periodizations_member
    return [g for g, sec in sections.items()
            if g != "shelf" and not is_shelf_member(sec)
            and not is_periodizations_member(sec)]


def semantic(section):
    """Nodi, archi e id di una sezione-grafo, per il diff."""
    nodes = {n.get("id"): n for n in section.get("nodes", [])}
    edges = {(e.get("source"), e.get("edge_type"), e.get("target")): e
             for e in section.get("edges", [])}
    return nodes, edges


def diff_sections(a, b):
    na, ea = semantic(a)
    nb, eb = semantic(b)
    changed = []
    for nid in set(na) & set(nb):
        x, y = na[nid], nb[nid]
        keys = set(x) | set(y)
        for k in sorted(keys):
            if k == "data":
                dx, dy = x.get("data") or {}, y.get("data") or {}
                for dk in sorted(set(dx) | set(dy)):
                    if dx.get(dk) != dy.get(dk):
                        changed.append(f"{nid}.data.{dk}")
            elif x.get(k) != y.get(k):
                changed.append(f"{nid}.{k}")
    top = sorted(k for k in set(a) | set(b)
                 if k not in ("nodes", "edges") and a.get(k) != b.get(k))
    return {"nodes_a": len(na), "nodes_b": len(nb),
            "nodes_removed": sorted(set(na) - set(nb))[:20],
            "nodes_added": sorted(set(nb) - set(na))[:20],
            "n_nodes_removed": len(set(na) - set(nb)),
            "n_nodes_added": len(set(nb) - set(na)),
            "edges_a": len(ea), "edges_b": len(eb),
            "n_edges_removed": len(set(ea) - set(eb)),
            "n_edges_added": len(set(eb) - set(ea)),
            "edges_removed": [list(k) for k in sorted(set(ea) - set(eb), key=str)[:10]],
            "edges_added": [list(k) for k in sorted(set(eb) - set(ea), key=str)[:10]],
            "n_fields_changed": len(changed), "fields_changed": changed[:40],
            "section_keys_changed": top}


def cube(name, loc=(0, 0, 0)):
    mesh = bpy.data.meshes.new(name + "_mesh")
    import bmesh
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(mesh)
    bm.free()
    ob = bpy.data.objects.new(name, mesh)
    SC.collection.objects.link(ob)
    ob.location = loc
    return ob


def select_only(*obs):
    for o in C.view_layer.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    C.view_layer.objects.active = obs[0] if obs else None


# ═════════════════════════════════════════════════════════════════════════════
# I casi
# ═════════════════════════════════════════════════════════════════════════════
RESULTS = []
CASES = []


def case(pid, title):
    def deco(fn):
        CASES.append((pid, title, fn))
        return fn
    return deco


class _Timeout(Exception):
    pass


def _alarm(*_a):
    raise _Timeout(f"più di {LIMIT} s")


def out(esito, prova, visto, **extra):
    return {"esito": esito, "prova": prova, "visto": visto, **extra}


# ── P1 · apertura ────────────────────────────────────────────────────────────
@case("P1", "Apertura: grafi nel Data Tree, nomi e codici, tempi")
def p1():
    per_file = {}
    issues = []
    for key in list(FILES) + ["f5_omonimie"]:
        reset_scene()
        path = copy_of(key, "p1")
        if path is None:
            per_file[key] = {"esito": "NP", "perché": "file assente in " + SRC}
            continue
        sections, doc = emjson_graphs(path)
        r, secs = load(path)
        rs = rows()
        tree = draw_tree()
        study = study_members(sections)
        no_code = [x["name"] for x in rs if not x["graph_code"]]
        # il codice che il file porta, per ogni grafo
        from emtools_wc.graph_code import section_code
        file_codes = {g: section_code(sections[g]) or sections[g].get("code", "")
                      for g in study}
        missing_code = [x["name"] for x in rs
                        if x["name"] in file_codes and file_codes[x["name"]]
                        and x["graph_code"] != file_codes[x["name"]]]
        per_file[key] = {"result": str(r), "seconds": secs,
                         "graphs_in_file": study, "shelf": "shelf" in sections,
                         "rows": rs, "active": EM.graphml_files[EM.active_file_index].name
                         if len(EM.graphml_files) else None,
                         "file_codes": file_codes,
                         "rows_without_the_file_code": missing_code,
                         "rows_without_code": no_code,
                         "tree": tree[:40]}
        if missing_code:
            issues.append(f"{key}: grafi non attivi senza il codice del file {missing_code}")
        if len(rs) != len(study):
            issues.append(f"{key}: {len(rs)} righe per {len(study)} grafi")
    esito = "DIFETTO" if issues else "OK"
    return out(esito, "H+L", "; ".join(issues) or "tutti i grafi in righe, codici letti",
               files=per_file)


# ── P2 · grafo attivo ────────────────────────────────────────────────────────
@case("P2", "Grafo attivo: che cosa cambia nelle liste, che cosa trapela")
def p2():
    report = {}
    leaks = []
    for key in ("f2_paesaggio", "f5_omonimie"):
        reset_scene()
        path = copy_of(key, "p2")
        if path is None:
            report[key] = "NP: file assente"
            continue
        load(path)
        per = {}
        prev_activities = None
        for r in list(EM.graphml_files):
            gid = r.name
            res = activate(gid)
            ls = lists_now()
            ids = node_ids(gid)
            names = node_names(gid)
            leak = {}
            for k in ("units", "sources", "properties", "extractors", "combiners"):
                bad = [n for n, i in ls[k] if (i and i not in ids) or (not i and n not in names)]
                if bad:
                    leak[k] = bad
            bad_ep = [e for e in ls["epochs"] if e not in names]
            if bad_ep:
                leak["epochs"] = bad_ep
            bad_act = [a for a in ls["activities"] if a not in names]
            if bad_act:
                leak["activities (senza refresh)"] = bad_act
            # le attività si rinfrescano solo col loro bottone
            bpy.ops.activity.refresh_list(graphml_index=row_index(gid))
            acts_after = [a.name for a in SC.activity_manager.activities]
            # The graph: il pannello legge il grafo attivo?
            gi = SC.em_graph_info
            loaded_before = gi.loaded_graph_id
            try:
                bpy.ops.em.graph_info_refresh()
            except Exception as exc:  # noqa: BLE001
                loaded_before += f" (refresh: {exc})"
            per[gid] = {"activate": str(res), "lists": {k: (v[:12] if isinstance(v, list) else v)
                                                       for k, v in ls.items()},
                        "counts": {k: len(v) for k, v in ls.items()},
                        "activities_after_refresh": acts_after,
                        "graph_info_before_refresh": loaded_before,
                        "graph_info_after_refresh": gi.loaded_graph_id,
                        "leak": leak}
            if leak:
                leaks.append(f"{key}/{gid}: {leak}")
            prev_activities = ls["activities"]
        # CronoFilter: gli orizzonti automatici leggono TUTTI i grafi caricati
        try:
            r_cf = bpy.ops.cronofilter.auto_horizons()
            hz = [(h.name, getattr(h, "start_time", None), getattr(h, "end_time", None))
                  for h in SC.cf_settings.horizons]
        except Exception as exc:  # noqa: BLE001
            r_cf, hz = repr(exc), []
        # le attività e il Document Manager dopo il cambio del grafo attivo
        order = [r.name for r in EM.graphml_files]
        stale = {}
        for first, second in ((order[-1], order[0]), (order[0], order[-1])):
            activate(first)
            bpy.ops.activity.refresh_list(graphml_index=row_index(first))
            activate(second)
            names2 = node_names(second)
            ids2 = node_ids(second)
            acts = [a.name for a in SC.activity_manager.activities]
            docs = [d.node_id for d in getattr(SC, "doc_list", [])]
            stale[f"{first}→{second}"] = {
                "activities": acts, "activities_foreign": [a for a in acts if a not in names2],
                "doc_list_ids": docs, "doc_list_foreign": [d for d in docs if d not in ids2],
                "row_codes": {r.name: r.graph_code for r in EM.graphml_files}}
            if stale[f"{first}→{second}"]["activities_foreign"]:
                leaks.append(f"{key}: Activities di {first} restano con {second} attivo")
            if stale[f"{first}→{second}"]["doc_list_foreign"]:
                leaks.append(f"{key}: Document Manager mostra i documenti di {first} "
                             f"con {second} attivo")
        per["_after_switch"] = stale
        per["_cronofilter_auto_horizons"] = {"result": str(r_cf), "horizons": hz}
        report[key] = per
    esito = "DIFETTO" if leaks else "OK"
    return out(esito, "H", "; ".join(leaks)[:800] or "nessuna fuga nelle liste", files=report)


# ── P3 · omonimie ────────────────────────────────────────────────────────────
@case("P3", "Omonimie (file 5): US1 e D.01 in due grafi")
def p3():
    reset_scene()
    path = copy_of("f5_omonimie", "p3")
    load(path)
    ob_a = cube(f"{CA}.US1", (0, 0, 0))
    ob_b = cube(f"{CB}.US1", (5, 0, 0))
    ob_bare = None
    helpers = M("operators.addon_prefix_helpers")
    seen = {}
    issues = []
    # nome del proxy che EM Tools cerca per US1, con il grafo e senza
    for gid in (GA, GB):
        activate(gid)
        seen[f"proxy_name[{gid}] (graph passed)"] = helpers.node_name_to_proxy_name(
            "US1", context=C, graph=get_graph(gid))
        seen[f"proxy_name[{gid}] (active only)"] = helpers.node_name_to_proxy_name(
            "US1", context=C)
        # lista → proxy
        strat = EM.stratigraphy
        idx = next((i for i, u in enumerate(strat.units) if u.name == "US1"), -1)
        strat.units_index = idx
        select_only()
        try:
            r = bpy.ops.select.fromlistitem(list_type="em_tools.stratigraphy.units")
        except RuntimeError as exc:
            r = str(exc)[:200]
        sel = [o.name for o in C.selected_objects]
        seen[f"list→proxy with {gid} active"] = {"result": str(r), "selected": sel}
        want = f"{CA if gid == GA else CB}.US1"
        if sel != [want]:
            issues.append(f"lista→proxy con {gid} attivo seleziona {sel}, atteso {want}")
        # proxy → lista: il proxy dell'ALTRO grafo
        other = ob_b if gid == GA else ob_a
        select_only(other)
        # parte da un'unità che NON è US1: se l'indice va su US1, ha scelto
        strat.units_index = next(i for i, u in enumerate(strat.units) if u.name != "US1")
        before = strat.units_index
        try:
            r2 = bpy.ops.select.listitem(list_type="em_list")
        except RuntimeError as exc:
            r2 = str(exc)[:200]
        it = strat.units[strat.units_index] if 0 <= strat.units_index < len(strat.units) else None
        seen[f"proxy {other.name} → list with {gid} active"] = {
            "result": str(r2), "index_before": before, "index_after": strat.units_index,
            "item": (it.name, getattr(it, "id_node", "")) if it else None}
        if it is not None and it.name == "US1":
            issues.append(f"il proxy {other.name} dell'altro grafo seleziona US1 "
                          f"({getattr(it, 'id_node', '')}) nella lista di {gid}")
        # proxy dello stesso grafo → lista
        same = ob_a if gid == GA else ob_b
        select_only(same)
        strat.units_index = next(i for i, u in enumerate(strat.units) if u.name != "US1")
        try:
            bpy.ops.select.listitem(list_type="em_list")
        except RuntimeError:
            pass
        it = strat.units[strat.units_index] if 0 <= strat.units_index < len(strat.units) else None
        seen[f"proxy {same.name} → list with {gid} active"] = (
            (it.name, getattr(it, "id_node", "")) if it else None)
        # icone «in scena» della lista
        seen[f"icons with {gid} active"] = [(u.name, u.icon) for u in strat.units]
    # Visual Manager: colori per epoca
    vis = {}
    for gid in (GA, GB):
        activate(gid)
        for op_name in ("set_materials.using_epoch_list",):
            try:
                r = eval("bpy.ops." + op_name)()
            except Exception as exc:  # noqa: BLE001
                r = repr(exc)[:200]
            vis[f"{op_name} with {gid} active"] = {
                "result": str(r),
                "materials": {o.name: [m.name for m in o.data.materials if m]
                              for o in (ob_a, ob_b)}}
        try:
            SC.em_tools.proxy_display_mode = "EPOCHS"
        except Exception:  # noqa: BLE001
            pass
        try:
            r = bpy.ops.visual.apply_colors()
        except Exception as exc:  # noqa: BLE001
            r = repr(exc)[:200]
        vis[f"visual.apply_colors with {gid} active"] = {
            "result": str(r),
            "materials": {o.name: [m.name for m in o.data.materials if m] for o in (ob_a, ob_b)}}
    # due grafi con un'epoca dallo STESSO nome e colori diversi: il materiale
    # dell'epoca è per nome?
    gb = get_graph(GB)
    epb = next(n for n in gb.nodes if n.node_type == "EpochNode")
    old_name = epb.name
    epb.name = "Età romana"
    try:
        epb.color = "#22CC44"
    except Exception:  # noqa: BLE001
        pass
    for gid in (GA, GB):
        activate(gid)
        bpy.ops.set_materials.using_epoch_list()
    mats = {}
    for o in (ob_a, ob_b):
        m = o.data.materials[0] if o.data.materials else None
        col = None
        if m is not None:
            col = tuple(round(c, 3) for c in m.diffuse_color[:3])
        mats[o.name] = (m.name if m else None, col)
    vis["same_epoch_name_two_colours"] = mats
    if mats[ob_a.name][0] == mats[ob_b.name][0]:
        issues.append(f"due epoche omonime di due grafi danno lo stesso materiale "
                      f"{mats[ob_a.name][0]!r}: l'ultimo colore vince su tutti e due "
                      f"({mats[ob_a.name][1]} / {mats[ob_b.name][1]})")
    epb.name = old_name
    seen["visual"] = vis
    # D.01 in due grafi
    docs = {}
    for gid in (GA, GB):
        activate(gid)
        docs[gid] = {"sources": [(s.name, getattr(s, "id_node", ""), s.url if hasattr(s, "url") else "")
                                 for s in EM.em_sources_list],
                     "doc_list": [(getattr(d, "name", ""), getattr(d, "node_id", ""))
                                  for d in getattr(SC, "doc_list", [])]}
    seen["D.01"] = docs
    for gid in (GA, GB):
        ids = node_ids(gid)
        for n, i, _u in docs[gid]["sources"]:
            if i and i not in ids:
                issues.append(f"D.01 di un altro grafo nella lista di {gid}")
        for n, i in docs[gid]["doc_list"]:
            if i and i not in ids:
                issues.append(f"Document Manager: con {gid} attivo mostra {n} ({i}) "
                              f"dell'altro grafo")
    return out("DIFETTO" if issues else "OK", "H", "; ".join(issues) or
               "omonimi distinti per codice", seen=seen)


# ── P4 · proxy e codice del grafo ────────────────────────────────────────────
@case("P4", "Proxy: nomi qualificati, proxies/<codice>, cambio del codice")
def p4():
    reset_scene()
    path = copy_of("f5_omonimie", "p4")
    load(path)
    pf = M("sync_manager.project_files")
    ob_a1 = cube(f"{CA}.US1", (0, 0, 0))
    ob_a2 = cube(f"{CA}.US2", (1, 0, 0))
    ob_b1 = cube(f"{CB}.US1", (5, 0, 0))
    ob_bare = cube("US3", (6, 0, 0))      # un proxy senza codice: di chi è?
    seen = {"rows": rows()}
    issues = []
    written = {}
    for gid in (GA, GB):
        activate(gid)
        g = get_graph(gid)
        tg = pf.proxy_targets(C, g, selected_only=False)
        seen[f"targets[{gid}]"] = [(o.name, u, i) for o, u, i in tg]
        try:
            res = pf.write_proxies(C, g, tg)
            written[gid] = {k: (v if not isinstance(v, list) else v[:10]) for k, v in res.items()
                            if k in ("written", "skipped", "failed", "folder", "files", "code")}
        except Exception as exc:  # noqa: BLE001
            written[gid] = repr(exc)[:300]
    seen["write_proxies"] = written
    tree = []
    for root, _d, fs in os.walk(os.path.dirname(path)):
        for f in fs:
            tree.append(os.path.relpath(os.path.join(root, f), os.path.dirname(path)))
    seen["files_on_disk"] = sorted(tree)
    if not any(t.startswith(f"proxies/{CA}/") for t in tree):
        issues.append(f"nessun file in proxies/{CA}/")
    if not any(t.startswith(f"proxies/{CB}/") for t in tree):
        issues.append(f"nessun file in proxies/{CB}/")
    # il cambio del codice del grafo A
    activate(GA)
    sha_b = {t: os.path.getsize(os.path.join(os.path.dirname(path), t))
             for t in tree if t.startswith(f"proxies/{CB}/")}
    try:
        r = bpy.ops.em.graph_code_change(new_code="AAX", old_prefix=CA)
    except RuntimeError as exc:
        r = str(exc)[:300]
    tree2 = []
    for root, _d, fs in os.walk(os.path.dirname(path)):
        for f in fs:
            tree2.append(os.path.relpath(os.path.join(root, f), os.path.dirname(path)))
    seen["code_change"] = {"result": str(r),
                           "objects": sorted(o.name for o in bpy.data.objects),
                           "files_after": sorted(tree2),
                           "rows": rows(),
                           "study_code_A": M("graph_code").graph_code_of(get_graph(GA)),
                           "study_code_B": M("graph_code").graph_code_of(get_graph(GB))}
    if f"{CB}.US1" not in bpy.data.objects:
        issues.append("il cambio del codice di A ha toccato il proxy di B")
    if "AAX.US1" not in bpy.data.objects:
        issues.append("il proxy di A non ha seguito il codice")
    # salvataggio: il codice nuovo nel file
    try:
        rs = save()
    except RuntimeError as exc:
        rs = str(exc)[:200]
    secs, _ = emjson_graphs(path)
    seen["saved_codes"] = {g: secs[g].get("code") for g in secs}
    if secs.get(GA, {}).get("code") != "AAX":
        issues.append(f"il file salvato dice code {secs.get(GA, {}).get('code')!r} per A")
    # proxy di B con A attivo: write_proxies di A non deve prendere BBB.US1
    return out("DIFETTO" if issues else "OK", "H", "; ".join(issues) or
               "cartelle per codice e cambio del codice limitati al grafo", seen=seen)


# ── P5 · RM e contenitori con due grafi ─────────────────────────────────────
@case("P5", "Modelli di rappresentazione e contenitori con due grafi")
def p5():
    reset_scene()
    path = copy_of("f5_omonimie", "p5")
    load(path)
    cont = M("rm_manager.containers")
    seen = {}
    issues = []
    rm1 = cube("RM_rilievo", (20, 0, 0))
    rm2 = cube("RM_blocco", (25, 0, 0))

    def epochs_of(o):
        return [e.epoch for e in o.EM_ep_belong_ob if e.epoch != "no_epoch"]

    def graph_rm(gid, o):
        g = get_graph(gid)
        rid = o.get("em_rm_node_id")
        node = g.find_node_by_id(rid) if rid else None
        eps = {n.node_id: n.name for n in g.nodes if n.node_type == "EpochNode"}
        e = sorted(eps[x.edge_target] for x in g.edges
                   if x.edge_source == rid and x.edge_target in eps)
        return {"rm_node": rid if node else None, "epochs": e}

    def run(op, objs, **kw):
        with C.temp_override(selected_objects=list(objs), active_object=objs[0], object=objs[0]):
            try:
                return str(op(**kw))
            except RuntimeError as exc:
                return str(exc)[:200]

    # A attivo: contenitore «Rilievo» con l'epoca di A, rm1 dentro
    activate(GA)
    EM.epochs.list_index = 0
    seen["create_A"] = str(bpy.ops.rmcontainer.create_empty(label="Rilievo"))
    seen["epoch_A"] = str(bpy.ops.rmcontainer.epoch_add_active())
    seen["add_rm1"] = run(bpy.ops.rmcontainer.add_selected_meshes, [rm1])
    # B attivo: la sua epoca nello stesso contenitore, rm2 dentro
    activate(GB)
    EM.epochs.list_index = 0
    seen["epoch_B"] = str(bpy.ops.rmcontainer.epoch_add_active())
    seen["container_epochs"] = [e.name for e in SC.rm_containers[0].epochs]
    seen["add_rm2"] = run(bpy.ops.rmcontainer.add_selected_meshes, [rm2])
    seen["apply"] = str(bpy.ops.rmcontainer.epochs_apply())
    for o in (rm1, rm2):
        seen[o.name] = {"scene_epochs": epochs_of(o), "em_rm_node_id": o.get("em_rm_node_id"),
                        "in_A": graph_rm(GA, o), "in_B": graph_rm(GB, o)}
    # rm1 sta in A, ha l'epoca di B nella scena: il grafo A non la ha
    if "Età medievale" in seen["RM_rilievo"]["scene_epochs"] and \
            "Età medievale" not in seen["RM_rilievo"]["in_A"]["epochs"] + \
            seen["RM_rilievo"]["in_B"]["epochs"]:
        issues.append("RM_rilievo ha l'epoca di B nella scena e in nessun grafo")
    if seen["RM_blocco"]["in_A"]["rm_node"] is None and seen["RM_blocco"]["in_B"]["rm_node"] is None:
        issues.append("RM_blocco senza nodo RM in alcun grafo")
    # un RM legato a epoche di due grafi
    ep_ab = set(seen["RM_rilievo"]["scene_epochs"])
    seen["rm_two_graph_epochs"] = sorted(ep_ab)
    # salvataggio: il contenitore in quali grafi?
    activate(GA)
    try:
        seen["save"] = str(save())
    except RuntimeError as exc:
        seen["save"] = str(exc)[:200]
    secs, _ = emjson_graphs(path)
    groups = {}
    for g, sec in secs.items():
        groups[g] = [(n.get("name"), n.get("id")) for n in sec.get("nodes", [])
                     if n.get("node_type") == "RepresentationModelNodeGroup"]
    seen["groups_in_file"] = groups
    seen["rm_nodes_in_file"] = {g: [n.get("name") for n in sec.get("nodes", [])
                                    if n.get("node_type") == "representation_model"]
                                for g, sec in secs.items()}
    if not groups.get(GB):
        issues.append("il contenitore che serve due grafi non è nel grafo B del file")
    return out("DIFETTO" if issues else "OK", "H", "; ".join(issues) or "ok", seen=seen)


# ── P6 · salvataggio e riapertura ───────────────────────────────────────────
@case("P6", "Salvataggio e riapertura: round-trip, grafo non toccato, ricarica")
def p6():
    seen = {}
    issues = []
    # (a) paesaggio: tocco LG, salvo, diff degli altri due
    for key, touched in (("f2_paesaggio", "LG"), ("f5_omonimie", GA),
                         ("f3_templumare", None), ("f1_due_saggi", "Site|S1")):
        reset_scene()
        path = copy_of(key, "p6")
        if path is None:
            seen[key] = "NP: file assente"
            continue
        before, _ = emjson_graphs(path)
        before = copy.deepcopy(before)
        load(path)
        study = study_members(before)
        if touched is None:
            touched = study[0]
        activate(touched)
        from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit
        get_graph(touched).add_node(StratigraphicUnit(node_id="emtc-new", name="US 999"))
        try:
            r = save()
        except RuntimeError as exc:
            r = str(exc)[:200]
        after, _ = emjson_graphs(path)
        d = {g: diff_sections(before.get(g, {}), after.get(g, {})) for g in
             sorted(set(before) | set(after))}
        seen[key] = {"save": str(r), "touched": touched,
                     "graphs_before": sorted(before), "graphs_after": sorted(after),
                     "diff": d}
        for g in d:
            if g == touched:
                continue
            x = d[g]
            if x["n_nodes_removed"] or x["n_edges_removed"] or x["n_nodes_added"] \
                    or x["n_edges_added"]:
                issues.append(f"{key}: il grafo non toccato {g} cambia "
                              f"(nodi -{x['n_nodes_removed']}/+{x['n_nodes_added']}, "
                              f"archi -{x['n_edges_removed']}/+{x['n_edges_added']})")
        if sorted(before) != sorted(after):
            issues.append(f"{key}: grafi {sorted(before)} → {sorted(after)}")
        # riapertura: un secondo giro non cambia più niente
        reset_scene()
        load(path)
        activate(touched)
        try:
            save()
        except RuntimeError:
            pass
        again, _ = emjson_graphs(path)
        d2 = {g: diff_sections(after.get(g, {}), again.get(g, {})) for g in
              sorted(set(after) | set(again))}
        seen[key]["second_round"] = {g: {k: v for k, v in x.items()
                                         if k.startswith("n_") or k in ("fields_changed",
                                                                         "section_keys_changed")}
                                     for g, x in d2.items()}
        for g, x in d2.items():
            if x["n_nodes_removed"] or x["n_edges_removed"] or x["n_nodes_added"] \
                    or x["n_edges_added"]:
                issues.append(f"{key}: secondo giro, {g} cambia ancora")
    # (b) ricarica di una riga contro tutto il contenitore
    reset_scene()
    path = copy_of("f5_omonimie", "p6r")
    load(path)
    from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit
    get_graph(GA).add_node(StratigraphicUnit(node_id="emtc-edit-A", name="US 700"))
    get_graph(GB).add_node(StratigraphicUnit(node_id="emtc-edit-B", name="US 800"))
    try:
        rr = IMPORT.em_emjson(file_index=row_index(GB))
    except RuntimeError as exc:
        rr = str(exc)[:200]
    seen["reload_row_B"] = {
        "result": str(rr),
        "A_keeps_its_unsaved_edit": get_graph(GA).find_node_by_id("emtc-edit-A") is not None,
        "B_edit_dropped": get_graph(GB).find_node_by_id("emtc-edit-B") is None,
        "rows": rows(), "active": EM.graphml_files[EM.active_file_index].name}
    if not seen["reload_row_B"]["A_keeps_its_unsaved_edit"]:
        issues.append("la ricarica della riga B butta le modifiche non salvate di A "
                      "(senza dirlo)")
    # ricarica di tutto: lo stesso file aperto di nuovo
    try:
        rall = IMPORT.em_emjson(filepath=path)
    except RuntimeError as exc:
        rall = str(exc)[:200]
    seen["reload_whole_file"] = {"result": str(rall), "rows": rows()}
    return out("DIFETTO" if issues else "OK", "H", "; ".join(issues)[:900] or
               "il grafo non toccato non cambia", seen=seen)


# ── P7 · aggiungere e togliere un grafo ─────────────────────────────────────
@case("P7", "Aggiungere e togliere un grafo; GraphML dentro un contenitore")
def p7():
    seen = {}
    issues = []
    # (a) «−» toglie B dalla scena, poi Save: B resta nel file?
    reset_scene()
    path = copy_of("f5_omonimie", "p7a")
    load(path)
    EM.active_file_index = row_index(GB)
    seen["remove_B"] = str(bpy.ops.em_tools.remove_file())
    seen["rows_after_remove"] = rows()
    activate(GA)
    try:
        seen["save_after_remove"] = str(save())
    except RuntimeError as exc:
        seen["save_after_remove"] = str(exc)[:200]
    secs, _ = emjson_graphs(path)
    seen["graphs_in_file_after_remove_and_save"] = sorted(secs)
    if GB not in secs:
        issues.append("«−» (toglie dalla scena, «il file non è cancellato») e poi Save: "
                      "B sparisce dal file")
    # (b) «Delete the graph from its em.json…»
    reset_scene()
    path = copy_of("f5_omonimie", "p7b")
    load(path)
    try:
        r = bpy.ops.em.graph_delete(index=row_index(GB))
    except RuntimeError as exc:
        r = str(exc)[:200]
    seen["graph_delete_B"] = {"result": str(r), "rows": rows()}
    activate(GA)
    try:
        save()
    except RuntimeError:
        pass
    secs, _ = emjson_graphs(path)
    seen["graphs_in_file_after_delete_and_save"] = sorted(secs)
    # (c) aggiungere un grafo NUOVO al contenitore
    seen["add_file"] = str(bpy.ops.em_tools.add_file())
    seen["rows_after_add"] = rows()
    seen["add_graph_into_container"] = ("«Add graph» aggiunge una riga vuota «New Graph» "
                                        "senza file né grafo; nessun operatore crea un "
                                        "grafo nuovo dentro l'em.json aperto")
    EM.graphml_files.remove(len(EM.graphml_files) - 1)
    # (d) un GraphML importato con un contenitore aperto
    gml_src = os.path.expanduser("~/Documents/GitHub/s3Dgraphy/tests/fixtures/epochs_partial_dates.graphml")
    reset_scene()
    path = copy_of("f5_omonimie", "p7d")
    load(path)
    if os.path.exists(gml_src):
        gml = os.path.join(os.path.dirname(path), "importato.graphml")
        shutil.copyfile(gml_src, gml)
        slot = EM.graphml_files.add()
        slot.name = "New Graph"
        slot.graphml_path = gml
        EM.active_file_index = len(EM.graphml_files) - 1
        try:
            r = IMPORT.em_graphml(graphml_index=len(EM.graphml_files) - 1)
        except RuntimeError as exc:
            r = str(exc)[:300]
        files = sorted(os.listdir(os.path.dirname(path)))
        secs, _ = emjson_graphs(path)
        seen["graphml_import"] = {"result": str(r), "rows": rows(), "files": files,
                                  "graphs_in_container": sorted(secs),
                                  "tree": [o.label for o, _ in M("graph_origins").tree(
                                      EM.graphml_files, abspath=bpy.path.abspath)]}
        if len(secs) == 2:
            seen["graphml_import"]["note"] = ("il GraphML diventa un em.json suo, accanto: "
                                              "un ramo nuovo, non un membro del contenitore")
    else:
        seen["graphml_import"] = "NP: fixture GraphML assente"
    return out("DIFETTO" if issues else "OK", "H", "; ".join(issues) or "ok", seen=seen)


# ── P8 · uscite ──────────────────────────────────────────────────────────────
@case("P8", "Uscite: CSV, RDF, statistiche, Heriverse, consegna dei proxy")
def p8():
    reset_scene()
    path = copy_of("f5_omonimie", "p8")
    load(path)
    d = os.path.dirname(path)
    seen = {}
    issues = []
    activate(GA)
    # CSV: la tabella è la lista del grafo attivo
    try:
        C.window_manager.export_tables_vars.table_type = "US/USV"
        r = bpy.ops.export.uuss_data(filepath=os.path.join(d, "uuss.csv"))
        seen["csv"] = {"result": str(r), "rows": open(os.path.join(d, "uuss.csv")).read().splitlines()}
    except Exception as exc:  # noqa: BLE001
        seen["csv"] = repr(exc)[:300]
    # RDF: un grafo o tutti
    for all_graphs in (False, True):
        SC.rdf_export_all_graphs = all_graphs
        outp = os.path.join(d, f"rdf_all_{all_graphs}")
        os.makedirs(outp, exist_ok=True)
        try:
            klass = M("export_operators.rdf.operator").EXPORT_OT_rdf
            seen[f"rdf_ids(all={all_graphs})"] = klass._resolve_graph_ids(None, C)
        except Exception as exc:  # noqa: BLE001
            seen[f"rdf_ids(all={all_graphs})"] = repr(exc)[:200]
        try:
            for attr in ("rdf_output_path", "rdf_export_path", "rdf_filepath"):
                if hasattr(SC, attr):
                    setattr(SC, attr, os.path.join(outp, "out.ttl"))
            r = bpy.ops.export.rdf()
            files = []
            for root, _d, fs in os.walk(outp):
                files += [os.path.join(os.path.relpath(root, outp), f) for f in fs]
            seen[f"rdf(all={all_graphs})"] = {"result": str(r), "files": files}
        except Exception as exc:  # noqa: BLE001
            seen[f"rdf(all={all_graphs})"] = repr(exc)[:300]
    # statistiche: la riga del grafo
    seen["statistics_rows"] = {r.name: {k: getattr(r, k) for k in dir(r)
                                         if k.startswith(("num_", "n_", "count")) and
                                         isinstance(getattr(r, k), (int, float))}
                               for r in EM.graphml_files}
    # le statistiche (export_mesh.csv) sui proxy dai nomi qualificati
    a1 = cube(f"{CA}.US1", (0, 0, 0))
    select_only(a1)
    try:
        r = bpy.ops.export_mesh.csv(filepath=os.path.join(d, "stats.csv"))
        seen["statistics_csv"] = {"result": str(r), "rows": open(
            os.path.join(d, "stats.csv"), encoding="utf-8-sig").read().splitlines()}
        if any(";none;" in l for l in seen["statistics_csv"]["rows"][1:]):
            issues.append("statistiche: il proxy AAA.US1 esce senza epoca né tipo "
                          "(confronta il nome dell'oggetto con quello dell'unità)")
    except Exception as exc:  # noqa: BLE001
        seen["statistics_csv"] = repr(exc)[:300]
    # RDF: che grafi ci sono nel ttl
    for all_graphs in (False, True):
        ttl = os.path.join(d, f"rdf_all_{all_graphs}", "out.ttl")
        if os.path.exists(ttl):
            t = open(ttl, encoding="utf-8").read()
            seen[f"rdf(all={all_graphs})"]["mentions"] = {
                g: t.count(g) for g in (GA, GB)}
            seen[f"rdf(all={all_graphs})"]["bytes"] = len(t)
    # Heriverse: i grafi del pacchetto
    try:
        hv = M("publication_deck_ui.heriverse")
        seen["heriverse_publishable_graphs"] = [g for g, _ in hv.publishable_graphs(C)]
    except Exception as exc:  # noqa: BLE001
        seen["heriverse_publishable_graphs"] = repr(exc)[:200]
    # consegna dei proxy a EMStudio: il payload porta un graph_id solo
    pf = M("sync_manager.project_files")
    seen["sidecar_payload_keys"] = list(pf.sent_payload(GA, path, "proxies/AAA", []).keys())
    seen["sidecar_payload_graph"] = pf.sent_payload(GA, path, "proxies/AAA", []).get("graph_id")
    # Heriverse: quale grafo prende il pacchetto
    try:
        heri = M("publication_heriverse")
        seen["heriverse_functions"] = [n for n in dir(heri) if "graph" in n.lower()][:30]
    except Exception as exc:  # noqa: BLE001
        seen["heriverse_functions"] = repr(exc)[:200]
    return out("DIFETTO" if issues else "OK", "H+C", "; ".join(issues) or
               "vedi seen: esito per uscita nel referto", seen=seen)


# ── P9 · georeferenza ───────────────────────────────────────────────────────
@case("P9", "Georeferenza con due grafi: shift per grafo o per contenitore")
def p9():
    reset_scene()
    path = copy_of("f5_omonimie", "p9")
    load(path)
    seen = {"reference_graph": SC.em_georef.reference_graph}
    a = cube(f"{CA}.US1", (0, 0, 0))
    b = cube(f"{CB}.US1", (0, 0, 0))
    try:
        r = bpy.ops.em.georef_align_graphs()
    except RuntimeError as exc:
        r = str(exc)[:300]
    seen["align"] = str(r)
    seen["A_loc"] = tuple(round(v, 4) for v in a.matrix_world.translation)
    seen["B_loc"] = tuple(round(v, 4) for v in b.matrix_world.translation)
    seen["notes"] = {r.name: r.geo_note for r in EM.graphml_files}
    want = tuple(SHIFT_B[k] - SHIFT_A[k] for k in range(3))
    seen["row_codes"] = {r.name: r.graph_code for r in EM.graphml_files}
    # prova: lo stesso con il codice di B scritto a mano sulla sua riga
    EM.graphml_files[row_index(GB)].graph_code = CB
    EM.graphml_files[row_index(GB)].geo_applied = False
    bpy.ops.em.georef_align_graphs()
    seen["B_loc_with_code_by_hand"] = tuple(round(v, 4) for v in b.matrix_world.translation)
    seen["notes_with_code_by_hand"] = {r.name: r.geo_note for r in EM.graphml_files}
    ok = all(abs(seen["B_loc"][k] - want[k]) < 1e-3 for k in range(3)) and \
        seen["A_loc"] == (0.0, 0.0, 0.0)
    seen["expected_B"] = want
    # la scena: un solo shift
    geo = SC.em_georef
    # il salvataggio con due shift diversi: chiede?
    seen["save_with_two_shifts"] = save()
    seen["scene_georef"] = {k: getattr(geo, k) for k in dir(geo)
                            if k.startswith(("shift", "epsg", "reference")) and
                            isinstance(getattr(geo, k), (int, float, str))}
    return out("OK" if ok else "DIFETTO", "H",
               "shift per grafo, uno di riferimento per la scena; B allineato ad A"
               if ok else "B non allineato come atteso", seen=seen)


# ── P10 · spostare pezzi fra grafi ──────────────────────────────────────────
@case("P10", "Spostare pezzi di grafo da un grafo all'altro")
def p10():
    hits = []
    for root, _d, fs in os.walk(REPO):
        if any(x in root for x in ("_dead_code", "/tests", "/.git", "__pycache__", "/build")):
            continue
        for f in fs:
            if f.endswith(".py"):
                p = os.path.join(root, f)
                try:
                    s = open(p, encoding="utf-8").read()
                except Exception:  # noqa: BLE001
                    continue
                for k in ("move_to_graph", "undo_graph_move", "merge_graphs("):
                    if k in s:
                        hits.append((os.path.relpath(p, REPO), k))
    from s3dgraphy import api
    return out("NON GESTITO" if not hits else "OK", "C",
               "non c'è" if not hits else str(hits),
               s3dgraphy_has=[n for n in ("move_to_graph", "undo_graph_move", "merge_graphs")
                              if hasattr(api, n)])


# ═════════════════════════════════════════════════════════════════════════════
for pid, title, fn in CASES:
    if ONLY and pid not in ONLY:
        continue
    print(f"[EMT-C] ── {pid} · {title}")
    t0 = time.time()
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(LIMIT)
    try:
        res = fn()
    except _Timeout as exc:
        res = out("NP", "H", f"interrotto: {exc}")
    except Exception as exc:  # noqa: BLE001
        res = out("NP", "H", f"il caso si è fermato: {exc!r}",
                  traceback=traceback.format_exc()[-2000:])
    finally:
        signal.alarm(0)
    res.update({"id": pid, "titolo": title, "secondi": round(time.time() - t0, 1)})
    RESULTS.append(res)
    print(f"[EMT-C] {pid}: {res['esito']} · {res['visto'][:300]}")

META["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump({"meta": META, "casi": RESULTS}, fh, ensure_ascii=False, indent=1, default=str)
print(f"[EMT-C] esiti → {OUT}")
sys.exit(0)
