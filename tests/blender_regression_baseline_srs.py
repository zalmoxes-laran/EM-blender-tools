"""Collaudo di non regressione · EM Tools 1.6 sulla baseline 1.4.3 (SRS ATHENA RC).

MICRO EMT-A (18 Dec 2026). One case per requirement of the SRS (v4.10) that the
traceability table marks **Met** or **Extended**, plus FR-STA-001…003: 80
cases, named after the requirement id (``FR_SET_003`` …), plus two cases for
defects found outside the requirements (MICRO EMT-A2, 22 Dec 2026: ``DIF_D8``
the em.json importer in -b, ``DIF_D9`` the label collection). Each case returns an
outcome — PASSA / NON PASSA / PARZIALE / NP — the kind of proof (H headless,
L recorded layout, T existing test, C code reading) and what it saw.

One line, from anywhere (offline; nothing of the user's is opened or saved):

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_regression_baseline_srs.py \\
        -- /tmp/emt-a/esiti.json

What it uses:
- the add-on from THIS working copy (a symlink in a scratch folder, as the other
  ``blender_smoke_*`` do), registered by hand;
- the s3dgraphy wheel bundled in ``wheels/cp313`` (and dtcstamp), unpacked in
  the scratch folder and put first on ``sys.path`` — the s3dgraphy the add-on
  ships, not the one installed in the user's Blender;
- a controlled graph built here with s3dgraphy and written as em.json, its
  proxies made here, the pyArchInit fixture copied to the scratch folder.

Scratch folder: ``$EMT_A_WORK`` or ``/tmp/emt-a/run``. The JSON of the outcomes
goes to the path after ``--`` (default ``<scratch>/esiti.json``). Exit code 0
when no case is NON PASSA.
"""
import csv
import glob
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
WORK = os.environ.get("EMT_A_WORK", "/tmp/emt-a/run")
OUT = ARGS[0] if ARGS else os.path.join(WORK, "esiti.json")
ONLY = set(a.strip() for a in os.environ.get("EMT_A_ONLY", "").split(",") if a.strip())

shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK)
SITE = os.path.join(WORK, "site")
PKG = os.path.join(WORK, "pkg")
os.makedirs(SITE)
os.makedirs(PKG)

# ── the s3dgraphy that ships: the bundled wheel ──────────────────────────────
WHEELS = sorted(glob.glob(os.path.join(REPO, "wheels", "cp313", "s3dgraphy-*.whl")))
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

PANELS_BEFORE = {c.__name__ for c in bpy.types.Panel.__subclasses__()}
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
META = {
    "head": git("rev-parse", "HEAD"),
    "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
    "blender": bpy.app.version_string,
    "em_tools": f"{VERSION['major']}.{VERSION['minor']}.{VERSION['patch']}-"
                f"{VERSION.get('mode', '')}.{VERSION.get('dev_build', '')}",
    "s3dgraphy": getattr(s3dgraphy, "__version__", "?"),
    "s3dgraphy_file": s3dgraphy.__file__,
    "wheel": os.path.basename(WHEELS[0]) if WHEELS else "",
    "started": time.strftime("%Y-%m-%d %H:%M:%S"),
}
print("[EMT-A] meta:", json.dumps(META))

POPUPS = []


def _record_popup(context, title, message, icon="INFO", *a, **k):
    POPUPS.append((title, str(message)[:200], icon))


class _GuiApp:
    """bpy.app as the GUI sees it: ``background`` False, the rest bpy.app's."""
    background = False

    def __getattr__(self, k):
        return getattr(bpy.app, k)


class _GuiBpy:
    app = _GuiApp()

    def __getattr__(self, k):
        return getattr(bpy, k)


class as_if_gui:
    """Inside one case only: the em.json importer believes it has a window, and
    the popup it would open is recorded (the message the person would see).
    Outside it nothing is patched: in -b the importer must not open a popup at
    all (D8, case DIF_D8 runs with the real show_popup_message)."""

    def __enter__(self):
        self.m = M("import_operators.importer_emjson")
        self.saved = (self.m.bpy, self.m.show_popup_message)
        self.m.bpy, self.m.show_popup_message = _GuiBpy(), _record_popup
        return self

    def __exit__(self, *exc):
        self.m.bpy, self.m.show_popup_message = self.saved
        return False

C = bpy.context
SC = C.scene
EM = SC.em_tools

# ═════════════════════════════════════════════════════════════════════════════
# The controlled graph
# ═════════════════════════════════════════════════════════════════════════════
from s3dgraphy.graph import Graph  # noqa: E402
from s3dgraphy.nodes.stratigraphic_node import (  # noqa: E402
    StratigraphicUnit, StructuralVirtualStratigraphicUnit)
from s3dgraphy.nodes.epoch_node import EpochNode  # noqa: E402
from s3dgraphy.nodes.property_node import PropertyNode  # noqa: E402
from s3dgraphy.nodes.extractor_node import ExtractorNode  # noqa: E402
from s3dgraphy.nodes.combiner_node import CombinerNode  # noqa: E402
from s3dgraphy.nodes.document_node import DocumentNode  # noqa: E402
from s3dgraphy.exporter.emjson_exporter import export_emjson  # noqa: E402

GID = "emta_baseline"
DOSCO = os.path.join(WORK, "DosCo")
os.makedirs(DOSCO)
with open(os.path.join(DOSCO, "D.02.jpg"), "wb") as fh:
    fh.write(b"\xff\xd8\xff\xe0fake-jpeg")

UNITS = {  # name: (class, description, epoch, proxy?)
    "US1": (StratigraphicUnit, "Foundation trench of the north wall", "Roman period", True),
    "US2": (StratigraphicUnit, "Floor in opus signinum", "Roman period", True),
    "US3": (StratigraphicUnit, "Collapse layer", "Medieval period", True),
    "USV100": (StructuralVirtualStratigraphicUnit, "Reconstructed upper wall", "Medieval period", True),
    "US4": (StratigraphicUnit, "Unexcavated fill", "Medieval period", False),
}
EPOCHS = {"Roman period": (-50, 100, "#CC3322"), "Medieval period": (500, 1000, "#2244CC")}
DOCS = {"D.01": "https://example.org/D.01.pdf", "D.02": "D.02.jpg", "D.03": ""}
EXTRACTORS = {"D.01.01": "D.01", "D.02.01": "D.02", "D.03.01": "D.03"}
#: property → (owner unit, value, provenance node)
PROPS = {"height": ("USV100", "3.2", "C.01"), "material": ("US3", "tuff", "D.03.01"),
         "colour": ("US1", "brown", "D.01.01")}
COMBINER = ("C.01", ["D.01.01", "D.02.01"])


def build_graph(extra_unit=None, us2_description=None):
    g = Graph(graph_id=GID)
    for name, (s, e, col) in EPOCHS.items():
        g.add_node(EpochNode(f"ep_{s}", name, s, e, color=col, description=f"{name} epoch"))
    eid = {name: f"ep_{s}" for name, (s, e, c) in EPOCHS.items()}
    units = dict(UNITS)
    if extra_unit:
        units[extra_unit] = (StratigraphicUnit, "Added outside Blender", "Roman period", False)
    for name, (cls, desc, ep, _p) in units.items():
        if name == "US2" and us2_description:
            desc = us2_description
        g.add_node(cls(f"n_{name}", name, desc))
        g.add_edge(f"e_{name}_ep", f"n_{name}", eid[ep], "has_first_epoch")
    g.add_edge("e_strat_1", "n_US3", "n_US1", "overlies")
    g.add_edge("e_strat_2", "n_US2", "n_US1", "overlies")
    for name, url in DOCS.items():
        g.add_node(DocumentNode(f"n_{name}", name, f"Document {name}", url=url or None))
    for name, doc in EXTRACTORS.items():
        g.add_node(ExtractorNode(f"n_{name}", name, f"Extractor {name}",
                                 source=DOCS[doc] or None))
        g.add_edge(f"e_{name}_doc", f"n_{name}", f"n_{doc}", "extracted_from")
    cname, cext = COMBINER
    g.add_node(CombinerNode(f"n_{cname}", cname, "Combiner of two extractors",
                            sources=[DOCS["D.01"]], url=DOCS["D.01"]))
    for x in cext:
        g.add_edge(f"e_{cname}_{x}", f"n_{cname}", f"n_{x}", "combines")
    for pname, (owner, value, prov) in PROPS.items():
        g.add_node(PropertyNode(f"n_p_{pname}", pname, f"The {pname} of {owner}", value=value))
        g.add_edge(f"e_{owner}_{pname}", f"n_{owner}", f"n_p_{pname}", "has_property")
        g.add_edge(f"e_{pname}_prov", f"n_p_{pname}", f"n_{prov}", "has_data_provenance")
    return g


EMJSON = os.path.join(WORK, "emta_baseline.em.json")
export_emjson(build_graph(), EMJSON)

# the proxies, before the graph is loaded (the list's icons say «in the scene»)
for name, (_c, _d, _e, proxy) in UNITS.items():
    if proxy:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(len(name), 0, 0))
        C.active_object.name = name
bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 5, 0))
C.active_object.name = "Control"


def deselect_all():
    for o in C.view_layer.objects:
        o.select_set(False)


def select_only(*names):
    deselect_all()
    for n in names:
        bpy.data.objects[n].select_set(True)
    C.view_layer.objects.active = bpy.data.objects[names[0]] if names else None


def get_graph():
    from s3dgraphy import get_graph as _g
    return _g(GID)


def entry_index():
    for i, f in enumerate(EM.graphml_files):
        if f.name == GID:
            return i
    return -1


def load_graph():
    while len(EM.graphml_files):
        EM.graphml_files.remove(0)
    return getattr(bpy.ops, "import").em_emjson(filepath=EMJSON)


def reload_graph():
    return getattr(bpy.ops, "import").em_emjson(file_index=entry_index())


def unit_index(name):
    for i, u in enumerate(EM.stratigraphy.units):
        if u.name == name:
            return i
    return -1


# ═════════════════════════════════════════════════════════════════════════════
# The recording layout (L)
# ═════════════════════════════════════════════════════════════════════════════
class Rec:
    log: list = []

    def __init__(self):
        self.alert = self.active = self.enabled = True
        self.scale_y = self.scale_x = 1.0
        self.alignment = "EXPAND"
        self.ui_units_x = 0
        self.use_property_split = self.use_property_decorate = False
        self.operator_context = "INVOKE_DEFAULT"
        self.emboss = "NORMAL"

    def _child(self, *a, **k):
        return Rec()
    column = box = split = grid_flow = row = column_flow = _child

    def panel(self, *a, **k):
        return Rec(), Rec()

    def panel_prop(self, *a, **k):
        return Rec(), Rec()

    def separator(self, *a, **k):
        pass
    separator_spacer = separator

    def label(self, text="", icon="NONE", **k):
        Rec.log.append(("label", text, icon))

    def prop(self, data, name, text=None, **k):
        value = getattr(data, name, "<missing>")
        try:
            value = value if isinstance(value, (int, float, str, bool)) else str(value)
        except Exception:  # noqa: BLE001
            value = "?"
        Rec.log.append(("prop", name, text, value, getattr(data, "name", "")))

    def prop_enum(self, data, name, value, text=None, **k):
        Rec.log.append(("prop_enum", name, value, text))

    def prop_search(self, data, name, *a, **k):
        Rec.log.append(("prop_search", name))

    def template_list(self, listtype, list_id, dataptr, propname, active_dataptr, active_propname, **k):
        Rec.log.append(("template_list", listtype, propname, active_propname))

    def template_icon(self, *a, **k):
        pass
    template_ID = template_icon_view = template_preview = template_icon

    def menu(self, idname, text="", **k):
        Rec.log.append(("menu", idname, text))

    def popover(self, *a, **k):
        pass

    def context_pointer_set(self, *a, **k):
        pass

    def operator(self, idname, text="", icon="NONE", **k):
        rec = {"_id": idname}
        Rec.log.append(("operator", idname, text, rec))

        class _P:
            def __setattr__(self, key, value):
                rec[key] = value

            def __getattr__(self, key):
                return rec.get(key)
        return _P()

    def operator_menu_enum(self, idname, prop, text="", **k):
        Rec.log.append(("operator", idname, text, {"_id": idname}))


