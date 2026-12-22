"""
Operators for the Stratigraphy Manager
This module contains all the operators needed for interacting with
stratigraphic units in the 3D viewport and in the UI lists.
"""

import bpy
import os
from bpy.props import StringProperty, IntProperty, BoolProperty
from bpy.types import Operator

from ..functions import check_material_presence, em_setup_mat_cycles, update_icons
from ..functions import select_list_element_from_obj_proxy, em_log
from ..us_types import US_PROPER_TYPES

from s3dgraphy.utils.utils import manage_id_prefix, get_base_name, add_graph_prefix

# Global flag to bypass filter update functions
_em_bypass_filter_update = False

def repopulate_list_without_sync(context):
    """
    Ripopola la lista stratigraphica senza fare sync della visibilità.
    Usato quando si disabilitano i filtri ma non si vuole modificare la visibilità degli oggetti.
    """
    from ..functions import is_graph_available, EM_list_clear
    from ..populate_lists import populate_stratigraphic_node

    scene = context.scene
    strat = scene.em_tools.stratigraphy

    # Get graph
    graph_exists, graph = is_graph_available(context)
    if not graph_exists:
        return

    # Save current selection
    current_selected = None
    if strat.units_index >= 0 and strat.units_index < len(strat.units):
        current_selected = strat.units[strat.units_index].name

    # Clear list
    EM_list_clear(context, "em_list")

    # Get all stratigraphic nodes
    strat_nodes = [node for node in graph.nodes
                   if hasattr(node, 'node_type') and
                   node.node_type in US_PROPER_TYPES]

    # Repopulate list
    from ..populate_lists import build_instance_chains
    instance_chains = build_instance_chains(graph)
    for i, node in enumerate(strat_nodes):
        populate_stratigraphic_node(scene, node, i, graph, instance_chains)

    # Restore index
    if len(strat.units) > 0:
        strat.units_index = 0
        # Try to restore previous selection
        if current_selected:
            for i, item in enumerate(strat.units):
                if item.name == current_selected:
                    strat.units_index = i
                    break
    else:
        strat.units_index = -1

def disable_filters_safely(context):
    """
    Disabilita i filtri E ripopola la lista senza fare sync.
    Questo permette di resettare i filtri mantenendo lo stato di visibilità degli oggetti.
    """
    global _em_bypass_filter_update

    scene = context.scene

    # Set bypass flag to prevent update functions from running
    _em_bypass_filter_update = True

    # Disable filters (non triggera filter_lists grazie al bypass)
    scene.filter_by_epoch = False
    scene.filter_by_activity = False

    # Remove bypass flag
    _em_bypass_filter_update = False

    # Ripopola la lista manualmente (senza sync)
    repopulate_list_without_sync(context)

def find_layer_collection(layer_collection, collection_name):
    """Trova ricorsivamente un layer_collection dato il nome della collection"""
    if layer_collection.name == collection_name:
        return layer_collection
    
    for child in layer_collection.children:
        found = find_layer_collection(child, collection_name)
        if found:
            return found
    return None

def activate_collection_fully(context, collection):
    """
    Attiva completamente una collezione sia a livello base che nel view layer
    E attiva ricorsivamente tutte le collezioni padre.
    
    Retrocompatibile con tutte le versioni di Blender (non usa layer_collection.parent)
    Returns: True se la collezione è stata attivata, False se era già attiva
    """
    was_activated = False
    
    # 1. Attiva collection base
    if collection.hide_viewport:
        collection.hide_viewport = False
        was_activated = True
    
    # 2. Attiva layer collection nel view layer
    layer_collection = find_layer_collection(context.view_layer.layer_collection, collection.name)
    if layer_collection and layer_collection.exclude:
        layer_collection.exclude = False
        was_activated = True
        
        # 3. ATTIVA RICORSIVAMENTE tutte le collezioni padre
        # Metodo retrocompatibile: costruisce il percorso dalla root
        def build_path_to_target(layer_col, target_name, path=None):
            """Costruisce il percorso dalla root alla collezione target"""
            if path is None:
                path = []
            
            if layer_col.name == target_name:
                path.append(layer_col)
                return True
            
            # Cerca ricorsivamente nei figli
            for child in layer_col.children:
                if build_path_to_target(child, target_name, path):
                    # Inserisci questo nodo all'inizio del path (prima del figlio)
                    path.insert(0, layer_col)
                    return True
            
            return False
        
        # Costruisci il path dalla root alla collezione target
        path = []
        if build_path_to_target(context.view_layer.layer_collection, collection.name, path):
            # Attiva tutte le collezioni nel percorso (esclusa la root del view layer)
            for layer_col in path:
                if layer_col != context.view_layer.layer_collection:
                    if layer_col.exclude:
                        layer_col.exclude = False
                        was_activated = True
    
    return was_activated

class EM_strat_toggle_visibility(Operator):
    bl_idname = "em.strat_toggle_visibility"
    bl_label = "Toggle Stratigraphy Visibility"
    bl_description = "Toggle visibility of the selected proxy in the scene"
    bl_options = {"REGISTER", "UNDO"}
    
    index: IntProperty(default=-1)  # type: ignore # -1 means use the active index
    
    def execute(self, context):
        """
        Toggle visibility for a single stratigraphic unit.

        ✅ CLEAN VERSION: Uses only scene.em_tools.stratigraphy paths
        ✅ UPDATED: Now uses all three visibility systems (viewport, render, restricted view layer)
        ✅ FIXED: Now uses graph prefix to find objects correctly
        ✅ FIXED: Disables active filters when toggling manually
        """
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name
        from ..functions import is_graph_available

        scene = context.scene
        strat = scene.em_tools.stratigraphy  # ✅ Nuovo

        # Disable active filters when manually toggling visibility
        if scene.filter_by_epoch or scene.filter_by_activity:
            scene.filter_by_epoch = False
            scene.filter_by_activity = False
            bpy.ops.em.reset_filters()

        index = self.index if self.index >= 0 else strat.units_index

        if index >= 0 and index < len(strat.units):
            item = strat.units[index]

            # ✅ FIXED: Get the graph and convert name with prefix
            graph_exists, graph = is_graph_available(context)
            active_graph = graph if graph_exists else None

            # ✅ OPTIMIZED: Use object cache for O(1) lookup
            from ..object_cache import get_object_cache

            # Convert node name to proxy name with graph prefix
            proxy_name = node_name_to_proxy_name(item.name, context=context, graph=active_graph)
            obj = get_object_cache().get_object(proxy_name)

            if obj:
                # Toggle visibility using ALL THREE systems
                new_visibility = not obj.hide_viewport

                # 1. Restricted View Layer (hide_set)
                obj.hide_set(not new_visibility)

                # 2. Viewport visibility
                obj.hide_viewport = not new_visibility

                # 3. Render visibility
                obj.hide_render = not new_visibility

                item.is_visible = new_visibility

                # If the object is shown, activate its collections
                if new_visibility:
                    self.activate_object_collections(obj, context)

                return {'FINISHED'}
            else:
                self.report({'WARNING'}, f"Object '{proxy_name}' not found in scene")

        return {'CANCELLED'}
    
    def is_in_hidden_collection(self, obj, context):
        """Check if the object is in a hidden collection."""
        for collection in bpy.data.collections:
            if obj.name in collection.objects and collection.hide_viewport:
                return True
        return False
    
    def activate_object_collections(self, obj, context):
        """Activate all collections containing the object."""
        activated_collections = []
        
        for collection in bpy.data.collections:
            if obj.name in collection.objects:
                if activate_collection_fully(context, collection):
                    activated_collections.append(collection.name)
        
        if activated_collections:
            self.show_activation_message(", ".join(activated_collections))
    
    def show_activation_message(self, collection_names):
        def draw(self, context):
            self.layout.label(text="The following collections have been activated:")
            self.layout.label(text=collection_names)
        
        bpy.context.window_manager.popup_menu(draw, title="Collections Activated", icon='INFO')

