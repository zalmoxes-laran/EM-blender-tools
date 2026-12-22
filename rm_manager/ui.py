import os as os
import bpy  # type: ignore
from bpy.types import Panel, UIList, Menu  # type: ignore

from ..functions import is_graph_available
from .. import icons_manager
# U1 · ONE change of level, the one of the asset versions: this panel calls it
from ..sync_manager import asset_versions as av

_split_lod_name = av.split_lod_name


def _base_name(name):
    """Return the LOD-stripped form of ``name`` (``Foo_LOD2`` → ``Foo``),
    or the name itself when no ``_LODn`` suffix is present. Used by the
    UIList filter and display so a mesh keeps its identity across LOD
    switches even if its real object name (and the entry stored in
    ``container.mesh_names``) drifts.
    """
    base, _ = _split_lod_name(name or "")
    return base or name


def _model_glyph(item, obj) -> str:
    """R2 · the glyph of the common list for where this model's file is
    (``sync_manager.file_states.model_state``), or "" when nothing is known."""
    try:
        from ..sync_manager.file_states import model_state
        from ..state_symbols import glyph
        state = model_state(str(getattr(item, "node_id", "") or ""), obj)
        return glyph("file." + state) if state else ""
    except Exception:  # noqa: BLE001 — a sign must never stop the list drawing
        return ""

# ✅ OPTIMIZED: Import object cache for O(1) lookups
from ..object_cache import get_object_cache

__all__ = [
    'RM_UL_List',
    'RM_UL_EpochList',
    'RMCONTAINER_UL_list',
    'RM_MT_epoch_selector',
    'VIEW3D_PT_RM_Manager',
    'register_ui',
    'unregister_ui',
]


# Master-Document variant → UIList icon (EM 1.6). Mirrors the Document
# Manager colour coding so containers and documents look consistent.
_MASTERDOC_VARIANT_ICONS = {
    "reality_based": "COLLECTION_COLOR_01",  # red
    "observable":    "COLLECTION_COLOR_02",  # orange
    "asserted":      "COLLECTION_COLOR_03",  # yellow
    "em_based":      "COLLECTION_COLOR_05",  # blue
}


def _container_icon(scene, container):
    """Pick the right icon for a container based on its document's
    geometry axis (variant_style_key). Fallback to a neutral icon for
    un-linked Legacy containers.
    """
    if not container.doc_node_id:
        return "PACKAGE"  # Legacy / unlinked
    try:
        from s3dgraphy import get_graph
        em_tools = scene.em_tools
        if em_tools.active_file_index < 0:
            return "PACKAGE"
        gi = em_tools.graphml_files[em_tools.active_file_index]
        graph = get_graph(gi.name)
        if graph is None:
            return "PACKAGE"
        n = graph.find_node_by_id(container.doc_node_id)
        if n is not None and hasattr(n, 'variant_style_key'):
            key = n.variant_style_key()
            return _MASTERDOC_VARIANT_ICONS.get(key, "KEYTYPE_KEYFRAME_VEC")
    except Exception:
        pass
    return "KEYTYPE_KEYFRAME_VEC"


class RMCONTAINER_UL_list(UIList):
    """UIList of RM Containers (top-level). Each row shows an
    on/off container icon (empty vs populated), the user-visible
    label, the document reference code, and the mesh count.
    """

    def draw_item(self, context, layout, data, item, icon, active_data,
                  active_propname, index):
        row = layout.row(align=True)

        # Container fill indicator: on = has meshes, off = empty.
        fill_icon = icons_manager.get_icon_value(
            "container_on" if len(item.mesh_names) > 0 else "container_off")
        if fill_icon:
            row.label(text="", icon_value=fill_icon)
        else:
            row.label(text="", icon='PACKAGE')

        row.prop(item, "label", text="", emboss=False)
        ref = item.doc_name if item.doc_name else "—"
        row.label(text=f"[{ref}]")
        # Inline link/create icon — placed next to the document ref so
        # the user always sees the document-link action near the doc
        # name. FILE_TEXT echoes the document icon used elsewhere. A
        # container with no document gets the light warning sign instead,
        # and the dialog proposes the document its models say.
        link_op = row.operator("rmcontainer.link_or_create_doc",
                               text="",
                               icon='FILE_TEXT' if item.doc_node_id else 'INFO',
                               emboss=False)
        link_op.container_index = index
        link_op.propose = not item.doc_node_id
        # its alternative, at a glance (⚠ when it was confirmed anyway)
        if item.alt_asset_id:
            row.label(text="", icon='ERROR' if item.alt_note else 'MOD_ARRAY')
        row.label(text=f"({len(item.mesh_names)})")
        op = row.operator("rmcontainer.unregister", text="",
                          icon='TRASH', emboss=False)
        op.container_index = index