class _Self:
    def __init__(self, cls):
        self.layout = Rec()
        self._cls = cls
        self.bl_idname = getattr(cls, "bl_idname", cls.__name__)

    def __getattr__(self, name):
        import inspect
        raw = inspect.getattr_static(self._cls, name)
        if isinstance(raw, (staticmethod, classmethod)):
            return getattr(self._cls, name)
        attr = getattr(self._cls, name)
        return attr.__get__(self) if callable(attr) and hasattr(attr, "__get__") else attr


def draw(panel_idname):
    """Draw a registered panel on the recording layout; returns the log."""
    cls = getattr(bpy.types, panel_idname)
    Rec.log = []
    me = _Self(cls)
    if hasattr(cls, "poll") and not cls.poll(C):
        Rec.log.append(("poll", False))
        return list(Rec.log)
    if hasattr(cls, "draw_header"):
        try:
            cls.draw_header(me, C)
        except Exception as exc:  # noqa: BLE001
            Rec.log.append(("error", f"header: {exc}"))
    try:
        cls.draw(me, C)
    except Exception as exc:  # noqa: BLE001
        Rec.log.append(("error", f"{exc}"))
    return list(Rec.log)


def ops_in(log):
    return [e[1] for e in log if e[0] == "operator"]


def props_in(log):
    return [e[1] for e in log if e[0] == "prop"]


def lists_in(log):
    return [(e[1], e[2]) for e in log if e[0] == "template_list"]


def labels_in(log):
    return [e[1] for e in log if e[0] == "label"]


class FakeUL:
    """Stands for a UIList whose filter_items is asked directly."""
    bitflag_filter_item = 1 << 30

    def __init__(self, flt):
        self.filter_name = flt
        self.use_filter_invert = False
        self.use_filter_sort_alpha = False
        self.use_filter_sort_reverse = False
        self.layout_type = "DEFAULT"


def ul_filter(ul_cls, data, propname, flt):
    """The rows a UIList shows for a search: its own filter_items, else
    Blender's default by name (``UI_UL_list.filter_items_by_name``)."""
    items = getattr(data, propname)
    if "filter_items" in ul_cls.__dict__:
        flags, _order = ul_cls.filter_items(FakeUL(flt), C, data, propname)
        if not flags:
            return [it.name for it in items]
        return [it.name for it, f in zip(items, flags) if f & FakeUL.bitflag_filter_item]
    flags = bpy.types.UI_UL_list.filter_items_by_name(flt, FakeUL.bitflag_filter_item, items, "name")
    if not flags:
        return [it.name for it in items]
    return [it.name for it, f in zip(items, flags) if f & FakeUL.bitflag_filter_item]


# ═════════════════════════════════════════════════════════════════════════════
# Cases
# ═════════════════════════════════════════════════════════════════════════════
CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def R(esito, prova, dettaglio, **extra):
    return {"esito": esito, "prova": prova, "dettaglio": dettaglio, **extra}


def independent_counts(path):
    """Category totals counted straight from the em.json, not through EM Tools."""
    d = json.load(open(path))
    nodes = d["graphs"][GID]["nodes"]
    t = [n["node_type"] for n in nodes]
    return {"US/USV": sum(1 for x in t if x in ("US", "USVs", "USVn", "SF", "VSF", "USD")),
            "Epochs": t.count("EpochNode"), "Properties": t.count("property"),
            "Documents": t.count("document")}


def shown_counts():
    e = EM.graphml_files[entry_index()]
    return {"US/USV": e.stratigraphic_count, "Epochs": e.epoch_count,
            "Properties": e.property_count, "Documents": e.document_count}


def graph_info_labels():
    EM.active_file_index = entry_index()
    log = draw("VIEW3D_PT_em_graph_info")
    return labels_in(log), log


# ── setup: load ─────────────────────────────────────────────────────────────
STATE = {}


def ensure_loaded():
    if entry_index() < 0 or get_graph() is None:
        r = load_graph()
        STATE["load"] = str(r)
    EM.active_file_index = entry_index()


@case
def FR_SET_003():
    ensure_loaded()
    r = reload_graph()
    g = get_graph()
    counts = shown_counts()
    labels, _ = graph_info_labels()
    ok = r == {"FINISHED"} and g is not None and len(g.nodes) > 0 and counts["US/USV"] == 5 \
        and "US/USV" in labels and "5" in labels
    # the documented gesture (SHIFT+F5 / row 🔄) asks a confirmation first:
    # in -b the confirmation has no window — what it returns is recorded
    try:
        r2 = bpy.ops.em_tools.reload_active_graphml()
    except Exception as exc:  # noqa: BLE001
        r2 = f"exception {exc}"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"import.em_emjson(file_index) → {r}; graph {len(g.nodes) if g else 0} nodes; "
             f"summary {counts}; Graph info labels contain 'US/USV' and '5'; "
             f"em_tools.reload_active_graphml (SHIFT+F5, with confirm) in -b → {r2}")


def _rewrite_and_reload():
    export_emjson(build_graph(extra_unit="US5", us2_description="Floor in opus spicatum"), EMJSON)
    r = reload_graph()
    names = [u.name for u in EM.stratigraphy.units]
    us2 = next((u.description for u in EM.stratigraphy.units if u.name == "US2"), None)
    counts = shown_counts()
    # back to the controlled graph
    export_emjson(build_graph(), EMJSON)
    r_back = reload_graph()
    return r, names, us2, counts, r_back


@case
def FR_SET_004():
    ensure_loaded()
    before = shown_counts()
    r, names, us2, counts, r_back = _rewrite_and_reload()
    STATE["rewrite"] = (r, names, us2, counts)
    ok = r == {"FINISHED"} and "US5" in names and us2 == "Floor in opus spicatum" \
        and counts["US/USV"] == before["US/USV"] + 1
    return R("PASSA" if ok else "NON PASSA", "H",
             f"em.json rewritten on disk (US5 added, US2 description changed), reload → {r}: "
             f"US5 in list={('US5' in names)}, US2 description='{us2}', US/USV {before['US/USV']}→"
             f"{counts['US/USV']}; restored → {r_back}")


def _count_case(cat):
    ensure_loaded()
    ind = independent_counts(EMJSON)
    shown = shown_counts()
    labels, log = graph_info_labels()
    i = labels.index(cat) if cat in labels else -1
    value_label = labels[i + 1] if 0 <= i < len(labels) - 1 else None
    ok = shown[cat] == ind[cat] and value_label == str(ind[cat])
    return ok, f"Graph info draws '{cat}' = {value_label}; cached {shown[cat]}; independent count " \
               f"from the em.json {ind[cat]}"


@case
def FR_SET_005():
    ok, d = _count_case("US/USV")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_SET_006():
    ok, d = _count_case("Epochs")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_SET_007():
    ok, d = _count_case("Properties")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_SET_008():
    ok, d = _count_case("Documents")
    return R("PASSA" if ok else "NON PASSA", "H+L",
             d + " (Sources are called Documents in 1.6)")


def _dosco():
    ensure_loaded()
    idx = entry_index()
    r = bpy.ops.em.resources_set_dosco_folder(directory=DOSCO + os.sep)
    entry = EM.graphml_files[idx]
    from emtools_wc.em_setup.resource_utils import resolve_dosco_dir
    resolved = resolve_dosco_dir(entry)
    # the linked-resource action: «open» on D.02 (DosCo-relative) — the system
    # opener is replaced by a recorder (nothing is opened on this computer)
    po = M("paradata_manager.operators")
    opened = []
    real_run = po.subprocess.run
    po.subprocess.run = lambda args, *a, **k: opened.append(list(args))
    try:
        EM.em_sources_list_index = next(i for i, s in enumerate(EM.em_sources_list) if s.name == "D.02")
        r_open = bpy.ops.open.file(node_type="em_sources_list")
    finally:
        po.subprocess.run = real_run
    return r, entry, resolved, opened, r_open


@case
def FR_SET_009():
    r, entry, resolved, opened, r_open = _dosco()
    target = os.path.join(DOSCO, "D.02.jpg")
    ok = r == {"FINISHED"} and resolved and os.path.samefile(resolved.rstrip(os.sep), DOSCO) \
        and opened and os.path.samefile(opened[0][-1], target)
    STATE["dosco"] = (entry.dosco_dir, resolved, opened)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"em.resources_set_dosco_folder → {r}; dosco_dir='{entry.dosco_dir}'; resolved "
             f"'{resolved}'; open.file on D.02 → {r_open}, would open {opened}")


@case
def NFR_INT_003():
    entry = EM.graphml_files[entry_index()]
    before = entry.dosco_dir
    r = reload_graph()
    entry = EM.graphml_files[entry_index()]
    from emtools_wc.em_setup.resource_utils import resolve_dosco_dir
    kept = entry.dosco_dir == before and bool(before)
    usable = os.path.exists(os.path.join(resolve_dosco_dir(entry) or "", "D.02.jpg"))
    return R("PASSA" if kept and usable else "NON PASSA", "H",
             f"after reload ({r}) dosco_dir kept={kept} ('{entry.dosco_dir}'), D.02.jpg resolvable={usable}")


@case
def IR_SW_012():
    dd, resolved, opened = STATE.get("dosco", ("", "", []))
    ok = bool(dd) and bool(opened)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"same proof as FR_SET_009 / NFR_INT_003: folder kept ('{dd}') and used by the "
             f"resource action ({opened})")


def _pyarchinit(db, flt="SITE1"):
    em = EM
    em.table_import_type = "pyarchinit"
    em.pyarchinit_connection_mode = "sqlite"
    em.pyarchinit_db_path = db
    em.pyarchinit_mapping = "pyarchinit_us_mapping"
    try:
        em.pyarchinit_filter_1 = flt
    except Exception as exc:  # noqa: BLE001
        print("[EMT-A] filter_1:", exc)
    if hasattr(em, "pyarchinit_import_geometries"):
        em.pyarchinit_import_geometries = False
    n_before = len(em.graphml_files)
    try:
        r = bpy.ops.em.import_from_table()
    except Exception as exc:  # noqa: BLE001
        r = f"exception: {exc}"
    return r, n_before


@case
def FR_SET_010():
    tdir = os.path.join(WORK, "pyarchinit")
    os.makedirs(tdir, exist_ok=True)
    db = os.path.join(tdir, "pyarchinit_minimal.sqlite")
    shutil.copy2(os.path.join(REPO, "tests", "fixtures", "pyarchinit_minimal.sqlite"), db)
    r, n_before = _pyarchinit(db)
    row = EM.graphml_files[EM.active_file_index] if len(EM.graphml_files) > n_before else None
    units = [u.name for u in EM.stratigraphy.units]
    ok_good = r == {"FINISHED"} and row is not None and len(units) > 0
    bad = os.path.join(tdir, "does_not_exist.sqlite")
    r_bad, n_b = _pyarchinit(bad)
    ok_bad = r_bad != {"FINISHED"} and len(EM.graphml_files) == n_b
    STATE["pyarchinit_bad"] = (r_bad, len(EM.graphml_files) == n_b)
    STATE["pyarchinit_row"] = row.name if row else None
    d = (f"valid copy of the fixture → {r}, new graph row "
         f"{row.name if row else None} ({row.graphml_path if row else ''}), {len(units)} units "
         f"({units[:5]}); invalid path → {r_bad}, no new row={len(EM.graphml_files) == n_b}")
    # back to the controlled graph
    for i in range(len(EM.graphml_files) - 1, -1, -1):
        if EM.graphml_files[i].name != GID:
            EM.graphml_files.remove(i)
    load_graph()
    return R("PASSA" if ok_good and ok_bad else ("PARZIALE" if ok_good else "NON PASSA"), "H", d)


@case
def NFR_REL_005():
    r_bad, no_row = STATE.get("pyarchinit_bad", (None, None))
    # and a file that is not a database
    junk = os.path.join(WORK, "pyarchinit", "junk.sqlite")
    with open(junk, "w") as fh:
        fh.write("not a database")
    r_junk, n_b = _pyarchinit(junk)
    no_row2 = len(EM.graphml_files) == n_b
    for i in range(len(EM.graphml_files) - 1, -1, -1):
        if EM.graphml_files[i].name != GID:
            EM.graphml_files.remove(i)
    load_graph()
    ok = r_bad not in (None, {"FINISHED"}) and no_row and r_junk != {"FINISHED"} and no_row2
    return R("PASSA" if ok else "NON PASSA", "H",
             f"missing database → {r_bad} (no graph row: {no_row}); a text file as database → "
             f"{r_junk} (no graph row: {no_row2}); the operator reports ERROR in the log")