class EM_strat_sync_visibility(Operator):
    bl_idname = "em.strat_sync_visibility"
    bl_label = "Sync Stratigraphy Visibility"
    bl_description = "Synchronize visibility of proxies and RM objects with the current selections"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        scene = context.scene
        
        # Handle proxy visibility sync
        if scene.sync_list_visibility:
            self.sync_proxy_visibility(context)
            
        # Handle RM visibility sync
        if scene.sync_rm_visibility:
            self.sync_rm_visibility(context)
            # the containers' alternatives (a tileset stands as a box): seen
            # in their container's epochs — its members', else its own
            # (MICRO tileset, shift e epoche, 25 Oct 2026)
            try:
                from ..rm_manager.alternative_operators import apply_all_views
                apply_all_views(context)
            except Exception as exc:  # noqa: BLE001 — the sync never fails for it
                print(f"[RM visibility] alternatives not applied: {exc}")
            
        return {'FINISHED'}
    
    def sync_proxy_visibility(self, context):
        """
        Synchronize proxy visibility with filtered list.

        ✅ CLEAN VERSION: Uses only scene.em_tools.stratigraphy paths
        """
        scene = context.scene
        strat = scene.em_tools.stratigraphy  # ✅ Nuovo

        # ✅ Usa SOLO nuovo path
        visible_proxy_names = {item.name for item in strat.units}

        # ✅ FIX: Get ALL stratigraphic nodes from graph to build complete proxy list
        from ..object_cache import get_object_cache
        from ..functions import is_graph_available
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name

        cache = get_object_cache()

        # Get graph to access ALL stratigraphic nodes
        graph_exists, graph = is_graph_available(context)
        if not graph_exists:
            return  # Can't sync without graph

        # Get ALL stratigraphic node names from graph (not just filtered list)
        all_strat_node_names = set()
        for node_type in US_PROPER_TYPES:
            for node in graph.indices.nodes_by_type.get(node_type, []):
                if hasattr(node, 'name'):
                    all_strat_node_names.add(node.name)

        # Build list of ALL proxy objects that correspond to stratigraphic nodes
        proxy_objects = []
        collections_with_visible = set()

        for node_name in all_strat_node_names:
            # Convert node name to proxy name (with graph prefix)
            proxy_name = node_name_to_proxy_name(node_name, context=context, graph=graph)
            obj = cache.get_object(proxy_name)

            if obj and obj.type == 'MESH':
                proxy_objects.append(obj)

                # Track collections that contain visible proxies (for activation)
                if node_name in visible_proxy_names:
                    for collection in bpy.data.collections:
                        if obj.name in collection.objects:
                            collections_with_visible.add(collection)

        # Activate collections that contain visible proxies
        activated_collections = []
        for collection in collections_with_visible:
            if activate_collection_fully(context, collection):
                activated_collections.append(collection.name)
        
        # Hide/Show proxy objects based on the list using ALL THREE visibility systems
        hidden_count = 0
        shown_count = 0

        for obj in proxy_objects:
            if get_base_name(obj.name) in visible_proxy_names:
                # Object should be visible AND renderable using ALL THREE systems
                if obj.hide_viewport or obj.hide_render:
                    # 1. Restricted View Layer (hide_set)
                    obj.hide_set(False)
                    # 2. Viewport visibility
                    obj.hide_viewport = False
                    # 3. Render visibility
                    obj.hide_render = False
                    shown_count += 1
            else:
                # Object should be hidden AND non-renderable using ALL THREE systems
                if not obj.hide_viewport or not obj.hide_render:
                    # 1. Restricted View Layer (hide_set)
                    try:
                        obj.hide_set(True)
                    except RuntimeError:
                        pass
                    # 2. Viewport visibility
                    obj.hide_viewport = True
                    # 3. Render visibility
                    obj.hide_render = True
                    hidden_count += 1
        
        # ✅ Update icons SOLO nuova lista (no dual-sync!)
        # ✅ OPTIMIZED: Reuse cache from above
        for item in strat.units:
            obj = cache.get_object(get_base_name(item.name))
            if obj:
                item.is_visible = not obj.hide_viewport
        
        # Report results
        message = f"Proxy visibility and render synchronized: {shown_count} shown, {hidden_count} hidden"
        if activated_collections:
            message += f". Activated collections: {', '.join(activated_collections)}"
        
        self.report({'INFO'}, message)
        
    def sync_rm_visibility(self, context):
        """Synchronize RM object visibility based on active epoch or horizon."""
        scene = context.scene
        is_landscape = getattr(scene, 'landscape_mode_active', False)

        if is_landscape:
            self._sync_rm_landscape(context)
        else:
            self._sync_rm_single(context)

    def _collect_rm_objects(self, context):
        """Collect all RM objects from rm_list and RM collection."""
        from ..object_cache import get_object_cache
        scene = context.scene
        cache = get_object_cache()
        rm_objects = []

        for item in scene.rm_list:
            obj = cache.get_object(item.name)
            if obj and obj.type == 'MESH':
                rm_objects.append((obj, item))

        rm_collection = bpy.data.collections.get('RM')
        if rm_collection:
            for obj in rm_collection.objects:
                if obj.type == 'MESH' and not any(o[0] == obj for o in rm_objects):
                    rm_item = None
                    for item in scene.rm_list:
                        if item.name == obj.name:
                            rm_item = item
                            break
                    if rm_item:
                        rm_objects.append((obj, rm_item))

        return rm_objects

    def _rm_belongs_to_epoch(self, rm_item, epoch_name):
        """Check if an RM item belongs to a given epoch by name."""
        if rm_item.first_epoch == epoch_name:
            return True
        for epoch_item in rm_item.epochs:
            if epoch_item.name == epoch_name:
                return True
        return False

    def _apply_rm_visibility(self, context, rm_objects, visible_rm_objects, label):
        """Apply visibility to RM objects and activate needed collections."""
        activated_collections = []
        visible_set = set(id(obj) for obj in visible_rm_objects)

        # Activate collections containing visible RM objects
        rm_collection = bpy.data.collections.get('RM')
        collections_to_check = set()
        if rm_collection:
            collections_to_check.add(rm_collection)
        for obj in visible_rm_objects:
            for collection in bpy.data.collections:
                if obj.name in collection.objects:
                    collections_to_check.add(collection)

        for collection in collections_to_check:
            contains_visible = any(obj.name in collection.objects for obj in visible_rm_objects)
            if contains_visible:
                if activate_collection_fully(context, collection):
                    activated_collections.append(collection.name)

        hidden_count = 0
        shown_count = 0
        for obj, rm_item in rm_objects:
            if id(obj) in visible_set:
                if obj.hide_viewport or obj.hide_render:
                    try:
                        obj.hide_set(False)
                    except RuntimeError:
                        pass
                    obj.hide_viewport = False
                    obj.hide_render = False
                    shown_count += 1
            else:
                if not obj.hide_viewport or not obj.hide_render:
                    try:
                        obj.hide_set(True)
                    except RuntimeError:
                        pass
                    obj.hide_viewport = True
                    obj.hide_render = True
                    hidden_count += 1

        message = f"RM visibility and render synchronized: {shown_count} shown, {hidden_count} hidden for {label}"
        if activated_collections:
            message += f". Activated collections: {', '.join(activated_collections)}"
        self.report({'INFO'}, message)

    def _sync_rm_single(self, context):
        """Single graph mode: filter RM by active epoch name."""
        scene = context.scene
        epochs = scene.em_tools.epochs

        if epochs.list_index < 0 or epochs.list_index >= len(epochs.list):
            self.report({'WARNING'}, "No active epoch selected")
            return

        active_epoch = epochs.list[epochs.list_index]
        active_epoch_name = active_epoch.name

        rm_objects = self._collect_rm_objects(context)
        visible = [obj for obj, rm_item in rm_objects
                   if self._rm_belongs_to_epoch(rm_item, active_epoch_name)]

        self._apply_rm_visibility(context, rm_objects, visible, f"epoch '{active_epoch_name}'")

    def _sync_rm_landscape(self, context):
        """Landscape mode: filter RM by horizon time range overlap.

        Each RM has one or more epoch names. We resolve those names to
        time ranges using all loaded graphs, then check for overlap with
        the active CronoFilter horizon.
        """
        scene = context.scene
        cf = scene.cf_settings

        if not cf.horizons or cf.active_horizon_index < 0 or cf.active_horizon_index >= len(cf.horizons):
            self.report({'WARNING'}, "No active horizon selected")
            return

        horizon = cf.horizons[cf.active_horizon_index]
        h_start = float(horizon.start_time)
        h_end = float(horizon.end_time)

        # Build epoch name → (start, end) lookup from all loaded graphs
        from ..landscape_system.populate_functions import get_all_loaded_graphs
        epoch_times = {}  # epoch_name -> (start, end)
        all_graphs = get_all_loaded_graphs(context)
        for graph_code, graph in all_graphs.items():
            for node in graph.nodes:
                if hasattr(node, 'node_type') and node.node_type == 'EpochNode':
                    s = getattr(node, 'start_time', None)
                    e = getattr(node, 'end_time', None)
                    if s is not None and e is not None:
                        try:
                            epoch_times[node.name] = (float(s), float(e))
                        except (ValueError, TypeError):
                            pass

        rm_objects = self._collect_rm_objects(context)

        # For each RM, check if any of its epochs overlap with the horizon
        visible = []
        for obj, rm_item in rm_objects:
            # Collect all epoch names for this RM
            rm_epoch_names = set()
            if rm_item.first_epoch:
                rm_epoch_names.add(rm_item.first_epoch)
            for epoch_item in rm_item.epochs:
                if epoch_item.name:
                    rm_epoch_names.add(epoch_item.name)

            # Check if any epoch time range overlaps with the horizon
            for ep_name in rm_epoch_names:
                if ep_name in epoch_times:
                    ep_start, ep_end = epoch_times[ep_name]
                    if ep_start <= h_end and ep_end >= h_start:
                        visible.append(obj)
                        break

        self._apply_rm_visibility(context, rm_objects, visible, f"horizon '{horizon.label}'")

class EM_strat_show_all_proxies(Operator):
    """Show all proxy objects"""
    bl_idname = "em.strat_show_all_proxies"
    bl_label = "Show All Proxies"
    bl_description = "Show all proxy objects with render enabled"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Reset epoch visibility toggles
        bpy.ops.epoch_manager.reset_visibility_ui()

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # Show all proxies
        shown_count = self.sync_all_proxies(scene, context)

        self.report({'INFO'}, f"All proxies shown and made renderable: {shown_count} objects")
        return {'FINISHED'}
    
    def sync_all_proxies(self, scene, context):
        """
        Show all proxy objects.

        ✅ CLEAN VERSION: Uses only scene.em_tools.stratigraphy paths
        ✅ USES get_base_name to handle graph prefixes correctly
        ✅ OPTIMIZED: O(n) instead of O(n⁴) using object cache and lookup dicts
        """
        from ..object_cache import get_object_cache

        strat = scene.em_tools.stratigraphy  # ✅ Nuovo

        # Use the same logic as sync_proxy_visibility but without filtering
        proxy_objects = []
        proxy_objects_set = set()
        activated_collections = []

        # Strategy: Look for collections that contain objects matching our em_list names
        proxy_collections = set()

        # ✅ OPTIMIZED: Get all mesh objects once from cache - O(1)
        cache = get_object_cache()
        all_mesh_objects = cache.get_mesh_objects()

        # ✅ OPTIMIZED: Build lookup dict by base name - O(n)
        mesh_by_base_name = {}
        for obj in all_mesh_objects:
            base_name = get_base_name(obj.name)
            if base_name not in mesh_by_base_name:
                mesh_by_base_name[base_name] = []
            mesh_by_base_name[base_name].append(obj)

        # ✅ OPTIMIZED: Build collection membership dict - O(n)
        obj_to_collections = {}
        for collection in bpy.data.collections:
            for obj in collection.objects:
                if obj not in obj_to_collections:
                    obj_to_collections[obj] = []
                obj_to_collections[obj].append(collection)

        # First pass: identify which collections contain objects from em_list
        # ✅ Usa SOLO nuovo path E get_base_name per gestire prefissi grafo
        all_em_list_names = {item.name for item in strat.units}

        # ✅ OPTIMIZED: Direct lookup instead of nested loops - O(n)
        for item_name in all_em_list_names:
            matching_objs = mesh_by_base_name.get(item_name, [])
            for obj in matching_objs:
                # Add object to proxy list
                if obj not in proxy_objects_set:
                    proxy_objects.append(obj)
                    proxy_objects_set.add(obj)

                # Get collections for this object
                obj_collections = obj_to_collections.get(obj, [])
                for collection in obj_collections:
                    proxy_collections.add(collection)

        # Add the original "Proxy" collection if it exists
        proxy_collection = bpy.data.collections.get('Proxy')
        if proxy_collection:
            proxy_collections.add(proxy_collection)
            # Add all mesh objects from Proxy collection
            for obj in proxy_collection.objects:
                if obj.type == 'MESH' and obj not in proxy_objects_set:
                    proxy_objects.append(obj)
                    proxy_objects_set.add(obj)

        # Activate all proxy collections
        for collection in proxy_collections:
            if activate_collection_fully(context, collection):
                activated_collections.append(collection.name)

        # Show ALL proxy objects and make them renderable
        shown_count = 0
        for obj in proxy_objects:
            was_hidden = obj.hide_viewport or obj.hide_render
            # Usa hide_set() per gestire correttamente la visibilità
            obj.hide_set(False)
            obj.hide_viewport = False
            obj.hide_render = False
            if was_hidden:
                shown_count += 1

        # ✅ Update icons SOLO nuova lista (no dual-sync!)
        # ✅ Cerca oggetti iterando e confrontando il base_name
        for item in strat.units:
            # Cerca l'oggetto con base_name corrispondente
            for obj in bpy.data.objects:
                if get_base_name(obj.name) == item.name:
                    item.is_visible = not obj.hide_viewport
                    break

        # MOSTRA messaggio collezioni attivate (riusa la funzione esistente)
        if activated_collections:
            self.show_activation_message(", ".join(activated_collections))

        return shown_count
    
    def show_activation_message(self, collection_names):
        """Mostra il messaggio delle collezioni attivate"""
        def draw(self, context):
            self.layout.label(text="The following collections have been activated:")
            self.layout.label(text=collection_names)
        
        bpy.context.window_manager.popup_menu(draw, title="Collections Activated", icon='INFO')

