"""MICRO EMT-B (22 Dec 2026) · `visual.benchmark_property_functions`, taken out of
`visual_manager/operators.py`: registered and called by nothing (PX4 § B.3,
the 11 safe ones). The header menu calls `em.benchmark_property_functions`
(`em_setup/operators.py`), a different operator, which stays."""

import bpy  # type: ignore
from bpy.types import Operator  # type: ignore


class VISUAL_OT_benchmark_property_functions(Operator):
    """Benchmark property mapping functions"""
    bl_idname = "visual.benchmark_property_functions"
    bl_label = "Benchmark Property Functions"
    bl_description = "Compare performance between legacy and optimized property mapping functions"
    
    def execute(self, context):
        test_optimization_performance(context)
        self.report({'INFO'}, "Benchmark completed. Check console for results.")
        return {'FINISHED'}