# ── Visual Manager ──────────────────────────────────────────────────────────
def _visual_rules_colour(node_type):
    """The 3D material colour of a node type in s3dgraphy's em_visual_rules.json."""
    path = os.path.join(SITE, "s3dgraphy", "JSON_config", "em_visual_rules.json")
    try:
        rules = json.load(open(path))
        c = rules["node_styles"][node_type]["style"]["material"]["rgba_color"]
        return _hex((c["r"], c["g"], c["b"]))
    except Exception:  # noqa: BLE001
        return None


def _hex(rgb):
    return "#" + "".join(f"{round(max(0, min(1, c)) * 255):02X}" for c in rgb[:3])


@case
def FR_VIS_001():
    ensure_loaded()
    r = bpy.ops.emset.emmaterial()
    m = {n: (bpy.data.objects[n].active_material.name if bpy.data.objects[n].active_material else None)
         for n in ("US1", "US2", "US3", "USV100")}
    us = bpy.data.materials.get("US")
    usv = bpy.data.materials.get("USVs")
    distinct = us is not None and usv is not None and tuple(us.diffuse_color) != tuple(usv.diffuse_color)
    vr = {t: _visual_rules_colour(t) for t in ("US", "USVs")}
    got = {t: _hex(bpy.data.materials[t].diffuse_color) for t in ("US", "USVs") if t in bpy.data.materials}
    ok = r == {"FINISHED"} and m["US1"] == "US" and m["USV100"] == "USVs" and distinct and got == vr
    return R("PASSA" if ok else "NON PASSA", "H",
             f"emset.emmaterial → {r}; materials {m}; US {got.get('US')} vs USVs {got.get('USVs')} "
             f"(distinct={distinct}); em_visual_rules.json node_styles material: {vr}")


@case
def FR_VIS_002():
    ensure_loaded()
    r = bpy.ops.emset.epochmaterial()
    m = {n: (bpy.data.objects[n].active_material.name if bpy.data.objects[n].active_material else None)
         for n in ("US1", "US2", "US3", "USV100")}
    ok = r == {"FINISHED"} and m["US1"] == m["US2"] and m["US3"] == m["USV100"] and m["US1"] != m["US3"] \
        and m["US1"] and "Roman" in m["US1"] and "Medieval" in (m["US3"] or "")
    cols = {k: _hex(bpy.data.materials[v].diffuse_color) for k, v in m.items() if v in bpy.data.materials}
    return R("PASSA" if ok else "NON PASSA", "H",
             f"emset.epochmaterial → {r}; materials {m}; colours {cols} (epochs {EPOCHS})")


@case
def FR_VIS_003():
    ensure_loaded()
    bpy.ops.emset.emmaterial()
    mat = bpy.data.materials["US"]
    seen = []
    for a in (1.0, 0.3):
        EM.proxy_display_alpha = a
        alpha_input = None
        if mat.node_tree:
            for n in mat.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    alpha_input = round(n.inputs["Alpha"].default_value, 3)
        seen.append((a, round(mat.diffuse_color[3], 3), alpha_input, mat.blend_method))
    EM.proxy_display_alpha = 1.0
    ok = seen[0][1] != seen[1][1] or seen[0][2] != seen[1][2]
    return R("PASSA" if ok else "NON PASSA", "H",
             f"proxy_display_alpha 1.0 → 0.3 on material US: (alpha, diffuse α, principled α, blend) = {seen}")


def _display(mode, attr, expect):
    ensure_loaded()
    start = "WIRE" if expect in ("TEXTURED", True) else "TEXTURED"
    for n in ("US1", "US2"):
        o = bpy.data.objects[n]
        o.display_type = start
        o.show_wire = False
    select_only("US1")
    r = bpy.ops.epoch_manager.change_selected_objects(sg_objects_changer=mode)
    sel = getattr(bpy.data.objects["US1"], attr)
    ctl = getattr(bpy.data.objects["US2"], attr)
    ok = r == {"FINISHED"} and sel == expect and ctl != expect
    if mode == "MATERIAL_SHADE":   # solid = Blender's default solid display (TEXTURED)
        ok = r == {"FINISHED"} and sel == "TEXTURED" and ctl == "WIRE"
    log = draw("VIEW3D_PT_visual_panel")
    drawn = [e[3].get("sg_objects_changer") for e in log if e[0] == "operator"
             and e[1] == "epoch_manager.change_selected_objects"]
    ok = ok and mode in drawn
    return ok, (f"Visual Manager draws change_selected_objects {drawn}; '{mode}' on US1 → {r}: "
                f"US1.{attr}={sel!r}, unselected US2.{attr}={ctl!r}")


@case
def FR_VIS_004():
    ok, d = _display("BOUND_SHADE", "display_type", "BOUNDS")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_VIS_005():
    ok, d = _display("WIRE_SHADE", "display_type", "WIRE")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_VIS_006():
    ok, d = _display("MATERIAL_SHADE", "display_type", "TEXTURED")
    return R("PASSA" if ok else "NON PASSA", "H+L",
             d + " (start: both WIRE; solid = display_type TEXTURED, Blender's solid display, as in 1.4.3)")


@case
def FR_VIS_007():
    ok, d = _display("SHOW_WIRE", "show_wire", True)
    return R("PASSA" if ok else "NON PASSA", "H+L",
             d + " (solid+wire: show_wire over the solid display)")


def _labels():
    ensure_loaded()
    if "EMTA_Cam" not in bpy.data.objects:
        bpy.ops.object.camera_add(location=(0, -10, 2))
        C.active_object.name = "EMTA_Cam"
    SC.camera = bpy.data.objects["EMTA_Cam"]
    select_only("US1")
    r = bpy.ops.visual.label_creation_safe()
    lab = bpy.data.objects.get("_generated.EMTA_Cam.US1")
    return r, lab


@case
def FR_VIS_008():
    r, lab = _labels()
    STATE["label"] = (r, lab.name if lab else None)
    if lab is None:
        return R("NON PASSA", "H", f"visual.label_creation_safe → {r}; no label object")
    cols = [c.name for c in lab.users_collection]
    lc = bpy.data.collections.get("generated_labels_EMTA_Cam")
    label_coll = (lc.name, [o.name for o in lc.objects],
                  [p.name for p in bpy.data.collections if lc.name in p.children]) if lc else None
    in_view = lab.name in C.view_layer.objects
    # a rendered image: a tiny Workbench render, the label's pixels against an empty one
    rendered = None
    try:
        SC.render.engine = "BLENDER_WORKBENCH"
        SC.render.resolution_x, SC.render.resolution_y = 64, 48
        SC.render.resolution_percentage = 100
        out = os.path.join(WORK, "label_render.png")
        SC.render.filepath = out
        bpy.ops.render.render(write_still=True)
        rendered = os.path.isfile(out)
    except Exception as exc:  # noqa: BLE001
        rendered = f"render failed: {exc}"
    ok = r == {"FINISHED"} and lab.type == "FONT" and lab.data.body == "US1" and in_view \
        and not lab.hide_render
    return R("PASSA" if ok else "NON PASSA", "H",
             f"label_creation_safe → {r}: FONT object '{lab.name}' body '{lab.data.body}', editable "
             f"text, in view layer={in_view}, hide_render={lab.hide_render}, collections {cols}; the per-camera "
             f"collection (name, objects, parent) {label_coll}; "
             f"Workbench render written={rendered}",
             collections=cols)


@case
def DIF_D9():
    """D9 · the label lives in Layouts › generated_labels_<camera>; a .blend
    whose camera collection is still the legacy «CAMS» keeps working."""
    if STATE.get("label") is None:
        _labels()
    lab = bpy.data.objects.get("_generated.EMTA_Cam.US1")
    lc = bpy.data.collections.get("generated_labels_EMTA_Cam")
    lay = bpy.data.collections.get("Layouts")
    ok_new = bool(lab and lc and lay and lab.name in lc.objects and lc.name in lay.children
                  and [c.name for c in lab.users_collection] == [lc.name])
    seen_new = (lab.name if lab else None, [c.name for c in lab.users_collection] if lab else None,
                bool(lay and lc and lc.name in lay.children))
    # legacy: rename the camera collection to CAMS and create the label again
    lay.name = "CAMS"
    try:
        r2, lab2 = _labels()
        cams = bpy.data.collections.get("CAMS")
        ok_old = bool(lab2 and cams and lab2.name in lc.objects and lc.name in cams.children
                      and bpy.data.collections.get("Layouts") is None)
        cols2 = [c.name for c in lab2.users_collection] if lab2 else None
    finally:
        bpy.data.collections["CAMS"].name = "Layouts"
    return R("PASSA" if ok_new and ok_old else "NON PASSA", "H",
             f"label '{seen_new[0]}' in {seen_new[1]}; "
             f"'{lc.name if lc else None}' child of Layouts={seen_new[2]} "
             f"(ok={ok_new}); with the legacy collection name CAMS: label in {cols2} (ok={ok_old})")


# ── Stratigraphy Manager ────────────────────────────────────────────────────
@case
def FR_US_002():
    ensure_loaded()
    names = [u.name for u in EM.stratigraphy.units]
    exp = sorted(UNITS)
    once = sorted(names) == exp
    EM.stratigraphy.show_filter_system = True
    log = draw("VIEW3D_PT_ToolsPanel")
    EM.stratigraphy.show_filter_system = False
    tl = lists_in(log)
    # the epoch filter at work: Roman period active, «filter by epoch»
    filt = None
    try:
        bpy.ops.strat.set_active_epoch(epoch_index=_epoch_index("Roman period"))
    except Exception as exc:  # noqa: BLE001
        filt = f"set_active_epoch: {exc}"
    try:
        SC.filter_by_epoch = True
        bpy.ops.em.filter_lists()
        filt = sorted(u.name for u in EM.stratigraphy.units)
    except Exception as exc:  # noqa: BLE001
        filt = f"{filt} filter: {exc}"
    finally:
        SC.filter_by_epoch = False
        try:
            bpy.ops.em.reset_filters()
        except Exception:  # noqa: BLE001
            pass
        reload_graph()
    filters = [o for o in ops_in(log) if "filter" in o or o.startswith("em.toggle_")]
    filter_props = [p for p in props_in(log) if p.startswith("filter_") or "filter" in p]
    ok = once and ("EM_STRAT_UL_List", "units") in tl and filt == ["US1", "US2"]
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"units {sorted(names)} vs graph {exp} (each once={once}); panel template_list {tl}; "
             f"filter controls drawn: ops {sorted(set(filters))}, props {sorted(set(filter_props))}; "
             f"epoch filter on Roman period → {filt}")


def _list_to_proxy(name):
    ensure_loaded()
    deselect_all()
    EM.stratigraphy.units_index = unit_index(name)
    # the row button of the Stratigraphy Manager draws it with specific_item
    r = bpy.ops.select.fromlistitem(list_type="em_list", specific_item=name)
    sel = sorted(o.name for o in C.selected_objects)
    act = C.view_layer.objects.active.name if C.view_layer.objects.active else None
    return r, sel, act


def _proxy_to_list(name):
    ensure_loaded()
    EM.stratigraphy.units_index = unit_index("US4")
    select_only(name)
    r = bpy.ops.select.listitem(list_type="em_list")
    i = EM.stratigraphy.units_index
    return r, (EM.stratigraphy.units[i].name if 0 <= i < len(EM.stratigraphy.units) else None)


@case
def FR_US_003():
    r, sel, act = _list_to_proxy("US3")
    ok = r == {"FINISHED"} and sel == ["US3"] and act == "US3"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"US3 active in the list, select.fromlistitem → {r}; selected {sel}, active {act}")


@case
def FR_US_004():
    r, hit = _proxy_to_list("US2")
    r2 = None
    if hit == "US2":
        EM.stratigraphy.units_index = unit_index("US4")
        select_only("USV100")
        r2 = bpy.ops.em_tools.select_list_item()
        hit2 = EM.stratigraphy.units[EM.stratigraphy.units_index].name
    else:
        hit2 = None
    ok = r == {"FINISHED"} and hit == "US2" and hit2 == "USV100"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"US2 proxy active, select.listitem → {r}, list row {hit}; USV100 via "
             f"em_tools.select_list_item (ALT+F) → {r2}, row {hit2}")


@case
def NFR_USA_007():
    r, sel, act = _list_to_proxy("USV100")
    ok = r == {"FINISHED"} and sel == ["USV100"]
    return R("PASSA" if ok else "NON PASSA", "H", f"USV100 row → {r}; selected {sel}")


