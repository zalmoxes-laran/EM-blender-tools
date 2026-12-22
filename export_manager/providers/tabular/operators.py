# export_manager/providers/tabular/operators.py
"""Tabular (CSV) export operators: UUSS data dump driven by the UI toggles."""

import csv

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator
from bpy_extras.io_utils import ExportHelper


class OBJECT_OT_ExportUUSS(Operator):
    bl_idname = "export.uuss_export"
    bl_label = "Export UUSS"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        bpy.ops.export.uuss_data('INVOKE_DEFAULT')
        return {'FINISHED'}


class ExportuussData(Operator, ExportHelper):
    """Export UUSS data into a csv file"""
    bl_idname = "export.uuss_data"
    bl_label = "Export UUSS Data"
    filename_ext = ".csv"

    filter_glob: StringProperty(
        default="*.csv",
        options={'HIDDEN'},
        maxlen=255,
    ) # type: ignore

    only_UUSS_with_proxies: BoolProperty(
        name="Only elements with proxies",
        description="Only elements with proxies",
        default=False,
    ) # type: ignore

    header_line: BoolProperty(
        name="Header line",
        description="Header line with description of the columns",
        default=True,
    ) # type: ignore

    def execute(self, context):
        return self._write(context, self.filepath, self.only_UUSS_with_proxies, self.header_line)

    def _write(self, context, filepath, only_UUSS, header):
        # Tab-separated throughout (header and rows), no leading blanks.
        # "In scene" is the LINKED icon set by
        # check_objs_in_scene_and_provide_icon_for_list_element.
        with open(filepath, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, delimiter="\t")
            table_type = context.window_manager.export_tables_vars.table_type

            if table_type == 'US/USV':
                if header:
                    writer.writerow(["Name", "Description", "Epoch", "Type"])
                strat = context.scene.em_tools.stratigraphy
                for US in strat.units:
                    if only_UUSS and US.icon != "LINKED":
                        continue
                    writer.writerow([US.name, US.description, US.epoch, US.node_type])

            elif table_type == 'Sources':
                if header:
                    writer.writerow(["Name", "Description"])
                for source in context.scene.em_tools.em_sources_list:
                    if only_UUSS and source.icon != "LINKED":
                        continue
                    writer.writerow([source.name, source.description])

            elif table_type == 'Extractors':
                if header:
                    writer.writerow(["Name", "Description"])
                for extractor in context.scene.em_tools.em_extractors_list:
                    if only_UUSS and extractor.icon != "LINKED":
                        continue
                    writer.writerow([extractor.name, extractor.description])

        return {'FINISHED'}


classes = (
    OBJECT_OT_ExportUUSS,
    ExportuussData,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
