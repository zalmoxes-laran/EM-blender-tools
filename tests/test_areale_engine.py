"""The areale engine, moved to ``areale_engine/`` (MICRO EMT-B, 22 Dec 2026),
proved WITHOUT Blender.

Until EMT-B the engine had no test at all (PX4 § C.1). It stays because the
bridge ``empkg.areale_from_graph`` uses it. The cases are those of EMStudio's
``frontend/scripts/check-surface-annotation.mjs``: a square on a plane, a patch
of a half cylinder (EMStudio asserts «EM Tools' scenario A or B»), the whole
half cylinder; then the dispatcher of the three strategies, and the contour's
cleaning (too few points, duplicates, a bow tie, resampling).

The three strategies themselves build meshes with ``bmesh`` and need Blender:
they are proved by the smoke ``blender_smoke_community_packages.py`` (an
areale from a graph surface on a plane RM). Here ``bpy``, ``bmesh`` and
``mathutils`` are stand-ins, and ``mathutils.Vector`` a small numpy vector:
what is measured is the engine's own arithmetic.
"""

import importlib.util
import math
import pathlib
import sys
import types

import numpy as np
import pytest

_REPO = pathlib.Path(__file__).resolve().parent.parent


class Vector:
    """The part of ``mathutils.Vector`` the engine uses."""

    def __init__(self, v=(0.0, 0.0, 0.0)):
        self._v = np.array([float(c) for c in v])

    x = property(lambda s: float(s._v[0]))
    y = property(lambda s: float(s._v[1]))
    z = property(lambda s: float(s._v[2]))

    def __add__(self, o): return Vector(self._v + Vector._of(o))
    __radd__ = __add__
    def __sub__(self, o): return Vector(self._v - Vector._of(o))
    def __mul__(self, k): return Vector(self._v * k)
    __rmul__ = __mul__
    def __truediv__(self, k): return Vector(self._v / k)
    def __neg__(self): return Vector(-self._v)
    def __iter__(self): return iter(float(c) for c in self._v)
    def __len__(self): return len(self._v)
    def __getitem__(self, i): return float(self._v[i])

    @staticmethod
    def _of(o):
        return o._v if isinstance(o, Vector) else np.array(o, dtype=float)

    @property
    def length(self): return float(np.linalg.norm(self._v))
    def normalized(self): return Vector(self._v / (np.linalg.norm(self._v) or 1.0))
    def dot(self, o): return float(self._v @ Vector._of(o))
    def cross(self, o): return Vector(np.cross(self._v, Vector._of(o)))
    def copy(self): return Vector(self._v.copy())
    def lerp(self, o, t): return Vector(self._v + (Vector._of(o) - self._v) * t)


def _stubs():
    mu = types.ModuleType("mathutils")
    mu.Vector = Vector
    mu.Matrix = object
    bvh = types.ModuleType("mathutils.bvhtree")
    bvh.BVHTree = object
    geo = types.ModuleType("mathutils.geometry")
    geo.delaunay_2d_cdt = lambda *a, **k: None
    mu.bvhtree, mu.geometry = bvh, geo
    return {"bpy": types.ModuleType("bpy"), "bmesh": types.ModuleType("bmesh"),
            "mathutils": mu, "mathutils.bvhtree": bvh, "mathutils.geometry": geo}


