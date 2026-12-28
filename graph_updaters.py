import bpy # type: ignore
from s3dgraphy import get_graph, get_all_graph_ids
from s3dgraphy.nodes.representation_node import RepresentationModelNode, RepresentationModelDocNode
from s3dgraphy.nodes.stratigraphic_node import StratigraphicNode
from s3dgraphy.nodes.document_node import DocumentNode
from .rm_manager.epoch_edges import sync_epoch_edges
import os
import uuid
import math

def update_graph_with_scene_data(graph_id=None, update_all_graphs=False, context=None):
    """
    Updates the graph(s) with current scene data.
    Considera solo i grafi pubblicabili se update_all_graphs è True.
    
    Args:
        graph_id (str, optional): ID of specific graph to update
        update_all_graphs (bool): If True, updates all publishable loaded graphs
        context: Blender context (needed for checking publishable status)
        
    Returns:
        bool: True if update was successful
    """
    if update_all_graphs:
        # Aggiorna tutti i grafi pubblicabili
        try:
            if context:
                # Usa la lista di EM_setup per verificare quali sono pubblicabili
                em_tools = context.scene.em_tools
                published_graph_ids = []
                
                for graphml_item in em_tools.graphml_files:
                    is_publishable = getattr(graphml_item, 'is_publishable', True)
                    if is_publishable:
                        published_graph_ids.append(graphml_item.name)
                
                print(f"Updating {len(published_graph_ids)} publishable graphs with scene data")
            else:
                # Fallback: aggiorna tutti i grafi se context non disponibile
                published_graph_ids = get_all_graph_ids()
                print(f"Updating {len(published_graph_ids)} graphs with scene data (context unavailable)")
            
            if not published_graph_ids:
                print("No publishable graphs available to update")
                return False
            
            updated_count = 0
            for gid in published_graph_ids:
                graph = get_graph(gid)
                if graph:
                    try:
                        update_semantic_shapes(graph)
                        update_representation_models(graph)
                        update_representation_model_docs(graph)
                        updated_count += 1
                        print(f"Updated graph: {gid}")
                    except Exception as e:
                        print(f"Error updating graph {gid}: {e}")
                else:
                    print(f"Could not retrieve graph: {gid}")
            
            print(f"Successfully updated {updated_count}/{len(published_graph_ids)} publishable graphs")
            return updated_count > 0
            
        except Exception as e:
            print(f"Error updating graphs: {e}")
            return False
    else:
        # Comportamento originale per un grafo specifico
        try:
            graph = get_graph(graph_id)
            if not graph:
                print("No graph available to update")
                return False
                
            update_semantic_shapes(graph)
            update_representation_models(graph)
            update_representation_model_docs(graph)
            return True
            
        except ValueError as e:
            print(f"Error getting graph: {e}")
            return False