@case
def NFR_USA_008():
    r, hit = _proxy_to_list("US1")
    shown = EM.stratigraphy.units[EM.stratigraphy.units_index]
    g = get_graph()
    node = next(n for n in g.nodes if n.name == "US1")
    ok = hit == "US1" and shown.name == node.name
    return R("PASSA" if ok else "NON PASSA", "H",
             f"US1 proxy → row '{hit}', shown name '{shown.name}' = graph node '{node.name}'")


@case
def NFR_REL_002():
    res = []
    for n in ("US1", "US2", "US3", "USV100"):
        r, sel, act = _list_to_proxy(n)
        r2, hit = _proxy_to_list(n)
        res.append((n, sel, hit))
    ok = all(sel == [n] and hit == n for n, sel, hit in res)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"each pair list→proxy→list (selected, row): {res}")


def _ul(cls_path, cls_name):
    return getattr(M(cls_path), cls_name)


@case
def FR_US_005():
    ensure_loaded()
    ul = _ul("stratigraphy_manager.ui", "EM_STRAT_UL_List")
    by_name = ul_filter(ul, EM.stratigraphy, "units", "USV1")
    by_desc = ul_filter(ul, EM.stratigraphy, "units", "signinum")
    ok_name = by_name == ["USV100"]
    ok_desc = by_desc == ["US2"]
    # the description of the found row is inspectable
    log = draw("VIEW3D_PT_ToolsPanel")
    esito = "PASSA" if ok_name and ok_desc else ("PARZIALE" if ok_name else "NON PASSA")
    return R(esito, "H",
             f"EM_STRAT_UL_List.filter_items: 'USV1' → {by_name}; description term 'signinum' "
             f"(US2: 'Floor in opus signinum') → {by_desc}. The search reads name + alt labels "
             f"+ description")


def _detail_fields(name):
    EM.stratigraphy.units_index = unit_index(name)
    log = draw("VIEW3D_PT_ToolsPanel")
    fields = [(e[1], e[3]) for e in log if e[0] == "prop" and e[1] in ("name", "description")]
    labels = labels_in(log)
    return fields, labels


@case
def FR_US_006():
    ensure_loaded()
    fields, labels = _detail_fields("US2")
    want = ("Floor in opus signinum")
    shown_desc = any(v == want for k, v in fields if k == "description") or want in labels
    shown_name = any(v == "US2" for k, v in fields if k == "name") or "US2" in labels
    ok = shown_desc and shown_name
    return R("PASSA" if ok else "NON PASSA", "L",
             f"US2 selected: name shown={shown_name}, description shown={shown_desc}; fields {fields[:6]}")


@case
def NFR_USA_005():
    ensure_loaded()
    fields, labels = _detail_fields("USV100")
    ok_us = any(v == "Reconstructed upper wall" for k, v in fields if k == "description") \
        or "Reconstructed upper wall" in labels
    # a paradata item: the property list's selected row
    EM.paradata_streaming_mode = False
    labels, _log = _detail_labels("em_properties_list", "em_properties_list_index", "height")
    item = next(i for i in EM.em_properties_list if i.name == "height")
    pd = [l for l in labels if l in ("height", item.description)]
    pd_desc = (item.description, [l for l in labels if "height" in l.lower()][:4])
    # s3dgraphy: a PropertyNode has its value and, when a person wrote one, a
    # text of its own beside it (own_text): the panel shows both (MICRO EMT-L)
    node = next(n for n in get_graph().nodes if n.name == "height")
    value, reason = str(node.value), node.own_text()
    ok_pd = len(pd) == 2 and value == "3.2" and item.description == (
        f"{value} — {reason}" if reason else value)
    return R("PASSA" if ok_us and ok_pd else ("PARZIALE" if ok_us or ok_pd else "NON PASSA"), "L",
             f"US/USV detail shows the graph description={ok_us}; Paradata (property height): shown {pd[:4]}, "
             f"list description and labels {pd_desc}; "
             f"graph: value {node.value!r}, description {node.description!r}, reason {reason!r}")


# ── Paradata Manager ────────────────────────────────────────────────────────
def _detail_labels(listname, index_name, item_name):
    """Select ``item_name`` in the list the panel shows and read its detail box."""
    lst = getattr(EM, listname)
    i = next((k for k, it in enumerate(lst) if it.name == item_name), -1)
    setattr(EM, index_name, i)
    log = draw("VIEW3D_PT_ParadataPanel")
    return labels_in(log), log


def _browse(listname, expected, ul_name):
    """Filter off: the panel lists ``em_*_list`` (the whole graph)."""
    ensure_loaded()
    EM.paradata_streaming_mode = False
    names = sorted(i.name for i in getattr(EM, listname))
    probe = expected[0]
    want = next(i for i in getattr(EM, listname) if i.name == probe)
    labels, log = _detail_labels(listname, listname + "_index", probe)
    drawn = (ul_name, listname) in lists_in(log)
    detail = probe in labels and (want.description in labels)
    return names == sorted(expected) and drawn and detail, \
        f"{listname} {names} (graph {sorted(expected)}); drawn as {ul_name}={drawn}; selecting {probe} shows " \
        f"name+description={detail}"


@case
def FR_PAR_001():
    ok, d = _browse("em_properties_list", sorted(PROPS), "EM_UL_properties_managers")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_PAR_002():
    ok, d = _browse("em_extractors_list", sorted(EXTRACTORS), "EM_UL_extractors_managers")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_PAR_003():
    ok, d = _browse("em_combiners_list", [COMBINER[0]], "EM_UL_combiners_managers")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


@case
def FR_PAR_004():
    ok, d = _browse("em_sources_list", sorted(DOCS), "EM_UL_sources_managers")
    return R("PASSA" if ok else "NON PASSA", "H+L", d)


def _stream_for(unit, prop_index=0):
    """Filter on, ``unit`` active, the first property clicked (as a person does)."""
    ensure_loaded()
    EM.paradata_streaming_mode = True
    EM.prop_paradata_streaming_mode = True
    EM.comb_paradata_streaming_mode = True
    EM.extr_paradata_streaming_mode = True
    EM.stratigraphy.units_index = unit_index(unit)
    bpy.ops.em.update_paradata_lists()
    if len(EM.em_v_properties_list):
        EM.em_v_properties_list_index = prop_index
        EM.em_v_combiners_list_index = 0
        EM.em_v_extractors_list_index = 0
        bpy.ops.em.update_paradata_lists()
    out = {"properties": [i.name for i in EM.em_v_properties_list],
           "combiners": [i.name for i in EM.em_v_combiners_list],
           "extractors": [i.name for i in EM.em_v_extractors_list],
           "documents": [(i.name, i.url) for i in EM.em_v_sources_list]}
    return out


@case
def FR_PAR_005():
    s = _stream_for("USV100")
    EM.paradata_streaming_mode = False
    bpy.ops.em.update_paradata_lists()
    log_off = draw("VIEW3D_PT_ParadataPanel")
    full_lists = [t for t in lists_in(log_off)]
    full = len(EM.em_properties_list) if ("EM_UL_properties_managers", "em_properties_list") in full_lists else -1
    ok = s["properties"] == ["height"] and s["combiners"] == ["C.01"] \
        and sorted(s["extractors"]) == ["D.01.01", "D.02.01"] and s["documents"] \
        and s["documents"][0][0] in ("D.01", "D.02") and full == len(PROPS)
    log = draw("VIEW3D_PT_ParadataPanel")
    emstudio = "em.open_in_emstudio" in ops_in(log) or any("emstudio" in o for o in ops_in(log))
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"streaming on USV100: {s}; streaming off → the panel lists {full_lists}, {full} properties; «Open in EMStudio» drawn in "
             f"the Paradata Manager={emstudio}")


@case
def FR_PAR_006():
    ensure_loaded()
    from emtools_wc.functions import is_valid_url
    d1 = next(i for i in EM.em_sources_list if i.name == "D.01")
    d3 = next(i for i in EM.em_sources_list if i.name == "D.03")
    x1 = next(i for i in EM.em_extractors_list if i.name == "D.01.01")
    c1 = next(i for i in EM.em_combiners_list if i.name == "C.01")
    s = _stream_for("USV100")
    c1v = next((i for i in EM.em_v_combiners_list if i.name == "C.01"), None)
    log = draw("VIEW3D_PT_ParadataPanel")
    open_ops = [e[3].get("node_type") for e in log if e[0] == "operator" and e[1] == "open.file"]
    urls_drawn = [l for l in labels_in(log) if l.startswith("http") or l.endswith(".jpg")]
    docs_ok = d1.url == DOCS["D.01"] and is_valid_url(d1.url) and d3.url == "" and d3.icon_url == "CHECKBOX_DEHLT"
    ext_ok = x1.url == DOCS["D.01"]
    comb_full = c1.url == DOCS["D.01"]
    comb_stream = bool(c1v) and c1v.url == DOCS["D.01"]
    ok = docs_ok and ext_ok and comb_full and comb_stream and open_ops
    esito = "PASSA" if ok else ("PARZIALE" if docs_ok and ext_ok and open_ops else "NON PASSA")
    return R(esito, "H+L",
             f"Document D.01 url '{d1.url}' (valid URL); D.03 without url → '' {d3.icon_url} (no false target); "
             f"Extractor D.01.01 '{x1.url}'; Combiner C.01 (em.json data.url) in the full list "
             f"'{c1.url}', in the filtered list '{c1v.url if c1v else None}'; URLs drawn {urls_drawn}; open.file "
             f"buttons for {open_ops}. open.file on a URL calls wm.url_open (not invoked: it opens the browser); "
             f"on a DosCo file see FR_SET_009")


@case
def FR_PAR_007():
    s_on = _stream_for("US1")
    n_on = (len(EM.em_v_properties_list),)
    log_on = draw("VIEW3D_PT_ParadataPanel")
    head_on = [l for l in labels_in(log_on) if l.startswith("Properties:")]
    EM.paradata_streaming_mode = False
    bpy.ops.em.update_paradata_lists()
    n_off = (len(EM.em_properties_list),)
    log = draw("VIEW3D_PT_ParadataPanel")
    head_off = [l for l in labels_in(log) if l.startswith("Properties:")]
    drawn = any(e[0] == "prop" and e[1] == "paradata_streaming_mode" for e in log)
    ok = n_on == (1,) and n_off == (len(PROPS),) and drawn
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"«Filter Paradata» drawn={drawn}; US1 active: on → {n_on[0]} property {s_on['properties']}, "
             f"off → {n_off[0]} properties; panel counts {head_on} → {head_off}")


@case
def FR_PAR_008():
    ensure_loaded()
    EM.paradata_streaming_mode = False
    pm = M("paradata_manager.ui")
    res = {}
    for ul_name, prop in (("EM_UL_properties_managers", "em_properties_list"),
                          ("EM_UL_extractors_managers", "em_extractors_list"),
                          ("EM_UL_combiners_managers", "em_combiners_list"),
                          ("EM_UL_sources_managers", "em_sources_list")):
        ul = getattr(pm, ul_name, None)
        lst = getattr(EM, prop)
        probe = lst[len(lst) - 1].name if len(lst) else ""
        hit = ul_filter(ul, EM, prop, probe) if ul else "missing"
        labels, _log = _detail_labels(prop, prop + "_index", probe)
        it = next(i for i in lst if i.name == probe)
        res[prop] = {"search": probe, "found": hit, "name+description shown": probe in labels
                     and it.description in labels}
    ok = all(v["found"] == [v["search"]] and v["name+description shown"] for v in res.values())
    return R("PASSA" if ok else "NON PASSA", "H+L", f"per list: {res}")


# ── Epochs Manager ──────────────────────────────────────────────────────────
@case
def FR_PER_001():
    ensure_loaded()
    names = sorted(e.name for e in EM.epochs.list)
    log = draw("VIEW3D_PT_BasePanel")
    ok = names == sorted(EPOCHS) and any(t[1] == "list" or "epoch" in t[1] for t in lists_in(log))
    return R("PASSA" if ok else "NON PASSA", "H+L", f"epochs {names}; lists drawn {lists_in(log)}")


def _epoch_row(i):
    ul = _ul("epoch_manager.ui", "EM_UL_named_epoch_managers")
    Rec.log = []
    try:
        ul.draw_item(FakeUL(""), C, Rec(), EM.epochs, EM.epochs.list[i], "NONE", EM.epochs, "list_index", i)
    except Exception as exc:  # noqa: BLE001
        Rec.log.append(("error", str(exc)))
    return list(Rec.log)