def _draw_alternative_row(layout, scene, cont):
    """The container's alternative as a row of its own above the models: the
    sign «alternative» and its uses, its eye, Models / Tileset / Automatic,
    and «Remove the alternative» (the resource and its file stay)."""
    box = layout.box()
    row = box.row(align=True)
    icon = icons_manager.get_icon_value("tileset_select")
    if icon:
        row.label(text=cont.alt_name or cont.alt_asset_id, icon_value=icon)
    else:
        row.label(text=cont.alt_name or cont.alt_asset_id, icon='MOD_ARRAY')
    row.prop(cont, "alt_shown", text="",
             icon='HIDE_OFF' if cont.alt_shown else 'HIDE_ON', emboss=False)
    rm = row.operator("rmcontainer.alt_remove", text="", icon='X', emboss=False)
    rm.container_index = scene.rm_containers_index
    small = box.row(align=True)
    small.scale_y = 0.7
    small.label(text="alternative · " + (cont.alt_uses or "no use declared"))
    modes = box.row(align=True)
    modes.prop(cont, "alt_mode", expand=True)
    if cont.alt_mode == 'AUTO':
        hint = box.row()
        hint.scale_y = 0.7
        if len(cont.mesh_names) == 0:
            # s3Dgraphy 1.6.40: a container with an alternative and no member
            # lights its alternative
            hint.label(text="Automatic is the tileset here: the container has no model",
                       icon='INFO')
        else:
            hint.label(text="Automatic is Models in Blender (no distance to switch on)",
                       icon='INFO')
    # MICRO tileset, shift e epoche · the epochs its alternative lies in (the
    # members', else the container's own) — a copy written by apply_view
    eps = box.row()
    eps.scale_y = 0.7
    whence = {"members": "its models'", "own": "the container's own",
              "own (local)": "the container's own", "scene": "«Epochs of this set»"}
    if cont.alt_epochs:
        eps.label(text=f"Seen in: {cont.alt_epochs} "
                       f"({whence.get(cont.alt_epochs_source, cont.alt_epochs_source)})",
                  icon='TIME')
    else:
        eps.alert = True
        eps.label(text="In no epoch: give the container an epoch («Epochs of this set») "
                       "or a document with one", icon='TIME')
    # the frame of the tileset's file: «its coordinates are the CRS minus the shift»
    from .frame_operators import draw_frame
    draw_frame(box, cont, container_index=scene.rm_containers_index)
    if cont.alt_note:
        warn = box.row()
        warn.alert = True
        warn.label(text=f"Coverage: {cont.alt_note}", icon='ERROR')