class EM_strat_show_all_rms(Operator):
    """Show all RM objects"""
    bl_idname = "em.strat_show_all_rms"
    bl_label = "Show All RMs"
    bl_description = "Show all RM objects with render enabled"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # Show all RMs without affecting proxies
        shown_count = self.sync_all_rms(scene, context)

        self.report({'INFO'}, f"All RM objects shown and made renderable: {shown_count} objects")
        return {'FINISHED'}
    
    def sync_all_rms(self, scene, context):
        """Show all RM objects using the existing system logic.

        Three sources of RM candidates are unioned:

        1. ``scene.rm_list`` — the legacy enumeration plus every
           container-promoted entry.
        2. The conventional ``RM`` Blender collection (legacy).
        3. ``scene.rm_containers[*].mesh_names`` — DP-47 containers.
           A mesh can be added to a container without an active epoch
           (the container ops warn and proceed), so without this
           source those container-only RMs would be invisible to
           the Visual Manager show/hide pair.

        Each candidate has ALL THREE Blender visibility flags
        cleared (``hide_set(False)`` for the per-view-layer eye
        icon plus ``hide_viewport`` and ``hide_render``). Without
        ``hide_set(False)`` anything the user hid via the H key or
        the outliner eye icon would stay hidden after a SHOW click —
        which is the symptom the user reports as
        "the RM show button doesn't show anything".

        Candidate type is now checked with ``is_rm_candidate`` (the
        same predicate the container subsystem uses) so CURVE and
        plain-EMPTY RMs (Cesium tilesets ride on EMPTY objects with
        a ``tileset_path`` custom property) are no longer silently
        skipped.
        """
        shown_count = 0
        activated_collections = []

        # ✅ OPTIMIZED: Use object cache for batch lookups
        from ..object_cache import get_object_cache
        cache = get_object_cache()
        # Defensive: scene may have been reshuffled (LOD switch,
        # rename, container moves) since the cache last rebuilt.
        # The cache only auto-rebuilds on object count change, so a
        # rename that keeps the count constant leaves it stale.
        try:
            cache.invalidate()
        except Exception:
            pass

        # is_rm_candidate matches the same predicate used by the
        # container subsystem (MESH / CURVE / plain EMPTY). Keeping
        # the filter in sync with promote_to_rm and the container
        # add-mesh paths avoids the previous MESH-only restriction
        # that hid non-MESH RMs from show/hide.
        try:
            from ..rm_manager.containers import is_rm_candidate
        except Exception:
            def is_rm_candidate(o):
                return o is not None and o.type == 'MESH'

        # Use the SAME logic as sync_rm_visibility but without epoch filtering
        rm_objects = []

        # Source 1 — rm_list (legacy + container-promoted entries)
        for item in scene.rm_list:
            obj = cache.get_object(item.name)
            if obj is not None and is_rm_candidate(obj):
                rm_objects.append(obj)

        # Source 2 — explicit 'RM' Blender collection (legacy)
        rm_collection = bpy.data.collections.get('RM')
        if rm_collection:
            for obj in rm_collection.objects:
                if is_rm_candidate(obj) and obj not in rm_objects:
                    rm_objects.append(obj)

            # ATTIVA COMPLETAMENTE la collezione RM (base + view layer)
            if activate_collection_fully(context, rm_collection):
                activated_collections.append('RM')

        # Source 3 — DP-47 RM containers. A mesh can live in a
        # container without being in rm_list (when "Add selected" is
        # invoked without an active epoch — the operator warns but
        # proceeds). Without this loop those container-only RMs are
        # invisible to the Visual Manager show/hide pair.
        for container in getattr(scene, "rm_containers", []):
            for entry in container.mesh_names:
                obj = cache.get_object(entry.name)
                if (obj is not None
                        and is_rm_candidate(obj)
                        and obj not in rm_objects):
                    rm_objects.append(obj)

        # ATTIVA anche eventuali altre collezioni che contengono RM
        for obj in rm_objects:
            for collection in bpy.data.collections:
                if obj.name in collection.objects:
                    if activate_collection_fully(context, collection):
                        if collection.name not in activated_collections:
                            activated_collections.append(collection.name)

        # Show and make renderable ALL RM objects — touching every
        # visibility flag unconditionally. The previous version
        # gated the body on ``obj.hide_viewport or obj.hide_render``,
        # which made it a no-op for anything hidden purely via the
        # outliner eye icon (``hide_get() == True``).
        for obj in rm_objects:
            was_hidden = (
                obj.hide_viewport
                or obj.hide_render
                or obj.hide_get()
            )
            try:
                obj.hide_set(False)
            except RuntimeError:
                # Object may not be visible in the current view layer;
                # the viewport flag below still takes effect.
                pass
            obj.hide_viewport = False
            obj.hide_render = False
            if was_hidden:
                shown_count += 1

        # MOSTRA messaggio collezioni attivate
        if activated_collections:
            self.show_activation_message(", ".join(activated_collections))

        return shown_count
    
    def show_activation_message(self, collection_names):
        """Mostra il messaggio delle collezioni attivate"""
        def draw(self, context):
            self.layout.label(text="The following collections have been activated:")
            self.layout.label(text=collection_names)
        
        bpy.context.window_manager.popup_menu(draw, title="Collections Activated", icon='INFO')


class EM_strat_hide_all_proxies(Operator):
    """Hide all proxy objects"""
    bl_idname = "em.strat_hide_all_proxies"
    bl_label = "Hide All Proxies"
    bl_description = "Hide all proxy objects in the viewport and disable rendering"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        strat = scene.em_tools.stratigraphy

        # Reset epoch visibility toggles
        bpy.ops.epoch_manager.reset_visibility_ui()

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # Hide all proxy objects
        # ✅ Cerca oggetti iterando su TUTTI gli oggetti e confrontando il base_name
        hidden_count = 0
        all_em_list_names = {item.name for item in strat.units}

        for obj_name in all_em_list_names:
            # Cerca tra TUTTI gli oggetti della scena
            for obj in bpy.data.objects:
                if obj.type == 'MESH' and get_base_name(obj.name) == obj_name:
                    try:
                        obj.hide_set(True)
                    except RuntimeError:
                        pass
                    obj.hide_viewport = True
                    obj.hide_render = True
                    hidden_count += 1

        # Update icon visibility
        # ✅ Cerca oggetti iterando e confrontando il base_name
        for item in strat.units:
            # Cerca l'oggetto con base_name corrispondente
            for obj in bpy.data.objects:
                if get_base_name(obj.name) == item.name:
                    item.is_visible = not obj.hide_viewport
                    break

        self.report({'INFO'}, f"All proxies hidden: {hidden_count} objects")
        return {'FINISHED'}


class EM_strat_hide_all_rms(Operator):
    """Hide all RM objects.

    Symmetric to :class:`EM_strat_show_all_rms`: iterates the same
    three sources (``rm_list``, the ``RM`` Blender collection,
    ``rm_containers[*].mesh_names``) and clears ALL THREE visibility
    flags on each — ``hide_set(True)`` for the per-view-layer eye
    icon plus ``hide_viewport`` and ``hide_render``. Without the
    ``hide_set`` call visibility ended up in an inconsistent state
    (viewport hidden but eye icon still ON) which then broke the
    SHOW pair.
    """
    bl_idname = "em.strat_hide_all_rms"
    bl_label = "Hide All RMs"
    bl_description = "Hide all RM objects in the viewport and disable rendering"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # ✅ OPTIMIZED: Use object cache for batch lookups
        from ..object_cache import get_object_cache
        cache = get_object_cache()
        try:
            cache.invalidate()
        except Exception:
            pass

        try:
            from ..rm_manager.containers import is_rm_candidate
        except Exception:
            def is_rm_candidate(o):
                return o is not None and o.type == 'MESH'

        # Collect candidate RMs from the same three sources used by
        # the SHOW pair — see EM_strat_show_all_rms.sync_all_rms for
        # rationale. Using a list (not a set) preserves first-seen
        # ordering so the report message stays deterministic.
        rm_objects = []

        for item in scene.rm_list:
            obj = cache.get_object(item.name)
            if obj is not None and is_rm_candidate(obj):
                rm_objects.append(obj)

        rm_collection = bpy.data.collections.get('RM')
        if rm_collection:
            for obj in rm_collection.objects:
                if is_rm_candidate(obj) and obj not in rm_objects:
                    rm_objects.append(obj)

        for container in getattr(scene, "rm_containers", []):
            for entry in container.mesh_names:
                obj = cache.get_object(entry.name)
                if (obj is not None
                        and is_rm_candidate(obj)
                        and obj not in rm_objects):
                    rm_objects.append(obj)

        # Hide all candidate RMs — unconditional clear of every flag.
        hidden_count = 0
        for obj in rm_objects:
            was_visible = (
                not obj.hide_viewport
                or not obj.hide_render
                or not obj.hide_get()
            )
            try:
                obj.hide_set(True)
            except RuntimeError:
                pass
            obj.hide_viewport = True
            obj.hide_render = True
            if was_visible:
                hidden_count += 1

        self.report({'INFO'}, f"All RM objects hidden: {hidden_count} objects")
        return {'FINISHED'}


class EM_strat_show_all_special_finds(Operator):
    """Show all Special Find objects.

    Touches ALL THREE Blender visibility flags (``hide_set(False)``
    for the per-view-layer eye icon plus ``hide_viewport`` and
    ``hide_render``) so any SF hidden via the outliner eye icon or
    the H key is also recovered. Without ``hide_set(False)`` the
    SHOW button looked like a no-op for any SF the user had hidden
    via the eye icon, mirroring the RM bug fixed in the same pass.
    """
    bl_idname = "em.strat_show_all_special_finds"
    bl_label = "Show All Special Finds"
    bl_description = "Show all Special Find objects in the viewport and enable rendering"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # Find and show all Special Find objects
        shown_count = 0
        sf_collection = bpy.data.collections.get('SF')

        if sf_collection:
            # Activate collection
            activate_collection_fully(context, sf_collection)

            # Show all SF objects — touching every visibility flag
            # unconditionally so an SF hidden via the eye icon is
            # also recovered.
            for obj in sf_collection.objects:
                if obj.type == 'MESH':
                    was_hidden = (
                        obj.hide_viewport
                        or obj.hide_render
                        or obj.hide_get()
                    )
                    try:
                        obj.hide_set(False)
                    except RuntimeError:
                        pass
                    obj.hide_viewport = False
                    obj.hide_render = False
                    if was_hidden:
                        shown_count += 1

        self.report({'INFO'}, f"All Special Finds shown: {shown_count} objects")
        return {'FINISHED'}


class EM_strat_hide_all_special_finds(Operator):
    """Hide all Special Find objects.

    Symmetric to :class:`EM_strat_show_all_special_finds`: touches
    ``hide_set(True)`` plus ``hide_viewport`` and ``hide_render`` so
    visibility state stays consistent across the three flags.
    """
    bl_idname = "em.strat_hide_all_special_finds"
    bl_label = "Hide All Special Finds"
    bl_description = "Hide all Special Find objects in the viewport and disable rendering"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync
        disable_filters_safely(context)

        # Find and hide all Special Find objects
        hidden_count = 0
        sf_collection = bpy.data.collections.get('SF')

        if sf_collection:
            # Hide all SF objects — touching every visibility flag
            # so SHOW can later recover state cleanly.
            for obj in sf_collection.objects:
                if obj.type == 'MESH':
                    was_visible = (
                        not obj.hide_viewport
                        or not obj.hide_render
                        or not obj.hide_get()
                    )
                    try:
                        obj.hide_set(True)
                    except RuntimeError:
                        pass
                    obj.hide_viewport = True
                    obj.hide_render = True
                    if was_visible:
                        hidden_count += 1

        self.report({'INFO'}, f"All Special Finds hidden: {hidden_count} objects")
        return {'FINISHED'}


