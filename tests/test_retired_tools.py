"""The registry of the retired tools (PX4 § C.0; MICRO EMT-B, 22 Dec 2026).

The registry is the living table of the slimming down in code. These proofs
read it outside Blender and fence what the mechanism promises:

* every entry has two texts (English and Italian), an EMStudio tool and a
  link to the EMStudio manual;
* no retired operator is called by a live panel (a button that leads to a
  tool that says no, or to a tool that is not there any more);
* a ``removed`` tool's code is in ``_dead_code/`` and its operators are
  registered by nobody; a ``disabled`` tool's operators are registered and
  their ``poll`` says no.
"""

import importlib.util
import pathlib
import re
import sys

import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent
_ESCLUSI = ("__pycache__", ".venv", "build/", "tests/", "wheels/", "_dead_code/")


def _load():
    spec = importlib.util.spec_from_file_location("_retired_tools_t", _REPO / "retired_tools.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_retired_tools_t"] = mod
    spec.loader.exec_module(mod)
    return mod


RT = _load()


def _live_sources():
    for f in sorted(_REPO.rglob("*.py")):
        rel = str(f.relative_to(_REPO))
        if any(x in rel for x in _ESCLUSI):
            continue
        yield rel, f.read_text(errors="replace")


def _strip_comments(text):
    """Code without comments and docstrings (the haystack rule of
    test_ux_panels_layout: a comment that NAMES a retired operator to say why
    it left is honest, not a call)."""
    out, inside = [], False
    for line in text.splitlines():
        s = line.strip()
        if inside:
            if s.endswith('"""'):
                inside = False
            continue
        if s.startswith("#"):
            continue
        if s.startswith('"""'):
            if not (len(s) > 6 and s.endswith('"""')):
                inside = True
            continue
        out.append(line)
    return "\n".join(out)


def test_the_registry_has_the_three_tools_of_EMT_B():
    keys = {r.key: r.state for r in RT.REGISTRY}
    assert keys == {"proxy_box": RT.REMOVED, "surface_areas": RT.REMOVED,
                    "shelf": RT.DISABLED}, keys


@pytest.mark.parametrize("r", RT.REGISTRY, ids=lambda r: r.key)
def test_every_entry_has_two_texts_a_tool_and_a_link(r):
    assert r.text_en.strip() and r.text_it.strip()
    assert r.text_en != r.text_it, "the Italian is not a copy of the English"
    assert r.text_en.startswith("Now in EMStudio"), r.text_en[:40]
    assert r.text_it.startswith("Ora si fa in EMStudio"), r.text_it[:40]
    assert "▸" in r.emstudio_tool, r.emstudio_tool
    assert r.emstudio_doc.startswith(RT.EMSTUDIO_DOC) and r.emstudio_doc.endswith(".html")
    assert r.panels and r.operators
    assert r.box_in in ("EM_PT_ws_graph_time", "EM_PT_ws_model_workshop",
                        "EM_PT_ws_refinement", "EM_PT_ws_exchange")
    assert r.state in (RT.DISABLED, RT.REMOVED) and r.gone_in


@pytest.mark.parametrize("r", RT.REGISTRY, ids=lambda r: r.key)
def test_the_manual_page_exists_in_EMStudio_doc_when_the_repo_is_beside(r):
    doc = _REPO.parent / "EMStudio-doc" / "docs"
    if not doc.is_dir():
        pytest.skip("EMStudio-doc not beside this repository")
    rel = r.emstudio_doc[len(RT.EMSTUDIO_DOC):].replace(".html", ".rst")
    assert (doc / rel).is_file(), rel


def test_the_italian_goes_through_blender_translations():
    d = RT.blender_dict()["it_IT"]
    for r in RT.REGISTRY:
        assert d[(RT.CONTEXT, r.text_en)] == r.text_it
        assert (RT.CONTEXT, RT.short_line(r)) in d
    assert d[(RT.CONTEXT, "Open in EMStudio")] == "Apri in EMStudio"
    # outside Blender the English stays
    assert RT.tr("Open in EMStudio") == "Open in EMStudio"


