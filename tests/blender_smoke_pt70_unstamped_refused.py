"""Headless smoke · MICRO-PT70 (E.D., 18 Dec 2026; s3Dgraphy#47 on the
receiving end): EM Tools refuses a removal that arrives without a clock.

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python-exit-code 1 \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_smoke_pt70_unstamped_refused.py

What arrives from EMStudio (the Sidecar) or a room goes through
`sync_manager/operators.py::_apply_op` → `_apply_wire_op`. Until PT70 a
`remove_node` / `remove_edge` without `ts` was applied to the live graph with
`graph.remove_node` / `graph.remove_edge`; now it is refused with EMStudio's
words («unstamped removal: stamp it first — nothing was written»), said with
`rifiuto()` (the console, the panel's feed `RIFIUTI`, the status bar), and the
graph is left as it was. `update_field` is unchanged (the same rule as #47).
The same removals WITH a clock are applied — the proof the check can pass.

Uses the add-on of THIS working copy and the s3dgraphy wheel it bundles
(`wheels/cp313`), as the PT59 smoke. Scratch: ``$EMT_PT70_WORK`` or
``/tmp/emt-pt70/run``. Nothing of the user's is opened or saved; no socket.
"""

import glob
import importlib
import os
import shutil
import sys
import zipfile

import bpy

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("EMT_PT70_WORK", "/tmp/emt-pt70/run")
FAILURES = []
PHRASE = "unstamped removal: stamp it first — nothing was written"


def check(label, condition, detail=""):
    print(f"[SMOKE] {'PASS' if condition else 'FAIL'}: {label} {detail}")
    if not condition:
        FAILURES.append(label)
    return condition


shutil.rmtree(WORK, ignore_errors=True)   # our own scratch folder only
SITE, PKG = os.path.join(WORK, "site"), os.path.join(WORK, "pkg")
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
from s3dgraphy.graph import Graph  # noqa: E402
from s3dgraphy.nodes.stratigraphic_node import StratigraphicUnit  # noqa: E402

print(f"[SMOKE] s3dgraphy {getattr(s3dgraphy, '__version__', '?')} from {s3dgraphy.__file__}")
addon = importlib.import_module("emtools_wc")
addon.register()
ops = importlib.import_module("emtools_wc.sync_manager.operators")

g = Graph(graph_id="pt70")
for i in (1, 2, 3):
    g.add_node(StratigraphicUnit(f"US{i}", f"US{i}", f"unit {i}"))
g.add_edge("e12", "US1", "US2", "is_after")
g.add_edge("e23", "US2", "US3", "is_after")
ctx = bpy.context
TS = "2026-12-18T21:00:00.123Z"


def edges():
    return sorted(e.edge_id for e in g.edges)


def newest():
    return ops.RIFIUTI[0]["frase"] if ops.RIFIUTI else ""


check("the words are EMStudio's", getattr(ops, "UNSTAMPED_REMOVAL", None) == PHRASE)

# ── without a clock: refused, said, nothing written ────────────────────────
cases = [
    ("remove_node", {"op": "remove_node", "id": "US3", "author": "EMStudio"}, "US3"),
    ("remove_edge by id", {"op": "remove_edge", "id": "e12"}, "e12"),
    ("remove_edge by its ends", {"op": "remove_edge", "source": "US2", "edge_type": "is_after", "target": "US3"},
     "US2 is_after US3"),
    ("delete_node (a store's verb)", {"op": "delete_node", "id": "US2"}, "US2"),
    ("delete_edge (nested)", {"op": "delete_edge", "edge": {"id": "e23", "source": "US2", "target": "US3",
                                                            "edge_type": "is_after"}}, "e23"),
]
for label, op, what in cases:
    n = len(ops.RIFIUTI)
    ops._apply_op(dict(op), ctx, g)
    check(f"{label} without ts: refused", len(ops.RIFIUTI) == n + 1, newest())
    check(f"…said with EMStudio's words, naming {what}", PHRASE in newest() and what in newest(), newest())
    check("…the graph as it was", edges() == ["e12", "e23"]
          and all(g.find_node_by_id(f"US{i}") is not None for i in (1, 2, 3)), str(edges()))

# ── update_field without a clock: unchanged (applied, as before) ───────────
n = len(ops.RIFIUTI)
ops._apply_op({"op": "update_field", "node_id": "US1", "field": "description", "value": "changed"}, ctx, g)
check("update_field without ts: applied as before, nothing refused",
      g.find_node_by_id("US1").description == "changed" and len(ops.RIFIUTI) == n, g.find_node_by_id("US1").description)

# ── with a clock: applied ───────────────────────────────────────────────────
n = len(ops.RIFIUTI)
ops._apply_op({"op": "remove_edge", "id": "e12", "ts": TS}, ctx, g)
check("remove_edge with ts: applied", edges() == ["e23"], str(edges()))
ops._apply_op({"op": "remove_edge", "source": "US2", "edge_type": "is_after", "target": "US3", "ts": TS}, ctx, g)
check("remove_edge by its ends with ts: applied", edges() == [], str(edges()))
ops._apply_op({"op": "delete_node", "id": "US3", "ts": TS}, ctx, g)
check("delete_node with ts: applied", g.find_node_by_id("US3") is None)
check("…and nothing refused", len(ops.RIFIUTI) == n, newest())

print(f"[SMOKE] {'ALL PASS' if not FAILURES else 'FAILURES: ' + ', '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