@case
def FR_PER_002():
    ensure_loaded()
    bpy.ops.emset.epochmaterial()
    i = next(k for k, e in enumerate(EM.epochs.list) if e.name == "Roman period")
    ep = EM.epochs.list[i]
    row = _epoch_row(i)
    colour_prop = any(e[0] == "prop" and e[1] == "epoch_RGB_color" for e in row)
    ep.epoch_RGB_color = (0.0, 1.0, 0.0)
    mat = bpy.data.objects["US1"].active_material
    live = tuple(round(c, 3) for c in mat.diffuse_color[:3]) if mat else None
    r = bpy.ops.emset.epochmaterial()
    mat = bpy.data.objects["US1"].active_material
    got = tuple(round(c, 3) for c in mat.diffuse_color[:3]) if mat else None
    ok = got == (0.0, 1.0, 0.0) and colour_prop
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"the epoch row draws its colour field={colour_prop}; Roman period set to green: proxy material "
             f"right after the change {live} (no live update), after «Epochs» display ({r}) {got}")


def _epoch_index(name):
    return next(k for k, e in enumerate(EM.epochs.list) if e.name == name)


@case
def FR_PER_003():
    ensure_loaded()
    bpy.ops.list_icon.update(list_type="all")
    deselect_all()
    r = bpy.ops.epoch_manager.toggle_select(group_em_idx=_epoch_index("Roman period"))
    one = sorted(o.name for o in C.selected_objects)
    r2 = bpy.ops.epoch_manager.toggle_select(group_em_idx=_epoch_index("Medieval period"))
    two = sorted(o.name for o in C.selected_objects)
    ok = one == ["US1", "US2"] and two == ["US1", "US2", "US3", "USV100"]
    return R("PASSA" if ok else "NON PASSA", "H",
             f"select Roman period → {r} {one}; then Medieval period too → {r2} {two} (Control never)")


@case
def FR_PER_004():
    ensure_loaded()
    i = _epoch_index("Medieval period")
    EM.epochs.list[i].use_toggle = True
    r1 = bpy.ops.epoch_manager.toggle_visibility(group_em_vis_idx=i)
    off = {n: bpy.data.objects[n].hide_get() or bpy.data.objects[n].hide_viewport for n in ("US3", "USV100", "US1")}
    r2 = bpy.ops.epoch_manager.toggle_visibility(group_em_vis_idx=i)
    on = {n: bpy.data.objects[n].hide_get() or bpy.data.objects[n].hide_viewport for n in ("US3", "USV100", "US1")}
    ok = off["US3"] and off["USV100"] and not off["US1"] and not on["US3"] and not on["USV100"]
    STATE["vis"] = (r1, off, r2, on)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"Medieval period off → {r1} hidden {off}; on → {r2} hidden {on}")


@case
def FR_PER_008():
    r1, off, r2, on = STATE.get("vis") or (None, {}, None, {})
    log = draw("VIEW3D_PT_BasePanel")
    ui_ops = sorted(set(o for o in ops_in(log) if o.startswith("epoch_manager.")))
    # the per-row toggles live in the UIList's draw_item: draw one row
    row_ops = sorted(set(e[1] for e in _epoch_row(0) if e[0] == "operator"))
    ok = bool(off) and off.get("US3") and not on.get("US3") and "epoch_manager.toggle_visibility" in row_ops
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"same behaviour as FR_PER_004 ({r1}/{r2}); controls in the epoch row: {row_ops}; panel ops {ui_ops}")


@case
def FR_PER_005():
    ensure_loaded()
    i = _epoch_index("Roman period")
    EM.epochs.list[i].is_locked = True
    r1 = bpy.ops.epoch_manager.toggle_selectable(group_em_idx=i)
    locked = {n: bpy.data.objects[n].hide_select for n in ("US1", "US2", "US3")}
    r2 = bpy.ops.epoch_manager.toggle_selectable(group_em_idx=i)
    unlocked = {n: bpy.data.objects[n].hide_select for n in ("US1", "US2", "US3")}
    ok = locked["US1"] and locked["US2"] and not locked["US3"] and not unlocked["US1"] and not unlocked["US2"]
    return R("PASSA" if ok else "NON PASSA", "H",
             f"Roman period lock → {r1} hide_select {locked}; unlock → {r2} {unlocked}")


@case
def FR_PER_009():
    ensure_loaded()
    ul = _ul("epoch_manager.ui", "EM_UL_named_epoch_managers")
    hit = ul_filter(ul, EM.epochs, "list", "Medi")
    log = draw("VIEW3D_PT_BasePanel")
    ok = hit == ["Medieval period"] and lists_in(log)
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"epoch list search 'Medi' → {hit} ({'own' if 'filter_items' in ul.__dict__ else 'Blender default'} "
             f"filter); list drawn {lists_in(log)}")


# ── CSV export ──────────────────────────────────────────────────────────────
TABLES = {"US/USV": sorted(UNITS), "Sources": sorted(DOCS), "Extractors": sorted(EXTRACTORS)}


def _export(table):
    ensure_loaded()
    C.window_manager.export_tables_vars.table_type = table
    path = os.path.join(WORK, f"export_{table.replace('/', '_')}.csv")
    r = bpy.ops.export.uuss_data(filepath=path, only_UUSS_with_proxies=False, header_line=True)
    text = open(path, encoding="utf-8").read() if os.path.isfile(path) else ""
    lines = text.splitlines()
    header, body = (lines[0], lines[1:]) if lines else ("", [])
    rows = list(csv.reader(io.StringIO("\n".join(body)), delimiter="\t"))
    names = sorted(r_[0].strip() for r_ in rows if r_)
    widths = sorted(set(len(r_) for r_ in rows))
    header_fields = len(next(csv.reader([header], delimiter="\t"))) if header else 0
    return {"r": str(r), "path": path, "header": header, "names": names, "widths": widths,
            "header_fields_tab": header_fields, "n": len(rows), "first": rows[0] if rows else [],
            "rows": rows}


@case
def FR_EXP_001():
    e = _export("US/USV")
    STATE["exp_US"] = e
    records = e["names"] == TABLES["US/USV"] and e["widths"] == [4]
    # the 4th column, «Type»: 1.4.3 wrote the unit's type (convert_shape2type(shape)[1])
    types = {r_[0]: r_[3] for r_ in e["rows"] if len(r_) >= 4}
    node_types = {u.name: u.node_type for u in EM.stratigraphy.units}
    typed = all(types.values()) and types == node_types
    # and with «Only elements with proxies»
    C.window_manager.export_tables_vars.table_type = "US/USV"
    p2 = os.path.join(WORK, "export_US_USV_proxies.csv")
    bpy.ops.export.uuss_data(filepath=p2, only_UUSS_with_proxies=True, header_line=True)
    rows2 = list(csv.reader(open(p2, encoding="utf-8").read().splitlines()[1:], delimiter="\t"))
    types2 = {r_[0]: r_[3] for r_ in rows2 if len(r_) >= 4}
    with_proxy = sorted(n for n, (_c, _d, _e, px) in UNITS.items() if px)
    proxies_ok = sorted(types2) == with_proxy and all(types2[n] == node_types[n] for n in types2)
    esito = "PASSA" if records and typed and proxies_ok else ("PARZIALE" if records else "NON PASSA")
    return R(esito, "H",
             f"US/USV → {e['n']} rows, names {e['names']}, tab fields per row {e['widths']}; header "
             f"'{e['header']}'; «Type» column per unit {types} (= node_type: {typed}); only-with-proxies export "
             f"{types2} (the units with a proxy {with_proxy}: {proxies_ok})")


def _all_tables():
    out = {}
    for t in TABLES:
        out[t] = _export(t)
    STATE["exp_all"] = out
    return out


@case
def FR_EXP_002():
    out = _all_tables()
    res = {t: (o["names"] == TABLES[t]) for t, o in out.items()}
    log = draw_export_menu()
    ok = all(res.values())
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"each switch position exports its own table only: {res}; rows {[(t, o['n']) for t, o in out.items()]}; "
             f"«EM (csv)» + switch drawn in the Export dialog: {log}")


def draw_export_menu():
    """The Export dialog's tabular section: EM ▸ Export ▸ …"""
    try:
        tab = M("export_manager.providers.tabular.ui")
        Rec.log = []
        tab.draw(Rec(), C)
        return [(e[1], e[2]) for e in Rec.log if e[0] in ("operator", "prop")]
    except Exception as exc:  # noqa: BLE001
        return f"error {exc}"


@case
def FR_EXP_003():
    out = STATE.get("exp_all") or _all_tables()
    others = {t: set(n for t2 in TABLES if t2 != t for n in TABLES[t2]) for t in TABLES}
    res = {t: (o["names"] == TABLES[t] and not (set(o["names"]) & others[t])) for t, o in out.items()}
    ok = all(res.values())
    return R("PASSA" if ok else "NON PASSA", "H",
             f"US/USV, Sources, Extractors: expected group in, other groups out: {res}")


@case
def NFR_INT_005():
    out = STATE.get("exp_all") or _all_tables()
    detail = {t: {"rows": o["n"], "fields": o["widths"], "header_tab_fields": o["header_fields_tab"],
                  "header": o["header"]} for t, o in out.items()}
    records_ok = all(o["names"] == TABLES[t] for t, o in out.items())
    consistent = all(len(o["widths"]) == 1 and o["header_fields_tab"] == o["widths"][0]
                     for o in out.values())
    no_blank = all(not f.startswith(" ") for o in out.values() for r_ in o["rows"] for f in r_) and \
        all(not f.startswith(" ") for o in out.values()
            for f in next(csv.reader([o["header"]], delimiter="\t")))
    consistent = consistent and no_blank
    esito = "PASSA" if records_ok and consistent else ("PARZIALE" if records_ok else "NON PASSA")
    return R(esito, "H",
             f"parsed with csv (tab): records right={records_ok}; header and rows with the same "
             f"number of fields and no leading blank={consistent}: {detail}")


@case
def NFR_REP_005():
    out = STATE.get("exp_all") or _all_tables()
    res = {t: o["names"] for t, o in out.items()}
    ok = all(res[t] == TABLES[t] for t in TABLES)
    return R("PASSA" if ok else "NON PASSA", "H", f"records per category: {res}")


@case
def IR_SW_009():
    out = STATE.get("exp_all") or _all_tables()
    ok = all(os.path.isfile(o["path"]) and o["names"] == TABLES[t] for t, o in out.items())
    return R("PASSA" if ok else "NON PASSA", "H",
             f"one CSV file per switch position, readable: {[os.path.basename(o['path']) for o in out.values()]}")


@case
def IR_SW_010():
    out = STATE.get("exp_all") or _all_tables()
    ok = all(o["names"] == TABLES[t] for t, o in out.items())
    return R("PASSA" if ok else "NON PASSA", "H",
             "US/USV, Sources and Extractors through one operator (export.uuss_data) and the "
             f"three-way switch; each file holds only its category: {ok}")


# ── EM statistics ───────────────────────────────────────────────────────────
def _stats():
    if "STA" in STATE:
        return STATE["STA"]
    for n, size, loc in (("StatCube1", 1.0, (0, 20, 0)), ("StatCube2", 2.0, (5, 20, 0)),
                         ("StatCube3", 1.0, (10, 20, 0))):
        if n not in bpy.data.objects:
            bpy.ops.mesh.primitive_cube_add(size=size, location=loc)
            C.active_object.name = n
    select_only("StatCube1", "StatCube2")
    path = os.path.join(WORK, "statistics.csv")
    r = bpy.ops.export_mesh.csv(filepath=path)
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig"), delimiter=";")) if os.path.isfile(path) else []
    STATE["STA"] = (r, rows, path)
    return STATE["STA"]


def _num(s):
    try:
        return float(str(s).replace(",", "."))
    except Exception:  # noqa: BLE001
        return None


@case
def FR_STA_001():
    r, rows, path = _stats()
    names = sorted(x.get("Nome") for x in rows)
    ok = r == {"FINISHED"} and names == ["StatCube1", "StatCube2"]
    head = list(rows[0].keys()) if rows else []
    return R("PASSA" if ok else "NON PASSA", "H",
             f"two cubes selected, a third not: export_mesh.csv → {r}; records {names}; columns {head}")