def update_semantic_shapes(graph):
    """Il proxy di ogni US che ha un oggetto in scena, come proprietà.

    L'abbinamento resta per NOME dell'oggetto (esatto, o suffisso ``.<US>``
    per il prefisso di grafo): è quello che conosce chi modella. Cambia solo
    cosa si scrive nel grafo — la catena di s3Dgraphy (`proxy_chain`)::

        US ─has_property→ Property(geometry) ─has_semantic_shape→ SemanticShape
                                                   └─has_linked_resource→ Resource(proxies/<US>.glb, proxy_model)

    e non più ``US ─has_semantic_shape→ '<US>_shape'(url)``, che s3Dgraphy
    migra in lettura e che questa funzione, prima, riscriveva a ogni click.
    """
    from .proxy_chain import ensure_unit_proxy, migrate_old_proxies
    from .sync_manager.ghost import is_ghost

    print("\n--- Updating Semantic Shapes ---")

    # La forma vecchia già nel grafo in memoria (sessione aperta col codice di
    # prima, o grafo da GraphML) diventa la nuova PRIMA di cercare i proxy:
    # così un proxy migrato è ritrovato, non duplicato.
    migrated = migrate_old_proxies(graph)
    if migrated["properties"] or migrated["resources"]:
        print(f"Migrated {migrated['properties']} legacy proxies to properties, "
              f"{migrated['resources']} shape urls to proxy_model resources")
    for warning in migrated["warnings"]:
        print(f"  ⚠ {warning}")

    stratigraphic_nodes = [node for node in graph.nodes
                          if isinstance(node, StratigraphicNode)]
    mesh_objects = [obj for obj in bpy.data.objects
                   if obj.type == 'MESH' and not is_ghost(obj)]

    created = 0
    kept = 0

    for strat_node in stratigraphic_nodes:
        # Try exact match first
        matching_proxy = next((obj for obj in mesh_objects
                             if obj.name == strat_node.name), None)

        # If not found, try finding object with name ending with ".{stratigraphic_name}"
        # This handles cases where proxy has graph prefix (e.g., "DEMO25.US02")
        if not matching_proxy:
            suffix = f".{strat_node.name}"
            matching_proxy = next((obj for obj in mesh_objects
                                 if obj.name.endswith(suffix)), None)

        if matching_proxy:
            # il glb porta il nome dell'unità, non quello dell'oggetto
            result = ensure_unit_proxy(graph, strat_node.node_id, strat_node.name)
            if result["created"]:
                created += 1
                print(f"Created proxy of {strat_node.name} for object "
                      f"{matching_proxy.name}: shape {result['shape_id']}")
            else:
                kept += 1
            for warning in result["warnings"]:
                print(f"  ⚠ {warning}")

    print(f"Proxies: {created} created, {kept} already in the graph")

