"""MICRO EMT-L · nothing of the world in ``node.data``: the modules of EM Tools that
need no Blender read the new form, else the older one, and write the new one only.
In Blender: ``blender_regression_data_to_nodes.py``, ``blender_regression_layout_groups.py``."""

import importlib.util
import json
import pathlib
import sys

import pytest

pytest.importorskip("s3dgraphy.data_to_nodes")

from s3dgraphy import data_to_nodes as D2N  # noqa: E402
from s3dgraphy.graph import Graph  # noqa: E402
from s3dgraphy.nodes.author_node import AuthorNode  # noqa: E402
from s3dgraphy.nodes.property_node import PropertyNode  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(relative):
    spec = importlib.util.spec_from_file_location(
        "_emt_l_" + pathlib.Path(relative).stem, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


HDTO = _load("graph_info/hdto_graph.py")
LABELS = _load("vocabulary_labels.py")
ORIGINS = _load("graph_origins.py")


def _study(g):
    return next(n for n in g.nodes if n.node_type == "study")


def test_an_older_study_is_read_and_applying_it_moves_its_authors():
    g = Graph("G")
    HDTO.apply_hdto(g, {"study_title": "Trench"})
    _study(g).data.update(authors=["Maria Rossi", "Anna Bianchi"], date=2016)
    got = HDTO.read_hdto(g)
    assert (got["study_authors"], got["study_date"]) == ("Maria Rossi; Anna Bianchi", "2016")
    got = HDTO.apply_hdto(g, got)
    assert (got["study_authors"], got["study_date"]) == ("Maria Rossi; Anna Bianchi", "2016")
    assert not {"authors", "date"} & set(_study(g).data)
    assert D2N.author_name(g, _study(g)) == "Maria Rossi; Anna Bianchi"


def test_copied_to_another_graph_an_author_keeps_the_id():
    a, b = Graph("A"), Graph("B")
    HDTO.apply_hdto(a, {"study_title": "Trench"})
    a.add_node(AuthorNode("au", name="Maria Rossi", orcid="0000-0002-1825-0097"))
    D2N.set_author(a, _study(a), "au")
    HDTO.apply_hdto(b, HDTO.read_hdto(a))
    (author,) = b.get_nodes_by_type("author")
    assert (author.name, author.data["orcid"]) == ("Maria Rossi", "0000-0002-1825-0097")


def test_the_study_taken_away_takes_its_date_and_leaves_the_author():
    g = Graph("G")
    HDTO.apply_hdto(g, {"study_title": "T", "study_authors": "Maria Rossi", "study_date": "2016"})
    HDTO.apply_hdto(g, {})
    kinds = [n.node_type for n in g.nodes]
    assert "study" not in kinds and "property" not in kinds and "author" in kinds


@pytest.mark.parametrize("value, description, row", [
    ("1400", "1400 — Set by the office.", "1400 — Set by the office."),
    ("1400", "Set by the office.", "1400 — Set by the office."),
    ("1400", "1400", "1400"),
    ("travertine", "", "travertine"),
])
def test_a_row_says_the_value_and_its_reason(value, description, row):
    p = PropertyNode("p", "height", description, value=value)
    assert LABELS.value_and_reason(p) == row
    assert LABELS.list_text(p, "en") == row


def test_a_geometry_keeps_its_label():
    p = PropertyNode("p", "geometry", "Geometry property for US1", value="US1", property_type="string")
    assert LABELS.value_and_reason(p) == "Geometry property for US1"
    assert LABELS.list_text(p, "en") == "US1"


def test_every_field_of_the_file_s_container_goes_back(tmp_path):
    """Also those s3Dgraphy will add: none is listed by name."""
    from s3dgraphy.container import Container, load_container_file, save_container_file
    path = tmp_path / "a.em.json"
    save_container_file(Container(graphs={"G": Graph("G"), "H": Graph("H")}, active_graph_id="G"), str(path))
    doc = json.loads(path.read_text())
    doc.update(future={"a": 1}, imported_notes=["n1"])
    doc["graphs"]["H"]["layout"] = {"positions": {"x": {"x": 1, "y": 2}}, "future": True}
    path.write_text(json.dumps(doc))
    base, _ = load_container_file(str(path))
    ORIGINS.remember(str(path), base)
    ORIGINS.save_file(str(path), ["G"], base.graphs.get, active_graph_id="G")
    after = json.loads(path.read_text())
    assert after["future"] == {"a": 1} and after["imported_notes"] == ["n1"]
    assert after["graphs"]["H"]["layout"] == doc["graphs"]["H"]["layout"]


def test_nobody_here_cleans_undeclared_data_or_validates():
    import subprocess
    names = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
    if not any(names):
        pytest.skip("not a git checkout")
    for name in names:
        if not name or name.startswith(("tests/", "_dead_code/")) or not (ROOT / name).is_file():
            continue
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "remove_undeclared" not in text and "api.validate(" not in text, name