class EM_strat_show_all_rmdocs(Operator):
    """Show all RMDoc quads (and their cameras)"""
    bl_idname = "em.strat_show_all_rmdocs"
    bl_label = "Show All RMDocs"
    bl_description = (
        "Show all RMDoc quads and their associated cameras with "
        "render enabled"
    )
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync (mirrors the
        # other show/hide-all operators).
        disable_filters_safely(context)

        shown_quads, shown_cams = self.sync_all_rmdocs(scene, context)

        self.report({'INFO'},
                    f"All RMDoc quads shown: {shown_quads} quads, "
                    f"{shown_cams} cameras")
        return {'FINISHED'}

    def sync_all_rmdocs(self, scene, context):
        """Show every quad in ``scene.rmdoc_list`` plus its associated
        camera, and activate the collections that hold them. Mirrors
        :class:`EM_strat_show_all_rms` so the four show/hide pairs
        (proxies, RMs, special finds, RMDocs) all behave the same.
        """
        shown_quads = 0
        shown_cams = 0
        activated_collections = []

        from ..object_cache import get_object_cache
        cache = get_object_cache()
        # Defensive: stale cache after a rename / LOD switch would
        # silently drop quads or cameras from the show set.
        try:
            cache.invalidate()
        except Exception:
            pass

        rmdoc_objects = []
        rmdoc_cameras = []
        for item in getattr(scene, "rmdoc_list", []):
            obj = cache.get_object(item.name)
            if obj is not None:
                rmdoc_objects.append(obj)
            # Each RMDocItem optionally carries the name of an
            # associated camera (set during sync from custom prop
            # ``em_camera_name`` or from a child CAMERA object). Pull
            # the camera object too so visibility stays in lock-step
            # with its quad.
            if getattr(item, "has_camera", False):
                cam_name = getattr(item, "camera_object_name", "") or ""
                if cam_name:
                    cam_obj = cache.get_object(cam_name)
                    if cam_obj is not None and cam_obj not in rmdoc_cameras:
                        rmdoc_cameras.append(cam_obj)

        # Activate the conventional 'RMDoc' collection if it exists.
        rmdoc_collection = bpy.data.collections.get('RMDoc')
        if rmdoc_collection:
            for obj in rmdoc_collection.objects:
                if obj not in rmdoc_objects:
                    rmdoc_objects.append(obj)
            if activate_collection_fully(context, rmdoc_collection):
                activated_collections.append('RMDoc')

        # Activate the 'Layouts' collection (renamed from the legacy
        # 'CAMS' in EM Tools 1.6.0-dev.8) used by the camera label
        # tools — see visual_manager. RMDoc cameras commonly live
        # there. Lookup prefers the new name and falls back to the
        # legacy 'CAMS' so projects authored against earlier dev
        # builds keep working.
        cams_collection = (bpy.data.collections.get('Layouts')
                           or bpy.data.collections.get('CAMS'))
        if cams_collection:
            if activate_collection_fully(context, cams_collection):
                activated_collections.append(cams_collection.name)

        # Activate any other collection that happens to host an RMDoc
        # quad or camera — users sometimes keep them grouped by
        # document or epoch.
        for obj in rmdoc_objects + rmdoc_cameras:
            for collection in bpy.data.collections:
                if obj.name in collection.objects:
                    if activate_collection_fully(context, collection):
                        if collection.name not in activated_collections:
                            activated_collections.append(collection.name)

        # Show RMDoc quads — touch every visibility flag
        # unconditionally so a quad hidden via the outliner eye icon
        # or the H key is also recovered. Same fix as the RM / SF
        # pairs in this module.
        for obj in rmdoc_objects:
            was_hidden = (
                obj.hide_viewport
                or obj.hide_render
                or obj.hide_get()
            )
            try:
                obj.hide_set(False)
            except RuntimeError:
                pass
            obj.hide_viewport = False
            obj.hide_render = False
            if was_hidden:
                shown_quads += 1

        # Same for the associated cameras.
        for cam in rmdoc_cameras:
            was_hidden = (
                cam.hide_viewport
                or cam.hide_render
                or cam.hide_get()
            )
            try:
                cam.hide_set(False)
            except RuntimeError:
                pass
            cam.hide_viewport = False
            cam.hide_render = False
            if was_hidden:
                shown_cams += 1

        if activated_collections:
            self.show_activation_message(", ".join(activated_collections))

        return shown_quads, shown_cams

    def show_activation_message(self, collection_names):
        def draw(self, context):
            self.layout.label(text="The following collections have been activated:")
            self.layout.label(text=collection_names)

        bpy.context.window_manager.popup_menu(
            draw, title="Collections Activated", icon='INFO')


class EM_strat_hide_all_rmdocs(Operator):
    """Hide all RMDoc quads (and their cameras).

    Symmetric to :class:`EM_strat_show_all_rmdocs`: clears all three
    visibility flags (``hide_set(True)`` plus ``hide_viewport`` and
    ``hide_render``) on every quad and its associated camera.
    """
    bl_idname = "em.strat_hide_all_rmdocs"
    bl_label = "Hide All RMDocs"
    bl_description = (
        "Hide all RMDoc quads and their associated cameras in the "
        "viewport and disable rendering"
    )
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene

        # Disable filters safely without triggering sync.
        disable_filters_safely(context)

        from ..object_cache import get_object_cache
        cache = get_object_cache()
        try:
            cache.invalidate()
        except Exception:
            pass

        def _hide_one(obj):
            """Hide ``obj`` via all three Blender visibility flags."""
            was_visible = (
                not obj.hide_viewport
                or not obj.hide_render
                or not obj.hide_get()
            )
            try:
                obj.hide_set(True)
            except RuntimeError:
                pass
            obj.hide_viewport = True
            obj.hide_render = True
            return was_visible

        hidden_quads = 0
        hidden_cams = 0
        for item in getattr(scene, "rmdoc_list", []):
            obj = cache.get_object(item.name)
            if obj is not None:
                if _hide_one(obj):
                    hidden_quads += 1
            # Mirror the show operator: keep the associated camera in
            # lock-step so toggling visibility doesn't leave dangling
            # cameras visible without their quad.
            if getattr(item, "has_camera", False):
                cam_name = getattr(item, "camera_object_name", "") or ""
                if cam_name:
                    cam_obj = cache.get_object(cam_name)
                    if cam_obj is not None:
                        if _hide_one(cam_obj):
                            hidden_cams += 1

        self.report({'INFO'},
                    f"All RMDoc quads hidden: {hidden_quads} quads, "
                    f"{hidden_cams} cameras")
        return {'FINISHED'}


class EM_strat_activate_collections(Operator):
    bl_idname = "em.strat_activate_collections"
    bl_label = "Activate Stratigraphy Collections"
    bl_description = "Activate all collections containing proxies in the current list"
    bl_options = {"REGISTER", "UNDO"}
    
    def execute(self, context):
        scene = context.scene
        strat = scene.em_tools.stratigraphy  # ✅ Nuovo

        # Create a set of names that are in the list
        proxy_names = {item.name for item in strat.units}
        activated_collections = []
        
        # Process all collections
        for collection in bpy.data.collections:
            contains_proxy = False
            
            for obj in collection.objects:
                if obj.name in proxy_names:
                    contains_proxy = True
                    break
            
            if contains_proxy:
                if activate_collection_fully(context, collection):
                    activated_collections.append(collection.name)
        
        if activated_collections:
            self.show_activation_message(", ".join(activated_collections))
            self.report({'INFO'}, f"Activated {len(activated_collections)} collections")
        else:
            self.report({'INFO'}, "No hidden collections with proxies found")
        
        return {'FINISHED'}
    
    def show_activation_message(self, collection_names):
        def draw(self, context):
            self.layout.label(text="The following collections have been activated:")
            self.layout.label(text=collection_names)
        
        bpy.context.window_manager.popup_menu(draw, title="Collections Activated", icon='INFO')

class EM_listitem_OT_to3D(Operator):
    bl_idname = "listitem.toobj"
    bl_label = "Use the selected object as this US's proxy"
    bl_description = ("The selected object becomes the proxy of this list's unit: it takes "
                      "the unit's name (Object ▸ EM ▸ «Make it the proxy of…» does the same "
                      "from the object)")
    bl_options = {"REGISTER", "UNDO"}

    list_type: StringProperty() # type: ignore

    @classmethod
    def poll(cls, context):
        obj = context.object
        if obj is None:
            pass
        else:
            return (obj.type in ['MESH'])

    def execute(self, context):

        from ..functions import is_graph_available as check_graph
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name

        scene = context.scene

        # ✅ Map legacy list_type to new em_tools paths
        if self.list_type == "em_list":
            item = scene.em_tools.stratigraphy.units[scene.em_tools.stratigraphy.units_index]
        else:
            # Handle both "em_list" and paradata list formats
            if "." in self.list_type:
                # Already has the full path (e.g., "em_tools.stratigraphy.units")
                item_name_picker_cmd = "scene." + self.list_type + "[scene." + self.list_type + "_index]"
            else:
                # Simple name, need to add em_tools prefix for paradata lists
                if self.list_type.startswith("em_v_") or self.list_type in ["em_extractors_list", "em_sources_list", "em_combiners_list", "em_properties_list"]:
                    item_name_picker_cmd = "scene.em_tools." + self.list_type + "[scene.em_tools." + self.list_type + "_index]"
                else:
                    item_name_picker_cmd = "scene." + self.list_type + "[scene." + self.list_type + "_index]"

            item = eval(item_name_picker_cmd)

        # ✅ Ottieni il grafo attivo
        graph_exists, graph = check_graph(context)
        active_graph = graph if graph_exists else None
        
        # ✅ Converti il nome con prefisso
        proxy_name = node_name_to_proxy_name(item.name, context=context, graph=active_graph)
        context.active_object.name = proxy_name

        # ✅ FIX: Invalidate object cache after renaming
        from ..object_cache import invalidate_object_cache
        invalidate_object_cache()

        update_icons(context, self.list_type)
        if self.list_type == "em_list":
            current_mode = scene.em_tools.proxy_display_mode

            if current_mode == "EM":
                bpy.ops.emset.emmaterial()
            elif current_mode == "Epochs":
                bpy.ops.emset.epochmaterial()
            elif current_mode == "Properties":
                # ✅ Aggiorna i colori dei proxy dopo il rename
                if scene.selected_property and hasattr(scene, 'property_values') and len(scene.property_values) > 0:
                    bpy.ops.visual.apply_colors()
            # Future modalità qui
        return {'FINISHED'}

class EM_OT_proxy_demote(Operator):
    """Inverse of listitem.toobj: sever the proxy ↔ node binding."""
    bl_idname = "em.proxy_demote"
    bl_label = "Demote Proxy from Stratigraphic Node"
    bl_description = (
        "Demote proxy: unlink the selected proxy (or the bound proxy of the "
        "active list row) from its stratigraphic node. The object is kept "
        "intact, renamed with the '_demoted' suffix and repainted with the "
        "magenta 'unlinked' colour"
    )
    bl_options = {"REGISTER", "UNDO"}

    node_name: StringProperty(
        name="Node name",
        description="Demote the proxy bound to this specific node (leave empty to demote the selected proxies)",
        default="",
    ) # type: ignore

    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            return False
        # A loaded graph is a requirement: without it the name-matching
        # layer cannot resolve graph prefixes and the binding state in the
        # list may be stale, so demoting would act on the wrong names
        from ..functions import is_graph_available
        graph_available, _graph = is_graph_available(context)
        if not graph_available:
            cls.poll_message_set("No graph loaded: import a GraphML file first")
            return False
        strat = context.scene.em_tools.stratigraphy
        if len(strat.units) == 0:
            return False
        # Cheap gate only: precise binding checks happen in execute()
        has_mesh_selected = any(o.type == 'MESH' for o in context.selected_objects)
        has_active_row = 0 <= strat.units_index < len(strat.units)
        return has_mesh_selected or has_active_row

    def execute(self, context):
        from ..functions import is_graph_available as check_graph
        from ..operators.addon_prefix_helpers import (
            node_name_to_proxy_name,
            sever_proxy_binding,
        )
        from ..object_cache import get_object_cache, invalidate_object_cache

        scene = context.scene
        strat = scene.em_tools.stratigraphy

        graph_exists, graph = check_graph(context)
        if not graph_exists:
            self.report({'ERROR'}, "No graph loaded: import a GraphML file first (EM Setup panel)")
            return {'CANCELLED'}
        active_graph = graph

        # Landscape mode: resolve each unit against its own source graph
        all_graphs = None
        if getattr(scene, 'landscape_mode_active', False):
            try:
                from ..landscape_system.populate_functions import get_all_loaded_graphs
                all_graphs = get_all_loaded_graphs(context)
            except Exception:
                all_graphs = None

        # Map proxy object name -> unit, in the same direction the display
        # logic resolves the binding (node name -> prefixed proxy name)
        proxy_map = {}
        for unit in strat.units:
            unit_graph = active_graph
            if all_graphs and getattr(unit, 'source_graph', ''):
                unit_graph = all_graphs.get(unit.source_graph) or active_graph
            proxy_name = node_name_to_proxy_name(unit.name, context=context, graph=unit_graph)
            proxy_map[proxy_name] = unit

        cache = get_object_cache()
        targets = []  # (obj, unit)

        # Explicit node (button in the Stratigraphy Manager row) takes
        # priority; otherwise demote the selected proxies, falling back to
        # the active list row when nothing bound is selected.
        wanted_node = self.node_name
        if not wanted_node:
            for obj in context.selected_objects:
                # Skip library-linked objects: their IDs are read-only
                if obj.type == 'MESH' and obj.library is None and obj.name in proxy_map:
                    targets.append((obj, proxy_map[obj.name]))
            if not targets and 0 <= strat.units_index < len(strat.units):
                wanted_node = strat.units[strat.units_index].name

        if wanted_node and not targets:
            for proxy_name, unit in proxy_map.items():
                if unit.name == wanted_node:
                    obj = cache.get_object(proxy_name)
                    if obj and obj.library is None:
                        targets.append((obj, unit))
                    break

        if not targets:
            if self.node_name:
                self.report({'WARNING'}, f"No proxy in the scene is linked to '{self.node_name}'")
            else:
                self.report({'WARNING'}, "Select a node-bound proxy (or a list row with a linked proxy) to demote")
            return {'CANCELLED'}

        # Reuse the magenta 'NotInTheMatrix' colour as the unlinked colour,
        # so a demoted proxy is immediately recognizable in the viewport
        unlinked_mat_name = "mat_NotInTheMatrix"
        if not check_material_presence(unlinked_mat_name):
            bpy.data.materials.new(unlinked_mat_name)
            em_setup_mat_cycles(unlinked_mat_name, 1.0, 0.0, 1.0)
        unlinked_mat = bpy.data.materials[unlinked_mat_name]

        demoted = []
        for obj, unit in targets:
            old_name = obj.name
            new_name = sever_proxy_binding(obj)
            obj.data.materials.clear()
            obj.data.materials.append(unlinked_mat)
            em_log(f"Demoted proxy '{old_name}' from node '{unit.name}' (object renamed to '{new_name}')", "INFO")
            demoted.append((unit.name, new_name))

        invalidate_object_cache()
        update_icons(context, "em_list")

        # Make the result visible: a demoted proxy may be hidden or buried
        # under other geometry, so without selection feedback the operation
        # looks like a no-op. Unhide, select and activate the demoted
        # objects so the new name and the magenta colour are apparent.
        try:
            bpy.ops.object.select_all(action='DESELECT')
        except RuntimeError:
            pass
        last_obj = None
        for obj, _unit in targets:
            for collection in obj.users_collection:
                activate_collection_fully(context, collection)
            if obj.hide_viewport:
                obj.hide_viewport = False
            if obj.hide_get():
                try:
                    obj.hide_set(False)
                except RuntimeError:
                    pass
            if obj.hide_select:
                obj.hide_select = False
            try:
                obj.select_set(True)
                context.view_layer.objects.active = obj
                last_obj = obj
            except RuntimeError:
                pass

        # Frame the demoted proxies when the user has zoom-on-select active
        if last_obj and strat.zoom_to_selected:
            win = context.window
            scr = win.screen if win else None
            if scr:
                for area in scr.areas:
                    if area.type == 'VIEW_3D':
                        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                        space = area.spaces.active if hasattr(area, "spaces") else None
                        if region:
                            with context.temp_override(
                                window=win,
                                screen=scr,
                                area=area,
                                region=region,
                                space_data=space,
                                scene=scene,
                                view_layer=context.view_layer
                            ):
                                bpy.ops.view3d.view_selected()
                        break

        if len(demoted) == 1:
            self.report({'INFO'}, f"Demoted '{demoted[0][0]}' — object renamed to '{demoted[0][1]}'")
        else:
            renames = ", ".join(f"{node}→{new}" for node, new in demoted)
            self.report({'INFO'}, f"Demoted {len(demoted)} proxies: {renames}")
        return {'FINISHED'}

class EM_update_icon_list(Operator):
    bl_idname = "list_icon.update"
    bl_label = "Update only the icons"
    bl_options = {"REGISTER", "UNDO"}

    list_type: StringProperty()

    def execute(self, context):
        if self.list_type == "all":
            lists = ["em_list","em_sources_list","em_properties_list","em_extractors_list","em_combiners_list","em_v_sources_list","em_v_properties_list","em_v_extractors_list","em_v_combiners_list"]
            for single_list in lists:
                update_icons(context, single_list)
        else:
            update_icons(context, self.list_type)
        return {'FINISHED'}

class EM_select_list_item(Operator):
    bl_idname = "select.listitem"
    bl_label = "Select element in the list above from a 3D proxy"
    bl_description = "(ALT+F WIN/Linux; OPTION+F on MAC) to select the 3D object from the list above"
    bl_options = {"REGISTER", "UNDO"}

    list_type: StringProperty() # type: ignore

    def execute(self, context):
        """
        Seleziona un elemento nella lista dal proxy 3D.
        
        ✅ MODIFICATO: Ora ottiene il graph attivo e lo passa
        """
        from ..functions import is_graph_available as check_graph
        
        scene = context.scene
        obj = context.object
        
        # ✅ Ottieni il grafo attivo
        graph_exists, graph = check_graph(context)
        active_graph = graph if graph_exists else None
        
        # MICRO EMT-D · D3: a proxy of another loaded graph activates that
        # graph; a prefix no loaded graph has selects nothing, and says so
        said = select_list_element_from_obj_proxy(
            obj, 
            self.list_type,
            context=context,
            graph=active_graph,  # ✅ Passa il graph
            follow_graph=True,
        )
        if said:
            self.report({'WARNING'}, said)
        
        return {'FINISHED'}

class EM_select_from_list_item(Operator):
    bl_idname = "select.fromlistitem"
    bl_label = "Select 3D Proxy from List Item"
    bl_description = "Select the 3D object linked to the active list item"
    bl_options = {"REGISTER", "UNDO"}

    list_type: StringProperty() # type: ignore
    specific_item: StringProperty(default="") # type: ignore
    changes_description: StringProperty(default="") # type: ignore

    def _get_active_graph(self, context):
        from ..functions import is_graph_available as check_graph

        graph_exists, graph = check_graph(context)
        return graph if graph_exists else None

    def _get_graph_for_item(self, context):
        """In landscape mode, resolve the correct graph using source_graph from the list item."""
        scene = context.scene
        if not getattr(scene, 'landscape_mode_active', False):
            return None

        strat = scene.em_tools.stratigraphy
        # Determine which item we're working with
        item = None
        if self.specific_item:
            # Find item by name
            for it in strat.units:
                if it.name == self.specific_item:
                    item = it
                    break
        elif strat.units_index >= 0 and strat.units_index < len(strat.units):
            item = strat.units[strat.units_index]

        if not item or not item.source_graph:
            return None

        # Find the graph this item came from: `source_graph` is its graph_id
        # (S1, 5 Oct 2026); a list built before keeps the code, matched as a fallback
        try:
            from s3dgraphy import get_graph
            for graph_file in scene.em_tools.graphml_files:
                try:
                    graph = get_graph(graph_file.name)
                    if graph and (getattr(graph, 'graph_id', '') == item.source_graph
                                  or graph.attributes.get('graph_code', '') == item.source_graph):
                        return graph
                except Exception:
                    continue
        except Exception:
            pass

        return None

    def _resolve_node_name(self, context):
        scene = context.scene
        if self.specific_item:
            return self.specific_item

        if "." in self.list_type:
            list_type_cmd = "scene." + self.list_type + "[scene." + self.list_type + "_index]"
        else:
            if self.list_type.startswith("em_v_") or self.list_type in ["em_extractors_list", "em_sources_list", "em_combiners_list", "em_properties_list"]:
                list_type_cmd = "scene.em_tools." + self.list_type + "[scene.em_tools." + self.list_type + "_index]"
            else:
                list_type_cmd = "scene." + self.list_type + "[scene." + self.list_type + "_index]"

        try:
            list_item = eval(list_type_cmd)
        except Exception:
            return None
        return getattr(list_item, "name", None)

    def _resolve_target_object(self, context):
        from ..object_cache import get_object_cache
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name

        node_name = self._resolve_node_name(context)
        if not node_name:
            return None, None, None

        # In landscape mode, use source_graph to find the correct graph
        graph = self._get_graph_for_item(context) or self._get_active_graph(context)
        proxy_name = node_name_to_proxy_name(node_name, context=context, graph=graph)
        obj = get_object_cache().get_object(proxy_name)
        return node_name, proxy_name, obj

    def _analyze_visibility_requirements(self, context, obj):
        needs_unhide = False
        needs_unprotect = False
        needs_collection_activation = set()

        for collection in obj.users_collection:
            layer_col = find_layer_collection(context.view_layer.layer_collection, collection.name)
            if layer_col:
                if layer_col.exclude:
                    needs_collection_activation.add(collection.name)
                if collection.hide_viewport:
                    needs_collection_activation.add(collection.name)

        if obj.hide_viewport or obj.hide_get():
            needs_unhide = True
        if obj.hide_select:
            needs_unprotect = True

        total_changes = int(needs_unhide) + int(needs_unprotect) + len(needs_collection_activation)
        return {
            "needs_unhide": needs_unhide,
            "needs_unprotect": needs_unprotect,
            "needs_collection_activation": sorted(needs_collection_activation),
            "total_changes": total_changes,
        }

    def _apply_visibility_changes(self, context, obj):
        activated_collections = []

        for collection in obj.users_collection:
            if activate_collection_fully(context, collection):
                activated_collections.append(collection.name)

        if obj.hide_viewport:
            obj.hide_viewport = False
        if obj.hide_get():
            try:
                obj.hide_set(False)
            except RuntimeError:
                pass
        if obj.hide_select:
            obj.hide_select = False

        return sorted(set(activated_collections))

    def invoke(self, context, event):
        node_name, _proxy_name, obj = self._resolve_target_object(context)
        if not node_name:
            self.report({'ERROR'}, "No valid list item selected")
            return {'CANCELLED'}
        if not obj:
            self.report({'ERROR'}, f"Object not found in scene for '{node_name}'")
            return {'CANCELLED'}

        analysis = self._analyze_visibility_requirements(context, obj)
        if analysis["total_changes"] == 0:
            return self.execute(context)

        parts = []
        if analysis["needs_unhide"]:
            parts.append("unhide object")
        if analysis["needs_unprotect"]:
            parts.append("unlock selection")
        if analysis["needs_collection_activation"]:
            col_count = len(analysis["needs_collection_activation"])
            parts.append(f"activate {col_count} collection{'s' if col_count > 1 else ''}")
        self.changes_description = ", ".join(parts)
        return context.window_manager.invoke_props_dialog(self, width=350)

    def draw(self, context):
        layout = self.layout
        node_name, _proxy_name, _obj = self._resolve_target_object(context)
        label = node_name if node_name else "the selected item"
        layout.label(text=f"To select '{label}':", icon='INFO')
        layout.label(text=f"  {self.changes_description}")
        layout.separator()
        layout.label(text="Press OK to proceed, or cancel to abort.")

    def execute(self, context):
        """
        Seleziona un oggetto 3D dalla lista.
        """
        scene = context.scene
        strat = scene.em_tools.stratigraphy
        node_name, proxy_name, obj = self._resolve_target_object(context)

        if not node_name:
            self.report({'ERROR'}, "No valid list item selected")
            return {'CANCELLED'}
        if not obj:
            self.report({'ERROR'}, f"Object '{proxy_name}' not found in scene")
            return {'CANCELLED'}

        if self.list_type == "em_list" and self.specific_item:
            for i, item in enumerate(strat.units):
                if item.name == self.specific_item:
                    strat.units_index = i
                    break

        bpy.ops.object.select_all(action='DESELECT')
        activated_collections = self._apply_visibility_changes(context, obj)

        try:
            obj.select_set(True)
            context.view_layer.objects.active = obj
        except RuntimeError as e:
            self.report({'ERROR'}, f"Could not select '{proxy_name}': {str(e)}")
            return {'CANCELLED'}

        if strat.zoom_to_selected:
            win = context.window
            scr = win.screen if win else None
            if scr:
                for area in scr.areas:
                    if area.type == 'VIEW_3D':
                        region = next((r for r in area.regions if r.type == 'WINDOW'), None)
                        space = area.spaces.active if hasattr(area, "spaces") else None
                        if region:
                            with context.temp_override(
                                window=win,
                                screen=scr,
                                area=area,
                                region=region,
                                space_data=space,
                                scene=scene,
                                view_layer=context.view_layer
                            ):
                                bpy.ops.view3d.view_selected()
                        break

        if activated_collections:
            self.report({'INFO'}, f"Selected '{node_name}' (activated {len(activated_collections)} collections)")
        else:
            self.report({'INFO'}, f"Selected '{node_name}'")
        return {'FINISHED'}

class EM_not_in_matrix(Operator):
    bl_idname = "notinthematrix.material"
    bl_label = "Helper for proxies visualization"
    bl_description = "Apply a custom material to proxies not yet present in the matrix"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        EM_mat_list = US_PROPER_TYPES
        EM_mat_name = "mat_NotInTheMatrix"
        R = 1.0
        G = 0.0
        B = 1.0
        
        # Crea il materiale se non esiste
        if not check_material_presence(EM_mat_name):
            newmat = bpy.data.materials.new(EM_mat_name)
            em_setup_mat_cycles(EM_mat_name, R, G, B)

        # ✅ MODIFICATO: Aggiungi import e graph
        from ..functions import is_graph_available as check_graph
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name
        
        graph_exists, graph = check_graph(context)
        active_graph = graph if graph_exists else None
        
        applied_count = 0  # Counter per statistiche
        
        for ob in bpy.data.objects:
            if ob.type == 'MESH':
                # ✅ CORREZIONE PRINCIPALE: Controlla che material_slots non sia vuoto
                # e che il primo slot abbia un materiale assegnato
                if ob.data.materials and len(ob.material_slots) > 0:
                    # ✅ Verifica che il materiale non sia None
                    if ob.material_slots[0].material is not None:
                        mat_name = ob.material_slots[0].material.name
                        
                        # Verifica se è un materiale EM o epoch
                        if mat_name in EM_mat_list or mat_name.startswith('ep_'):
                            matrix_mat = True
                        else:
                            matrix_mat = False
                        
                        # Verifica se l'oggetto è nella em_list
                        not_in_matrix = True
                        strat = context.scene.em_tools.stratigraphy  # ✅ Nuovo
                        for item in strat.units:
                            # ✅ AGGIUNTO: Converti il nome del nodo in proxy name
                            proxy_name = node_name_to_proxy_name(
                                item.name, 
                                context=context, 
                                graph=active_graph
                            )
                            if proxy_name == ob.name:
                                not_in_matrix = False
                                break
                        
                        # Applica il materiale "NotInTheMatrix" se necessario
                        if matrix_mat and not_in_matrix:
                            ob.data.materials.clear()
                            notinmatrix_mat = bpy.data.materials[EM_mat_name]
                            ob.data.materials.append(notinmatrix_mat)
                            applied_count += 1

        self.report({'INFO'}, f"Applied 'NotInTheMatrix' material to {applied_count} objects")
        
        return {'FINISHED'}

class EM_set_EM_materials(Operator):
    bl_idname = "emset.emmaterial"
    bl_label = "Change proxy materials EM"
    bl_description = "Change proxy materials using EM standard palette"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        context.scene.em_tools.proxy_display_mode = "EM"
        update_icons(context, "em_list")
        bpy.ops.set_materials.using_em_list()
        return {'FINISHED'}

class EM_set_epoch_materials(Operator):
    bl_idname = "emset.epochmaterial"
    bl_label = "Change proxy Epochs"
    bl_description = "Change proxy materials using Epochs or Horizons"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        is_landscape = getattr(context.scene, 'landscape_mode_active', False)
        context.scene.em_tools.proxy_display_mode = "Horizons" if is_landscape else "Epochs"
        update_icons(context, "em_list")
        bpy.ops.set_materials.using_epoch_list()
        return {'FINISHED'}

class SET_materials_using_em_list(Operator):
    bl_idname = "set_materials.using_em_list"
    bl_label = "Set Materials Using EM List"
    bl_description = "Set materials based on EM node types"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        # ✅ AGGIUNTO: Import delle funzioni necessarie
        from ..functions import consolidate_EM_material_presence, em_setup_mat_cycles
        from ..functions import is_graph_available
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name
        
        # ✅ AGGIUNTO: Ottieni il grafo attivo una sola volta
        graph_exists, graph = is_graph_available(context)
        active_graph = graph if graph_exists else None
        
        # Prepare EM materials
        overwrite_mats = True
        consolidate_EM_material_presence(overwrite_mats)
        
        # Apply materials based on node types
        strat = context.scene.em_tools.stratigraphy  # ✅ Nuovo
        em_list_lenght = len(strat.units)
        applied_count = 0  # ✅ AGGIUNTO: Counter per il report

        counter = 0
        while counter < em_list_lenght:
            current_ob_em_list = strat.units[counter]
            if current_ob_em_list.icon == 'LINKED':
                # ✅ MODIFICATO: Converti il nome con prefisso
                proxy_name = node_name_to_proxy_name(
                    current_ob_em_list.name, 
                    context=context, 
                    graph=active_graph
                )
                
                # Use get() instead of [] to avoid KeyError
                current_ob_scene = context.scene.objects.get(proxy_name)
                
                if not current_ob_scene:
                    counter += 1
                    continue
                
                ob_material_name = 'US'  # Default
                
                # Check the node_type first (most reliable method)
                if hasattr(current_ob_em_list, 'node_type') and current_ob_em_list.node_type:
                    if current_ob_em_list.node_type in US_PROPER_TYPES:
                        ob_material_name = current_ob_em_list.node_type
                else:
                    ob_material_name ='US'
                    pass
                    # to be removed after testing: fallback to shape-based method for legacy items without node_type
                    if current_ob_em_list.shape == 'rectangle':
                        ob_material_name = 'US'
                    elif current_ob_em_list.shape == 'ellipse_white':
                        ob_material_name = 'US'
                    elif current_ob_em_list.shape == 'ellipse':
                        ob_material_name = 'USVn'
                    elif current_ob_em_list.shape == 'parallelogram':
                        ob_material_name = 'USVs'
                    elif current_ob_em_list.shape == 'hexagon':
                        ob_material_name = 'USVn'
                    elif current_ob_em_list.shape == 'octagon':
                        # Check border style for octagon shapes
                        if current_ob_em_list.border_style == '#D8BD30':
                            ob_material_name = 'SF'
                        elif current_ob_em_list.border_style == '#B19F61':
                            ob_material_name = 'VSF'
                        elif current_ob_em_list.border_style == '#9B3333':
                            ob_material_name = 'RSF'
                        else:
                            # Default for octagon without recognized border
                            ob_material_name = 'VSF'
                    elif current_ob_em_list.shape == 'roundrectangle':
                        ob_material_name = 'USD'
                
                if ob_material_name in bpy.data.materials:
                    mat = bpy.data.materials[ob_material_name]
                    current_ob_scene.data.materials.clear()
                    current_ob_scene.data.materials.append(mat)
                    applied_count += 1

            counter += 1

        self.report({'INFO'}, f"Applied EM materials to {applied_count} objects")
        
        return {'FINISHED'}

class SET_materials_using_epoch_list(Operator):
    bl_idname = "set_materials.using_epoch_list"
    bl_label = "Set Materials Using Epoch List"
    bl_description = "Set materials based on epoch assignments"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        is_landscape = getattr(scene, 'landscape_mode_active', False)

        if is_landscape:
            return self._execute_landscape(context)
        else:
            return self._execute_single(context)

    def _execute_single(self, context):
        """Original single-graph epoch coloring."""
        from ..functions import (
            check_material_presence,
            em_setup_mat_cycles,
            consolidate_epoch_material_presence,
            epoch_material_name,
        )
        from ..functions import is_graph_available as check_graph
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name

        graph_exists, graph = check_graph(context)
        active_graph = graph if graph_exists else None

        scene = context.scene
        epochs = scene.em_tools.epochs.list
        applied_count = 0

        # Create/update epoch materials
        for epoch in epochs:
            # D6 · ep_<code>.<name>, the graph's code as the proxies have it
            matname = epoch_material_name(epoch.name, context, active_graph)
            mat = consolidate_epoch_material_presence(matname)
            R = epoch.epoch_RGB_color[0]
            G = epoch.epoch_RGB_color[1]
            B = epoch.epoch_RGB_color[2]
            em_setup_mat_cycles(matname, R, G, B)

            from ..object_cache import get_object_cache
            cache = get_object_cache()

            strat = scene.em_tools.stratigraphy
            for em_element in strat.units:
                if em_element.icon == "LINKED":
                    if em_element.epoch == epoch.name:
                        proxy_name = node_name_to_proxy_name(
                            em_element.name,
                            context=context,
                            graph=active_graph
                        )
                        obj = cache.get_object(proxy_name)

                        if obj:
                            obj.data.materials.clear()
                            obj.data.materials.append(mat)
                            applied_count += 1

        self.report({'INFO'}, f"Applied Epoch materials to {applied_count} objects")
        return {'FINISHED'}

    def _execute_landscape(self, context):
        """Landscape mode: color proxies using CronoFilter horizons and temporal overlap."""
        from ..functions import em_setup_mat_cycles, consolidate_epoch_material_presence
        from ..operators.addon_prefix_helpers import node_name_to_proxy_name
        from ..object_cache import get_object_cache
        from ..landscape_system.populate_functions import get_all_loaded_graphs

        scene = context.scene
        cf_settings = scene.cf_settings
        strat = scene.em_tools.stratigraphy
        cache = get_object_cache()
        mat_prefix = "ep_"
        applied_count = 0

        if not cf_settings.horizons:
            self.report({'WARNING'}, "No CronoFilter horizons defined. Use Auto from Epochs first.")
            return {'CANCELLED'}

        # Build graph lookup by graph_code for resolving proxy names
        all_graphs = get_all_loaded_graphs(context)

        # Create materials for each horizon
        horizon_materials = {}
        for horizon in cf_settings.horizons:
            if not horizon.enabled:
                continue
            matname = mat_prefix + horizon.label
            mat = consolidate_epoch_material_presence(matname)
            R, G, B = horizon.color[0], horizon.color[1], horizon.color[2]
            em_setup_mat_cycles(matname, R, G, B)
            horizon_materials[horizon.label] = {
                'mat': mat,
                'start': float(horizon.start_time),
                'end': float(horizon.end_time),
            }

        # For each unit, find matching horizon via temporal overlap
        for em_element in strat.units:
            if em_element.icon != "LINKED":
                continue

            # Get the graph for this element
            graph = all_graphs.get(em_element.source_graph)
            if not graph:
                continue

            # Find node in graph to get CALCUL_START_T / CALCUL_END_T
            node = None
            for n in graph.nodes:
                if n.name == em_element.name:
                    node = n
                    break
            if not node:
                continue

            node_start = node.attributes.get("CALCUL_START_T")
            node_end = node.attributes.get("CALCUL_END_T")
            if node_start is None or node_end is None:
                continue

            node_start = float(node_start)
            node_end = float(node_end)

            # Find best matching horizon (most overlap)
            best_horizon = None
            best_overlap = 0.0
            for h_label, h_data in horizon_materials.items():
                overlap_start = max(node_start, h_data['start'])
                overlap_end = min(node_end, h_data['end'])
                overlap = max(0.0, overlap_end - overlap_start)
                if overlap > best_overlap:
                    best_overlap = overlap
                    best_horizon = h_label

            if not best_horizon:
                continue

            # Apply material
            proxy_name = node_name_to_proxy_name(em_element.name, context=context, graph=graph)
            obj = cache.get_object(proxy_name)
            if obj:
                obj.data.materials.clear()
                obj.data.materials.append(horizon_materials[best_horizon]['mat'])
                applied_count += 1

        self.report({'INFO'}, f"Applied Horizon materials to {applied_count} objects")
        return {'FINISHED'}


class EM_debug_filters(Operator):
    bl_idname = "em.debug_filters"
    bl_label = "Debug Filters"
    bl_description = "Print debug information about the current graph and connections"
    bl_options = {"REGISTER", "UNDO"}
    
    debug_mode: bpy.props.EnumProperty(
        items=[
            ('FULL', "Full Graph", "Debug the entire graph structure"),
            ('CURRENT', "Current Node", "Debug only the currently selected node")
        ],
        default='CURRENT',
        name="Debug Mode"
    )
    
    max_depth: bpy.props.IntProperty(
        name="Max Recursion Depth",
        description="Maximum recursion depth for graph traversal",
        default=5,
        min=1,
        max=20
    )
    
    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)
    
    def draw(self, context):
        layout = self.layout
        layout.prop(self, "debug_mode")
        layout.prop(self, "max_depth")
    
    def execute(self, context):
        scene = context.scene
        
        # Get current graph
        from ..functions import is_graph_available as check_graph
        graph_exists, graph = check_graph(context)
        
        if not graph_exists:
            self.report({'WARNING'}, "No active graph found. Please load a GraphML file first.")
            return {'CANCELLED'}
        
        try:
            # Import debug_graph_structure
            from s3dgraphy.utils.utils import debug_graph_structure
            
            if self.debug_mode == 'FULL':
                # Debug full graph
                debug_graph_structure(graph, max_depth=self.max_depth)
                self.report({'INFO'}, "Full graph debug information printed to console")
            else:
                # Debug current node
                strat = scene.em_tools.stratigraphy  # ✅ Nuovo
                if strat.units_index >= 0 and len(strat.units) > 0:
                    node_id = strat.units[strat.units_index].id_node
                    debug_graph_structure(graph, node_id, max_depth=self.max_depth)
                    self.report({'INFO'}, f"Node debug information printed to console for {strat.units[strat.units_index].name}")
                else:
                    # Fallback to full graph if no node is selected
                    self.report({'WARNING'}, "No node selected, showing full graph information")
                    debug_graph_structure(graph, max_depth=self.max_depth)
            
            return {'FINISHED'}
            
        except RecursionError as e:
            self.report({'ERROR'}, f"Recursion error in debug function. Try reducing the max depth: {str(e)}")
            import traceback
            traceback.print_exc()
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'}, f"Error during debug: {str(e)}")
            import traceback
            traceback.print_exc()  
            return {'CANCELLED'}