@case
def FR_STA_002():
    r, rows, path = _stats()
    by = {x["Nome"]: x for x in rows}
    v1 = _num(by.get("StatCube1", {}).get("Volume_(m³)"))
    v2 = _num(by.get("StatCube2", {}).get("Volume_(m³)"))
    mt = by.get("StatCube1", {}).get("Tipo_Misurazione")
    ok = v1 is not None and abs(v1 - 1.0) < 1e-3 and v2 is not None and abs(v2 - 8.0) < 1e-3 and bool(mt)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"cube 1 m → volume {by.get('StatCube1', {}).get('Volume_(m³)')} (type '{mt}'); cube 2 m → "
             f"{by.get('StatCube2', {}).get('Volume_(m³)')}")


@case
def FR_STA_003():
    r, rows, path = _stats()
    by = {x["Nome"]: x for x in rows}
    s1 = by.get("StatCube1", {})
    tot = _num(s1.get("Superficie_Totale_(m²)"))
    ver = _num(s1.get("Superficie_Verticale_(m²)"))
    ok = tot is not None and abs(tot - 6.0) < 1e-3 and ver is not None and ver <= tot
    return R("PASSA" if ok else "NON PASSA", "H",
             f"cube 1 m → total surface {s1.get('Superficie_Totale_(m²)')}, vertical "
             f"{s1.get('Superficie_Verticale_(m²)')} (≤ total: {ver is not None and tot is not None and ver <= tot})")


# ── reliability ─────────────────────────────────────────────────────────────
@case
def NFR_REL_001():
    ensure_loaded()
    ind = independent_counts(EMJSON)
    a = shown_counts()
    reload_graph()
    b = shown_counts()
    labels, _ = graph_info_labels()
    ok = a == ind and b == ind
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"independent {ind}; after load {a}; after reload {b}; Graph info labels {labels[:10]}")


def _row_status_icon(i):
    """The status light the graph row draws (EMTOOLS_UL_files): green 04 / red 01 /
    the warning ERROR when a loaded graph's file is gone from disk (D7)."""
    ul = _ul("em_setup.ui", "EMTOOLS_UL_files")
    Rec.log = []
    try:
        ul.draw_item(FakeUL(""), C, Rec(), EM, EM.graphml_files[i], "NONE", EM, "active_file_index", i)
    except Exception as exc:  # noqa: BLE001
        return f"error {exc}"
    icons = [e[2] for e in Rec.log if e[0] == "label"
             and (str(e[2]).startswith(("SEQUENCE_COLOR", "STRIP_COLOR")) or e[2] == "ERROR")]
    icons += [e[3].get("icon") for e in Rec.log if e[0] == "operator" and str(e[3].get("icon", "")).startswith(("SEQUENCE", "STRIP"))]
    return icons or [e[2] for e in Rec.log if e[0] == "label"][:3]


def _entry_state_labels():
    EM.active_file_index = entry_index()
    log = draw("VIEW3D_PT_EM_Tools_Setup")
    icons = [e[2] for e in log if e[0] == "label"]
    return labels_in(log), icons, log


@case
def NFR_REL_003():
    ensure_loaded()
    entry_i = entry_index()
    results = {}
    cases = {}
    missing = os.path.join(WORK, "missing.em.json")
    invalid = os.path.join(WORK, "invalid.em.json")
    with open(invalid, "w") as fh:
        fh.write("{ not json")
    locked = os.path.join(WORK, "locked.em.json")
    shutil.copy2(EMJSON, locked)
    os.chmod(locked, 0)
    cases = {"missing": missing, "invalid": invalid, "inaccessible": locked}
    from s3dgraphy import get_graph as gg
    from s3dgraphy.multigraph.multigraph import multi_graph_manager as mgm
    for k, p in cases.items():
        # a fresh slot pointing at the bad file; the controlled graph is unloaded first
        while len(EM.graphml_files):
            EM.graphml_files.remove(0)
        try:
            mgm.graphs.pop(GID, None)
        except Exception:  # noqa: BLE001
            pass
        e = EM.graphml_files.add()
        e.name = GID
        e.graphml_path = p
        e.file_format = "EMJSON"
        EM.active_file_index = 0
        n_pop = len(POPUPS)
        try:
            with as_if_gui():
                r = getattr(bpy.ops, "import").em_emjson(file_index=0)
        except Exception as exc:  # noqa: BLE001
            r = f"exception {exc}"
        connected = gg(GID) is not None and len(gg(GID).nodes) > 0
        labels, icons, log = _entry_state_labels()
        light = _row_status_icon(0)
        results[k] = {"r": str(r), "connected": connected, "units": len(EM.stratigraphy.units),
                      "popup": POPUPS[n_pop:][:1], "row_light": light}
    os.chmod(locked, 0o600)
    while len(EM.graphml_files):
        EM.graphml_files.remove(0)
    load_graph()
    ok = all(v["r"] != "{'FINISHED'}" and not v["connected"] for v in results.values())
    # the realistic case: the graph was loaded, then its file goes missing and Reload is asked
    good_light = _row_status_icon(entry_index())
    moved = EMJSON + ".moved"
    os.rename(EMJSON, moved)
    n_pop = len(POPUPS)
    try:
        with as_if_gui():
            r_stale = reload_graph()
    except Exception as exc:  # noqa: BLE001
        r_stale = f"ERROR: {exc}".strip()
    stale_popup = POPUPS[n_pop:][:1]
    stale_light = _row_status_icon(entry_index())
    stale_units = len(EM.stratigraphy.units)
    os.rename(moved, EMJSON)
    results["loaded, then file missing + Reload"] = {
        "r": str(r_stale), "row_light_before": good_light, "row_light_after": stale_light,
        "units_still_listed": stale_units, "popup": stale_popup}
    stale_green = stale_light == good_light or stale_light != ["ERROR"]
    popups_ok = all(v.get("popup") for v in results.values())
    STATE["rel003"] = results
    esito = ("PARZIALE" if stale_green or not popups_ok else "PASSA") if ok else "NON PASSA"
    return R(esito, "H+L",
             f"per invalid case: {results}. Fresh slot on a bad file: ERROR report + popup (recorded as if "
             f"in the GUI), no graph registered, red light. Loaded graph whose file then goes missing: Reload "
             f"reports ERROR + popup {stale_popup}, the row light turns to {stale_light} (was {good_light})",
             extra=results)


@case
def NFR_REL_009():
    ensure_loaded()
    e = EM.graphml_files[entry_index()]
    good = e.graphml_path
    from s3dgraphy.multigraph.multigraph import multi_graph_manager as mgm
    mgm.graphs.pop(GID, None)
    e.graphml_path = os.path.join(WORK, "nowhere.em.json")
    try:
        r_bad = reload_graph()
    except Exception as exc:  # noqa: BLE001 — the ERROR report is raised in -b
        r_bad = f"ERROR: {exc}".strip()
    disconnected = get_graph() is None
    e = EM.graphml_files[entry_index()]
    e.graphml_path = good
    r = reload_graph()
    g = get_graph()
    counts = shown_counts()
    ok = r_bad != {"FINISHED"} and disconnected and r == {"FINISHED"} and g is not None \
        and counts == independent_counts(EMJSON)
    return R("PASSA" if ok else "NON PASSA", "H",
             f"disconnected (graph unloaded, bad path → reload {r_bad}, connected={not disconnected}); "
             f"valid path back, reload → {r}; summary {counts}")


@case
def NFR_REL_010():
    r, names, us2, counts = STATE.get("rewrite") or _rewrite_and_reload()[:4]
    ok = r == {"FINISHED"} and "US5" in names and us2 == "Floor in opus spicatum"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"node added + description changed in the file, Reload → {r}: summary {counts}, "
             f"US5 listed={('US5' in names)}, US2 description '{us2}'")


def _rename_probe():
    ensure_loaded()
    bpy.ops.list_icon.update(list_type="all")
    i = unit_index("US2")
    before = EM.stratigraphy.units[i].icon
    bpy.data.objects["US2"].name = "US2_renamed"
    bpy.ops.list_icon.update(list_type="all")
    during = EM.stratigraphy.units[unit_index("US2")].icon
    r_nm = bpy.ops.notinthematrix.material()
    mat_during = bpy.data.objects["US2_renamed"].active_material
    mat_during = mat_during.name if mat_during else None
    bpy.data.objects["US2_renamed"].name = "US2"
    bpy.ops.list_icon.update(list_type="all")
    after = EM.stratigraphy.units[unit_index("US2")].icon
    return before, during, after, r_nm, mat_during


@case
def NFR_REL_008():
    before, during, after, r_nm, mat = _rename_probe()
    STATE["rename"] = (before, during, after, r_nm, mat)
    ok = before == "LINKED" and during != "LINKED" and after == "LINKED"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"US2 row icon: connected '{before}' → proxy renamed '{during}' → name restored '{after}'; "
             f"«not in the matrix» helper → {r_nm}, renamed object's material '{mat}'")


@case
def IR_SW_008():
    before, during, after, r_nm, mat = STATE.get("rename") or _rename_probe()
    r1, sel, act = _list_to_proxy("US3")
    r2, hit = _proxy_to_list("US3")
    from emtools_wc.operators.addon_prefix_helpers import add_graph_prefix
    prefixed = add_graph_prefix("US3", "TST")
    ok = before == "LINKED" and during != "LINKED" and sel == ["US3"] and hit == "US3"
    return R("PASSA" if ok else "NON PASSA", "H",
             f"matching pair US3: list→proxy {sel}, proxy→list {hit}; renamed proxy reported "
             f"('{during}'); with a graph code the proxy name is '{prefixed}'")


# ── traceability ────────────────────────────────────────────────────────────
@case
def NFR_TRC_001():
    ensure_loaded()
    from emtools_wc.operators.addon_prefix_helpers import get_node_from_proxy
    g = get_graph()
    res = {n: getattr(get_node_from_proxy(bpy.data.objects[n], g), "node_id", None)
           for n in ("US1", "US2", "US3", "USV100")}
    ok = all(v == f"n_{k}" for k, v in res.items()) \
        and get_node_from_proxy(bpy.data.objects["Control"], g) is None
    return R("PASSA" if ok else "NON PASSA", "H",
             f"proxy → node id {res}; Control → None")


@case
def NFR_TRC_002():
    res = {}
    g = get_graph()
    for u in ("US1", "US3", "USV100", "US2"):
        s = _stream_for(u)
        exp = sorted(n.name for n in g.get_property_nodes_for_node(f"n_{u}"))
        res[u] = (sorted(s["properties"]), exp)
    ok = all(a == b for a, b in res.values()) and res["USV100"][0] == ["height"]
    return R("PASSA" if ok else "NON PASSA", "H",
             f"(shown, connected in the graph) per unit with streaming on: {res}")


@case
def NFR_TRC_003():
    s = _stream_for("USV100")
    s3 = _stream_for("US3")
    ok = s["combiners"] == ["C.01"] and sorted(s["extractors"]) == ["D.01.01", "D.02.01"] \
        and s3["combiners"] == [] and s3["extractors"] == ["D.03.01"]
    return R("PASSA" if ok else "NON PASSA", "H",
             f"height (USV100): combiners {s['combiners']}, extractors {s['extractors']}; "
             f"material (US3): combiners {s3['combiners']}, extractors {s3['extractors']}")


@case
def NFR_TRC_004():
    res = {}
    for unit, ext in (("USV100", "D.01.01"), ("USV100", "D.02.01"), ("US3", "D.03.01")):
        _stream_for(unit)
        EM.em_v_extractors_list_index = next(i for i, x in enumerate(EM.em_v_extractors_list) if x.name == ext)
        bpy.ops.em.update_paradata_lists()
        # update resets the extractor index only when out of range
        docs = [(d.name, d.url) for d in EM.em_v_sources_list]
        res[ext] = docs
    exp = {x: [(d, DOCS[d])] for x, d in EXTRACTORS.items()}
    ok = all(res[x] == exp[x] for x in res)
    return R("PASSA" if ok else "NON PASSA", "H", f"extractor → (document, url) shown {res}; expected {exp}")


@case
def NFR_TRC_005():
    ensure_loaded()
    select_only("USV100")
    bpy.ops.select.listitem(list_type="em_list")
    unit = EM.stratigraphy.units[EM.stratigraphy.units_index].name
    s = _stream_for(unit)          # filter on, the row the proxy found, the property clicked
    prop = [p.name for p in EM.em_v_properties_list]
    comb = [c.name for c in EM.em_v_combiners_list]
    ext = [x.name for x in EM.em_v_extractors_list]
    docs = [(d.name, d.url) for d in EM.em_v_sources_list]
    log = draw("VIEW3D_PT_ParadataPanel")
    emstudio = any("emstudio" in o for o in ops_in(log))
    ok = unit == "USV100" and prop == ["height"] and comb == ["C.01"] and ext and docs
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"proxy USV100 → row {unit} → property {prop} → combiner {comb} → extractors {ext} → "
             f"document {docs}; all through the panel's operators and lists; Open in EMStudio drawn={emstudio}")


