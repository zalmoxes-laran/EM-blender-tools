import bpy # type: ignore
import os
from s3dgraphy import get_graph
from s3dgraphy import remove_graph
from s3dgraphy.nodes.group_node import GroupNode

from ..populate_lists import *
from ..functions import *
from ..functions import normalize_path, show_popup_message
from s3dgraphy.multigraph.multigraph import load_graph_from_file


class EM_import_GraphML(bpy.types.Operator):
    """G1 · a GraphML is read ONCE: the graph goes into an em.json beside it
    (`em_setup/graphml_entry.py`), the slot becomes that em.json, and nothing
    writes the GraphML again (decision of E.D., 4 Oct 2026)."""
    bl_idname = "import.em_graphml"
    bl_label = "Import GraphML into em.json"
    bl_description = ("Read this GraphML once and continue in an em.json saved "
                      "beside it (you confirm the name). The GraphML is not "
                      "written again")
    bl_options = {"REGISTER", "UNDO"}

    # Aggiungiamo una proprietà per passare l'indice del file GraphML selezionato
    # Q5 · -1 (the default) is THE ACTIVE SLOT. Measured on 4 Oct 2026: the
    # default was 0, so from a script or a second slot the first graph was
    # reloaded instead of the one in front.
    graphml_index: bpy.props.IntProperty(default=-1) # type: ignore
    #: Q4 · reload even if versions added here would be lost (asked in invoke)
    discard_unsaved: bpy.props.BoolProperty(default=False, options={"HIDDEN", "SKIP_SAVE"}) # type: ignore
    #: G1 · where the em.json goes — proposed beside the GraphML, confirmed in
    #: the dialog; empty from a script means the proposal
    emjson_path: bpy.props.StringProperty(  # type: ignore
        name="em.json", subtype="FILE_PATH", options={"SKIP_SAVE"},
        description="The em.json the graph will live in from now on (never an "
                    "existing file)")

    def _row(self, context):
        em_tools = context.scene.em_tools
        idx = self.graphml_index if self.graphml_index >= 0 else em_tools.active_file_index
        if 0 <= idx < len(em_tools.graphml_files):
            return em_tools.graphml_files[idx]
        return None

    def _proposal(self, context) -> str:
        from ..em_setup.graphml_entry import proposed_emjson_path
        row = self._row(context)
        if row is None or not row.graphml_path:
            return ""
        return proposed_emjson_path(normalize_path(row.graphml_path))

    def draw(self, context):
        layout = self.layout
        col = layout.column(align=True)
        col.label(text="The GraphML is read once: from now on this graph lives "
                       "in an em.json.", icon="INFO")
        col.label(text="Models and proxies of the scene go into it; the GraphML "
                       "is not written again.")
        layout.prop(self, "emjson_path")
        if self.emjson_path and os.path.exists(bpy.path.abspath(self.emjson_path)):
            warn = layout.row()
            warn.alert = True
            warn.label(text="That file exists: choose another name", icon="ERROR")
        lost = self._lost(context)
        if lost:
            box = layout.box()
            box.alert = True
            for line in (lost[i:i + 90] for i in range(0, len(lost), 90)):
                box.label(text=line)

    def _lost(self, context):
        em_tools = context.scene.em_tools
        idx = self.graphml_index if self.graphml_index >= 0 else em_tools.active_file_index
        if not (0 <= idx < len(em_tools.graphml_files)):
            return ""
        from ..sync_manager.asset_versions import reload_warning
        return reload_warning(em_tools.graphml_files[idx].name)

    def invoke(self, context, event):
        if self._lost(context):
            self.discard_unsaved = True
        if not self.emjson_path:
            self.emjson_path = self._proposal(context)
        return context.window_manager.invoke_props_dialog(
            self, width=560, title="Import this GraphML into an em.json",
            confirm_text="Import")

    def execute(self, context):
        # Setup scene variable
        scene = context.scene
        em_tools = scene.em_tools

        lost = self._lost(context)
        if lost and not self.discard_unsaved:
            self.report({'ERROR'}, lost)
            return {'CANCELLED'}
        if lost:
            from ..sync_manager.asset_versions import mark_saved
            idx = self.graphml_index if self.graphml_index >= 0 else em_tools.active_file_index
            mark_saved([em_tools.graphml_files[idx].name])
        if self.graphml_index < 0:
            self.graphml_index = em_tools.active_file_index
        if not (0 <= self.graphml_index < len(em_tools.graphml_files)):
            self.report({'ERROR'}, f"no graph slot {self.graphml_index}: "
                                   f"{len(em_tools.graphml_files)} slot(s) in the list")
            return {'CANCELLED'}
        if em_tools.graphml_files[self.graphml_index]:
            # Ottieni il file GraphML selezionato
            graphml = em_tools.graphml_files[self.graphml_index]
            # G1 · a slot that is an em.json is never read as a GraphML (it
            # became one when its GraphML was imported)
            if getattr(graphml, "file_format", "") == "EMJSON" or \
                    str(graphml.graphml_path).lower().endswith(".json"):
                self.report({'ERROR'}, "this graph is an em.json now: reload it "
                                       "with its own button (import.em_emjson)")
                return {'CANCELLED'}

            # Verifica che il campo path sia valorizzato
            if not graphml.graphml_path:
                error_msg = "GraphML path is not specified."
                self.report({'ERROR'}, error_msg)
                show_popup_message(context, "Path Error", error_msg, 'ERROR')
                return {'CANCELLED'}

            print(f"Il file GraphML da caricare è {graphml.graphml_path}")
            # Usa normalize_path invece di bpy.path.abspath
            graphml_file = normalize_path(graphml.graphml_path)
            
            # Verifica che il file esista
            if not os.path.exists(graphml_file):
                error_msg = f"GraphML file not found: {graphml_file}"
                self.report({'ERROR'}, error_msg)
                show_popup_message(context, "File Error", error_msg, 'ERROR')
                return {'CANCELLED'}

            # Recupera gli altri percorsi (DosCo, XLSX, EMdb) e normalizzali
            dosco_dir = normalize_path(graphml.dosco_dir) if graphml.dosco_dir else ""
            xlsx_filepath = normalize_path(graphml.xlsx_filepath) if graphml.xlsx_filepath else ""
            emdb_filepath = normalize_path(graphml.emdb_filepath) if graphml.emdb_filepath else ""

            # Clear Blender Lists
            clear_lists(context)
            
            try:
                # ✅ OPTIMIZATION: Add progress bar for better UX during long operations
                wm = context.window_manager
                wm.progress_begin(0, 100)

                # Step 1: Load graph from file (0-30%)
                wm.progress_update(0)
                final_graph_id = load_graph_from_file(graphml_file, overwrite=True)
                print(f"Graph loaded with final ID: {final_graph_id}")
                wm.progress_update(30)

                # Ottieni l'istanza del grafo
                graph_instance = get_graph(final_graph_id)

                if graph_instance:

                    # Step 2: Connect paradata groups (30-40%)
                    # Nuova funzionalità per collegare PropertyNode dai ParadataNodeGroup
                    # Questa chiamata crea collegamenti diretti tra unità stratigrafiche e PropertyNode
                    # quando sono collegati attraverso un ParadataNodeGroup
                    print("\nApplicazione della funzionalità di collegamento PropertyNode da ParadataNodeGroup...")
                    try:
                        stats = graph_instance.connect_paradatagroup_propertynode_to_stratigraphic(verbose=False)
                        if stats["connections_created"] > 0:
                            print(f"Creati {stats['connections_created']} nuovi collegamenti diretti tra unità stratigrafiche e PropertyNode")
                        else:
                            print("Nessun nuovo collegamento creato")
                    except Exception as e:
                        print(f"AVVISO: Errore durante il collegamento PropertyNode: {str(e)}")
                        # Non interrompiamo l'esecuzione per questo errore
                    wm.progress_update(40)

                    # Aggiorna UI e continua con il popolamento
                    graphml.name = final_graph_id
                    # Aggiorna anche il codice del grafo se disponibile
                    # il codice dello studio (E.D., 11 ott 2026): graph_code.py
                    from ..graph_code import adopt_graph_code
                    _code = adopt_graph_code(graph_instance)
                    if _code:
                        graphml.graph_code = _code
                    elif 'graph_code' in graph_instance.attributes:
                        graphml.graph_code = graph_instance.attributes['graph_code']
                    elif hasattr(graphml, 'graph_code'):  # Assicuriamoci che la proprietà esista
                        graphml.graph_code = "site_id"  # Valore di fallback
                    # MICRO-PX10 · lo spazio in fondo a un nome è un refuso: va via (solo nel log)
                    try:
                        from ..sync_manager.project_files import trim_names_here
                        trim_names_here(context, graph_instance, when="load")
                    except Exception as exc:  # noqa: BLE001
                        print(f"[GraphML import] names not trimmed: {exc}")

                    # Propagate import warnings from s3dgraphy to Blender UI property
                    if hasattr(graph_instance, 'warnings') and graph_instance.warnings:
                        graphml.import_warnings = "\n".join(graph_instance.warnings)
                        print(f"\nWarning: {len(graph_instance.warnings)} import warning(s) detected:")
                        for w in graph_instance.warnings:
                            print(f"  - {w}")
                    else:
                        graphml.import_warnings = ""

                    # Structured records for the warnings the importer knows
                    # the subject of (it emits them via add_state_warning while
                    # parsing, so they keep their richer wording AND name their
                    # node). That is what makes the panel's reveal button work
                    # on a GraphML source too, not only on em.json.
                    if hasattr(graphml, "import_warning_records"):
                        try:
                            import json as _json
                            graphml.import_warning_records = _json.dumps(
                                list(getattr(graph_instance,
                                             "warning_records", []) or []))
                        except Exception as exc:  # noqa: BLE001
                            graphml.import_warning_records = ""
                            print(f"[GraphML import] WARN warning records: {exc}")

                    # S6 — version banner. A GraphML declares no schema of its
                    # own; what we can always state is the EM datamodel version
                    # doing the reading.
                    try:
                        from ..em_setup.version_banner import read_graph_versions
                        _v = read_graph_versions(graph_instance)
                        graphml.emjson_schema_version = _v["emjson_schema"]
                        graphml.em_datamodel_version = _v["em_datamodel"]
                        graphml.stratigraph_version = _v["stratigraph"]
                    except Exception as exc:  # noqa: BLE001
                        print(f"[GraphML import] WARN version banner: {exc}")
                else: 
                    error_msg = f"Grafo non trovato con ID: {final_graph_id}"
                    self.report({'ERROR'}, error_msg)
                    show_popup_message(context, "Graph Error", error_msg, 'ERROR')
                    return {'CANCELLED'}
                                
                
                
                print(f"Aggiornato ID nell'interfaccia a: {graphml.name}")
                # Imposta esplicitamente gli indici a 0 prima di popolare
                strat = scene.em_tools.stratigraphy  # ✅ Nuovo
                strat.units_index = 0  # ✅ Nuovo path

                em_tools.epochs.list_index = 0
                
                
                
                if hasattr(scene, "em_sources_list_index"):
                    scene.em_tools.em_sources_list_index = 0
                if hasattr(scene, "em_properties_list_index"):
                    scene.em_tools.em_properties_list_index = 0
                if hasattr(scene, "em_extractors_list_index"):
                    scene.em_tools.em_extractors_list_index = 0
                if hasattr(scene, "em_combiners_list_index"):
                    scene.em_tools.em_combiners_list_index = 0


                # Step 3: Integrate external data (40-50%)
                # Integrazione di dati esterni PRIMA di popolare le liste
                em_settings = bpy.context.window_manager.em_addon_settings
                if em_settings.overwrite_url_with_dosco_filepath:
                    inspect_load_dosco_files_on_graph(graph_instance, dosco_dir)  # ← Nuova funzione
                wm.progress_update(50)

                # Step 4: Auto-import auxiliary files (50-70%)
                # ✅ IMPORTANTE: Auto-import dei file ausiliari PRIMA di popolare le liste
                # In questo modo il grafo viene completamente popolato (incluso DosCo)
                # e poi le liste vengono popolate una volta sola con tutti i dati
                from ..em_setup import auto_import_auxiliary_files
                imported, errors = auto_import_auxiliary_files(context, self.graphml_index)
                wm.progress_update(70)

                # Step 5: Populate Blender lists (70-85%)
                # ✅ ORA procedi con il popolamento delle liste (grafo completamente popolato)
                if getattr(scene, 'landscape_mode_active', False):
                    from ..landscape_system.populate_functions import populate_lists_landscape_mode
                    populate_lists_landscape_mode(context)
                else:
                    populate_blender_lists_from_graph(context, graph_instance)
                wm.progress_update(85)

                # Step 6: Update graph statistics (85-90%)
                # ✅ Aggiorna le statistiche del grafo (conteggi nodi per UI)
                from ..populate_lists import update_graph_statistics
                update_graph_statistics(context, graph_instance, graphml)
                wm.progress_update(90)

                # ✅ Usa nuovi paths centralizzati
                strat = scene.em_tools.stratigraphy
                ensure_valid_index(strat.units, "units_index", context, data_object=strat)
                ensure_valid_index(em_tools.epochs.list, "list_index", context, show_popup=False, data_object=em_tools.epochs)
                ensure_valid_index(scene.em_tools.em_sources_list, "em_sources_list_index", context, data_object=em_tools)
                ensure_valid_index(scene.em_tools.em_properties_list, "em_properties_list_index", context, data_object=em_tools)
                ensure_valid_index(scene.em_tools.em_extractors_list, "em_extractors_list_index", context, data_object=em_tools)
                ensure_valid_index(scene.em_tools.em_combiners_list, "em_combiners_list_index", context, data_object=em_tools)

                # verifica post importazione
                self.check_index_coherence(scene)

                #per aggiornare i nomi delle proprietà usando come prefisso in nome del nodo padre
                #self.newnames_forproperties_from_fathernodes(scene)
                # ho disabilitato questa funzione perchè non mi sembra utile. Se serve, si può riabilitare

                # Step 7: Create derived lists (90-95%)
                #crea liste derivate per lo streaming dei paradati
                # ✅ Usa nuovo path
                if strat.units_index >= 0 and strat.units_index < len(strat.units):
                    create_derived_lists(strat.units[strat.units_index])
                wm.progress_update(95)

                # Step 8: Material setup and final operations (95-100%)
                #setup dei materiali di scena dopo l'importazione del graphml
                self.post_import_material_setup(context)

                bpy.ops.epoch_manager.update_us_list

                bpy.ops.activity.refresh_list(graphml_index=self.graphml_index)

                # Sync Document Manager list from em_sources_list
                try:
                    from ..document_manager.data import sync_doc_list
                    sync_doc_list(scene)
                except Exception as e:
                    print(f"[GraphML Import] doc_list sync: {e}")

                wm.progress_update(100)

                # ✅ End progress bar
                wm.progress_end()

                if imported > 0:
                    self.report({'INFO'}, f"GraphML loaded + {imported} auxiliary file(s) auto-imported")
                elif errors > 0:
                    self.report({'WARNING'}, f"GraphML loaded but {errors} auxiliary import(s) failed")

                # G1 · the GraphML is read once: the graph goes into its
                # em.json and the slot becomes that file
                try:
                    from ..em_setup.graphml_entry import convert
                    done = convert(context, self.graphml_index,
                                   self.emjson_path or self._proposal(context))
                    self.report({'INFO'}, done["sentence"])
                except Exception as e:  # noqa: BLE001 — loaded, not converted: say it
                    self.report({'WARNING'},
                                f"GraphML loaded but not saved as em.json: {e}")

                # MICRO georiferimento dal grafo · as for an em.json
                try:
                    from ..georef_manager.graph_sync import on_graph_opened
                    from ..functions import em_log as _em_log
                    on_graph_opened(scene, graph_instance, log=_em_log)
                except Exception as e:  # noqa: BLE001 — loaded anyway
                    print(f"[GraphML Import] georeferencing from the graph: {e}")

                # B1 · chi aspettava un grafo dal ponte (EMStudio in Sidecar) lo
                # riceve adesso, senza doversi riconnettere.
                try:
                    from ..sync_manager.operators import grafo_caricato
                    grafo_caricato(context)
                except Exception as e:  # noqa: BLE001 — il caricamento è riuscito comunque
                    print(f"[GraphML Import] snapshot push skipped: {e}")


            except Exception as e:
                # ✅ Ensure progress bar is closed on error
                wm = context.window_manager
                wm.progress_end()

                error_msg = f"Error loading graph: {e}"
                print(error_msg)
                self.report({'ERROR'}, str(e))
                show_popup_message(context, "Graph Loading Error", str(e), 'ERROR')
                return {'CANCELLED'}

        return {'FINISHED'}
            
    def print_groups_and_contents(self, graph):
        """
        Stampa tutti i gruppi nel grafo e i nodi contenuti in essi,
        elencando l'ID, il nome e la descrizione di ciascun nodo.
        """
        for node in graph.nodes:
            if isinstance(node, GroupNode):
                print(f"Gruppo ID: {node.node_id}, Nome: {node.name}, Descrizione: {node.description}")
                print("Nodi contenuti:")
                # Trova tutti gli archi di tipo 'is_grouped_in' con target su questo gruppo
                for edge in graph.edges:
                    if edge.edge_type == "is_grouped_in" and edge.edge_target == node.node_id:
                        # Ottieni il nodo sorgente (nodo contenuto nel gruppo)
                        contained_node = graph.find_node_by_id(edge.edge_source)
                        if contained_node:
                            print(f"  Nodo ID: {contained_node.node_id}, Nome: {contained_node.name}, Descrizione: {contained_node.description}")
                print("------")


    def find_node_element_by_id(self, context, node_id):
        tree = ET.parse(bpy.path.abspath(context.scene.em_tools.EM_file))
        allnodes = tree.findall('.//{http://graphml.graphdrawing.org/xmlns}node')
        
        for node_element in allnodes:
            if node_element.attrib['id'] == node_id:
                return node_element
        return None

    # GESTIONE EDGES
    def get_edge_target(self, tree, node_element):
        alledges = tree.findall('.//{http://graphml.graphdrawing.org/xmlns}edge')
        id_node = self.getnode_id(node_element)
        EM_us_target = "" 
        node_y_pos = 0.0
        
        for edge in alledges:
            id_node_edge_source = self.getnode_edge_source(edge) 
            if id_node_edge_source == id_node:
                my_continuity_node_description, node_y_pos = self.EM_extract_continuity(node_element)
                id_node_edge_target = self.getnode_edge_target(edge)
                EM_us_target = self.find_node_us_by_id(id_node_edge_target)
                #print("edge with id: "+ self.getnode_id(edge)+" with target US_node "+ id_node_edge_target+" which is the US "+ EM_us_target)
        #print("edge with id: "+ self.getnode_id(edge)+" with target US_node "+ id_node_edge_target+" which is the US "+ EM_us_target)
        return EM_us_target, node_y_pos

    def check_index_coherence(self, scene):
        strat = scene.em_tools.stratigraphy  # ✅ Nuovo
        # Se la lista è vuota, imposta indice a -1
        if len(strat.units) == 0:
            strat.units_index = -1
            return
        # Altrimenti verifica che l'indice sia valido
        try:
            node_send = strat.units[strat.units_index]
        except IndexError as error:
            strat.units_index = 0
            node_send = strat.units[strat.units_index]

    def post_import_material_setup(self, context):
        current_mode = context.scene.em_tools.proxy_display_mode
        
        if current_mode == "EM":
            bpy.ops.emset.emmaterial()
        elif current_mode == "Epochs":
            bpy.ops.emset.epochmaterial()
        elif current_mode == "Properties":
            # Mantieni Properties attivo dopo import
            if hasattr(context.scene, 'property_values') and context.scene.property_values:
                try:
                    bpy.ops.visual.apply_colors()
                except:
                    pass  # Fallback sicuro

    def newnames_forproperties_from_fathernodes(self, scene):
        poly_property_counter = 1
        strat = scene.em_tools.stratigraphy  # ✅ Nuovo
        for property in scene.em_tools.em_properties_list:
            node_list = []

            for edge in scene.em_tools.edges_list:
                if edge.target == property.id_node:
                    for node in strat.units:
                        if edge.source == node.id_node:
                            node_list.append(node.name)
                            break # Interrompe il ciclo una volta trovata la corrispondenza
            #una volta fatto un pass generale è il momento di cambiare la label alla property
            if len(node_list) == 1:
                property.name = node_list[0] + "." + property.name
            elif len(node_list) > 1:
                property.name = "poly"+ str(poly_property_counter)+"." + property.name
                poly_property_counter +=1

    def find_node_us_by_id(self, id_node):
        us_node = ""
        strat = bpy.context.scene.em_tools.stratigraphy  # ✅ Nuovo
        for us in strat.units:
            if id_node == us.id_node:
                us_node = us.name
        return us_node
    
classes = [
    EM_import_GraphML
    ]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in classes:
        bpy.utils.unregister_class(cls)
