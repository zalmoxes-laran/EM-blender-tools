"""MICRO EMT-B (22 Dec 2026) · DISABLED: the panel draws only the box «Now
in EMStudio» (`retired_tools`), in the workstation Model Workshop; it goes in
1.7. The UIList below is still registered and drawn by nobody.

EM Shelf tool UI — its own panel in the EM Scene tab (U6: it was a child of `Resources & Shelf`, now `Files`, in EM Scene since 5 Oct 2026).

EM16-UX (11-09-2026): the `EM Shelf` tab is gone and this panel moved under
`Resources & Shelf`. Absorbed as a CHILD PANEL and not as a section, and the
choice is about the one thing of value in here: the **UIList with its built-in
name filter and sort**. A `template_list` nested in a box inside another panel
gets squeezed — the filter funnel is the first thing to lose room — while a
child panel keeps the list at full width and keeps its own collapse state.
Nothing in the panel body changed.

A 3D-first project-folder search populates a Shelf of acquired resources. The
resources are shown in a scalable **UIList** (one compact row each, built-in
name filter/sort — essential with hundreds of items); the ACTIVE row's fields
(name, media type, size in bytes, tier badge) are shown in a details box below,
with the Hat and Remove actions. Hat opens a dialog where the user picks the
FACET explicitly (RM / RMSF / RMDoc / Document) and a compatible target; the
facets are not exclusive, so the same resource can be hatted more than once. All
data comes from shelf_backend (in-process s3dgraphy) mirrored into
scene.em_shelf.items.
"""

from __future__ import annotations

import bpy

from . import shelf_backend


class SHELF_UL_resources(bpy.types.UIList):
    """One compact row per shelf resource: icon + name + tier badge (+ size)."""

    #: WHERE the bytes are → the icon that says it at a glance. Data, not an
    #: if-chain, and keyed by the library's own values (`RESIDENCE`).
    RESIDENCE_ICONS = {"disk": 'FILE_FOLDER', "s3": 'URL', "uri": 'WORLD'}
    #: …and whether it is already part of the study. `used_in_graph` is the one
    #: worth a solid mark: it is the answer to "have I already brought this in?"
    MODE_ICONS = {"used_in_graph": 'LINKED', "only_shelf": 'UNLINKED'}
    #: the role, compacted for a row that also has to hold a name
    ROLE_SHORT = {"comparandum": "cmp", "internal_source": "src"}

    def draw_item(self, context, layout, data, item, icon, active_data,
                  active_propname, index):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)
            # residence first: it answers "can I even open this?" before the name
            # matters (a URI-only entry has no file here at all)
            if item.residence:
                row.label(text="", icon=self.RESIDENCE_ICONS.get(
                    item.residence, 'QUESTION'))
            row.label(text=item.name or item.resource_id[:8],
                      icon='MESH_DATA' if item.exists else 'ERROR')
            #: VLONG-DEV27/D4 · the small seal of a stamped entry (an isfile
            #: per row: the check that hashes is the Seals card's)
            if item.locator and item.exists:
                try:
                    from ..resource_seal import find_stamp
                    from ..resources_tab.operators import draw_seal_button
                    if find_stamp(bpy.path.abspath(item.locator)):
                        draw_seal_button(row, item.resource_id,
                                         path=bpy.path.abspath(item.locator),
                                         name=item.name)
                except Exception:                  # noqa: BLE001 — no seal, the row stays
                    pass
            badge = row.row()
            badge.alignment = 'RIGHT'
            if item.role:
                badge.label(text=self.ROLE_SHORT.get(item.role, item.role[:3]))
            if item.mode:
                badge.label(text="", icon=self.MODE_ICONS.get(item.mode, 'DOT'))
            badge.label(text=item.tier_short)      # compact "T0"
            badge.label(text=item.size_text)        # size to the right
        elif self.layout_type == 'GRID':
            layout.alignment = 'CENTER'
            layout.label(text=item.tier_short)

    # rely on the built-in name filter/sort (filters on item.name) — the funnel
    # in the UIList header lets the user type-to-filter hundreds of resources.


class EM_PT_shelf(bpy.types.Panel):
    bl_label = "Shelf"
    bl_idname = "EM_PT_shelf"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_exchange"  # EMT-E: beside Files, it was theirs
    bl_order = 2
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="INFO")

    def draw(self, context):
        """MICRO EMT-B (E.D. 22 Dec 2026) · the Shelf is DISABLED: «Now in
        EMStudio» and Open in EMStudio, nothing else (the mechanism of PX4
        § C.0, ``retired_tools``). The PropertyGroups stay registered and the
        handlers keep saving and reading the project's shelf beside the .blend,
        so nothing is lost. The panel and the module go in 1.7. What it drew
        until then (folder, scan, the project's shelf, the UIList, Materialize…)
        is in git, at the commit before EMT-B 4."""
        from ..retired_tools import draw_box, entry
        draw_box(self.layout, entry("shelf"))


classes = (SHELF_UL_resources, EM_PT_shelf)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