def update_representation_models(graph):
    """Updates representation model nodes in the graph based on scene objects."""
    print("\n--- Updating Representation Models ---")

    # Cerca sia oggetti mesh che oggetti vuoti con tileset_path; mai il
    # fantasma di un tileset (EMT-H): è un ingombro, non un modello
    from .sync_manager.ghost import is_ghost
    objects_to_check = [
        obj for obj in bpy.data.objects
        if not is_ghost(obj) and (
            (obj.type == 'MESH' and len(obj.EM_ep_belong_ob) > 0) or
            ("tileset_path" in obj and obj.get("tileset_path")))
    ]

    # ✅ OPTIMIZATION: Pre-build epoch lookup dict to avoid O(n²) nested loop
    # Build once: O(n), then lookup is O(1) per RM object
    epoch_nodes_by_name = {}
    for node in graph.indices.nodes_by_type.get('EpochNode', []):
        if hasattr(node, 'name'):
            epoch_nodes_by_name[node.name] = node

    # Publishable flag per oggetto, come lo leggono i loop di export dei
    # modelli (default True quando l'oggetto non è nella rm_list).
    publishable_by_name = {}
    scene = bpy.context.scene
    if hasattr(scene, "rm_list"):
        for rm_item in scene.rm_list:
            publishable_by_name[rm_item.name] = rm_item.is_publishable

    nodes_added = 0
    edges_added = 0
    edges_removed = 0

    for obj in objects_to_check:
        print(f'Object RM is {obj.name}')
        # NIGHT-RIM/A4 · l'identificatore è `em_rm_node_id`, il nome è
        # un'etichetta. `resolve_rm_node_id` legge la property, ripiega su
        # `rm_list` e infine sull'eredità `f"{nome}_model"` migrandola una
        # volta sola nella property.
        #
        # Se non risolve NIENTE siamo al primo passaggio su questo oggetto e
        # il nodo va creato: l'id nuovo resta l'eredità e non un UUID, così
        # un grafo già esistente continua a combaciare. La property la
        # scrive `_scrivi_prop_rm` qui sotto, subito dopo la creazione.
        from .rm_manager.containers import resolve_rm_node_id
        model_node_id = (resolve_rm_node_id(graph, obj, scene=scene)
                         or f"{obj.name}_model")
        model_node = graph.find_node_by_id(model_node_id)

        # Un oggetto non pubblicabile non viene esportato come file: se il
        # grafo lo attribuisse comunque a delle epoche, il JSON dichiarerebbe
        # un modello che non esiste sul disco (era il caso della mesh
        # sostituita da un tileset). Niente nodo nuovo, e le attribuzioni
        # eventualmente rimaste vengono tolte.
        if not publishable_by_name.get(obj.name, True):
            print(f"  '{obj.name}' is not publishable: skipping (and clearing epochs)")
            if model_node:
                model_node.attributes['is_publishable'] = False
                edges_removed += sync_epoch_edges(graph, model_node_id, [])[1]
            continue
        
        # Determina il tipo di URL e il tipo di rappresentazione
        if "tileset_path" in obj:
            # Per i tilesets
            tileset_filename = os.path.basename(obj["tileset_path"])
            tileset_name = os.path.splitext(tileset_filename)[0]
            url = f"tilesets/{tileset_name}/tileset.json"
            model_type = "RM"
            is_tileset = True
        else:
            # Per le mesh normali
            url = f"models/{obj.name}.gltf"
            model_type = "RM"
            is_tileset = False
        
        if not model_node:
            model_node = RepresentationModelNode(
                node_id=model_node_id,
                name=f"Model for {obj.name}",
                type=model_type,
                #url=url
            )
            
            # Aggiungi attributi per i tilesets
            model_node.attributes['is_tileset'] = is_tileset
            if is_tileset:
                model_node.attributes['tileset_path'] = obj["tileset_path"]
            
            graph.add_node(model_node)
            nodes_added += 1

        # NIGHT-RIM/A4 · la property è L'IDENTIFICATORE, quindi la si scrive
        # qui, sull'oggetto, ogni volta che si è risolto un id valido — non
        # solo alla creazione. Un oggetto che arriva da un file vecchio ha
        # l'RM nel grafo e la property vuota: questo è «il primo gesto che lo
        # riguarda», e la migrazione pigra avviene qui.
        #
        # Si scrive solo se cambia: toccare una custom property marca il
        # .blend come modificato, e farlo a ogni passata su ogni oggetto
        # sporcherebbe il file per niente.
        if obj.get("em_rm_node_id", "") != model_node_id:
            obj["em_rm_node_id"] = model_node_id
        
        # Gestisci le epoche: il grafo deve RISPECCHIARE la scena, non solo
        # accumulare. Un'epoca staccata dall'oggetto in Blender lasciava
        # l'edge nel grafo e il modello continuava a comparire sotto
        # quell'epoca nel JSON esportato.
        scene_epochs = [ep.epoch for ep in obj.EM_ep_belong_ob
                        if ep.epoch and ep.epoch != "no_epoch"]

        for name in scene_epochs:
            if name not in epoch_nodes_by_name:
                print(f"Warning: No epoch node found for {name}")

        added, removed = sync_epoch_edges(graph, model_node_id, scene_epochs)
        edges_added += added
        edges_removed += removed

    print(f"Added {nodes_added} representation model nodes")
    print(f"Added {edges_added} representation model edges, "
          f"removed {edges_removed} stale ones")