class STRAT_OT_preview_document(bpy.types.Operator):
    """Preview document image"""
    bl_idname = "strat.preview_document"
    bl_label = "Preview Document"
    bl_description = "Preview document image"
    
    document_url: bpy.props.StringProperty()
    document_name: bpy.props.StringProperty()
        
    def execute(self, context):
        if not self.document_url:
            return {'CANCELLED'}
        
        # Build full path and load image
        full_path = self._build_file_path(context, self.document_url)
        
        if full_path and os.path.exists(full_path):
            try:
                # Check if already loaded
                preview_name = f"StratPreview_{self.document_name}"
                existing_img = None
                
                for img in bpy.data.images:
                    if img.name == preview_name:
                        existing_img = img
                        break
                
                if existing_img:
                    # Reload existing
                    existing_img.reload()
                    img = existing_img
                else:
                    # Load new
                    img = bpy.data.images.load(full_path)
                    img.name = preview_name
                
                img.use_fake_user = True  # ✅ Keep in memory
                
                self.report({'INFO'}, f"Loaded preview: {self.document_name}")
            except Exception as e:
                self.report({'ERROR'}, f"Error loading image: {str(e)}")
                return {'CANCELLED'}
        else:
            self.report({'WARNING'}, f"Image not found: {self.document_url}")
            return {'CANCELLED'}
        
        return {'FINISHED'}
    
    def _build_file_path(self, context, relative_path):
        """Build full file path from relative path"""
        scene = context.scene
        
        # Get resource folder from auxiliary file settings
        try:
            em_tools = scene.em_tools
            if em_tools.active_file_index >= 0:
                graphml = em_tools.graphml_files[em_tools.active_file_index]
                if graphml.auxiliary_files:
                    aux_file = graphml.auxiliary_files[graphml.active_auxiliary_index]
                    if aux_file.resource_folder:
                        return os.path.join(aux_file.resource_folder, relative_path)
        except:
            pass
        
        # Fallback: try as absolute path
        if os.path.isabs(relative_path):
            return relative_path
            
        return None

