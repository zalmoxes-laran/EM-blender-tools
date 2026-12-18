"""Headless smoke · MICRO-PT59 (s3Dgraphy#47): a deletion made in Blender
reaches EMStudio stamped, and EMStudio applies it.

    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --factory-startup \\
        --python-exit-code 1 \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_smoke_pt59_stamped_removals.py

Since EMStudio 9f97dd5a a `remove_edge` / `remove_node` without a clock is
refused («unstamped removal: stamp it first — nothing was written»), and an
`add_edge` without one is born there without `created_at`. EM Tools sends to
the Sidecar (the PORT: `sync_bridge/ws_server.py`, EMStudio connected to this
Blender) through ONE door, `sync_manager/operators.py::emit_op`. This smoke
runs the real producers of the add-on through it, with the Sidecar replaced
by a recorder (no socket, no room, nothing of the user's opened or saved):

  (A) «Sync the scene…» / Withdraw / georef-on-save — `scene_sync.to_the_room`
      around a node deletion: its edges go as `remove_edge`, then
      `remove_node` (`section_delta_ops`, built WITHOUT a clock);
  (B) «Remove link» of the unit images — `unit_images.blender._emit_removed`
      (a store-verb `delete_edge`, nested edge);
  (C) EM scripting — `em_scripting.core.wire_ops` of a delta that removes a
      relation and adds one (it drops the transaction's `ts`);
  (D) a new edge — `unit_images.blender._emit` (nested `add_edge`) and the
      flat shape of `us_helpers.create_us_node`.

Every broadcast body must carry a millisecond `ts` (`now_op_iso`, the
clock of EMStudio's `nowOpIso`). Then `tests/pt59_apply_on_emstudio.mjs` hands
the bodies to EMStudio's own `hub.opsForLocalChange` + `crdt.applyOp` (read
only, bundled with its esbuild): all applied, the live graph equal to
Blender's, every new edge with `created_at`; and the same bodies without
`ts` refused — the proof the check can fail.

Uses the add-on of THIS working copy and the s3dgraphy wheel it bundles
(`wheels/cp313`), as `tests/blender_regression_baseline_srs.py`. Scratch:
``$EMT_PT59_WORK`` or ``/tmp/emt-pt59/run``. Needs `node` and an EMStudio
checkout (``$EMSTUDIO_DIR``, default ~/Documents/GitHub/EMStudio); without
them part (2) says SKIP and the exit code reflects part (1) only.
"""

import glob
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

import bpy  # noqa: F401 — Blender, headless

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.environ.get("EMT_PT59_WORK", "/tmp/emt-pt59/run")
EMSTUDIO = os.environ.get("EMSTUDIO_DIR", os.path.expanduser("~/Documents/GitHub/EMStudio"))
FAILURES = []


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


def M(name):
    return importlib.import_module("emtools_wc." + name)


ops = M("sync_manager.operators")
ss = M("sync_manager.scene_sync")
core = M("em_scripting.core")
images = M("unit_images.blender")
SESSION = M("sync_manager.room_session").SESSION


class Recorder:
    """The Sidecar's `WsServer` as far as `emit_op` uses it."""
    running = True

    def __init__(self):
        self.sent = []

    def broadcast(self, text):
        self.sent.append(json.loads(text))


rec = Recorder()
ops._server = rec
check("no room: only the port is spoken to", not (SESSION.joined or SESSION.seated))

# ── a small graph, the same on both ends before the gestures ───────────────
g = Graph(graph_id="pt59")
for i in (1, 2, 3, 4):
    g.add_node(StratigraphicUnit(f"US{i}", f"US{i}", f"unit {i}"))
g.add_edge("e12", "US1", "US2", "is_after")
g.add_edge("e23", "US2", "US3", "is_after")
g.add_edge("e13", "US1", "US3", "is_after")
g.add_edge("e14", "US1", "US4", "is_after")
before = ss._section(g)

# (A) a node deleted, sent by the scene's delta (its edges first)
ss.to_the_room(g, lambda graph: graph.remove_node("US3"))
n_a = len(rec.sent)
# (B) «Remove link»: the edge goes here, then `_emit_removed`
gone = [e for e in g.edges if e.edge_id == "e12"]
g.remove_edge("e12")
images._emit_removed(gone)
n_b = len(rec.sent)
# (C) EM scripting: a relation removed and one added, as `after_apply` sends them
from s3dgraphy.contract import Delta  # noqa: E402
d = Delta()
d.remove_edge("e14")
d.edges.append({"id": "e24", "source": "US2", "edge_type": "is_after", "target": "US4"})
d.ops[0]["ts"] = "2026-01-01T00:00:00Z"   # the transaction's clock: wire_ops drops it
g.remove_edge("e14")
g.add_edge("e24", "US2", "US4", "is_after")
for op in core.wire_ops(d):
    ops.emit_op(op)