def update_representation_model_docs(graph):
    """
    Updates representation model doc nodes in the graph based on scene objects.

    Looks for Blender plane objects or empties that represent documents in 3D space.
    These are identified by a custom property 'em_doc_node_id' pointing to a DocumentNode.

    For each matching object, creates or updates a RepresentationModelDocNode with:
    - Transform (position, rotation, scale) from the Blender object
    - Quad dimensions (width, height) from the mesh bounding box
    - Whether dimensions are real or symbolic
    - Camera reference if a child camera exists
    """
    print("\n--- Updating Representation Model Docs ---")

    document_nodes = [node for node in graph.nodes
                      if isinstance(node, DocumentNode)]

    if not document_nodes:
        print("No document nodes in graph, skipping RM doc update")
        return

    # Find scene objects tagged as document representations
    doc_objects = [obj for obj in bpy.data.objects
                   if obj.get('em_doc_node_id')]

    nodes_added = 0
    nodes_updated = 0
    edges_added = 0

    for obj in doc_objects:
        doc_node_id = obj.get('em_doc_node_id')
        doc_node = graph.find_node_by_id(doc_node_id)
        if not doc_node or not isinstance(doc_node, DocumentNode):
            print(f"Warning: Object '{obj.name}' references unknown document node '{doc_node_id}'")
            continue

        rm_doc_id = f"{doc_node_id}_rm_doc"
        rm_doc_node = graph.find_node_by_id(rm_doc_id)

        # Extract transform from Blender object: the new form of s3Dgraphy's
        # node datamodel 1.6.31 (numbers, degrees, the order, the pivot)
        from .transform_export import object_transform
        scale = obj.scale
        transform = object_transform(obj)

        # Extract quad dimensions from bounding box
        if obj.type == 'MESH' and obj.data:
            bb = obj.bound_box
            # Compute width and height from bounding box in local space
            xs = [v[0] for v in bb]
            ys = [v[1] for v in bb]
            zs = [v[2] for v in bb]
            quad_width = (max(xs) - min(xs)) * scale.x
            quad_height = (max(ys) - min(ys)) * scale.y
            if quad_height < 0.001:
                # Try Z axis if Y is flat (vertical plane)
                quad_height = (max(zs) - min(zs)) * scale.z
        else:
            quad_width = 1.0
            quad_height = 1.0

        dimensions_type = obj.get('em_dimensions_type', 'symbolic')

        # Find associated camera (child camera or named camera)
        camera_name = obj.get('em_camera_name', '')
        if not camera_name:
            # Look for a child camera
            for child in obj.children:
                if child.type == 'CAMERA':
                    camera_name = child.name
                    break

        # Determine representation type
        rm_type = "spatialized_image" if camera_name else "RM"

        if not rm_doc_node:
            rm_doc_node = RepresentationModelDocNode(
                node_id=rm_doc_id,
                name=f"RM Doc for {doc_node.name}",
                type=rm_type,
                transform=transform,
                description=f"Document representation: {doc_node.name}"
            )
            # Store extended spatial metadata in data dict
            rm_doc_node.data['quad_width'] = quad_width
            rm_doc_node.data['quad_height'] = quad_height
            rm_doc_node.data['dimensions_type'] = dimensions_type
            rm_doc_node.data['camera_name'] = camera_name
            rm_doc_node.data['blender_object'] = obj.name

            graph.add_node(rm_doc_node)
            nodes_added += 1
        else:
            # Update existing node — data["transform"] too: until 17 Oct only the
            # attribute changed and the em.json kept the old placement
            rm_doc_node.transform = transform
            rm_doc_node.data['transform'] = transform
            rm_doc_node.data['quad_width'] = quad_width
            rm_doc_node.data['quad_height'] = quad_height
            rm_doc_node.data['dimensions_type'] = dimensions_type
            rm_doc_node.data['camera_name'] = camera_name
            rm_doc_node.data['blender_object'] = obj.name
            nodes_updated += 1

        # Create edge: document -> rm_doc
        edge_id = f"{doc_node_id}_has_rm_doc_{rm_doc_id}"
        if not graph.find_edge_by_id(edge_id):
            try:
                graph.add_edge(
                    edge_id=edge_id,
                    edge_source=doc_node_id,
                    edge_target=rm_doc_id,
                    edge_type="has_representation_model_doc"
                )
                edges_added += 1
            except Exception as e:
                print(f"Error creating RM doc edge: {e}")

    print(f"RM Docs: added {nodes_added}, updated {nodes_updated}, edges added {edges_added}")