class STRAT_OT_open_document_file(bpy.types.Operator):
    """Open document file in system default application"""
    bl_idname = "strat.open_document_file"
    bl_label = "Open File"
    bl_description = "Open document file in system default application"
    
    document_url: bpy.props.StringProperty()
    
    def execute(self, context):
        if not self.document_url:
            return {'CANCELLED'}
            
        full_path = STRAT_OT_preview_document._build_file_path(None, context, self.document_url)
        
        if full_path and os.path.exists(full_path):
            import subprocess
            import platform
            
            try:
                if platform.system() == "Windows":
                    os.startfile(full_path)
                elif platform.system() == "Darwin":  # macOS
                    subprocess.run(["open", full_path])
                else:  # Linux
                    subprocess.run(["xdg-open", full_path])
                    
                self.report({'INFO'}, f"Opened: {os.path.basename(full_path)}")
            except Exception as e:
                self.report({'ERROR'}, f"Error opening file: {str(e)}")
                return {'CANCELLED'}
        else:
            self.report({'ERROR'}, f"File not found: {self.document_url}")
            return {'CANCELLED'}
        
        return {'FINISHED'}

class STRAT_OT_open_document_folder(bpy.types.Operator):
    """Open document folder in system file manager"""
    bl_idname = "strat.open_document_folder"
    bl_label = "Open Folder"
    bl_description = "Open document folder in system file manager"
    
    document_url: bpy.props.StringProperty()
    
    def execute(self, context):
        if not self.document_url:
            return {'CANCELLED'}
            
        full_path = STRAT_OT_preview_document._build_file_path(None, context, self.document_url)
        
        if full_path and os.path.exists(full_path):
            folder_path = os.path.dirname(full_path)
            
            import subprocess
            import platform
            
            try:
                if platform.system() == "Windows":
                    subprocess.run(["explorer", folder_path])
                elif platform.system() == "Darwin":  # macOS
                    subprocess.run(["open", folder_path])
                else:  # Linux
                    subprocess.run(["xdg-open", folder_path])
                    
                self.report({'INFO'}, f"Opened folder: {folder_path}")
            except Exception as e:
                self.report({'ERROR'}, f"Error opening folder: {str(e)}")
                return {'CANCELLED'}
        else:
            self.report({'ERROR'}, f"File not found: {self.document_url}")
            return {'CANCELLED'}
        
        return {'FINISHED'}


