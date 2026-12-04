"""Headless smoke · MICRO-PX8, the Basilica's proxies from Blender to EMStudio,
on a COPY (never OneDrive):

    PX8_EMJSON=/tmp/px8/B/06_EM/Basilica.em.json \\
    "/Applications/Blender 520.app/Contents/MacOS/Blender" -b --python-use-system-env \\
        --python-exit-code 1 /tmp/px8/B/06_EM/Basilica_EM_512_20260904_test_eman.blend \\
        --python ~/Documents/GitHub/EM-blender-tools/tests/blender_smoke_px8_proxies.py

The .blend names its graph by a Windows path (``C:\\Users\\Utente\\…``): first
that path is shown to be no place to write; then the row is pointed at the
copy and loaded. Proxies are written into a temporary folder beside a copy of
the em.json, never beside the original.

(1) the graph code wins: ``A4`` / ``Cn3`` are models of millions of vertices,
``BSL.A4`` / ``BSL.Cn3`` their proxies; (2) a name with a space at its end
(``BSL.408994 ``) is a proxy — since MICRO-PX10 its space is trimmed at the
load, and the files go under the graph's code (``proxies/BSL/``); (3) a proxy in a collection excluded from the
view layer (``BSL.USM2``) is written, the collections stay as they were;
(4) «Send to EMStudio» writes the selected proxies and broadcasts
``proxies_sent`` with url, digest and size (a stand-in for the sidecar's
server catches the frame).
"""
import hashlib
import importlib
import json
import os
import shutil
import sys
import tempfile

import bpy

FAILURES = []


def check(label, condition, detail=""):
    print(f"[SMOKE] {'PASS' if condition else 'FAIL'}: {label} {detail}")
    if not condition:
        FAILURES.append(label)


names = [n for n in sys.modules if n.endswith(".graph_origins") and n.startswith("bl_ext.")]
PKG = names[0].rsplit(".graph_origins", 1)[0]
pf = importlib.import_module(PKG + ".sync_manager.project_files")
ops = importlib.import_module(PKG + ".sync_manager.operators")

SRC = os.environ.get("PX8_EMJSON", "/tmp/px8/B/06_EM/Basilica.em.json")
TMP = tempfile.mkdtemp(prefix="px8-smoke-")
EMJ = os.path.join(TMP, "Basilica.em.json")
shutil.copy2(SRC, EMJ)

em = bpy.context.scene.em_tools
row = em.graphml_files[0]
em.active_file_index = 0

# ── (0) a Windows path is no place ────────────────────────────────────────
row.graphml_path = r"C:\Users\Utente\OneDrive - CNR\06_EM\Basilica.em.json"
if hasattr(row, "origin_path"):
    row.origin_path = row.graphml_path
check("a Windows em.json path is no place to write", pf.folders_here(bpy.context) is None)
check("…and it is said", "not on this computer" in pf.no_place_line(bpy.context),
      pf.no_place_line(bpy.context))

row.graphml_path = EMJ
if hasattr(row, "origin_path"):
    row.origin_path = EMJ
r = getattr(bpy.ops, "import").em_emjson(file_index=0)
check("the copy loads", r == {"FINISHED"}, str(r))
from s3dgraphy import get_graph  # noqa: E402
graph = get_graph(row.name)
where = pf.folders_here(bpy.context)
check("proxies beside the copy", where is not None
      and os.path.normpath(where["proxies"]) == os.path.join(TMP, "proxies"), str(where))

# ── (1)(2) who is whose proxy ─────────────────────────────────────────────
targets = pf.proxy_targets(bpy.context, graph, selected_only=False)
by_unit = {u: o.name for o, u, _ in targets}
check("A4 → BSL.A4 (not the 3.7 M model)", by_unit.get("A4") == "BSL.A4", str(by_unit.get("A4")))
check("Cn3 → BSL.Cn3", by_unit.get("Cn3") == "BSL.Cn3", str(by_unit.get("Cn3")))
# MICRO-PX10 · the space at the end of the name is a typo: gone at the load
check("408994 → 'BSL.408994' (its space trimmed at the load)", by_unit.get("408994") == "BSL.408994",
      repr(by_unit.get("408994")))
print("[SMOKE] targets:", len(targets))

# ── (3) a proxy outside the view layer ────────────────────────────────────
pick = [t for t in targets if t[1] in ("USM2", "A4", "408994")]
outside = [o.name for o, _, _ in pick if o.name not in bpy.context.view_layer.objects]
check("USM2 is outside the view layer", "BSL.USM2" in outside, str(outside))
before = {o.name: tuple(c.name for c in o.users_collection) for o, _, _ in pick}
out = pf.write_proxies(bpy.context, graph, pick)
check("the three written", sorted(out["written"]) == ["408994", "A4", "USM2"],
      f"{out['written']} failed {out['failed']}")
after = {o.name: tuple(c.name for c in o.users_collection) for o, _, _ in pick}
check("collections as they were", before == after)
# MICRO-PX10 · under the graph's code
a4 = os.path.join(where["proxies"], "BSL", "A4.glb")
check("A4.glb is a proxy's size", os.path.isfile(a4) and os.path.getsize(a4) < 100_000,
      str(os.path.getsize(a4) if os.path.isfile(a4) else None))

# ── (4) «Send to EMStudio» ────────────────────────────────────────────────
class FakeServer:
    running = True
    frames = []

    def broadcast(self, text):
        self.frames.append(json.loads(text))

    def client_count(self):
        return 1


fake = FakeServer()
saved = ops._server
ops._server = fake
try:
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    obj = bpy.data.objects["BSL.Cn3"]
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    check("Send to EMStudio is offered", bpy.ops.em.proxies_send_to_emstudio.poll())
    r = bpy.ops.em.proxies_send_to_emstudio()
    check("Send to EMStudio", r == {"FINISHED"}, str(r))
finally:
    ops._server = saved
frame = fake.frames[-1] if fake.frames else {}
check("one proxies_sent frame", frame.get("type") == "proxies_sent", str(frame.get("type")))
items = (frame.get("payload") or {}).get("items") or []
cn3 = os.path.join(where["proxies"], "BSL", "Cn3.glb")
digest = "sha256:" + hashlib.sha256(open(cn3, "rb").read()).hexdigest() if os.path.isfile(cn3) else ""
check("…naming Cn3 with its url, digest and size",
      len(items) == 1 and items[0]["url"] == "proxies/BSL/Cn3.glb" and items[0]["checksum"] == digest
      and items[0]["size_bytes"] == os.path.getsize(cn3), json.dumps(items)[:300])
check("…and the em.json and graph", (frame.get("payload") or {}).get("emjson") == EMJ
      and frame.get("graph_id") == row.name, json.dumps(frame.get("payload", {}))[:200])

print("[SMOKE] temporary project:", TMP)
print("[SMOKE] RESULT:", "ALL PASS" if not FAILURES else f"FAILED {FAILURES}")
shutil.rmtree(TMP, ignore_errors=True)
sys.stdout.flush()
sys.exit(0 if not FAILURES else 1)
