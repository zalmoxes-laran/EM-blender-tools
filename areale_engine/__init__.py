"""The engine of the areali, without a panel (MICRO EMT-B, E.D. 22 Dec 2026).

Surface Areas left EM Tools: an areale is drawn in EMStudio (Space ▸ Annotate
surface) and comes back here through the bridge ``empkg.areale_from_graph``
(``community_packages/operators.py``), which this engine serves:

* ``ring.build_areale_from_ring`` — resample, reproject on the RM, the
  strategy, the tail (decimation, offset, material, graph);
* ``strategies`` — the classifier (``classify_complexity``) and the three
  strategies (projective, shrinkwrap, boolean);
* ``contour_builder`` — resampling, validation, the BVH of the RM;
* ``postprocess`` — offset, decimation, material, linking to the graph;
* ``settings`` — ``SurfaceArealeSettings`` (``scene.em_tools.surface_areale``),
  the target RM and the parameters the bridge reads; registered by
  ``em_props``, so the .blend files keep it.

Nothing here registers a class of its own.
"""