def test_the_box_has_open_in_emstudio_and_how_to():
    src = (_REPO / "retired_tools.py").read_text()
    i = src.index("def draw_box(")
    box = src[i:src.index("\ndef ", i + 10)]
    assert '"em.open_in_emstudio"' in box
    assert '"wm.url_open"' in box and "op.url = r.emstudio_doc" in box
    # the operator it relies on exists (sync_manager/open_in_emstudio.py)
    assert 'bl_idname = "em.open_in_emstudio"' in \
        (_REPO / "sync_manager" / "open_in_emstudio.py").read_text()


def test_no_retired_operator_is_called_by_a_live_panel():
    """Not by name in a layout (`.operator("…")`), not by `bpy.ops.…`."""
    retired = RT.retired_operators()
    found = []
    for rel, text in _live_sources():
        if rel == "retired_tools.py":
            continue
        code = _strip_comments(text)
        for op in retired:
            mod, name = op.split(".")
            if (re.search(rf'["\']{re.escape(op)}["\']', code)
                    or re.search(rf'bpy\.ops\.{re.escape(mod)}\.{re.escape(name)}\b', code)):
                # a DISABLED tool's own module declares its operators: that is
                # the registration, not a call
                if re.search(rf'bl_idname\s*=\s*["\']{re.escape(op)}["\']', code):
                    continue
                found.append(f"{rel}: {op}")
    assert not found, "\n".join(found)


def test_a_removed_tool_is_in_dead_code_and_registered_by_nobody():
    for r in RT.REGISTRY:
        if r.state != RT.REMOVED:
            continue
        for op in r.operators:
            hits = [rel for rel, text in _live_sources()
                    if re.search(rf'bl_idname\s*=\s*["\']{re.escape(op)}["\']', text)]
            assert not hits, (op, hits)
            dead = [str(f.relative_to(_REPO)) for f in (_REPO / "_dead_code").rglob("*.py")
                    if re.search(rf'bl_idname\s*=\s*["\']{re.escape(op)}["\']',
                                 f.read_text(errors="replace"))]
            assert dead, f"{op}: not in _dead_code either"


def test_a_disabled_tool_keeps_its_operators_with_a_poll_that_says_no():
    ops = (_REPO / "shelf_tool" / "operators.py").read_text()
    for op in RT.entry("shelf").operators:
        assert f'bl_idname = "{op}"' in ops, op
    assert 'retire_operator(cls, "shelf")' in ops
    src = (_REPO / "retired_tools.py").read_text()
    i = src.index("def retire_operator(")
    body = src[i:src.index("\ndef ", i + 10)]
    assert "poll_message_set(" in body and "return False" in body


def test_the_settings_of_the_removed_tools_stay_registered():
    """The .blend files keep what they carry: the PropertyGroups of Proxy Box
    and Surface Areas are still in em_props, from their new homes."""
    props = (_REPO / "em_props.py").read_text()
    assert "from .proxy_box_settings import ProxyBoxSettings, ProxyBoxPointSettings" in props
    assert "from .areale_engine.settings import SurfaceArealeSettings" in props
    for name in ("proxy_box: PointerProperty(", "surface_areale: PointerProperty("):
        assert name in props, name


def test_the_shelf_box_is_in_Exchange_where_its_panel_went():
    """EMT-E (E.D. 22 Dec 2026): the Shelf panel left the Model Workshop for
    Exchange, beside Files; its registry entry follows it. Nobody names the
    old workstation Delivery any more."""
    assert RT.entry("shelf").box_in == "EM_PT_ws_exchange"
    assert 'bl_parent_id = "EM_PT_ws_exchange"' in \
        (_REPO / "shelf_tool" / "ui.py").read_text()
    stale = [rel for rel, text in _live_sources()
             if "EM_PT_ws_delivery" in _strip_comments(text)]
    assert not stale, stale


def test_the_poll_message_is_short_and_says_where():
    for r in RT.REGISTRY:
        line = RT.short_line(r)
        assert r.emstudio_tool in line and len(line) < 90, line