n_c = len(rec.sent)
# (D) new edges: nested (unit images) and flat (create_us_node)
g.add_edge("e41", "US4", "US1", "is_before")
images._emit([], [g.find_edge_by_id("e41")])
g.add_edge("e21", "US2", "US1", "is_before")
ops.emit_op({"type": "op", "op": "add_edge", "edge": {
    "id": "e21", "source": "US2", "target": "US1", "edge_type": "is_before"}})

# ── (1) what left: every body stamped, to the millisecond ──────────────────
payloads = [m.get("payload") or {} for m in rec.sent if m.get("type") == "op"]
kinds = [p.get("op") for p in payloads]
print(f"[SMOKE] sent: {kinds}")
check("(A) the deletion sends its edges, then the node",
      kinds[:n_a] == ["remove_edge", "remove_edge", "remove_node"], str(kinds[:n_a]))
check("(B) «Remove link» sends one remove_edge", kinds[n_a:n_b] == ["remove_edge"])
check("(C) EM scripting sends add_edge + remove_edge",
      sorted(kinds[n_b:n_c]) == ["add_edge", "remove_edge"], str(kinds[n_b:n_c]))
check("(D) two add_edge", kinds[n_c:] == ["add_edge", "add_edge"], str(kinds[n_c:]))
MS = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
unstamped = [p for p in payloads if not MS.match(str(p.get("ts") or ""))]
check("every op leaves with a millisecond ts", not unstamped, json.dumps(unstamped)[:300])
check("(C) the transaction's old clock is not what leaves",
      all(p.get("ts") != "2026-01-01T00:00:00Z" for p in payloads))
check("the clocks do not go backwards",
      [p["ts"] for p in payloads] == sorted(p["ts"] for p in payloads))

# ── (2) what EMStudio does with them ─────────────────────────────────────────
after = ss._section(g)
live_nodes = sorted(n["id"] for n in after.get("nodes") or [])
live_edges = sorted(f"{e['source']}|{e['edge_type']}|{e['target']}" for e in after.get("edges") or [])
capture = os.path.join(WORK, "capture.json")
with open(capture, "w", encoding="utf-8") as fh:
    json.dump({"before": before, "payloads": payloads}, fh, ensure_ascii=False, indent=1)
node = shutil.which("node")
script = os.path.join(REPO, "tests", "pt59_apply_on_emstudio.mjs")
if not node or not os.path.isdir(os.path.join(EMSTUDIO, "frontend", "node_modules", "esbuild")):
    print(f"[SMOKE] SKIP (2): node={node!r}, EMStudio esbuild under {EMSTUDIO}")
else:
    run = subprocess.run([node, script, capture, EMSTUDIO], capture_output=True, text=True,
                         timeout=120)
    if not check("EMStudio's applier ran", run.returncode == 0, run.stderr[-800:]):
        out = None
    else:
        out = json.loads(run.stdout.strip().splitlines()[-1])
    if out:
        with open(os.path.join(WORK, "emstudio_answers.json"), "w", encoding="utf-8") as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
        st, un = out["stamped"], out["unstamped"]
        refused = [a for a in st["answers"] if not a["applied"]]
        check("EMStudio applies every op as sent", not refused, json.dumps(refused))
        check("EMStudio's live nodes = Blender's", st["nodes"] == live_nodes,
              f"{st['nodes']} vs {live_nodes}")
        check("EMStudio's live edges = Blender's", st["edges"] == live_edges,
              f"{st['edges']} vs {live_edges}")
        check("every new edge is born with created_at in EMStudio",
              all(st["created_at"].get(e) for e in ("e24", "e41", "e21")),
              json.dumps(st["created_at"]))
        removals = [a for a in un["answers"] if a["op"] in ("remove_edge", "remove_node")]
        check("without ts, every removal is refused (the check can fail)",
              removals and all(not a["applied"] and a["reason"] == out["unstamped_reason"]
                               for a in removals), json.dumps(removals)[:400])
        check("without ts, US3 would stay alive in EMStudio", "US3" in un["nodes"])
        check("without ts, a new edge has no created_at",
              not any(un["created_at"].get(e) for e in ("e24", "e41", "e21")))

print(f"[SMOKE] {'ALL PASS' if not FAILURES else 'FAILURES: ' + ', '.join(FAILURES)}")
sys.exit(1 if FAILURES else 0)