# ══════════════════════════════════════════════════════════════════
# STRAT_OT_add_us — "+ Add US" button next to the Stratigraphy list
# ══════════════════════════════════════════════════════════════════

def _strat_add_us_type_items(self, context):
    """Dynamic EnumProperty items for the Add-US dialog. Delegates to
    ``us_types.get_us_type_items`` (the JSON datamodel is the source
    of truth). A module-level cache is kept inside us_types to avoid
    Blender's macOS string-GC issue.
    """
    from ..us_types import get_us_type_items
    return get_us_type_items(
        include_series=True, include_special=False)


def _strat_add_us_epoch_update(self, context):
    """Update callback for ``STRAT_OT_add_us.epoch_name`` — re-runs
    the Activity filter so the Activity picker reflects the current
    epoch selection.
    """
    from ..us_helpers import update_activity_filter
    update_activity_filter(self, context)


class STRAT_OT_add_us(Operator):
    """Create a new Stratigraphic Unit from the Stratigraphy Manager.

    Opens a modal dialog that mirrors the ProxyBox / Surface Areas
    "Create new US" form (type, name, epoch, activity, optional
    stratigraphic link), then delegates to the shared
    :func:`us_helpers.create_us_node` factory. A single source of
    truth for US creation — consistent defaults, consistent
    validation, consistent population of the list.
    """
    bl_idname = "strat.add_us"
    bl_label = "Add Stratigraphic Unit"
    bl_description = (
        "Open a dialog to create a new Stratigraphic Unit and add it "
        "to the current graph. Uses the shared us_helpers factory "
        "(same logic as ProxyBox and Surface Areas).")
    bl_options = {'REGISTER', 'UNDO'}

    us_type: bpy.props.EnumProperty(
        name="Type",
        description="Canonical stratigraphic node_type",
        items=_strat_add_us_type_items,
    )  # type: ignore
    # ``us_name`` is kept OFF the operator on purpose: the Name field
    # binds to ``scene.em_tools.stratigraphy.pending_us_name`` (a
    # scene-level sentinel) so the "+" suggest-next button — which
    # runs as a separate operator and therefore can't reach this
    # operator's transient props — has a shared place to write the
    # proposed value into.
    epoch_name: bpy.props.StringProperty(
        name="Epoch",
        description="Epoch this unit belongs to (mandatory)",
        default="",
        update=lambda self, ctx: _strat_add_us_epoch_update(self, ctx),
    )  # type: ignore
    activity_name: bpy.props.StringProperty(
        name="Activity",
        description="ActivityNodeGroup this unit is part of (optional)",
        default="",
    )  # type: ignore
    description: bpy.props.StringProperty(
        name="Description",
        description="Freeform description (stored on the node)",
        default="",
    )  # type: ignore
    add_strat_link: bpy.props.BoolProperty(
        name="Add stratigraphic link",
        description="Optionally relate the new US to an existing one "
                    "via is_after / is_before",
        default=False,
    )  # type: ignore
    strat_rel: bpy.props.EnumProperty(
        name="Relation",
        items=[
            ('is_after', 'is_after',
             'New US is more recent than (lies above) the target'),
            ('is_before', 'is_before',
             'New US is older than (lies below) the target'),
        ],
        default='is_after',
    )  # type: ignore
    strat_target: bpy.props.StringProperty(
        name="Target US",
        description="Existing US to relate the new one to",
        default="",
    )  # type: ignore
    shared_numbering: bpy.props.BoolProperty(
        name="Shared numbering across US types",
        description="When filling Name via the '+' button, draw from "
                    "the global numeric pool across every US type. "
                    "Recommended (default): keeps every stratigraphic "
                    "id globally unique across US / USVs / SF / …",
        default=True,
    )  # type: ignore
    persist_after_create: bpy.props.BoolProperty(
        name="Save the graph immediately after create",
        description="Persist the new US + its edges to the graph's "
                    "em.json right after Create (in a room it is already "
                    "there). Recommended — a Blender crash otherwise "
                    "loses the US.",
        default=True,
    )  # type: ignore
    lock_us_type: bpy.props.BoolProperty(
        name="Lock US Type",
        description="Internal: when True, the US Type dropdown is "
                    "rendered read-only. Used by callers (e.g. the "
                    "RMSF flow) that must constrain the type to a "
                    "specific value while reusing this dialog.",
        default=False,
        options={'HIDDEN', 'SKIP_SAVE'},
    )  # type: ignore

    @classmethod
    def poll(cls, context):
        return context.scene.em_tools.active_file_index >= 0

    def invoke(self, context, event):
        # Reset the scene-level Name sentinel so the dialog opens
        # blank (otherwise a previous invocation's name would leak).
        context.scene.em_tools.stratigraphy.pending_us_name = ""
        self.strat_target = ""
        # Prime the Activity filter. We populate the filtered list
        # directly (not via bpy.ops) — from inside invoke the
        # operator context is unreliable.
        try:
            from ..activity_manager.operators import (
                _populate_filtered_activities)
            _populate_filtered_activities(
                context.scene.activity_manager, self.epoch_name or "")
        except Exception as e:
            print(f"[strat.add_us] invoke filter priming failed: {e}")
        return context.window_manager.invoke_props_dialog(
            self, width=460)

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        em_tools = scene.em_tools
        strat = em_tools.stratigraphy

        # ── Identity: Type → Name → Description (read top-to-bottom
        #    like a label on the unit). "+ suggest next" receives
        #    ``us_type`` and ``shared_numbering`` as explicit params
        #    at click time, so it doesn't have to reach into this
        #    operator's transient props.
        # When ``lock_us_type`` is True the dropdown is shown disabled
        # so callers (e.g. the RMSF "+ New SF" flow) can pre-set the
        # type and prevent accidental edits.
        type_row = layout.row()
        type_row.enabled = not self.lock_us_type
        type_row.prop(self, "us_type")
        name_row = layout.row(align=True)
        name_row.prop(strat, "pending_us_name", text="Name")
        op = name_row.operator(
            "strat.add_us_suggest_next", text="", icon='ADD')
        op.us_type = self.us_type
        op.shared_numbering = self.shared_numbering
        layout.prop(self, "description")
        layout.prop(self, "shared_numbering")

        # ── Context: which epoch + which activity (both drive
        #    placement in the yEd swimlane).
        if hasattr(em_tools, 'epochs') and em_tools.epochs.list:
            row = layout.row(align=True)
            row.alert = not bool(self.epoch_name)
            row.prop_search(self, "epoch_name",
                             em_tools.epochs, "list", text="Epoch *")
        else:
            layout.label(text="No epochs defined — create one first.",
                         icon='ERROR')

        from ..us_helpers import draw_activity_picker
        draw_activity_picker(
            layout, scene,
            self, "activity_name",
            epoch_name=self.epoch_name or None,
            text="Activity")

        # ── Optional stratigraphic link.
        link_box = layout.box()
        link_box.prop(self, "add_strat_link")
        if self.add_strat_link:
            link_box.prop(self, "strat_rel")
            if strat.units:
                link_box.prop_search(self, "strat_target",
                                      strat, "units",
                                      text="Target US")
            else:
                link_box.prop(self, "strat_target", text="Target US")

        # ── Persist-to-disk toggle. Plain checkbox (no prominent
        #    icon) so it reads as "option" not "big-action button".
        layout.separator()
        layout.prop(self, "persist_after_create")

    def execute(self, context):
        scene = context.scene
        em_tools = scene.em_tools
        from s3dgraphy import get_graph
        gi = em_tools.graphml_files[em_tools.active_file_index]
        graph = get_graph(gi.name)
        if graph is None:
            self.report({'ERROR'}, "Graph not loaded")
            return {'CANCELLED'}

        # Read Name from the scene-level sentinel (see field comment).
        us_name = (scene.em_tools.stratigraphy.pending_us_name
                   or "").strip()

        from ..us_helpers import create_us_node
        ok, us_node, err = create_us_node(
            scene=scene,
            graph=graph,
            us_type=self.us_type,
            name=us_name,
            epoch_name=self.epoch_name,
            activity_name=(self.activity_name or None),
            description=self.description,
            strat_link_target=(
                self.strat_target if self.add_strat_link else None),
            strat_link_rel=self.strat_rel,
        )
        if not ok:
            self.report({'ERROR'}, f"Failed to create US: {err}")
            return {'CANCELLED'}
        # (reverse live-sync emit now happens inside create_us_node — the
        #  graphml-independent factory shared by all create-US flows)

        # ── Persist to disk (mirror ProxyBox "salvataggio virtuoso") ─
        persisted = False
        if self.persist_after_create:
            try:
                from ..em_setup.graph_tree import persist_active
                persisted, said = persist_active(context)
                if not persisted:
                    self.report({'WARNING'}, f"Auto-save: {said}")
            except Exception as e:
                self.report({'WARNING'},
                            f"Auto-save failed: {e}. Save the graph manually "
                            f"(Save, EM panel).")

        tag = " [persisted]" if persisted else ""
        self.report(
            {'INFO'},
            f"Created {us_node.name} "
            f"(epoch: {self.epoch_name}"
            f"{', activity: ' + self.activity_name if self.activity_name else ''})"
            f"{tag}")
        return {'FINISHED'}