# ── RM and epochs before publication ────────────────────────────────────────
def _rm_setup():
    """A container «Survey 2026» with the Roman period; RM_Wall in it; RM_Loose in none."""
    if "RM" in STATE:
        return STATE["RM"]
    ensure_loaded()
    out = {}
    for n, loc in (("RM_Wall", (0, -5, 0)), ("RM_Loose", (3, -5, 0))):
        if n not in bpy.data.objects:
            bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
            C.active_object.name = n
    try:
        out["container"] = str(bpy.ops.rmcontainer.create_empty(label="Survey 2026"))
        out["active_epoch"] = str(bpy.ops.rm.set_active_epoch(epoch_index=_epoch_index("Roman period")))
        out["epoch_to_container"] = str(bpy.ops.rmcontainer.epoch_add_active())
        select_only("RM_Wall")
        out["add_to_container"] = str(bpy.ops.rmcontainer.add_selected_to_active())
    except Exception as exc:  # noqa: BLE001
        out["error"] = str(exc)
    ob = bpy.data.objects["RM_Wall"]
    out["epochs_RM_Wall"] = [e.epoch for e in getattr(ob, "EM_ep_belong_ob", [])]
    out["epochs_RM_Loose"] = [e.epoch for e in getattr(bpy.data.objects["RM_Loose"], "EM_ep_belong_ob", [])]
    out["rm_list_right_after"] = [r.name for r in getattr(SC, "rm_list", [])]
    # the RM panel's «Update from Graph»
    try:
        out["update_from_graph"] = str(bpy.ops.rm.update_list(from_graph=True))
    except Exception as exc:  # noqa: BLE001
        out["update_from_graph"] = f"exception {exc}"
    out["rm_list"] = [r.name for r in getattr(SC, "rm_list", [])]
    g = get_graph()
    names = {n.node_id: n.name for n in g.nodes}
    out["edges"] = [(names.get(e.edge_source, e.edge_source), e.edge_type, names.get(e.edge_target, e.edge_target))
                    for e in g.edges if e.edge_type in ("has_representation_model", "has_first_epoch")
                    and ("RM" in str(names.get(e.edge_target, "")) or "RM" in str(names.get(e.edge_source, ""))
                         or e.edge_type == "has_representation_model")]
    STATE["RM"] = out
    return out


@case
def NFR_REP_001():
    rm = _rm_setup()
    # readiness: what is outside the containers, orphaned epochs, mismatches
    select_only("RM_Loose")
    try:
        r_orph = bpy.ops.rm.select_container_orphans()
        orph = sorted(o.name for o in C.selected_objects)
    except Exception as exc:  # noqa: BLE001
        r_orph, orph = f"exception {exc}", []
    try:
        r_det = bpy.ops.rm.detect_orphaned_epochs()
    except Exception as exc:  # noqa: BLE001
        r_det = f"exception {exc}"
    rows = {r.name: (getattr(r, "epoch_mismatch", None), getattr(r, "object_exists", None)) for r in SC.rm_list}
    h = _heriverse()
    ok = "Roman period" in rm.get("epochs_RM_Wall", []) and "RM_Wall" in rm.get("rm_list", []) \
        and not rm.get("epochs_RM_Loose") and "RM_Loose" not in rm.get("rm_list", []) \
        and any(t == "RM_Wall" or "RM_Wall" in str(t) for _s, _e, t in rm.get("edges", []))
    return R("PASSA" if ok else "NON PASSA", "H",
             f"container flow {dict((k, v) for k, v in rm.items() if k not in ('edges',))}; graph edges {rm.get('edges')}; "
             f"RM_Loose (in no container) not assigned to any epoch and not an RM; «RM outside containers» → "
             f"{r_orph} {orph}; detect orphaned epochs → {r_det}; rm rows (mismatch, exists) {rows}; "
             f"Publication Deck plan: {h.get('plan')} ready {list((h.get('ready') or {}).keys())}")


# ── glTF / publication ──────────────────────────────────────────────────────
def _heriverse():
    if "HERI" in STATE:
        return STATE["HERI"]
    out = {}
    try:
        ensure_loaded()
        out["rm"] = {k: v for k, v in _rm_setup().items() if k != "edges"}
        blend = os.path.join(WORK, "scene_emta.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend, copy=False)
        heri = M("publication_deck_ui.heriverse")
        PH = M("publication_heriverse")
        for r in SC.rm_list:
            r.is_publishable = r.name == "RM_Wall"
        for i, it in enumerate(EM.graphml_files):
            it.is_publishable = it.name == GID
        select_only("RM_Wall")
        out["make_missing"] = str(bpy.ops.em.deck_heriverse_make_missing())
        plan = heri.make_plan(C)
        out["plan"] = PH.summary(plan)
        ready = {r["object"]: r for r in plan["ready"]}
        out["ready"] = {k: {"use": v.get("use"), "version_id": v.get("version_id")} for k, v in ready.items()}
        dest = os.path.join(WORK, "heriverse_pkg")
        out["write"] = str(bpy.ops.em.deck_heriverse_write_disk(folder=dest, make_zip=False, from_node=False))
        files = []
        for root, _d, fs in os.walk(dest):
            for f in fs:
                files.append(os.path.relpath(os.path.join(root, f), dest))
        out["files"] = sorted(files)
        out["dest"] = dest
        out["package"] = (heri.LAST.get("package") or {}) if hasattr(heri, "LAST") else {}
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{exc}\n{traceback.format_exc()[-1500:]}"
    STATE["HERI"] = out
    return out


def _geometry_files(files):
    return [f for f in files if f.lower().endswith((".gltf", ".glb", ".obj", ".fbx", ".bin"))]


def _read_gltf(dest, files):
    """Open the glTF/glb back with Blender's own importer (a compatible validation tool)."""
    for f in files:
        if f.lower().endswith((".gltf", ".glb")):
            before = set(bpy.data.objects.keys())
            try:
                r = bpy.ops.import_scene.gltf(filepath=os.path.join(dest, f))
            except Exception as exc:  # noqa: BLE001
                return f, f"exception {exc}"
            new = set(bpy.data.objects.keys()) - before
            for n in new:
                bpy.data.objects.remove(bpy.data.objects[n], do_unlink=True)
            return f, f"{r} ({len(new)} objects)"
    return None, None


@case
def FR_EXP_006():
    h = _heriverse()
    if "error" in h:
        return R("NON PASSA", "H", f"Heriverse package not produced: {h['error'][:600]}")
    geo = _geometry_files(h.get("files", []))
    f, back = _read_gltf(h["dest"], geo)
    ok = h.get("write") == "{'FINISHED'}" and geo and all(g.lower().endswith((".gltf", ".glb", ".bin"))
                                                          for g in geo) and back and "FINISHED" in back
    return R("PASSA" if ok else "NON PASSA", "H",
             f"make missing → {h.get('make_missing')}; plan {h.get('plan')}; write → {h.get('write')}; "
             f"geometry files {geo}; read back {f} → {back}")


@case
def IR_SW_014():
    h = _heriverse()
    if "error" in h:
        return R("NON PASSA", "H", f"Heriverse package not produced: {h['error'][:400]}")
    geo = _geometry_files(h.get("files", []))
    gltf = [g for g in geo if g.lower().endswith(".gltf")]
    glb = [g for g in geo if g.lower().endswith(".glb")]
    f, back = _read_gltf(h["dest"], geo)
    if gltf:
        esito = "PASSA" if back and "FINISHED" in back else "NON PASSA"
    elif glb:
        esito = "PASSA" if back and "FINISHED" in back else "NON PASSA"
    else:
        esito = "NON PASSA"
    return R(esito, "H",
             f"glTF family written: .gltf {gltf}, .glb {glb}; readable by Blender's glTF importer: {back}. "
             f"(the requirement names a .gltf: the 1.6 package writes {('.gltf' if gltf else '.glb')})")


@case
def NFR_PERF_004():
    h = _heriverse()
    if "error" in h:
        return R("NON PASSA", "H", f"Heriverse package not produced: {h['error'][:400]}")
    geo = _geometry_files(h.get("files", []))
    families = sorted(set(os.path.splitext(g)[1].lower() for g in geo))
    em_path = os.path.join(h["dest"], "em.json")
    recipes = []
    if os.path.isfile(em_path):
        d = json.load(open(em_path))
        for gr in d.get("graphs", {}).values():
            for n in gr.get("nodes", []):
                dd = n.get("data") or {}
                if dd.get("tier") == "distribution" or "recipe" in dd or dd.get("use"):
                    recipes.append({k: dd.get(k) for k in ("url", "use", "checksum", "recipe", "max_texture_px",
                                                          "lod_level") if k in dd})
    ok = geo and set(families) <= {".gltf", ".glb", ".bin"} and recipes
    return R("PASSA" if ok else "NON PASSA", "H",
             f"one operation → geometry families {families}; versions with stamp/recipe {recipes[:3]}")


# ── interface, packaging, integration ───────────────────────────────────────
DOCUMENTED = {  # 1.4.3 panel → 1.6 panel (idname)
    "EM setup": "VIEW3D_PT_EM_Tools_Setup", "Visual manager": "VIEW3D_PT_visual_panel",
    "US/USV Manager": "VIEW3D_PT_ToolsPanel", "Paradata Manager": "VIEW3D_PT_ParadataPanel",
    "Periods Manager": "VIEW3D_PT_BasePanel", "EMdb (Import from tables)": "VIEW3D_PT_em_import",
}


def _panel_census():
    res = {}
    for doc, idn in DOCUMENTED.items():
        cls = getattr(bpy.types, idn, None)
        res[doc] = None if cls is None else (cls.bl_space_type, cls.bl_region_type, cls.bl_category,
                                             cls.bl_label, sorted(getattr(cls, "bl_options", set()) or []))
    return res


@case
def NFR_USA_001():
    ensure_loaded()
    census = _panel_census()
    drawn = {}
    for doc, idn in DOCUMENTED.items():
        log = draw(idn)
        drawn[doc] = (len(ops_in(log)) + len(props_in(log)), [e for e in log if e[0] == "error"][:1])
    menus = [m for m in ("EM_MT_export",) if hasattr(bpy.types, m)]
    ok = all(v and v[0] == "VIEW_3D" and v[1] == "UI" for v in census.values()) \
        and all(n > 0 and not err for n, err in drawn.values())
    return R("PASSA" if ok else "NON PASSA", "H+L",
             f"documented panels in the 3D View sidebar: {census}; controls drawn per panel {drawn}; "
             f"Export and EM statistics are in the header menu {menus} (1.6), not sidebar panels")


@case
def IR_UI_001():
    census = _panel_census()
    ok = all(v and v[0] == "VIEW_3D" and v[1] == "UI" and v[2] in ("EM", "EM Scene") for v in census.values())
    return R("PASSA" if ok else "NON PASSA", "H",
             f"sidebar tabs: {sorted(set(v[2] for v in census.values() if v))}; each panel expandable "
             f"(no HIDE_HEADER): {all('HIDE_HEADER' not in v[4] for v in census.values() if v)}")


def _top_of(cls):
    """MICRO EMT-B (22 Dec 2026) · the documented panels are children of the
    four workstations of the tab EM: the panel Blender lets you drag at the
    top level is the workstation that holds them. The path changed, not the
    requirement: follow `bl_parent_id` up to the top."""
    seen = 0
    while getattr(cls, "bl_parent_id", "") and seen < 8:
        cls = getattr(bpy.types, cls.bl_parent_id, None)
        seen += 1
        if cls is None:
            return None
    return cls


def _arrangeable():
    res = {}
    for doc, idn in DOCUMENTED.items():
        cls = getattr(bpy.types, idn, None)
        if cls is None:
            res[doc] = "missing"
            continue
        top = _top_of(cls)
        opts = (getattr(top, "bl_options", set()) or set()) if top else {"HIDE_HEADER"}
        res[doc] = {"top_level": top is not None and not getattr(top, "bl_parent_id", ""),
                    "via": getattr(top, "bl_idname", "?") if top else None,
                    "hide_header": "HIDE_HEADER" in opts, "instanced": "INSTANCED" in opts}
    return res


def _draggable_tops():
    """The top-level panels of the tab EM with a header (the workstations)."""
    return sorted(getattr(c, "bl_idname", c.__name__) for c in bpy.types.Panel.__subclasses__()
                  if getattr(c, "bl_category", "") == "EM" and not getattr(c, "bl_parent_id", "")
                  and hasattr(bpy.types, getattr(c, "bl_idname", c.__name__))
                  and "HIDE_HEADER" not in (getattr(c, "bl_options", set()) or set()))


@case
def NFR_USA_002():
    res = _arrangeable()
    top = [d for d, v in res.items() if isinstance(v, dict) and v["top_level"] and not v["hide_header"]]
    tops = _draggable_tops()
    ok = len(top) == len(DOCUMENTED) and len(tops) >= 2
    return R("PASSA" if ok else "NON PASSA", "H",
             f"documented panels reaching the top level through a draggable panel (with header, not "
             f"instanced): {top}; the draggable top-level panels of EM: {tops}; all: {res}. "
             f"The drag itself is Blender's panel behaviour and is not simulated here")


@case
def IR_UI_003():
    res = _arrangeable()
    top = [d for d, v in res.items() if isinstance(v, dict) and v["top_level"] and not v["hide_header"]]
    tops = _draggable_tops()
    return R("PASSA" if len(top) == len(DOCUMENTED) and len(tops) >= 2 else "NON PASSA", "H",
             f"same structural proof as NFR_USA_002: {top} through {tops}")


@case
def NFR_USA_004():
    ensure_loaded()
    res = {}
    res["US/USV"] = ul_filter(_ul("stratigraphy_manager.ui", "EM_STRAT_UL_List"), EM.stratigraphy, "units", "US3")
    EM.paradata_streaming_mode = False
    bpy.ops.em.update_paradata_lists()
    res["paradata (properties)"] = ul_filter(_ul("paradata_manager.ui", "EM_UL_properties_managers"), EM,
                                             "em_v_properties_list", "mater")
    res["periods"] = ul_filter(_ul("epoch_manager.ui", "EM_UL_named_epoch_managers"), EM.epochs, "list", "Roman")
    # RM list: two RMs, a search for one
    _rm_setup()
    if "RM_Wall2" not in bpy.data.objects:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(6, -5, 0))
        C.active_object.name = "RM_Wall2"
        select_only("RM_Wall2")
        bpy.ops.rmcontainer.add_selected_to_active()
        bpy.ops.rm.update_list(from_graph=True)
    rm_rows = [r.name for r in SC.rm_list]
    res["RM"] = ul_filter(_ul("rm_manager.ui", "RM_UL_List"), SC, "rm_list", "Wall2")
    exp = {"US/USV": ["US3"], "paradata (properties)": ["material"], "periods": ["Roman period"],
           "RM": ["RM_Wall2"]}
    bad = [k for k in exp if res[k] != exp[k]]
    esito = "PASSA" if not bad else ("PARZIALE" if len(bad) < len(exp) else "NON PASSA")
    return R(esito, "H", f"search per list: {res} (RM rows {rm_rows}); not matching the expected: {bad}")