class RM_UL_List(UIList):
    def filter_items(self, context, data, propname):
        """Filter the mesh list by the active RM container.

        - No active container (``rm_containers`` empty or invalid
          index) → show every mesh in ``rm_list`` (fallback, matches
          historical behaviour before DP-47).
        - Active container present → filter strictly by its
          ``mesh_names`` membership. An empty container shows an
          empty list — NOT the full rm_list — so the user can see at
          a glance that the container is empty and populate it via
          "Add selected" or "Move selected".
        """
        try:
            from .containers import active_container
        except Exception:
            active_container = None  # type: ignore
        items = getattr(data, propname)
        filter_flags = [self.bitflag_filter_item] * len(items)
        order: list = []
        # D4: a UIList with its own filter_items loses Blender's name
        # filter, so apply the search text here (as EM_STRAT_UL_List does).
        flt = (self.filter_name or "").strip().casefold()
        if flt:
            for i, item in enumerate(items):
                ok = flt in item.name.casefold()
                if self.use_filter_invert:
                    ok = not ok
                if not ok:
                    filter_flags[i] = 0
        if active_container is None:
            return filter_flags, order
        ac = active_container(context.scene)
        if ac is None:
            return filter_flags, order
        # Match on LOD-stripped base names so a mesh that switched LOD
        # (e.g. ``Foo_LOD2`` → ``Foo_LOD3``) still resolves to the
        # container entry that was stored under the previous suffix.
        allowed = {_base_name(e.name) for e in ac.mesh_names}
        for i, item in enumerate(items):
            if _base_name(item.name) not in allowed:
                filter_flags[i] = 0
        return filter_flags, order

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        try:
            if self.layout_type in {'DEFAULT', 'COMPACT'}:
                # Get the object to check if it's a tileset — the
                # selector icon at the end of the row distinguishes
                # tileset rows from plain mesh rows, so no extra
                # icon is needed on the name field.
                obj = get_object_cache().get_object(item.name)
                is_tileset = bool(obj and "tileset_path" in obj)

                # Error markers get their own icon on the name prop so
                # problems stay visible at a glance. In the healthy
                # case we leave the name icon blank.
                has_error = False
                if not (hasattr(item, 'object_exists') and item.object_exists):
                    has_error = True
                if hasattr(item, 'epoch_mismatch') and item.epoch_mismatch:
                    has_error = True

                # Main row
                row = layout.row(align=True)

                # LOD indicator — fixed width, first element
                sub = row.row(align=True)
                sub.ui_units_x = 2.3
                if av.has_levels(bpy.data.objects.get(item.name)):
                    op = sub.operator("em.asset_level_menu", text=str(item.active_lod), icon='MOD_DECIM')
                    op.object_name = item.name
                else:
                    sub.label(text="X", icon='MOD_DECIM')

                # Name of the RM model — shown as label so switching
                # LOD doesn't leak the ``_LODn`` suffix into the user-
                # visible identity. The real object name still carries
                # the suffix and is what bpy operators target; the
                # label is just the stable base name.
                display_name = _base_name(item.name)
                # R2 · the sign of the common list beside the model: where its
                # file is, as the one resolver said at the last «Check files»
                # (blank before it, or for a model the graph gives no file)
                sign_cell = row.row(align=True)
                sign_cell.ui_units_x = 1.0
                sign_cell.label(text=_model_glyph(item, obj))
                if has_error:
                    row.label(text=display_name, icon='ERROR')
                else:
                    row.label(text=display_name, icon='BLANK1')

                # Epoch of belonging
                if hasattr(item, 'first_epoch'):
                    if item.first_epoch == "no_epoch":
                        row.label(text="[No Epoch]", icon='QUESTION')
                    else:
                        row.label(text=item.first_epoch, icon='TIME')
                else:
                    row.label(text="[Unknown]", icon='QUESTION')

                # Add list item to epoch
                op = row.operator("rm.promote_to_rm", text="", icon='ADD', emboss=False)
                op.mode = 'RM_LIST'

                # Selection — tileset_select for tileset rows,
                # RM_select for plain meshes. This is also the visual
                # cue that distinguishes the two row types.
                sel_key = "tileset_select" if is_tileset else "RM_select"
                sel_icon = icons_manager.get_icon_value(sel_key)
                if sel_icon:
                    op = row.operator("rm.select_from_list", text="",
                                      icon_value=sel_icon, emboss=False)
                else:
                    op = row.operator("rm.select_from_list", text="",
                                      icon='RESTRICT_SELECT_OFF', emboss=False)
                op.rm_index = index

                # Flag pubblicabile (custom icons)
                if hasattr(item, 'is_publishable'):
                    pub_icon = icons_manager.get_icon_value("em_publish") if item.is_publishable else icons_manager.get_icon_value("em_no_publish")
                    if pub_icon:
                        row.prop(item, "is_publishable", text="", icon_value=pub_icon)
                    else:
                        row.prop(item, "is_publishable", text="", icon='EXPORT' if item.is_publishable else 'CANCEL')

                # Add trash bin button for demote functionality
                op = row.operator("rm.demote_from_rm_list", text="", icon='TRASH', emboss=False)
                op.rm_index = index
                
            elif self.layout_type in {'GRID'}:
                layout.alignment = 'CENTER'
                layout.label(text="", icon=obj_icon)
                
        except Exception as e:
            # In caso di errore, mostra un elemento base
            row = layout.row()
            row.label(text=f"Error: {str(e)}", icon='ERROR')