class STRAT_OT_add_us_suggest_next(Operator):
    """The "+ next number" button inside the Add-US dialog. Receives
    ``us_type`` and ``shared_numbering`` as explicit parameters from
    the dialog's ``draw()`` and writes the proposed name into the
    scene-level sentinel ``scene.em_tools.stratigraphy.pending_us_name``.

    No operator-stack lookup — the dialog passes everything needed.
    """
    bl_idname = "strat.add_us_suggest_next"
    bl_label = "Next US Number"
    bl_description = (
        "Propose the next free number for the selected US type. "
        "Respects the 'Shared numbering' toggle.")

    us_type: bpy.props.StringProperty(
        name="US Type",
        description="Canonical stratigraphic node_type forwarded from "
                    "the Add-US dialog",
        default="US",
    )  # type: ignore
    shared_numbering: bpy.props.BoolProperty(
        name="Shared Numbering",
        description="Forwarded from the Add-US dialog's toggle",
        default=False,
    )  # type: ignore

    @classmethod
    def poll(cls, context):
        return context.scene.em_tools.active_file_index >= 0

    def execute(self, context):
        from s3dgraphy import get_graph
        em_tools = context.scene.em_tools
        gi = em_tools.graphml_files[em_tools.active_file_index]
        graph = get_graph(gi.name)
        if graph is None:
            self.report({'ERROR'}, "Graph not loaded")
            return {'CANCELLED'}
        strat = em_tools.stratigraphy

        if self.shared_numbering:
            from ..us_types import US_PROPER_TYPES
            from ..us_helpers import _next_shared_us_number
            proposed = _next_shared_us_number(
                graph, self.us_type, US_PROPER_TYPES)
        else:
            from ..canonical_document_helpers import get_next_numbered_name
            proposed = get_next_numbered_name(
                graph, self.us_type, node_type_filter=self.us_type)
        strat.pending_us_name = proposed
        self.report({'INFO'}, f"Next: {proposed}")
        return {'FINISHED'}


def register_operators():
    """Register all operator classes."""
    operators = [
        STRAT_OT_set_active_epoch,
        STRAT_OT_set_active_horizon,
        STRAT_OT_set_active_activity,
        EM_strat_toggle_visibility,
        EM_strat_sync_visibility,
        EM_strat_show_all_proxies,
        EM_strat_hide_all_proxies,
        EM_strat_show_all_rms,
        EM_strat_hide_all_rms,
        EM_strat_show_all_special_finds,
        EM_strat_hide_all_special_finds,
        EM_strat_show_all_rmdocs,
        EM_strat_hide_all_rmdocs,
        EM_strat_activate_collections,
        EM_listitem_OT_to3D,
        EM_OT_proxy_demote,
        EM_update_icon_list,
        EM_select_list_item,
        EM_select_from_list_item,
        EM_not_in_matrix,
        EM_set_EM_materials,
        EM_set_epoch_materials,
        SET_materials_using_em_list,
        SET_materials_using_epoch_list,
        EM_debug_filters,
        STRAT_OT_preview_document,
        STRAT_OT_open_document_file,
        STRAT_OT_open_document_folder,
        STRAT_OT_add_us,
        STRAT_OT_add_us_suggest_next,
    ]
    
    for cls in operators:
        try:
            bpy.utils.register_class(cls)
        except ValueError:
            # Class might already be registered
            pass

class STRAT_OT_set_active_epoch(Operator):
    """Set the active epoch for filtering"""
    bl_idname = "strat.set_active_epoch"
    bl_label = "Set Active Epoch"
    bl_description = "Set the active epoch for stratigraphy filtering"
    bl_options = {'REGISTER'}

    epoch_index: IntProperty(
        name="Epoch Index",
        description="Index of the epoch to set as active",
        default=0
    )

    def execute(self, context):
        scene = context.scene
        epochs = scene.em_tools.epochs

        # Validate index
        if self.epoch_index < 0 or self.epoch_index >= len(epochs.list):
            self.report({'ERROR'}, "Invalid epoch index")
            return {'CANCELLED'}

        # Set the active epoch
        epochs.list_index = self.epoch_index
        epoch = epochs.list[self.epoch_index]

        self.report({'INFO'}, f"Active epoch set to: {epoch.name}")
        return {'FINISHED'}


class STRAT_OT_set_active_horizon(Operator):
    """Set the active horizon for filtering in landscape mode"""
    bl_idname = "strat.set_active_horizon"
    bl_label = "Set Active Horizon"
    bl_description = "Set the active CronoFilter horizon for stratigraphy filtering"
    bl_options = {'REGISTER'}

    horizon_index: IntProperty(
        name="Horizon Index",
        description="Index of the horizon to set as active",
        default=0
    )  # type: ignore

    def execute(self, context):
        scene = context.scene
        cf_settings = scene.cf_settings

        if self.horizon_index < 0 or self.horizon_index >= len(cf_settings.horizons):
            self.report({'ERROR'}, "Invalid horizon index")
            return {'CANCELLED'}

        cf_settings.active_horizon_index = self.horizon_index
        horizon = cf_settings.horizons[self.horizon_index]

        # If filter_by_epoch is active, trigger re-filter
        if scene.filter_by_epoch:
            bpy.ops.em.filter_lists()

        self.report({'INFO'}, f"Active horizon set to: {horizon.label}")
        return {'FINISHED'}


class STRAT_OT_set_active_activity(Operator):
    """Set the active activity for filtering"""
    bl_idname = "strat.set_active_activity"
    bl_label = "Set Active Activity"
    bl_description = "Set the active activity for stratigraphy filtering"
    bl_options = {'REGISTER'}

    activity_index: IntProperty(
        name="Activity Index",
        description="Index of the activity to set as active",
        default=0
    )

    def execute(self, context):
        scene = context.scene
        activities = scene.activity_manager.activities

        # Validate index
        if self.activity_index < 0 or self.activity_index >= len(activities):
            self.report({'ERROR'}, "Invalid activity index")
            return {'CANCELLED'}

        # Set the active activity
        scene.activity_manager.active_index = self.activity_index
        activity = activities[self.activity_index]

        self.report({'INFO'}, f"Active activity set to: {activity.name}")
        return {'FINISHED'}


def unregister_operators():
    """Unregister all operator classes."""
    operators = [
        STRAT_OT_set_active_epoch,
        STRAT_OT_set_active_horizon,
        STRAT_OT_set_active_activity,
        STRAT_OT_open_document_folder,
        STRAT_OT_open_document_file,
        STRAT_OT_preview_document,
        EM_debug_filters,
        SET_materials_using_epoch_list,
        SET_materials_using_em_list,
        EM_set_epoch_materials,
        EM_set_EM_materials,
        EM_not_in_matrix,
        EM_select_from_list_item,
        EM_select_list_item,
        EM_update_icon_list,
        EM_OT_proxy_demote,
        EM_listitem_OT_to3D,
        EM_strat_activate_collections,
        EM_strat_hide_all_special_finds,
        EM_strat_show_all_special_finds,
        EM_strat_hide_all_rms,
        EM_strat_show_all_rms,
        EM_strat_hide_all_proxies,
        EM_strat_show_all_proxies,
        EM_strat_sync_visibility,
        EM_strat_toggle_visibility,
    ]

    for cls in reversed(operators):
        try:
            bpy.utils.unregister_class(cls)
        except ValueError:
            # Class might already be unregistered
            pass