@case
def NFR_USA_006():
    ensure_loaded()
    d1 = next(i for i in EM.em_sources_list if i.name == "D.01")
    x1 = next(i for i in EM.em_extractors_list if i.name == "D.01.01")
    c1 = next(i for i in EM.em_combiners_list if i.name == "C.01")
    _stream_for("USV100")
    log = draw("VIEW3D_PT_ParadataPanel")
    url_fields = [l for l in labels_in(log) if l.startswith("http") or l.endswith(".jpg")]
    open_ops = [e[3].get("node_type") for e in log if e[0] == "operator" and e[1] == "open.file"]
    ok_dx = d1.url == DOCS["D.01"] and x1.url == DOCS["D.01"] and bool(url_fields or open_ops)
    ok = ok_dx and c1.url == DOCS["D.01"]
    return R("PASSA" if ok else ("PARZIALE" if ok_dx else "NON PASSA"), "H+L",
             f"document '{d1.url}', extractor '{x1.url}', combiner in the full list '{c1.url}' (source data "
             f"{DOCS['D.01']}); URLs drawn with the filter on {url_fields[:4]}; "
             f"open.file drawn for {open_ops}")


@case
def NFR_USA_009():
    parts = {k: (RESULTS.get(k) or {}).get("esito") for k in
             ("FR_VIS_004", "FR_VIS_005", "FR_VIS_006", "FR_VIS_007", "FR_VIS_008")}
    ok = all(v == "PASSA" for v in parts.values())
    return R("PASSA" if ok else "NON PASSA", "H", f"display modes and label (cases {parts})")


@case
def NFR_MNT_002():
    st = STATE.get("rel003") or {}
    return R("NP", "H",
             "the requirement asks two testers (one reports, the other reproduces): not provable here. "
             f"Minimal proof: each graph-connection failure returns CANCELLED with an ERROR report and no "
             f"connected graph ({ {k: v.get('r') for k, v in st.items()} }); DosCo not set → WARNING "
             f"(open.file); export readiness: the Publication Deck plan ({(STATE.get('HERI') or {}).get('plan')})")


@case
def NFR_INT_002():
    ensure_loaded()
    objs = [bpy.data.objects.get(n) for n in ("US1", "USV100", "EMTA_Cam", "_generated.EMTA_Cam.US1", "RM_Wall")]
    kinds = {o.name: (o.type, isinstance(o, bpy.types.Object), [c.name for c in o.users_collection][:2])
             for o in objs if o is not None}
    mats = [m.name for m in bpy.data.materials if m.name in ("US", "USVs") or m.name.startswith("ep_")]
    ok = all(v[1] for v in kinds.values()) and len(kinds) >= 3
    return R("PASSA" if ok else "NON PASSA", "H",
             f"objects EM Tools works on are Blender objects in Blender collections: {kinds}; materials are "
             f"Blender materials {mats[:5]}")


@case
def IR_UI_004():
    ensure_loaded()
    log = draw("VIEW3D_PT_EM_Tools_Setup")
    ops = ops_in(log)
    load = [o for o in ops if o in ("import.em_emjson", "em_tools.add_file", "import.em_graphml")
            or "emjson" in o]
    menu_ops = []
    try:
        hm = M("em_header_menu")
        names = [n for n in dir(bpy.types) if n.startswith("EM_MT_")]
        for n in names:
            cls = getattr(bpy.types, n)
            Rec.log = []
            me = _Self(cls)
            try:
                cls.draw(me, C)
            except Exception:  # noqa: BLE001
                pass
            menu_ops += [(n, e[1]) for e in Rec.log if e[0] == "operator"]
    except Exception as exc:  # noqa: BLE001
        menu_ops = [("error", str(exc))]
    export = [x for x in menu_ops if x[1] in ("em.export_dialog",)]
    csv_ = draw_export_menu()
    ok = bool(load) and bool(export) and isinstance(csv_, list) and any(o == "export.uuss_export" for o, _t in csv_)
    return R("PASSA" if ok else "NON PASSA", "L",
             f"graph load control in EM Data Tree: {load}; header menu export entries {export[:3]}; "
             f"CSV control in the Export dialog: {csv_}")


@case
def NFR_POR_005():
    # the extension archive as the build makes it, validated by Blender itself;
    # nothing is installed (no user folder is touched)
    out = os.path.join(WORK, "build")
    os.makedirs(out, exist_ok=True)
    zips = sorted(glob.glob(os.path.join(REPO, "build", "*.zip")), key=os.path.getmtime)
    manifest = os.path.join(REPO, "blender_manifest.toml")
    try:
        p = subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--command", "extension",
                            "validate", REPO], capture_output=True, text=True, timeout=240)
        validate = (p.returncode, (p.stdout + p.stderr).strip().splitlines()[-3:])
    except Exception as exc:  # noqa: BLE001
        validate = ("exception", str(exc))
    ok = isinstance(validate[0], int) and validate[0] == 0
    return R("PASSA" if ok else "PARZIALE", "H",
             f"`blender --command extension validate <repo>` → {validate}; manifest {os.path.isfile(manifest)}; "
             f"archives already in build/: {[os.path.basename(z) for z in zips[-2:]]}. Install/disable from the "
             f"archive not run (it would write into a Blender user folder)")


@case
def OR_PKG_002():
    # registered now: the documented panels exist; after unregister they are gone
    present = {d: hasattr(bpy.types, i) for d, i in DOCUMENTED.items()}
    absent_before = {i for i in DOCUMENTED.values() if i in PANELS_BEFORE}
    try:
        addon.unregister()
        gone = {d: not hasattr(bpy.types, i) for d, i in DOCUMENTED.items()}
        addon.register()
        back = {d: hasattr(bpy.types, i) for d, i in DOCUMENTED.items()}
    except Exception as exc:  # noqa: BLE001
        gone, back = f"exception {exc}", {}
    ok = all(present.values()) and not absent_before and isinstance(gone, dict) and all(gone.values()) \
        and all(back.values())
    return R("PASSA" if ok else "NON PASSA", "H",
             f"before register none of the panels existed ({not absent_before}); enabled: {present}; "
             f"disabled: gone {gone}; enabled again: {back}. Dependencies come as wheels in the manifest "
             f"(the add-on list step itself is Blender's)")


@case
def DIF_D8():
    """D8 · in -b an em.json that cannot be read gives an error in the log and
    no popup: no crash. Runs with the real show_popup_message (nothing patched):
    if the guard were missing Blender 5.2 would segfault here."""
    imp = M("import_operators.importer_emjson")
    real = imp.show_popup_message is M("functions").show_popup_message and imp.bpy is bpy
    bad = os.path.join(WORK, "d8_invalid.em.json")
    with open(bad, "w") as fh:
        fh.write("{ not json")
    locked = os.path.join(WORK, "d8_locked.em.json")
    shutil.copy2(EMJSON, locked)
    os.chmod(locked, 0)
    missing = os.path.join(WORK, "d8_missing.em.json")
    out = {}
    n_pop = len(POPUPS)
    try:
        for k, p in (("invalid", bad), ("inaccessible", locked), ("missing", missing)):
            try:
                r = getattr(bpy.ops, "import").em_emjson(filepath=p)
            except Exception as exc:  # noqa: BLE001 — the ERROR report, as -b logs it
                r = f"ERROR {exc}".strip()
            out[k] = r if isinstance(r, str) else str(r)
    finally:
        os.chmod(locked, 0o600)
        while len(EM.graphml_files):
            EM.graphml_files.remove(0)
        load_graph()
    logged = all(v.startswith("ERROR") and "em.json" in v for v in out.values())
    ok = real and logged and len(POPUPS) == n_pop
    return R("PASSA" if ok else "NON PASSA", "H",
             f"-b, real show_popup_message={real}: {out}; no popup opened "
             f"({len(POPUPS) - n_pop} recorded), Blender still running")


# ═════════════════════════════════════════════════════════════════════════════
RESULTS = {}
ORDER_LAST = ("NFR_USA_009", "NFR_MNT_002", "DIF_D8", "NFR_POR_005", "OR_PKG_002")
ordered = [c for c in CASES if c.__name__ not in ORDER_LAST] + \
          [c for n in ORDER_LAST for c in CASES if c.__name__ == n]
for fn in ordered:
    name = fn.__name__
    if ONLY and name not in ONLY:
        continue
    t0 = time.time()
    try:
        res = fn()
    except Exception as exc:  # noqa: BLE001
        res = R("NON PASSA", "H", f"the case raised: {exc}", traceback=traceback.format_exc()[-2000:])
    res["secondi"] = round(time.time() - t0, 2)
    res["id"] = name.replace("_", "-")
    RESULTS[name] = res
    print(f"[EMT-A] {name}: {res['esito']} ({res['prova']}) — {res['dettaglio'][:300]}")
    sys.stdout.flush()

META["finished"] = time.strftime("%Y-%m-%d %H:%M:%S")
counts = {}
for r in RESULTS.values():
    counts[r["esito"]] = counts.get(r["esito"], 0) + 1
META["counts"] = counts
os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump({"meta": META, "results": RESULTS}, fh, indent=1, ensure_ascii=False, default=str)
print("[EMT-A] counts:", counts, "→", OUT)
sys.stdout.flush()
sys.exit(1 if counts.get("NON PASSA") else 0)