@pytest.fixture(scope="module")
def engine(request):
    saved = {k: sys.modules.get(k) for k in _stubs()}
    sys.modules.update(_stubs())
    out = {}
    for name in ("strategies", "contour_builder"):
        spec = importlib.util.spec_from_file_location(
            f"_areale_engine_{name}", _REPO / "areale_engine" / f"{name}.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out[name] = mod

    def restore():
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    request.addfinalizer(restore)
    return types.SimpleNamespace(**out)


# ── the surfaces ─────────────────────────────────────────────────────────────

def _square_on_plane(side=1.0, n_side=8):
    """A square on the plane z = 0, normals up."""
    pts = []
    for k in range(4 * n_side):
        s = (k % n_side) / n_side * side
        corner = k // n_side
        x, y = [(s, 0), (side, s), (side - s, side), (0, side - s)][corner]
        pts.append(Vector((x, y, 0.0)))
    return pts, [Vector((0, 0, 1)) for _ in pts]


def _half_cylinder_patch(theta, r=2.0, x0=-1.0, x1=2.0, n=24):
    """A contour on the upper half cylinder of radius r along x (y up): the
    patch φ ∈ [π/2 − θ, π/2 + θ], x ∈ [x0, x1]; normals along the radius."""
    def p(x, phi):
        return Vector((x, r * math.sin(phi), r * math.cos(phi)))

    def nrm(phi):
        return Vector((0.0, math.sin(phi), math.cos(phi)))
    lo, hi = math.pi / 2 - theta, math.pi / 2 + theta
    pts, nor = [], []
    for k in range(n):                       # along x at φ = lo
        x = x0 + (x1 - x0) * k / n
        pts.append(p(x, lo)); nor.append(nrm(lo))
    for k in range(n):                       # across the arc at x = x1
        phi = lo + (hi - lo) * k / n
        pts.append(p(x1, phi)); nor.append(nrm(phi))
    for k in range(n):                       # back along x at φ = hi
        x = x1 - (x1 - x0) * k / n
        pts.append(p(x, hi)); nor.append(nrm(hi))
    for k in range(n):                       # back across the arc at x = x0
        phi = hi - (hi - lo) * k / n
        pts.append(p(x0, phi)); nor.append(nrm(phi))
    return pts, nor


# ── the classifier ───────────────────────────────────────────────────────────

def test_a_square_on_a_plane_is_scenario_A_projective(engine):
    pts, nor = _square_on_plane()
    a = engine.strategies.classify_complexity(pts, nor, bvh_tree=None)
    assert a["scenario"] == "A" and a["recommended_strategy"] == "PROJECTIVE", a
    # arccos near 1 is not exact: thousandths of a degree
    assert a["planarity"] < 1e-9 and a["normal_variation"] < 0.01


def test_a_patch_of_the_half_cylinder_is_A_or_B_as_EMStudio_says(engine):
    """check-surface-annotation.mjs: «cylinder: EM Tools' scenario A or B»."""
    theta = 0.6
    pts, nor = _half_cylinder_patch(theta)
    a = engine.strategies.classify_complexity(pts, nor, bvh_tree=None)
    assert a["scenario"] in ("A", "B"), a
    # the normals turn by θ either side of the mean (which points up)
    assert a["normal_variation"] == pytest.approx(math.degrees(theta), abs=0.5)
    assert a["scenario"] == "B" and a["recommended_strategy"] == "SHRINKWRAP", a


def test_the_whole_half_cylinder_is_scenario_C_boolean(engine):
    pts, nor = _half_cylinder_patch(math.pi / 2)
    a = engine.strategies.classify_complexity(pts, nor, bvh_tree=None)
    assert a["normal_variation"] == pytest.approx(90.0, abs=0.5)
    assert a["scenario"] == "C" and a["recommended_strategy"] == "BOOLEAN", a


# ── the dispatcher of the three strategies ──────────────────────────────────

@pytest.mark.parametrize("surface,expected", [
    ("plane", "projective"), ("patch", "shrinkwrap"), ("half", "boolean")])
def test_AUTO_runs_the_strategy_the_classifier_recommends(engine, monkeypatch, surface, expected):
    called = []
    for name in ("projective", "shrinkwrap", "boolean"):
        monkeypatch.setattr(engine.strategies, f"strategy_{name}",
                            lambda *a, _n=name, **k: called.append(_n) or _n)
    pts, nor = {"plane": _square_on_plane(), "patch": _half_cylinder_patch(0.6),
                "half": _half_cylinder_patch(math.pi / 2)}[surface]
    settings = types.SimpleNamespace(strategy="AUTO")
    out = engine.strategies.generate_areale(pts, nor, pts[0], None, None, settings)
    assert called == [expected] and out == expected


@pytest.mark.parametrize("strategy", ["PROJECTIVE", "SHRINKWRAP", "BOOLEAN"])
def test_an_explicit_strategy_is_obeyed_and_an_unknown_one_refused(engine, monkeypatch, strategy):
    called = []
    for name in ("projective", "shrinkwrap", "boolean"):
        monkeypatch.setattr(engine.strategies, f"strategy_{name}",
                            lambda *a, _n=name, **k: called.append(_n))
    pts, nor = _square_on_plane()
    engine.strategies.generate_areale(pts, nor, pts[0], None, None,
                                      types.SimpleNamespace(strategy=strategy))
    assert called == [strategy.lower()]
    with pytest.raises(ValueError):
        engine.strategies.generate_areale(pts, nor, pts[0], None, None,
                                          types.SimpleNamespace(strategy="NOPE"))


# ── the contour ─────────────────────────────────────────────────────────────

def test_two_points_are_not_a_contour(engine):
    pts, warnings, ok = engine.contour_builder.validate_contour(
        [Vector((0, 0, 0)), Vector((1, 0, 0))])
    assert not ok and "fewer than 3" in warnings[0]


def test_duplicate_points_are_removed(engine):
    sq = [Vector(p) for p in ((0, 0, 0), (0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 0))]
    pts, warnings, ok = engine.contour_builder.validate_contour(sq)
    assert ok and len(pts) == 4
    assert any("duplicate" in w for w in warnings), warnings


def test_a_bow_tie_is_found_and_untied(engine):
    """The «X» of check-surface-annotation.mjs: (0,0) (1,1) (1,0) (0,1)."""
    cb = engine.contour_builder
    bow = [Vector(p) for p in ((0, 0, 0), (1, 1, 0), (1, 0, 0), (0, 1, 0))]
    pts_2d, _axes, _c = cb._project_to_2d(bow)
    assert len(cb._find_self_intersections(pts_2d)) == 1
    pts, warnings, ok = cb.validate_contour(bow)
    assert any("self-intersection" in w for w in warnings), warnings
    fixed_2d, _a, _c = cb._project_to_2d(pts)
    assert cb._find_self_intersections(fixed_2d) == []


def test_resampling_spaces_the_points_evenly(engine):
    sq = [Vector(p) for p in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))]
    out = engine.contour_builder.resample_contour(sq, 0.25)
    assert 15 <= len(out) <= 17, len(out)
    steps = [(out[i + 1] - out[i]).length for i in range(len(out) - 1)]
    # along a side the step is the distance; at a corner the chord is shorter
    assert max(steps) == pytest.approx(0.25, abs=1e-9)
    assert min(steps) >= 0.25 / math.sqrt(2) - 1e-9