class RM_UL_EpochList(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        if self.layout_type in {'DEFAULT', 'COMPACT'}:
            row = layout.row(align=True)

            # Icona per indic
            # are la prima/altre epoche
            if item.is_first_epoch:
                row.label(text="", icon='KEYFRAME_HLT')  # Prima epoch
            else:
                row.label(text="", icon='KEYFRAME')  # Altre epoche

            # Nome dell'epoca
            row.label(text=item.name)

            # Bottone per rimuovere l'associazione con l'epoca
            # Mostra sempre il bottone per rimuovere, anche con una sola epoca
            op = row.operator("rm.remove_epoch_from_rm_list", text="", icon='X', emboss=False)

        elif self.layout_type in {'GRID'}:
            layout.alignment = 'CENTER'
            layout.label(text=item.name)


class RM_MT_epoch_selector(Menu):
    bl_label = "Select Active Epoch"
    bl_idname = "RM_MT_epoch_selector"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        epochs = scene.em_tools.epochs

        if len(epochs.list) == 0:
            layout.label(text="No epochs available", icon='ERROR')
            return

        # Draw each epoch as a menu item
        for i, epoch in enumerate(epochs.list):
            # Format: "Epoch Name"
            epoch_label = epoch.name

            # Create operator to set this epoch as active
            op = layout.operator("rm.set_active_epoch", text=epoch_label, icon='TIME')
            op.epoch_index = i

            # Highlight current active epoch
            if i == epochs.list_index:
                layout.separator()


class VIEW3D_PT_RM_Manager(Panel):
    bl_label = "Representation Model (RM)"
    bl_idname = "VIEW3D_PT_RM_Manager"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "EM"
    bl_parent_id = "EM_PT_ws_model_workshop"  # EMT-B: the workstation
    bl_order = 1
    bl_options = {'DEFAULT_CLOSED'}
        
    def draw_header(self, context):
        layout = self.layout
        icon_id = icons_manager.get_icon_value("show_all_RMs")
        if icon_id:
            layout.label(text="", icon_value=icon_id)
        else:
            layout.label(text="", icon='OBJECT_DATA')
    
    def draw(self, context):
        layout = self.layout
        scene = context.scene
        em_tools = scene.em_tools

        # Check if a graph is available
        graph_available, _graph = is_graph_available(context)

        '''
        # Update controls
        row = layout.row(align=True)
        row.operator("rm.update_list", text="Update from Scene", icon='FILE_REFRESH').from_graph = False

        # Check if a graph is available
        if graph_available:
            row.operator("rm.update_list", text="Update from Graph", icon='NODE_MATERIAL').from_graph = True
        '''
        # Orphaned epochs mapping panel (only shown when orphaned epochs are detected)
        rm_settings = scene.rm_settings
        if rm_settings.has_orphaned_epochs and len(rm_settings.orphaned_epochs) > 0:
            box = layout.box()
            box.alert = True

            # Header
            header_row = box.row()
            header_row.label(text=f"Orphaned Epochs Detected: {len(rm_settings.orphaned_epochs)}", icon='ERROR')

            # Refresh button
            refresh_row = box.row(align=True)
            refresh_row.operator("rm.refresh_orphaned_epochs", text="Refresh", icon='FILE_REFRESH')
            refresh_row.operator("rm.clear_orphaned_epochs", text="Clear", icon='X')

            box.separator()

            # Mapping table
            for orphaned_item in rm_settings.orphaned_epochs:
                item_box = box.box()

                # Row 1: Orphaned epoch info
                info_row = item_box.row()
                info_row.label(text=f"Epoch: '{orphaned_item.orphaned_epoch_name}' ({orphaned_item.object_count} objects)", icon='TIME')

                # Row 2: Replacement dropdown and select button
                mapping_row = item_box.row(align=True)
                mapping_row.label(text="Replace with:", icon='FORWARD')
                mapping_row.prop(orphaned_item, "replacement_epoch", text="")

                # Select objects button
                select_op = mapping_row.operator("rm.select_orphaned_objects", text="", icon='RESTRICT_SELECT_OFF')
                select_op.orphaned_epoch_name = orphaned_item.orphaned_epoch_name

            box.separator()

            # Apply mapping button
            apply_row = box.row()
            apply_row.scale_y = 1.5
            apply_row.operator("rm.apply_epoch_mapping", text="Apply Mapping", icon='CHECKMARK')

        # ═══════════════════════════════════════════════════════════════
        # SECTION 1 (TOP) — RM Containers (DP-47 extension)
        # Container-level commands are at the TOP of the section,
        # followed by the container UIList and an active-container
        # summary. Mesh-level controls live in SECTION 2 below (between
        # the two UILists) because they operate on the content of the
        # selected container.
        #
        # Note: we can't write to Scene data during draw() (Blender
        # restriction on ID writes). The Legacy bootstrap and the full
        # sanitisation both run via explicit operators — we just
        # *detect* when a bootstrap is needed and show a one-click
        # button.
        # ═══════════════════════════════════════════════════════════════
        from .containers import active_container

        # Bootstrap notice — visible only when there are legacy RMs
        # and no containers yet.
        if len(scene.rm_containers) == 0 and len(scene.rm_list) > 0:
            boot_box = layout.box()
            boot_row = boot_box.row(align=True)
            boot_row.label(
                text=f"{len(scene.rm_list)} legacy RM(s) "
                     f"not yet grouped into a container",
                icon='INFO')
            boot_row.operator("rmcontainer.bootstrap_legacy",
                              text="Bootstrap", icon='PACKAGE')

        # Unassigned-RM banner — an RM in no container has no row in
        # RM_UL_List (the filter is strict), so its epochs and tileset
        # path are unreachable. Offer the one-click repair.
        if len(scene.rm_containers) > 0:
            try:
                from .containers import unassigned_rm_names
                _orphans = unassigned_rm_names(scene)
            except Exception:
                _orphans = []
            if _orphans:
                orph_box = layout.box()
                orph_box.alert = True
                orow = orph_box.row(align=True)
                orow.label(
                    text=f"{len(_orphans)} RM(s) in no container — hidden "
                         f"from the list below",
                    icon='ERROR')
                orow.operator("rmcontainer.assign_unassigned",
                              text="Assign", icon='PACKAGE')
                ocol = orph_box.column(align=True)
                ocol.scale_y = 0.8
                for _n in _orphans[:6]:
                    ocol.label(text=f"  \u2022 {_n}", icon='DOT')
                if len(_orphans) > 6:
                    ocol.label(
                        text=f"  \u2022 ... and {len(_orphans) - 6} more")

        # Warnings banner: meshes removed by the sync pass, models refused by
        # the projection, and the differences found opening an em.json — so
        # the count says «warnings», not only «missing meshes».
        if len(scene.rm_container_warnings) > 0:
            warn_box = layout.box()
            warn_box.alert = True
            wrow = warn_box.row(align=True)
            wrow.label(
                text=f"{len(scene.rm_container_warnings)} RM container "
                     f"warning(s)",
                icon='ERROR')
            wrow.operator("rmcontainer.acknowledge_warnings",
                          text="Acknowledge", icon='CHECKMARK')
            col = warn_box.column(align=True)
            col.scale_y = 0.8
            for w in list(scene.rm_container_warnings)[:6]:
                col.label(
                    text=f"  • {w.mesh_name}  (from {w.container_label})",
                    icon='DOT')
            if len(scene.rm_container_warnings) > 6:
                col.label(
                    text=f"  • ... and {len(scene.rm_container_warnings) - 6} "
                         f"more")

        cont_box = layout.box()
        cont_box.label(text="RM Containers (wrapped by DocumentNodes)",
                       icon='OUTLINER_COLLECTION')
        # Container-level commands ABOVE the UIList (dominating the
        # list). "Add RM container" creates an empty unlinked
        # container; linking/creating documents is then handled by the
        # inline link icon on each container row, which opens a search
        # dropdown with "+ Add New Document..." as the first option.
        cmd_row = cont_box.row(align=True)
        cmd_row.operator("rmcontainer.create_empty",
                         text="New container…", icon='ADD')
        cmd_row.operator("rmcontainer.sync",
                         text="Sync", icon='FILE_REFRESH')
        # EM16-RMNG · the projection into the graph is a BUTTON, and that is the
        # requirement rather than an ergonomic choice: opening a .blend whose
        # containers have no node group yet must not rewrite the graph. Shown
        # only when there is something to project, so a project already
        # projected has no button that does nothing.
        if any(not c.group_node_id for c in scene.rm_containers):
            cmd_row.operator("rmcontainer.project",
                             text="Project", icon='NODETREE')
        # Container UIList
        row = cont_box.row()
        row.template_list(
            "RMCONTAINER_UL_list", "rm_containers",
            scene, "rm_containers",
            scene, "rm_containers_index",
            rows=4,
        )
        ac = active_container(scene)
        if ac is not None:
            # UX3/D · LA RISALITA.
            #
            # Il `doc:` era scritto dentro la stessa `label` degli altri due
            # pezzi, quindi non era cliccabile. Adesso la riga è spezzata e il
            # documento è un bottone che porta al Document Manager
            # selezionando QUEL documento: un grafo si impara percorrendolo
            # nei due versi, in un verso solo resta un albero.
            #
            # L'operatore NON è nuovo: `em.rmdoc_jump_to_document` esiste già
            # e fa esattamente questo (cerca `doc_node_id` in `doc_list` e
            # muove `doc_list_index`). Era usato dal pannello RMDoc.
            info = cont_box.row(align=True)
            info.label(
                text=f"Active: {ac.label!r}  |  "
                     f"{len(ac.mesh_names)} mesh(es)  |  doc:")
            if ac.doc_node_id:
                salta = info.operator(
                    "em.rmdoc_jump_to_document",
                    text=ac.doc_name or ac.doc_node_id,
                    icon='FILE_TEXT', emboss=False)
                salta.doc_node_id = ac.doc_node_id
            else:
                #: senza documento collegato non c'è dove andare, e un
                #: bottone che non porta da nessuna parte è peggio di un
                #: trattino.
                info.label(text="—")
                # E.D. 17 Oct 2026 · the title says «wrapped by DocumentNodes»:
                # a container without one says so, lightly, with the cure
                # (the document its models say is proposed in the dialog)
                cura = cont_box.row(align=True)
                cura.label(text="No document wraps this container", icon='INFO')
                link = cura.operator("rmcontainer.link_or_create_doc",
                                     text="Link to document…", icon='FILE_TEXT')
                link.container_index = scene.rm_containers_index
                link.propose = True
            # E.D. 17 Oct 2026 · the container's ALTERNATIVE: a tileset whose
            # hat is the container, chosen without a path written by hand
            alt = cont_box.row(align=True)
            alt.label(text=f"Alternative: {ac.alt_name or '—'}", icon='MOD_ARRAY')
            alt.menu("RMCONTAINER_MT_alt_choose",
                     text="Choose…" if not ac.alt_asset_id else "Replace…")
            # E.D. 23 Oct 2026 · the epochs of the SET: a default given to
            # every mesh that joins it; each mesh stays free to have others
            ep_box = cont_box.box()
            ep_head = ep_box.row(align=True)
            ep_head.label(text="Epochs of this set:", icon='TIME')
            ep_head.operator("rmcontainer.epoch_add_active", text="Active epoch",
                             icon='ADD')
            if len(ac.epochs):
                ep_col = ep_box.column(align=True)
                for i, ep in enumerate(ac.epochs):
                    ep_row = ep_col.row(align=True)
                    ep_row.label(text=ep.name, icon='KEYFRAME_HLT' if i == 0
                                 else 'KEYFRAME')
                    rm_ep = ep_row.operator("rmcontainer.epoch_remove", text="",
                                            icon='X', emboss=False)
                    rm_ep.index = i
                ep_box.operator("rmcontainer.epochs_apply",
                                text="Apply to its meshes", icon='CHECKMARK')
            else:
                ep_box.label(text="None yet: the meshes that join it get the "
                                  "epochs you give it here", icon='INFO')
            try:
                from ..sync_manager.project_files import draw_container_files
                draw_container_files(cont_box, context, ac)
            except ImportError:
                pass

        # ═══════════════════════════════════════════════════════════════
        # SECTION 2 (MIDDLE) — Mesh-level controls between the two
        # UILists. These operate on the content of the ACTIVE container:
        # the Active Epoch selector picks which epoch the
        # promote/remove-epoch buttons will target, and the "Sel: N
        # objs" row carries the batch mesh operations.
        # ═══════════════════════════════════════════════════════════════

        # E.D. 23 Oct 2026 · containers are mandatory: with none, the epoch
        # tools below wait for one, and the panel says why
        if len(scene.rm_containers) == 0:
            need = layout.box()
            need.alert = True
            need.label(text="Representation models live in containers: "
                            "create one first", icon='OUTLINER_COLLECTION')
            need.label(text="e.g. «Survey 2015», «Reconstruction, 2nd century "
                            "AD»", icon='BLANK1')
            need.operator("rmcontainer.create_empty", text="New container…",
                          icon='ADD')
        elif ac is None:
            need = layout.box()
            need.label(text="Select a container in the list above to add "
                            "meshes to an epoch", icon='INFO')

        # Show active epoch
        has_active_epoch = False
        epochs = em_tools.epochs
        if len(epochs.list) > 0 and epochs.list_index >= 0:
            active_epoch = epochs.list[epochs.list_index]
            has_active_epoch = True

        # Active Epoch Selector Box
        box = layout.box()
        if has_active_epoch:
            row = box.row(align=True)
            # Active graph indicator
            if em_tools.graphml_files and 0 <= em_tools.active_file_index < len(em_tools.graphml_files):
                gf = em_tools.graphml_files[em_tools.active_file_index]
                code = gf.graph_code if hasattr(gf, 'graph_code') and gf.graph_code not in ("site_id", "") else gf.name
                from ..stratigraphy_manager.ui import _get_graph_icon
                row.label(text=code, icon=_get_graph_icon(code))
            row.label(text="Active Epoch:", icon='TIME')
            row.menu("RM_MT_epoch_selector", text=active_epoch.name)
            row.operator("rm.select_all_from_active_epoch", text="", icon='SELECT_EXTEND')
            row.operator("rm.detect_orphaned_epochs", text="", icon='ORPHAN_DATA')
            row.operator("rm.cleanup_missing_objects", text="", icon='TRASH')
            _tileset_add_icon = icons_manager.get_icon_value("tileset_add")
            if _tileset_add_icon:
                row.operator("rm.add_tileset", text="",
                             icon_value=_tileset_add_icon)
            else:
                row.operator("rm.add_tileset", text="", icon='ORIENTATION_GLOBAL')
            help_op = row.operator("em.help_popup", text="", icon='QUESTION')
            help_op.title = "RM Manager"
            help_op.text = (
                "Manage Representation Models (RM) linked to epochs and graph data.\n"
                "Use the active epoch selector, RM list actions, LOD controls,\n"
                "and Cesium tileset tools to keep reconstruction models consistent.\n"
                "See the full manual section for workflow details."
            )
            help_op.url = "panels/rm_manager.html#_RM_Manager"
            help_op.project = 'em_tools'
        else:
            row = box.row(align=True)
            # Active graph indicator
            if em_tools.graphml_files and 0 <= em_tools.active_file_index < len(em_tools.graphml_files):
                gf = em_tools.graphml_files[em_tools.active_file_index]
                code = gf.graph_code if hasattr(gf, 'graph_code') and gf.graph_code not in ("site_id", "") else gf.name
                from ..stratigraphy_manager.ui import _get_graph_icon
                row.label(text=code, icon=_get_graph_icon(code))
            row.label(text="No active epoch selected", icon='INFO')
            row.operator("rm.detect_orphaned_epochs", text="", icon='ORPHAN_DATA')
            row.operator("rm.cleanup_missing_objects", text="", icon='TRASH')
            _tileset_add_icon = icons_manager.get_icon_value("tileset_add")
            if _tileset_add_icon:
                row.operator("rm.add_tileset", text="",
                             icon_value=_tileset_add_icon)
            else:
                row.operator("rm.add_tileset", text="", icon='ORIENTATION_GLOBAL')
            help_op = row.operator("em.help_popup", text="", icon='QUESTION')
            help_op.title = "RM Manager"
            help_op.text = (
                "Manage Representation Models (RM) linked to epochs and graph data.\n"
                "Use the active epoch selector, RM list actions, LOD controls,\n"
                "and Cesium tileset tools to keep reconstruction models consistent.\n"
                "See the full manual section for workflow details."
            )
            help_op.url = "panels/rm_manager.html#_RM_Manager"
            help_op.project = 'em_tools'

        # Main action buttons — operate on selected mesh objects.
        # The "+ to container" button is placed here so mesh-level
        # controls stay grouped.
        if has_active_epoch:
            selected_objects = context.selected_objects
            if selected_objects:
                sel_count = len(selected_objects)
                box = layout.box()
                row = box.row(align=True)
                row.label(text=f"Sel: {sel_count} obj{'s' if sel_count != 1 else ''}", icon='OBJECT_DATA')
                row.operator("rm.select_from_object", text="", icon='VIEWZOOM')
                op = row.operator("rm.promote_to_rm", text="", icon='ADD')
                op.mode = 'SELECTED'
                row.operator("rm.remove_epoch_from_selected", text="", icon='REMOVE')
                sub = row.row(align=True)
                sub.alert = True
                sub.operator("rm.demote_from_rm", text="", icon='TRASH')
                if any(av.has_levels(obj) for obj in selected_objects):
                    sub = row.row(align=True)
                    sub.menu("EM_MT_asset_levels_selected", text="", icon='MOD_DECIM')
                # Container-scoped op: move selected meshes between
                # containers. The previous "add to active container"
                # action is subsumed by "+": adding to an epoch now
                # auto-anchors orphan meshes to the active container.
                row.separator()
                # a mesh may be in several containers (23 Oct 2026): «add»
                # keeps the others, «move» takes it out of them
                row.operator("rmcontainer.add_selected_to_active",
                             text="", icon='COLLECTION_NEW')
                row.operator("rmcontainer.move_selected_to_container",
                             text="", icon='EXPORT')
        else:
            box = layout.box()
            box.label(text="Select an epoch to manage RM objects", icon='INFO')

        # ═══════════════════════════════════════════════════════════════
        # SECTION 3 (BOTTOM) — Mesh list, filtered by active container.
        # The container's alternative first, as a row of its own.
        # ═══════════════════════════════════════════════════════════════
        if ac is not None and ac.alt_asset_id:
            _draw_alternative_row(layout, scene, ac)
        row = layout.row()
        row.template_list(
            "RM_UL_List", "rm_list",
            scene, "rm_list",
            scene, "rm_list_index"
        )
        # R2 · the sign beside each model comes from «Check files»: before it
        # the column is blank, and the panel says where to get it
        try:
            from ..sync_manager.file_states import ULTIMI as _files
            if len(scene.rm_list) and not _files.get("results"):
                layout.label(text="Where each model's file is: «Check files» "
                                  "in EM ▸ Model Workshop ▸ Files", icon='INFO')
        except Exception:  # noqa: BLE001
            pass

        # RM objects that no container holds are filtered out of the list
        # above but are still exported with their epochs: say so, instead
        # of letting a hidden epoch attribution reach the Heriverse JSON.
        try:
            from .containers import find_container_for_mesh
            orphans = [item.name for item in scene.rm_list
                       if find_container_for_mesh(scene, item.name) is None]
        except Exception:
            orphans = []
        if orphans:
            box = layout.box()
            row = box.row(align=True)
            row.alert = True
            row.label(
                text=f"{len(orphans)} RM outside containers (hidden, still exported)",
                icon='ERROR')
            row.operator("rm.select_container_orphans", text="", icon='RESTRICT_SELECT_OFF')
        
        # List of associated epochs only if an RM is selected
        if scene.rm_list_index >= 0 and len(scene.rm_list) > 0:
            item = scene.rm_list[scene.rm_list_index]

            # U1 · the levels: the same box as Asset versions, the same gesture
            lod_obj = bpy.data.objects.get(item.name)
            if av.has_levels(lod_obj):
                row = layout.row(align=True)
                op = row.operator("rm.open_linked_file", text="", icon='FILE_FOLDER')
                op.rm_index = scene.rm_list_index
                help_op = row.operator("em.help_popup", text="", icon='QUESTION')
                help_op.title = "RM Levels of Detail"
                help_op.text = (
                    "The levels of this model: its versions, or the\n"
                    "meshes named _LOD0, _LOD1… in its library.\n"
                    "LOD ▸ shows the next lighter one, ◂ LOD the\n"
                    "heavier; Whole list moves every RM of the list."
                )
                help_op.url = "panels/rm_manager.html#rm-lod"
                help_op.project = 'em_tools'
                av.draw_levels(layout, lod_obj, scope="RM_LIST")

            # D1 · where the model comes from: its DTC as a card
            if lod_obj is not None and graph_available:
                try:
                    from .. import provenance_card
                    from ..functions import check_active_graph
                    _ok, _g = check_active_graph(context, show_message=False)
                    if _ok and _g is not None:
                        provenance_card.draw(layout, context,
                                             provenance_card.resource_of_object(_g, lod_obj, scene))
                except Exception as exc:  # noqa: BLE001 — a card never breaks the panel
                    print(f"[RM] where it comes from: {exc}")

            # Show the list of associated epochs
            box = layout.box()
            row = box.row(align=True)
            row.label(text=f"Epochs for {item.name}:", icon='TIME')
            help_op = row.operator("em.help_popup", text="", icon='QUESTION')
            help_op.title = "RM Epochs"
            help_op.text = (
                "Epochs the RM belongs to. One is marked\n"
                "as 'first' (filled keyframe icon). Filters\n"
                "in the Stratigraphy Manager use these to\n"
                "decide which RMs to show at a given time."
            )
            help_op.url = "panels/rm_manager.html#rm-epochs"
            help_op.project = 'em_tools'
            
            # Sublist of epochs
            row = box.row()
            row.template_list(
                "RM_UL_EpochList", "rm_epochs",
                item, "epochs",
                item, "active_epoch_index",
                rows=3  # Limit to 3 rows by default
            )
            
            # If there's a mismatch, show a warning and buttons to resolve it
            if item.epoch_mismatch:
                row = box.row()
                row.alert = True
                row.label(text="Epoch Mismatch Detected!", icon='ERROR')
                
                row = box.row(align=True)
                row.operator("rm.show_mismatch_details", icon='INFO')
                
                row = box.row(align=True)
                if graph_available:
                    row.operator("rm.resolve_mismatches", text="Use Graph Epochs", icon='NODE_MATERIAL').use_graph_epochs = True
                row.operator("rm.resolve_mismatches", text="Use Scene Epochs", icon='OBJECT_DATA').use_graph_epochs = False
        
        # Tileset properties — collapsible per-row panel shown only
        # when the active row is a tileset. The "Add Tileset" action
        # lives in the top header row (next to cleanup); no section
        # header is drawn here to keep the sidebar tidy.
        if has_active_epoch and 0 <= scene.rm_list_index < len(scene.rm_list):
            rm_item = scene.rm_list[scene.rm_list_index]
            obj = get_object_cache().get_object(rm_item.name)
            if obj and "tileset_path" in obj:
                box = layout.box()
                row = box.row()
                row.prop(
                    scene.rm_settings, "show_tileset_properties",
                    icon="TRIA_DOWN" if scene.rm_settings.show_tileset_properties else "TRIA_RIGHT",
                    text=f"Tileset: {rm_item.name}",
                    emboss=False,
                )

                if scene.rm_settings.show_tileset_properties:
                    row = box.row(align=True)
                    tileset_icon = icons_manager.get_icon_value("tileset")
                    if tileset_icon:
                        row.label(text="", icon_value=tileset_icon)
                    else:
                        row.label(text="", icon='ORIENTATION_GLOBAL')
                    row.prop(obj, '["tileset_path"]', text="")
                    op = row.operator("rm.set_tileset_path", text="",
                                      icon='FILEBROWSER')
                    op.object_name = obj.name
                    #: impacchettare una cartella in `.3tz` lo fa 3DSC
                    op = row.operator("rm.pack_tileset_3tz", text="",
                                      icon='PACKAGE')
                    op.object_name = obj.name

                    path = obj.get("tileset_path", "")
                    if path and not os.path.exists(bpy.path.abspath(path)):
                        row = box.row()
                        row.alert = True
                        row.label(text="Warning: File not found!", icon='ERROR')
                    # MICRO tileset, shift e epoche · the frame of its file
                    from .frame_operators import draw_frame
                    draw_frame(box, obj, object_name=obj.name)

        # Settings (collapsible) — kept at the bottom so routine per-row
        # editing (tilesets, epochs) stays above the fold.
        box = layout.box()
        row = box.row()
        row.prop(scene.rm_settings, "show_settings",
                icon="TRIA_DOWN" if scene.rm_settings.show_settings else "TRIA_RIGHT",
                text="Settings",
                emboss=False)

        if scene.rm_settings.show_settings:
            row = box.row()
            row.prop(scene.rm_settings, "zoom_to_selected")

            if em_tools.experimental_features:
                row = box.row()
                row.prop(scene.rm_settings, "show_mismatches")
                row = box.row()
                row.prop(scene.rm_settings, "auto_update_on_load")

# NOTE: VIEW3D_PT_RMDoc_Manager has been moved to document_manager/ui.py
# as a standalone panel (bl_order=3) rather than a sub-panel of RM Manager.

classes = [
    VIEW3D_PT_RM_Manager,
    RM_UL_List,
    RM_UL_EpochList,
    RMCONTAINER_UL_list,
    RM_MT_epoch_selector,
]


def _register_class_once(cls):
    try:
        bpy.utils.register_class(cls)
    except ValueError:
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
        bpy.utils.register_class(cls)


def register_ui():
    for cls in classes:
        _register_class_once(cls)


def unregister_ui():
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
