# Changelog

All notable changes to EM Tools will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed — s3dgraphy 1.6.0.dev253 (MICRO EMT-L, 29 December 2026)
- The library is pinned to 1.6.0.dev253; the datamodel fingerprint is taken from the wheel on PyPI.
- A file opened from the disk whose nodes keep authors, dates, notes or tools in their `data` is moved to the new form by the library when it is read (author nodes, properties, `software`), and is written in the new form at the next save. Unknown keys stay where they are. The document of a room is read as the room holds it: the room converts its own data.
- What EM Tools writes follows: authors and date of the study (HDT-O panel) are AuthorNodes and a property; the date of a document made with «Create document» is a property. Both forms are read. Several authors are shown as «A; B».
- The row of a property shows its value and, when a person wrote one, the reason beside it: «3.2 — The height of USV100».

### Fixed — MICRO EMT-L
- Saving a file from Blender keeps everything the file holds: presentation, vocabularies, sections this version does not know. They were dropped when not listed one by one.
- «Save as» of a graph that came from a room keeps its arrangement (positions and layout groups) as it was at the entry; only the groups were left.
- A property arriving from a room with an old number in its description no longer takes that number as its value.
- A property whose value is a number or a list no longer stops the filling of the lists.

### Tests — MICRO EMT-L
- `blender_regression_layout_groups.py` (LG1–LG8) and `blender_regression_data_to_nodes.py` (DN1–DN9; DN9 with a real file, `EMT_L_REAL`), in Blender 5.2 and 5.3; `test_data_to_nodes.py`, without Blender.
- `blender_regression_baseline_srs.py`: NFR-USA-005 expects the value and its reason.

### Changed — The tileset preview without the geoid grid (MICRO EMT-K, 28 December 2026)
- Without the EGM2008 grid (`us_nga_egm08_25.tif`) on this computer, a tileset whose heights must be converted is no longer refused: its preview arrives with the heights of the file and says so. «Height uncertain: ellipsoidal heights not converted to orthometric (EGM2008 grid not found on this computer). It can be tens of metres off (about 44 m at Templu Mare).» is on its card in Files, in its properties (`em_height_uncertain`, `em_height_warning`), in the Log and in the report of Sync; its row in Files ends with «height uncertain».
- When the grid is there, the next Sync, «More detail here» or «Less detail» moves an uncertain preview to the right height and removes the warning, downloading nothing for the correction. The previews not marked uncertain are not touched.
- A grid put in PROJ's folder while Blender is open is found without restarting. It is still looked for on the disk only.
- «More detail here» does not put finer tiles at heights not converted beside tiles already converted: it is refused, with the reason.

### Tests — MICRO EMT-K
- `test_ghost.py`: without the grid (heights as they are, warning), then with it (moved = placed again, within 1 cm).
- `blender_regression_ghost.py`: GH11, in a Blender of its own whose PROJ has no grid, then has it; `EMT_WHEELS` for a Blender without pyproj (5.3).

### Changed — The tileset preview at the height EMStudio declares (MICRO EMT-J, 28 December 2026)
- What MICRO EMT-H called the ghost is now the «Tileset preview (coarsest level)» in Files, in the Log and on the object (`<name>·preview`). It is no longer half transparent: it looks like any other model. The mark that keeps it out of proxies, RMs, exports and uploads is the same (`em_ghost`).
- Its heights follow the two declarations of EMStudio: `ecef_heights` of the tileset (not declared = ellipsoidal) and `vertical_reference` of the study (orthometric unless it says ellipsoidal). When they differ, the EGM2008 undulation is subtracted or added. The object and its card in Files say how they were read: «heights: ellipsoidal → orthometric (EGM2008, −44.4 m)».
- The EGM2008 grid (`us_nga_egm08_25.tif`) is looked for on this computer only: PROJ's own folders (where EMStudio's is), `PROJ_DATA`, the system's. Without it a tileset whose heights must be converted is not placed; the Log and its card in Files say why.
- An undeclared tileset that would lie wholly under the sea is said to be doubtful, as EMStudio does.

### Fixed — MICRO EMT-J
- The preview of the large Templu Mare tilesets was 44 m above the proxies.
- A tileset whose frame says EPSG:4978 was read as a file with shifted coordinates.

### Tests — MICRO EMT-J
- `test_ghost.py`: the declared cases against `em_gis.relocate_true_ecef` of the EMStudio checkout, within 1 cm; the missing grid; the doubt.
- `blender_regression_ghost.py`: GH10 (the four combinations), GH9 against the real proxies (`EMT_J_PROXIES`), the opaque material.

### Added — The sums before a download (MICRO EMT-I, 28 December 2026)
- Before a download one line says what it costs: «This room: 9.1 GB · already here: 8.8 GB · to download: 0.3 GB · free on the disk: 192 GB». It counts the files Blender needs (a tileset as its ghost), not the whole room; «already here» is what is in the scene, in a model's library, or in a file on this computer. «Download» (Files) and «Sync the scene…» open a dialog with it when there is something to download; «Compose a .blend from the graph…» has it in its dialog; the geometry brought at the entry in a room says it in the Log. «Bring the models of this study» says it too, and still downloads nothing.
- When the disk does not hold it nothing is begun, and less is proposed: «Light levels» (of a model with levels only the lightest) or «Proxies and ghosts». 1 GB is always kept free, and every single file asks the disk again before it is written.
- At the opening of a .blend that works in a room, a line under «Where you work»: «120 here · 4 changed · 2 only online». A room's graph is not saved in the .blend, so the file remembers the list of the files it needs. With no network, what is not here is said missing.

### Changed — MICRO EMT-I
- What Sync downloads stays in the cache by its digest (`em_cache/files/<hh>/<digest>`): closing without saving, or opening again, downloads nothing twice. A model with levels is kept there and in its library.
- Downloads go to the disk block by block instead of through the memory, in a hidden `.part-<digest>`; a connection that falls goes on from there, at once or at the next try, when the node accepts `Range`. The digest is verified on the whole file, and only then does it take its name.

### Fixed — MICRO EMT-I
- «Download» in Files stopped at the first file that failed, and an interrupted write could leave half a file under its final name.

### Tests — MICRO EMT-I
- `test_room_counts.py` (new, no Blender): the sums of a room of known weights on a disk almost full, the opening, the download cut halfway by a local server, with and without `Range`.
- `blender_regression_room_cache.py`: RC9 (the line, a full disk), RC10 (closed without saving), RC11 (the line at the opening), RC12 (levels, a lost library, a composition).

### Added — A Cesium tileset arrives as its ghost (MICRO EMT-H, 28 December 2026)
- The rule of Sync and «Download the geometry now»: the meshes of a model when there are some (its levels, else the static one); when a model has only a 3D Tiles tileset, its ghost, the coarsest level. A tileset is never downloaded whole unless its own row in Files asks for it; «Download» of everything leaves tilesets out and says how many.
- The ghost is read by parts from the room (HTTP `Range`): of a `.3tz` its end, the pieces of its index that are needed, `tileset.json` and the coarsest tile; of a tileset kept as a folder, the single files. Measured on Templu Mare 2013 (6.58 GB): 231,454 bytes in 6 requests.
- It is called `<name>·ghost`, half transparent, with the property «footprint of the tileset, not the model»; Files and the Log say it, with «read in part, digest of the file not verified» (the files of a folder with declared digests are verified one by one).
- It never leaves: not a proxy, not an RM, not in «Write proxy files», «Send to EMStudio», «Bring into a room», promotion or web versions.
- «More detail here» starts from the ghost and reads from the room only the tiles asked for.
- A tileset in Earth coordinates is placed with the scene's EPSG, shift and azimuth and the datum operation the graph declares; without an EPSG it is not placed, and the Log says so. Heights are not converted between vertical datums, and the ghost says it.

### Fixed — MICRO EMT-H
- A tile that requires KTX2 textures (`KHR_texture_basisu`), which Blender's importer refuses, is loaded without them, shape only.

### Tests — MICRO EMT-H
- `test_ghost.py` (new, no Blender, a local server with `Range`): the reader, the index, the folder and its digests, the rule, the placement, the KTX2 tiles.
- `blender_regression_ghost.py` (new, Blender 5.2, offline): three models (tileset only, mesh with levels, static mesh), the bytes sent counted by the fake node, the ghost kept out of every exit, «More detail here»; `EMT_H_REAL` adds a real `.3tz`, read only.

### Added — Blender follows EMStudio (MICRO EMT-F, 25 December 2026)
- In «With EMStudio» the study can now be opened in EMStudio and arrive here: a new sidecar message, `study_offer` (`{path, graph_id, graph_code, reason}`, the path of the SAVED em.json on this computer), answered with `study_offer_result` (`{accepted, reason, path, loaded_graphs, active, proxies_loaded, proxies_missing, models_on_disk, models_only_in_room}`). The transport is unchanged (Blender still serves 127.0.0.1); the road the other way (load in Blender → EMStudio receives the snapshot) is unchanged too.
- The four rules: an empty Blender loads the whole em.json with the usual importer (every graph, the shelf), activates the offered graph and brings the proxies from `proxies/<code>/` beside the em.json, named as «Write proxy files» names them (`<code>.<unit>`, collection «Proxy»; a glb whose digest is not the graph's is brought and flagged); the same study only activates the graph; another open study is refused with a reason that names its file; the entry gate at «Nothing» refuses with the reason («Selection» and «Everything» accept).
- When the offer is accepted the snapshot EMStudio asked for leaves by itself, once, after the answer and with the proxies already counted in `scene_proxies`.
- The representation models are not loaded by the offer: they are counted with the plan of «Compose a .blend from the graph» (on this disk, beside the em.json or in `em_cache/files`; only in the room). «Bring the models of this study», in Model Workshop, brings those on this disk into the scene (one object per model, in its container's collection, with the graph's tags). Nothing is downloaded.
- «Where you work» says «Waiting for EMStudio: open a study there and it arrives here» when EMStudio is connected and nothing is loaded, and, after an accepted offer, the study's name with its graphs, proxies and models.
- The connector descriptor declares what this host receives (`vendor.receives`, `study_offer` included), so EMStudio can tell a Blender that does not receive studies yet.

### Tests — MICRO EMT-F
- `test_study_offer.py` (new, no Blender): the four rules, the proxies found in their folder (digest matching, flagged, missing, orphans, a unit with a separator), the models split by where their bytes are, the panel's lines.
- `blender_regression_sidecar_offer.py` (new, Blender 5.2, a real sidecar server and a fake WebSocket client): `request_snapshot` then `study_offer` on the two-graph file of the multigraph check; the result, the snapshot arrived by itself, the proxies in the scene, the four rules, the panel and the descriptor.

### Changed — The fourth workstation is «Exchange» (MICRO EMT-E, 22 December 2026)
- «Delivery» is now «Exchange» (Italian «Lo scambio», through Blender's translations): the boundary of Blender, in and out. `EM_PT_ws_delivery` is renamed `EM_PT_ws_exchange`; the Shelf's entry in the retired tools registry follows its panel.
- Exchange holds, in this order: the link with EMStudio (sidecar: «Write proxy files…», «Send to EMStudio»), the room (enter, leave, «Bring into a room…»), Files (with the cache on disk and the «on the disk / only in the room» states), the Shelf beside them, Project storage, the Publication Deck, the exports (now a child panel, the last one).
- Model Workshop keeps what produces the model: RM, Asset versions, Proxy to RM Projection, Georeferencing. Files, Project storage and the Shelf moved to Exchange. Table import and GraphML stay in the Data Tree.

### Fixed — MICRO EMT-E
- The card of a model with versions said the master was where the version in use is («Here and on the node» for a master only on the disk): the master's line keeps its own state.
- «Free local copies» never plans the cache beside the .blend (`em_cache/`): after an upload to the room the resolver reads a file from there, and the cache copy could be freed in place of the project's file.

### Tests — MICRO EMT-E
- `blender_regression_room_cache.py` (new, offline: a fake node in the process and a local object store): Files tells «only on the disk», «only in the room» and «in both» for a proxy, an RM with LOD0/LOD1 and a reality-based model; «Keep on this computer», «Upload to the bucket», «Free local copies», «Upload to the room» and «Download the package» run through `bpy.ops` and change what they should; the cache is never freed; Files and Project storage are drawn in Exchange.
- `test_ux_panels_layout.py`, `test_retired_tools.py`, `test_publication_deck_ui.py`, `blender_regression_multigraph.py` and `blender_inventory_where_you_work.py` follow the move.

### Fixed — The defects of the multigraph check (MICRO EMT-D, 22 December 2026)
- D1 · Saving an em.json no longer drops the RM group memberships whose model has no object in the scene (TempluMare opened in an empty scene and saved kept 97 memberships out of 97, it lost all of them before). A member leaves a group only by an explicit gesture — removing the mesh from its container, or a mesh in the scene that is not in the container — and the Log always says how many memberships were kept and dropped.
- D2 · Opening an em.json gives every graph row its own code, not only the active one: «Align graphs» moves the objects of the other graphs, and the qualified proxy names (`BBB.US1`) are found for every graph.
- D9 · The graph rows follow the order of the graphs in the file; the active one is selected after.
- D3 · Proxy → list reads the graph code in the proxy name: a proxy of another loaded graph activates that graph and selects its unit; a prefix that no loaded graph has selects nothing and says so.
- D4 · Reloading a graph row replaces only that graph: the file's other graphs and its shelf stay as they are in memory, unsaved edits included; the confirmation names the graph and the file it reloads.
- D5 · Activating a graph refreshes the activities, the Document Manager and «The graph» too.
- D6 · The epoch material carries the graph code, `ep_<code>.<name>` (bare `ep_<name>` for a graph without a code): homonymous epochs of two graphs keep their own colours. Every reader still asks `startswith("ep_")`, so an older .blend with `ep_<name>` is read as before.
- D8 · Adding a mesh to a container logs the container's epochs that the active graph does not have.
- D7 · The statistics CSV recognises the proxies by their qualified names.

### Tests — MICRO EMT-D
- `blender_regression_multigraph.py` gains one case per defect (D1–D9) and DELIV, which guards the delivery of the proxies to EMStudio: «Write proxy files…» (glb in `proxies/<code>/`, digest in the graph, stamp beside, carried by the em.json Save) and «Send to EMStudio» through a real sidecar server with a stand-in WebSocket client (the `proxies_sent` frame with the right `graph_id` and one item per selected proxy; without the sidecar the poll says «EMStudio is not connected: Mode ▸ Work with EMStudio»); both buttons drawn in Delivery.
- `test_rm_container_group_nodes.py`: the reconciliation keeps the members it is told to keep.

### Changed — One tab, four workstations (MICRO EMT-B, 22 December 2026)
- One sidebar tab «EM» with four workstations: Graph & Time, Model Workshop, Refinement, Delivery (Italian: «Il grafo e il tempo», «L'officina del modello», «La rifinitura», «L'uscita»); today's panels are their children; only Graph & Time opens by default.
- The tab «EM Scene» is gone: its panels are children of the workstations; the empty Contents container (`scene_spaces.py`) moved to `_dead_code`.
- Delivery gathers the publication deck, «Write proxy files…» / «Send to EMStudio», the room commands and the exports menu; the two proxy buttons left the Stratigraphy toolbar.
- Import ends with a note: GraphML is deprecated, better imported from EMStudio (a `.graphml` path still loads).
- Conflict Resolution is no longer a panel: a warning box at the top of the EM Data Tree, drawn only while a merge or an epoch conflict waits.
- Retired tools registry (`retired_tools.py`): what left EM Tools, where it went in EMStudio, the box «Now in EMStudio» and the disabled poll message, EN/IT.
- Shelf disabled: the panel shows only the box «Now in EMStudio»; its operators stay registered with a poll that says where the tool went; its properties stay until 1.7.
- Proxy projection panel is registered again (it never reached the sidebar) and marked «experimental» in Model Workshop.

### Removed — Proxy Box, Surface Areas and dead operators (MICRO EMT-B, 22 December 2026)
- Proxy Box and Surface Areas moved to `_dead_code`; Refinement shows for one release a box «Now in EMStudio» with the texts of PX4 §C.1 and «Open in EMStudio».
- The areale engine lives in `areale_engine/` (strategies, contour builder, post-processing, ring) and still serves the bridge `empkg.areale_from_graph`.
- The bridge `empkg.proxybox_point_from_graph` is retired (kept in `_dead_code/community_packages`).
- `_next_shared_us_number` moved to `us_helpers.py`; the property groups of Proxy Box and Surface Areas stay registered (`proxy_box_settings.py`, `areale_engine/settings.py`).
- The 11 dead operators of PX4 §B.3 moved to `_dead_code` (graph2geometry, EMdb excel, update graph, save template, debug connections, proxy colours, property benchmark, Google credentials).

### Tests — MICRO EMT-B
- `test_ux_panels_layout.py` follows the four workstations; new `test_retired_tools.py` and `test_areale_engine.py` (engine without Blender); the baseline acceptance test reaches the panels through their workstation; the smokes check the add-on by `em_header_menu`.

### Fixed — The defects of the baseline acceptance test (MICRO EMT-A2, 22 December 2026)
- D1 · `EM (csv)` US/USV: the «Type» column holds the unit's node type, no longer the (empty) shape.
- D2 · `EM (csv)` «Only elements with proxies»: exports the units that have a proxy in the scene (the 1.6 «in scene» icon is `LINKED`).
- D6 · `EM (csv)` US/USV, Sources, Extractors: header and rows written with `csv.writer` and a tab delimiter, no leading blank in the fields.
- D4 · RM list: the search box filters the rows again (`RM_UL_List.filter_items` applies `filter_name`).
- D5 · Stratigraphy list: the search finds a unit by its description too.
- D3 · Paradata, full list: a combiner shows its link when `sources` is empty, from `url` and then `data.url` (as an em.json graph carries it).
- D7 · EM Setup graph row: the status light turns to a warning when a loaded graph's file is gone from disk; «file not found» at Reload also opens a popup.
- D8 · em.json import in background (`-b`): no popup is opened when the file cannot be read (Blender 5.2 crashed); the error goes to the log.
- D9 · Labels: created in `Layouts › generated_labels_<camera>` (the legacy collection name `CAMS` is still read); «Move to Layouts» creates `Layouts`, not `CAMS`.

### Added — EM Tools reads the repositories of extensions (19 November 2026)
- MICRO-PL26, row X6 of the extensions plan. Preferences ▸ Community
  packages ▸ «Repositories»: the SAME repositories EMStudio reads
  (`~/.s3dgraphy/extensions/repositories.json`, s3Dgraphy's client X2–X4):
  «Allow online access» (one switch for the computer; with Blender's own
  «Allow Online Access» off EM Tools stays offline, in this Blender only),
  «Add repository…» (an address, a folder of the lab or NAS, or the
  official index; name, access token, «Check for updates at start-up»),
  each repository with its state, «Refresh», its token, «Its reviews
  count», «Remove» (what came from it stays).
- What the repositories offer Blender: the community packages and the
  plugins whose code names `blender` (a plugin for EMStudio only is counted,
  not listed); «Install» / «Update» with the confirmation of the two panels
  and the plan (the archive the index names, the requirements installed
  first, what nobody offers, the optional offers, tier C); a code for
  Blender with the tick «Install the code too: I trust it», a reviewed code
  without it («verified»); the requirements' code trusted with the same tick
  only when it runs in Blender. «Update all (n)»: the updates that ask the
  trust again said first, trusted with one tick only when their code runs
  in Blender (the others: «update it in EMStudio»). At start-up the
  repositories that ask are read once and the updates said, never installed.
- With the bundled s3dgraphy dev124 (before the repositories) the box says so
  and nothing else changes. EN + IT.

### Added — em in Blender: EM Tools is the host of the scripting API (19 November 2026)
- MICRO-PL19, row W16 of the extensions plan. New `em_scripting/`: at
  registration EM Tools becomes the host of s3Dgraphy's `em`
  (`from s3dgraphy import em`, the same API as in EMStudio and in a script) on
  the ACTIVE graph of EM Setup. Every `em.write` is one step through the
  contract (`apply_delta_to_graph`): the session's author (the room's, else
  the iD of the Preferences), a `dtc_process` node naming the console, the
  script (its code, D-8) or the plugin (unverified), a line in the EM Log, the
  lists rebuilt, the same operations sent to a room / EMStudio, and an «Undo»
  that is the inverse act through the seam (Blender's undo does not hold the
  graph). `em.app`: selection ↔ proxies, `select`, `frame`, the 3D view's
  camera as EMStudio's `{pos, target}` in the scene's frame, `notify`,
  `commands.run`; `view` and `space.pick` say they do not exist in Blender.
  Events: selection-changed, graph-changed, document-opened/closed/saved,
  locale-changed.
- EM ▸ Plugin: the plugins whose `hosts` names `blender`, with the mark «not
  verified» / «development», their commands (`when` against the selection,
  slots from the selection, a file asked for a reader, a save dialog for an
  exporter); Undo, EM Log, Reload the plugins; with Experimental on, «Open EM
  console» (Blender's Python console with `em` ready) and Text ▸ «Run as EM
  script».
- Preferences ▸ Community packages: a code for Blender installs with the tick
  «Install the code too: I trust it» (a plugin with no data too); an installed
  code says whether Blender loaded it and can be turned off and on.
- Needs an s3Dgraphy with `em` (dev124 or later); with the bundled dev123 the
  menu says so and nothing else changes. EN + IT.

### Changed — The value of a property in two places; a property documented through its extractor (28 October 2026)
- MICRO valore-proprietà, decided by E.D. Every operator and panel that
  creates or changes a property already passes through s3Dgraphy's
  `PropertyNode` (constructor and setter: `canonical_document_helpers`,
  `proxy_box_creator`, `surface_areale`, the sync and setup panels), which now
  keeps `description` and `value` (`data.value`) equal — the geometry property
  and a uuid value excepted. Tested on the shapes of those calls.
- EM Setup's resource folder no longer writes property → document
  `has_documentation` (read-only since connections 1.6.51): it puts an extractor
  in between, `D.NN.n`, with `has_data_provenance` and `extracted_from`, in the
  property's paradata group (`property_documentation.py`, no `bpy`). Existing
  files are not touched.

### Changed — The object store is S3 (RustFS); MinIO is gone (18 October 2026)
- The shared object store is any S3-compatible server (RustFS in the EM
  ecosystem); the MinIO community edition is deprecated and every trace of it
  left the add-on. EM Tools now calls s3Dgraphy's `api.ingest_s3_resource`
  (was `ingest_minio_resource`) and needs its optional `s3` extra (boto3)
  instead of the `minio` one. Needs the s3Dgraphy release that carries the new
  names.
- Renamed: `resource_backend.minio_supported` → `s3_supported`,
  `resource_backend.promote_resource_to_minio` → `promote_resource_to_s3`;
  the Files section expander `EM_ResourcesProps.show_minio` → `show_s3`
  («Object store (S3)»). The Shelf's residence kind is `s3` (was `minio`), as
  s3Dgraphy reports it; its icon is unchanged.
- The unused per-file promote operator kept in `_dead_code/resources_tab/` was
  deleted.

### Changed — Files and «Bring into a room» call the engine (MICRO-BRING-CHIAMA-IL-MOTORE, 15 October 2026)
- **One engine, three doors** (E.D.: «un motore, tre porte»): «Bring into a
  room…» is now the dialog around s3Dgraphy's room importer
  (`s3dgraphy.room_import`): `engine.prepare` creates the room — before any
  question about its files — and makes the plan from the study the scene
  holds (its live graphs and the file's shelf, `container=`, `base_dirs=`);
  the dialog's choices (per group / per item, «Move here», the confirmed
  lots) go to `engine.apply_choices` and `engine.execute`. What stays in EM
  Tools is the scene: the models exported and published (`promote_model`,
  the engine's `before_seed` hook, so they are in the one seeding), entering
  the room, the people and the embargo.
- **Moved, not copied**: `sync_manager/inventory.py`, `asset_upload.py`,
  `access.py`, `trust.py` are gone; every importer reads
  `s3dgraphy.room_import.{inventory,node,access,trust}`. `RoomError` is the
  engine's (`room_import.errors`); `rooms_list.create_room` / `room_info` /
  `send_ops` / `room_id_from_name`, `room_access.set_study_access` and
  `handoff.open_targets` are the engine's `node`. The renewal follows EM
  Tools' copies of the token through a hook registered with the add-on
  (`access.ON_RENEWED` ← `room._follow`) and says where to sign in again
  (`access.SIGN_IN_HINT`). `study.birth_sections` / `seed_plan` went to the
  engine (`engine.birth_sections`); the DTC corpus is not seated (as in the
  engine: on a node the documentation register is the node's own).
- **What the engine decided, the client follows**: every `resource_file` of a
  set is a row (the 132 files of Templu Mare v3.2's `file_set`s), a tileset
  folder goes up file by file with its members' list, `blend://` is a
  reference by digest, a file at home in another room is hosted here without
  moving it unless «Move here» is ticked (`elsewhere="host"`), a room is
  taken up again only by its owner or an admin, the journal and the report
  are written beside the study's em.json (`.em_room_import.json`,
  `<room>.room-import.json/.md`).
- **Files («Upload», «Send a web version»)** upload through the engine's
  doors (`node.upload_asset`, `node.asset_reference` on a personal node) with
  the file's media type, and rewrite the resource with
  `inventory.make_store_backed` + the `media_type` when the graph did not say
  it (the engine's choice 11).
- **One model is one row, not the batch**: a scene model that cannot be
  exported (measured on `GreatTemple_2026_v2.blend`: 153 objects «not in View
  Layer») is a FAILED line of the report; the gesture goes on and the graph
  is seated. A proxy's chain resource the scene gave bytes to is no longer
  counted missing.

### Changed — The units' order comes from the chronology, not from y_pos (MICRO, E.D. 10 October 2026)
- **`y_pos` is a fossil of the GraphML**: the yEd coordinate, which only the
  GraphML importer needs to rebuild the chronology from the drawing. The
  em.json will stop carrying it (s3dgraphy), so EM-tools stops depending on
  it first: an em.json opened here would otherwise put every unit at 0.0.
- **The instance-chain filter** (Stratigraphy Manager) sorted by `y_pos`; it
  now sorts with `chrono_order.chronological_order`: s3dgraphy's chronology
  (`Graph.chronology()`, most recent first, undated last), then the
  stratigraphic order (what lies above first, along `is_after` / `cuts` /
  `overlies` / `fills`), then the name.
- **The `y_pos` properties are gone** from the units' list item
  (`FloatProperty`), the activities (`FloatProperty`) and the epoch's unit
  list (`StringProperty`): they were written and never read. A .blend saved
  before keeps the old values as orphan ID properties, which Blender ignores.
- Measured: Templu Mare (s3dgraphy fixture through a GraphML, and the real
  `TempluMare_EM_GT25.graphml`, 93 units) gives the same order from the
  GraphML and from its em.json without `y_pos`
  (`tests/test_chrono_order.py`).

### Changed — The parameters become the recipe of the version (MICRO, E.D. 6 October 2026)
- **The recipe of a version.** «Prepare for a use…» has the parameters of the
  old Heriverse export, preset by the object's category and written in the
  version's `lod_generation` step and in its stamp (`version_recipe.py`): for
  Heriverse/ATON a **glTF with its .bin and textures** in a folder of its own
  (`<object>@<level>-<uses>-<digest8>/`), one version of several files
  (`file_set`, checksum = members digest, url = the `.gltf`). RM and RMSF: the
  object's placement in the glTF node, textures as they are. RMDoc: the quad at
  the origin and its placement on the RMDoc node («Preserve Transforms for each
  RMDoc»), textures capped and JPEGs re-encoded at the size and quality the
  scene keeps (`heriverse_rmdoc_texture_max_res` / `_quality`: 1024 px and 60
  on Templu Mare v2). Animations (none / active / all, frame range) are
  parameters too; Draco never for a viewer (Q5). An RMDoc's version hangs off
  its RMDoc node, an RMSF's off its RMSF node (made as the old export made it
  when missing). Made again at a level whose version has the same use, a
  version is a **revision** of it (the glb for Heriverse becomes a glTF); with
  other uses the level is named after the uses. Measured on a copy of Templu
  Mare v2 against the old exporter run on the same objects: the same glTF
  nodes, vertices, textures and placements (smoke `blender_smoke_heriverse_recipe.py`).
- **Every version is born with its dtcstamp** (R4, «molto importante»). «Prepare
  for a use…» and «Add version…» (Asset versions, the LODs) write the stamp
  BEFORE the version enters the graph (`version_stamp.py`, the writer of
  `birth_stamp`): the input of the step by id and digest (the mother version, or
  the master datablock with its fingerprint and the sha256 of its .blend), the
  recipe as `how.parameters`, the technique, the software, `was_revision_of`
  for a revision; a stamp that cannot be written, or measures other bytes than
  the graph will register, cancels the version. The graph keeps the receipt
  (`stamp_receipt`, the Shelf's form). «Where it comes from» says «stamp ✓ … ·
  from its mother», checked member by member. The package on disk is stamped
  too (a tree, made from the versions it carries).
- **The package on disk carries what the old exporter carried.** «Write the
  package on disk» has its old parameters with the defaults the .blend kept
  (RM, RMDoc, RMSF, proxies, DosCo, panorama, zip, keep tilesets already
  there): a glTF with its textures goes in `versions/<model>@<tag>/`, each file
  checked and the set against its members digest; a tileset's tree in
  `tilesets/`, checked by its content digest; the url of an RMDoc or an RMSF is
  its version's (Heriverse opens an RMDoc by its own url); the proxies' glb in
  `proxies/`, the DosCo in `dosco/` (urls rewritten), the default sky in
  `panorama/` named in `defaults.panorama` with the epochs' HDRs; the models
  not published are left out of its em.json (left in, Heriverse asked for 97
  versions outside the package). The same version for two models is written
  once. Measured: Heriverse opens the package from the folder, the RM with its
  glTF, .bin and texture, no request to a node.

### Changed — Clean panels (MICRO pannelli puliti, 6 October 2026)
- **Where you work says only what says something.** On this computer it is one
  line, «□ On this computer · <file>» with Change… (and Log… as an icon):
  «not signed in to a node — none needed here», «already standalone» and «no
  refused edit» are no longer drawn. In a room the long line of the counts is
  one word for the scene — «✓ aligned», «✕ N to download», «≠ N changed» — with
  the numbers in its tooltip and in Log….
- **EM Data Tree.** The step guide «To see a content» and its preference are
  gone (the steps are Add graph's tooltip; the stored preference is dropped
  silently). The six buttons in columns are a compact bar of icons above the
  tree — + Add graph, ↻ Reload, Save, − Remove — with Save as…, Save all files
  and Multigraph in the ▾ menu. One way of saving a branch: Save writes the
  branch of the active graph (✓); the per-branch icon and «Save all files» left
  the view. Graphs are shown by code or name, never by UUID (a graph listed and
  not loaded takes its name from its em.json). The Path is in the selected
  graph's row, with Load beside it; Graph info is a sub-panel, closed.
- **EM Scene in EMStudio's spaces.** Contents (Storage — once «Files», named
  after EMStudio's window —, Shelf, Document Manager), Space (Representation
  Model, Asset versions, RMDoc, Anastylosis, Proxy & surface tools,
  Georeferencing), and the Publication Deck last. No panel and no command lost.
- **Visual Manager: the transparency answers.** The slider «Proxy
  Transparency» changes the alpha of the proxies' materials in every display
  mode; the default mode is EM, and a file saved with the old «select» gets the
  mode its materials show.

### Changed — Heriverse reads the study (MICRO-HERIVERSE-LEGGE-LO-STUDIO, 5 October 2026)
- **Nothing is re-exported for Heriverse.** Heriverse reads the em.json and
  picks, for each representation model, the version to load with the rule of
  s3dgraphy (`version_for`: a version for heriverse, then aton, then web, then
  realtime; none → the master, said). The exporter `export.heriverse`, its JSON
  writer and its settings section are in `_dead_code/` with a note.
- **The Publication Deck, destination Heriverse: two roads.** «Heriverse…»
  says, for each published model, the version the rule will pick (name, level,
  use, sha256) and which models have none. **On the node**: whether the bytes
  are there. **On disk**: «Write the package on disk» makes a folder with the
  em.json (the study as the Heriverse surface shows it: removed nodes absent),
  `project.json` (the name Heriverse's upload reads) and `versions/`, the bytes
  of each chosen version copied and checked against their sha256, the urls
  relative to the em.json — also as a zip. Heriverse and ATON open it offline.
- **A version for Heriverse is a version on disk**: «Prepare for a use…» has
  the uses **Heriverse** and **ATON**; such a version is written by the glTF
  writer of the old exporter, as the model is (no decimation, no texture cap, no
  Draco), registered in the graph with its sha256 and in the asset's library.
  «Make the missing versions» in the Deck makes one for each published model
  that has none.

### Changed — the panel tells the truth (MICRO-IL-PANNELLO-DICE-IL-VERO, 5 October 2026)
- **One source for the room.** «Where you work», the EM Data Tree, Sync and the
  commands read the same session: the active graph's room, else the room the
  file saved. A file reopened in its room says «not connected» with
  **Reconnect**; **Sync the scene…** reconnects by itself, and when it cannot it
  says why in one sentence.
- **The EM Data Tree says what is mounted**: the study (a file, or «the study
  in the room»), its graphs, «Writing in: <graph>» by the graph's name, and the
  commands on the graphs with their names (Add graph, Reload, Save, Save as…,
  Multigraph, Remove graph). No room, node or role repeated from Where you work.
- **Where the geometry went**: Sync says it downloads the proxies and models
  missing here; with the preference «Materialise geometry when adopting a room»
  off, a room entered with geometry on the node offers **Download the geometry
  now**.
- **Where it comes from**: the DTC is a card for the selected asset (RM list,
  Asset versions, Document Manager, Files) — the step that made it, who, when,
  the tool, its inputs with their signs — and «Open in EMStudio»; Files has no
  DTC section any more.
- **⇄** is in the common list of signs (`room.paired`).
- A **source-based model with versions** goes into a library like the others.
- The **Heriverse exporter** has no optimisation of its own (no Draco, no
  texture compression): Heriverse receives the version made by «Prepare for a
  use…».

### Changed — where you work and the collaborative room (MICRO-DOVE-LAVORI, 5 October 2026)
- **Two tabs, EM and EM Scene.** The tab EM Room is gone: **Where you work**
  heads EM, above the EM Data Tree; Files and the Publication Deck are in EM
  Scene; the exporters (Tabular, RDF, PyArchInit, Export statistics) are
  dialogs of **EM ▸ Export**.
- **Where you work** says, like EMStudio's bar, where you work (on this
  computer · with EMStudio · in a collaborative room) with **Change…**, who you
  are, one message and the log (**Log…**), and under them only the commands of
  the place: 3 on this computer, 2 with EMStudio, 4 and a menu in a room. The
  choices are windows: **Choose the node** (one finder: this computer, the
  local network, the saved nodes by host and port, an address that probes
  itself), **Enter a collaborative room…**, **Permissions…**, **Room
  settings…**, **The .blend in the room…** (snapshots and the starting
  package). The red alarm of a reopened file is a sentence with Reconnect.
- **Offline is kept and sent again.** Edits a room has not confirmed wait
  («⋯ N edits waiting to be sent»), are saved with the .blend and go at the
  re-entry: as they were, or re-stamped with the emptyings kept when the room
  has compacted past this Blender's base.
- **Sync the scene…** downloads what is missing, checks the files, and offers
  the models linked to the graph that changed here or are new; a changed one
  goes up as a new revision of its resource. Materialise left the panel.
- **Create a collaborative room from this study…** builds the room around the
  em.json whole (its graphs and shelf, each graph seeded by operations that
  name it), asks who takes part (people by ORCID with a role, an invitation
  link) and who sees (visibility, embargo); a study already in a room is
  offered that room. Entering a room with a file that holds a study asks first:
  open the room's .blend beside it, start a new file, or merge.
- **The residence follows the origin**: reality-based models in a library
  linked per asset, source-based models and proxies resident; read off the
  document's geometry axis, else the RB/ and SB/ folders.
- **Prepare for a use…** in Asset versions: a distribution version for the web,
  realtime… — decimated, textures capped, Draco — with its level, its numbers
  and its DTC step; the Publication Deck offers Heriverse the web and realtime
  versions and makes its package with the same engine.
- Files: «Project folder…» holds Set DosCo folder, Scan, New EM project and
  Reorder; Promote to MinIO went. `em.sync_toggle`, `em.mode_explain`,
  `server.py` and the two export panels are in `_dead_code/`.

### Changed — the decisions of the evening (MICRO-LE-DECISIONI-DELLA-SERA, 5 October 2026)
- **The interface speaks English.** The tab is **EM Room**, its panel **Room**,
  «Il grafo» is **The graph**; the Activity Manager, the CSV export, the
  pyArchInit table kinds, the EM menus' tooltips and the Heriverse export's
  skipped/failed lines were still Italian. «Offset proxy» stays; the Visual
  Manager stays in EM. A test reads every label, property, report and tooltip.
- **Re-import a table**, beside Import from tables, out of the experimental
  state: the newer version of the table a graph came from (an Excel through a
  mapping or the unified em_data.xlsx, an Excel sheet, pyArchInit with its
  filters) updates the active graph that already has work on it — each
  difference field by field in Conflict Resolution, the epochs of the new units
  checked, what is applied written to the graph's em.json. Not an auxiliary:
  an auxiliary is not saved into the graph, it is grafted on it at each load.
  Each conflict row now resolves its own conflict (from the second choice on it
  resolved the next one), and the epoch check reads the epochs' dates (it asked
  for a GraphML drawing's `min_y`).
- **Tapestry is an add-on of its own**, EM Tapestry (local repository
  `EM-Tapestry-blender`): its settings are `scene.em_tapestry`, `requests` is in
  its wheels, it leans on EM Tools for epochs and proxies. EM Tools no longer
  carries it; EM ▸ About says whether it is installed.
- **Edit in EMStudio lands on the unit**: through the Sidecar with EMStudio
  connected, or in a room with `stratigraph://open?…&node=<id>`; otherwise the
  button is grey and says how to turn it on.
- **The geometries of pyArchInit find their US** (482 of 482 on the test
  database, was 1): the US keep the label of the mapping (`1.US10`), an adapter
  outside Enzo Cocca's reader resolves each polygon by `node_uuid`, then by the
  label composed with the mapping's rule, then by the bare number.
- **Remove link** for an image linked to a unit by mistake (the resource stays).
- **Also known as**: the Stratigraphy Manager shows the alternative labels of
  a unit with their numbering (s3dgraphy `alternative_label`, qualia 1.6.7),
  and the list's search finds a unit by any of them («1004» finds 1.US10).
- Disabling and enabling EM Tools in one session no longer says «already
  registered» (seven modules were left out of the unregistration).

### Changed — em.json everywhere (MICRO-EMJSON-DAPPERTUTTO, 4 October 2026)
- **A GraphML comes in once.** Loading a GraphML slot asks where its em.json
  goes (beside the GraphML, a name never taken), puts the scene's models (their
  own `em_rm_node_id`, under their container's document and their epochs) and
  the units' proxies into the graph, writes the em.json and makes the slot that
  file. The GraphML is not touched. «Save GraphML», «Save GraphML As…», the
  GraphML choice of Save As and «Bake Paradata into GraphML» are gone
  (`_dead_code/`); the saves after creating a US, a document, a proxy or a host
  write the graph's em.json; Bake auxiliaries and Apply Merge write the graph.
- **The access to a node does not expire in silence.** The sign-in keeps the
  refresh token (in memory); every call to a node renews an access about to run
  out, and once more after a 401; when the realm will not renew, «the access to
  <node> has expired: sign in again» with **Sign in again** in EM Stanza —
  never «Broken pipe» (the `em-tools` client's tokens live 15 minutes).
- **«Bring into a room…» counts apart** what travelled and what the node
  already had: «66 already on the node, nothing uploaded».

### Changed — less and better (MICRO-EMTOOLS-MENO-E-MEGLIO, 4 October 2026)
- **One change of level of detail.** RM Manager and Anastylosis call the asset
  versions' `em.asset_lod_step` / `em.asset_set_level` / `em.asset_level_menu`
  (same buttons, same sentences); the `_LODn` meshes of a library (the tiles of
  Templu Mare, the RMSF fragments) and the nearest-heavier fallback live there.
  Their own codes are in `_dead_code/`.
- **Offset proxy** («Scosta il proxy») replaces the inflation: a Displace «EM
  offset» along the normals, 1 cm by default (measured clean from 40 m on Templu
  Mare), for the active proxy, the selection or all; the panel removes the old
  Solidify modifiers.
- **The graph in the Node Editor is gone** (`_dead_code/graph_editor/`, with a
  README on why).
- **Import from tables** replaces the 3D GIS mode: an Excel through a mapping,
  an Excel sheet or pyArchInit (SQLite/PostgreSQL, filters) becomes a real graph
  saved as em.json and listed with the others, with the US geometries of Enzo
  Cocca's reader when asked. `mode_em_advanced`, `emtools.switch_mode`,
  `3dgis_graph` and the xlsx → GraphML wizard are gone.
- **Images of the units** are resources (sha256 + position) proposed by a naming
  pattern in the EM tree and linked when confirmed (`has_linked_resource`); their
  thumbnails are a cache keyed by sha256; they show in the Stratigraphy Manager
  with the file's state. The old thumbnails are in `_dead_code/thumbnails/`.
- **Tabs**: EM (the graph in the scene), EM Scene (the 3D, now with Asset
  versions and the Shelf), EM Stanza (Stanza — once EMStudio Sync —, Files,
  Publication Deck, Export Manager, statistics, Tapestry). «HDT-O» is «Il
  grafo»; EM Data Tree has Import from tables and Auxiliary files as
  sub-panels.
- **Paradata in Blender read only**, with «Edit … in EMStudio».
- `./em.sh` runs with `EM_PYTHON`, else the repository's `.venv`, and says when
  that Python has no pip.

### Planned for 1.6 — .em.json adoption (decision 2026-07-11)
- Adopt `.em.json` v1 (frozen in s3Dgraphy: `emjson_exporter` / `emjson_importer`)
  as the native project format alongside GraphML: GraphML becomes legacy one-way
  import; exports towards Heriverse 1.6 switch to `.em.json` (the flat graph
  section replaces the bucketed payload). Wiring entry point:
  `emjson_support.py` (thin wrapper around s3dgraphy, added 2026-07-11).


### Added — "Demote proxy" button (2026-06)

First-class reverse of the proxy ↔ node link (`em.proxy_demote`,
broken-chain icon in the Visual Manager toolbar and in the selected-node
row of the Stratigraphy Manager; also in F3 search as "Demote Proxy from
Stratigraphic Node"). Demoting severs the name-match binding in one click:
the object is kept intact (mesh, transforms, modifiers), renamed with the
`_demoted` suffix via the new `sever_proxy_binding()` API in
`operators/addon_prefix_helpers.py`, and immediately repainted with the
magenta `mat_NotInTheMatrix` "unlinked" colour — no manual colour-scheme
round-trip needed anymore. List icons and the object cache refresh in the
same step, the demotion is logged through `em_log()`, and `Ctrl+Z`
reverses it. After demotion the objects are unhidden, selected and made
active (and framed when "Zoom to selected" is enabled), so the result is
visible even for proxies buried under other geometry. Selecting several
bound proxies demotes them all at once; with no viewport selection the
button acts on the active list row. A loaded graph is a requirement:
without it the name-matching layer cannot resolve graph prefixes, so the
button is greyed out (with an explanatory tooltip via
`poll_message_set`) and the operator aborts with a clear error. Uses the
`proxies_unlink` custom icon. Replaces the fragile "rename the object to
break the match" workaround.

### Added — PyArchInit PostgreSQL + reverse-export (2026-06)

Round-trip pyArchInit ⇄ EM through one shared connection config
(issue #27). Consumes the s3dgraphy 1.6.0.dev6 API.

- **PostgreSQL/PostGIS read for the 3D GIS import** (Sub-2, PR #28):
  a **SQLite | PostgreSQL** switch in the pyArchInit import panel
  (host / port / db / user / password) that passes
  `connection_url=` to `PyArchInitImporter` instead of `filepath=`.
  PostGIS geometry is read as WKB via `ST_AsBinary(<geom>)` so the
  existing `wkb_parser` is reused unchanged; a new
  `PyArchInitReader` dispatches SQLite vs Postgres. The password is
  held in a `SKIP_SAVE` field and the OS keychain (`keyring`, with a
  session-memory fallback) — **never written to the .blend** — and
  `redacted_db_spec()` strips credentials from any provenance or
  error text.
- **"Export to PyArchInit DB" reverse-export** (Sub-3, PR #29): a new
  section in the Export panel that writes the active s3dgraphy graph
  back into a PyArchInit database (SQLite or PostgreSQL) via
  `s3dgraphy.sync.GraphIngestor`, with a **dry-run preview** that
  reports planned inserts / updates / skips / conflicts without
  touching the DB. Connection settings are shared with the import
  panel (`resolve_db_spec`).
- **Best-effort `node_uuid` migration** (`import_operators/pyarchinit_migrate.py`):
  when the target DB lacks the `node_uuid` columns `s3dgraphy.sync`
  requires, the real export adds them (`ALTER TABLE` + partial unique
  index + uuid backfill, via SQLAlchemy, SQLite + PostgreSQL) and
  retries. Dry-run never mutates the schema; on failure both paths
  surface a clear "update the database from PyArchInit" message.
- **Bundled wheels**: `psycopg2-binary`, `keyring`, `SQLAlchemy`,
  `typing_extensions`. The s3dgraphy pin is bumped to
  `s3dgraphy>=1.6.0.dev6`.

### Added — US creation workflow unification (2026-04)

- **Unified "Add Stratigraphic Unit" dialog** (`strat.add_us`):
  single floating form used by the Stratigraphy Manager (new
  `+ Add US` button under the list), the Proxy Box Creator (`+` next
  to the Active US picker), and Surface Areas (`+` next to the
  Existing US picker). Fields: Type, Name (+ gap-aware suggest-next
  button), Description, Shared-numbering toggle (default ON — one
  global numeric pool across every US type), Epoch (mandatory,
  drives the Activity filter), Activity (optional → `is_in_activity`
  edge), optional stratigraphic link (is_after / is_before). OK
  optionally saves the graphml to disk and pins the new unit as
  active so every panel picks it up via `target_us_name`.
- **`us_helpers.create_us_node(...)` factory**: one entry point for
  US creation (Stratigraphy Manager dialog, ProxyBox, Surface Areas
  all delegate here). Writes the node, `has_first_epoch`, optional
  `is_in_activity` (with a mirror on the PD nodegroup when the
  ProxyBox creates one), optional stratigraphic relation, and
  populates `scene.em_tools.stratigraphy.units` in a single pass.
- **`us_types.py` facade**: JSON-driven US type registry derived
  from s3Dgraphy's `s3Dgraphy_node_datamodel.json` v1.5.2 (patch) and its
  new `classification` API. Exposes `get_us_type_items()` for
  EnumProperty pickers (cached, macOS GC-safe), `US_PROPER_TYPES`,
  `us_material_names()`, plus re-exports of `is_real / is_virtual /
  is_series`.
- **Activity picker filtered by epoch**:
  `scene.activity_manager.filtered_activities` +
  `ACTIVITY_OT_filter_by_epoch` operator +
  `us_helpers.draw_activity_picker(..., epoch_name=…)` widget.
  Direct populator invocation from update callbacks (no silent
  `bpy.ops` failures), inline refresh icon, "no activities for
  epoch" warning.
- **ParadataNodeGroup per US** (`<US>_PD`): Proxy Box Creator now
  wraps every new paradata chain (Document instance clone →
  Extractors → Combiner → PropertyNode) inside a per-US
  ParadataNodeGroup. When the US has an `is_in_activity` edge the
  PD group inherits it, so both sit inside the Activity container
  at save time.
- **Document instance cloning**: Proxy Box Creator duplicates the
  Step-1 anchor Document into a fresh instance (same display name,
  new UUID, copied three-axis classification) for each run so the
  new extractors never attach to a Document already wrapped inside
  another PD group.
- **Chain summary box** in Proxy Box Creator — collapsible
  narrative of the paradata chain that will be written on Create.
- **Save-after-create toggle** (`persist_after_create`, default ON)
  on both the Add-US dialog and the Proxy Box Creator — the
  paradata chain is persisted to .graphml via
  `export.graphml_update` immediately after Create (write-lock
  guard handles yEd conflict detection).
- **Add-US button icon** (`proxies_rows_add`): visually distinct
  from the `+` "suggest next number" button inside the dialog.
- **Next-number gap-aware from 1**: `get_next_numbered_name` and
  `_next_extractor_for_doc` fill the first gap starting at 1
  (previously scanned `[min(used), max(used)]`, leaving `US.1..4`
  unreachable when only `US.5+` existed). Shared-pool mode counts
  trailing digits across every US type, so `SU001` ≡ `US.1` in the
  numbering pool.
- **Legacy prefix aliases** in the numbering helper: Italian `SU…`
  treated as alias of English `US…` (and `USNEG` / `US_NEG` as
  alias of `USN`), so the "+" button never proposes a name that
  collides with legacy-style entries.
- **Negative Stratigraphic Unit (USN)**: new canonical type in every
  US picker (rendered with dashed border in yEd via
  `em_visual_rules.json`). Replaces the ad-hoc `US_NEG` UI-only
  placeholder with a proper s3dgraphy class.

### Changed — US creation workflow unification (2026-04)

- **US creation consolidated to one form**: the inline
  `create_new_us` toggle in ProxyBox and Surface Areas is gone;
  both now launch the shared `strat.add_us` dialog. Single
  changepoint for future US creation rules.
- **Proxy Box Creator edge direction/types**: extractors → Document
  edge is now `extracted_from` (canonical, dashed) instead of the
  non-canonical `has_extractor` (rendered as solid); Combiner →
  Extractors is `combines` instead of `is_combined_in`.
- **Proxy Box Creator PropertyNode** named after the canonical
  qualia ("Proxy Geometry", `property_type="proxy_geometry"`, new
  entry in `em_qualia_types_additions.json`) instead of
  `<US>_proxy_geometry`. Per-US distinction comes from the
  containing PD group, not from the PN name.
- **Centralised hardcoded US-type lists**: 15 occurrences in
  `functions.py`, `populate_lists.py`, `debug_graph_connections.py`,
  `stratigraphy_manager/filters.py` (×3),
  `stratigraphy_manager/operators.py` (×4),
  `landscape_system/populate_functions.py`,
  `visual_manager/utils.py` (×2), `graph_editor/operators.py`,
  `export_operators/heriverse/operator.py` now import
  `US_PROPER_TYPES` / `ALL_US_TYPES` from `us_types.py`. Three
  were incomplete (missing UL + series types) — fixed
  incidentally.

### Removed — US creation workflow unification (2026-04)

- `PROXYBOX_OT_suggest_next_us`, `EMTOOLS_OT_suggest_next_us`
  operators; the `create_new_us` / `new_us_*` / `share_numbering_
  across_types` fields on `ProxyBoxSettings`; the `create_new_us` /
  `new_us_*` / `link_to_existing_us` / `add_stratigraphic_link` /
  `link_relation_type` fields on `SurfaceArealeSettings`.
- `_create_and_activate_new_us` (ProxyBox) and `_create_us_node` /
  `_link_us_to_epoch` / `_link_us_stratigraphically` (Surface
  Areas) — replaced by `us_helpers.create_us_node`.
- `GENERIC` placeholder from the Surface Areas US type picker —
  replaced by the proper typed flow backed by the JSON datamodel.

### Added — Visual Manager + EM Setup wording polish (2026-06)

- **"Layouts" replaces "CAMS"** as the name of the standard
  collection holding camera + label setups for 2D plate authoring.
  The legacy name was a Blender-ism that confused archaeologists;
  "Layouts" reflects what the collection actually holds. New
  projects created via `create.collection` get `Layouts`; all
  lookups across the addon prefer `Layouts` and fall back to
  `CAMS` so projects authored against earlier 1.6 dev builds keep
  working without a manual migration.
- **RM sub-collections `RB` and `SB`** are created as children of
  the `RM` collection by `create.collection`:
  - `RB` = reality-based — photogrammetry, laser scan, drone
    imagery, and other reconstructions derived from a captured
    surface.
  - `SB` = source-based — hand-modelled reconstructions built
    from textual / iconographic / archaeological sources.
  Routing is left to the user (drag meshes between sub-collections
  in the outliner). A future patch may auto-route on
  `promote_to_rm`.
- **"Proxy Alpha" slider renamed to "Proxy Transparency"** in the
  Visual Manager. The internal property identifier
  (`scene.em_tools.proxy_display_alpha`) is preserved so saved
  .blend files and existing operator wiring keep working — only
  the user-visible label changes.

### ### Fixed — Visual Manager show/hide-all pairs (2026-06)

- **"Show All RMs" no-op** when any RM had been hidden via the
  outliner eye icon or the `H` key in the 3D viewport — the
  operator set `hide_viewport=False` / `hide_render=False` but
  never called `obj.hide_set(False)`, so the per-view-layer eye
  flag stayed ON and the object remained invisible. Symmetric
  hole on the HIDE side left state inconsistent across the three
  Blender visibility flags. Fixed by clearing all three flags
  (`hide_set` + `hide_viewport` + `hide_render`) unconditionally
  in `EM_strat_show_all_rms` / `EM_strat_hide_all_rms`.
- **MESH-only filter excluded valid RMs**: CURVE objects and
  Cesium tileset EMPTY wrappers (which carry the `tileset_path`
  custom property) are accepted as RMs by the container
  subsystem (`is_rm_candidate`) but were silently skipped by the
  show/hide pair. The show/hide operators now reuse
  `is_rm_candidate` so non-MESH RMs participate.
- **Container-only RMs invisible to show/hide**: meshes added to
  an RM container without an active epoch (the container "Add
  selected" path warns and proceeds) live in
  `scene.rm_containers[*].mesh_names` but not in `rm_list`. The
  show/hide operators now iterate a third source —
  `rm_containers` — and union it with `rm_list` + the legacy
  `RM` collection.
- **Stale object cache after rename / LOD switch** could cause
  `cache.get_object(item.name)` to return None for objects whose
  Blender name changed without affecting the object count. The
  show/hide RM and RMDoc operators now invalidate the cache on
  entry.
- **Same three-flag bug also fixed for SF (Special Finds) and
  RMDoc show/hide pairs** so all four Visual Manager pairs
  (Proxy / RM / SF / RMDoc) now behave consistently: each
  flips `hide_set`, `hide_viewport`, and `hide_render` together.

### Fixed — US creation workflow unification (2026-04)

- **Paradata chain edges rendered as solid lines** in yEd because
  `has_extractor` / `is_in_combiner` weren't canonical edge types.
  Now dashed and in the correct direction.
- **Extractor / Combiner NodeLabel** positioned as Corner-NorthWest
  (matches the reference TempluMare graphml); previously the
  GraphMLPatcher left `modelName=Internal / modelPosition=Center`,
  overlapping the SVG glyph.
- **ParadataNodeGroup positioning**: new PD groups anchored to the
  host US's epoch Y instead of (0,0) (fell outside any swimlane
  row in yEd) and their paradata children nested inside the PD's
  `<graph>`.
- **ActivityNodeGroup containment**: children with `is_in_activity`
  are nested inside the Activity's `<graph>` at save time — the US
  and its PD visibly sit inside the right Activity yEd group.
- **Document instance collisions**: Proxy Box Creator used to
  attach extractors to whichever `D.XX` was encountered first in
  the graph (often one already in another PD group). Now it
  resolves the Step-1 anchor by UUID and clones it locally.
- **Activity filter not refreshing silently**: epoch-change
  callback invoked `bpy.ops.activity.filter_by_epoch` via the
  operator layer, which Blender silently rejects inside property
  update callbacks. Now calls the populator directly.
- **Add-US "not on operator stack"** warning when clicking the
  `+ next number` button: the operator stack is populated only
  after a dialog FINISHES, so the cross-operator lookup always
  failed. Replaced with a shared scene-level sentinel
  (`scene.em_tools.stratigraphy.pending_us_name`).

### Added
- **StratiMiner workflow panel in EM Bridge** (replaces the legacy
  "GraphML Wizard" 3-step panel). The new panel lives at
  ``VIEW3D_PT_stratiminer_bridge`` and exposes three stacked actions:
  - **Prepare AI prompt** — copies the v5.0 extraction prompt to the
    clipboard, with optional documents-folder path and toggles for
    the validation script, the end-of-session checklist and the
    stratigraphy-only appendix.
  - **Action A — Import em_data.xlsx** — parses the unified 5-sheet
    xlsx via ``UnifiedXLSXImporter`` into a fresh in-memory graph and
    optionally writes out a ``.graphml`` in a single pass.
  - **Action B — Merge into active graph** — delegates to the existing
    ``em.merge_xlsx_start`` button (still present in the EM tree tab);
    the operator was updated to auto-detect the unified schema by
    sheet presence and fall back to the legacy ``stratigraphy.xlsx``
    format for backward compatibility.
  New scene properties to drive the panel:
  ``stratiminer_documents_folder``, ``stratiminer_input_xlsx``,
  ``stratiminer_output_graphml``, ``stratiminer_export_on_import``.
  New operator ``emtools.save_em_data_template`` saves the unified
  ``em_data_template.xlsx`` to a chosen directory. The obsolete 2-step
  xlsx wizard (``xlsx_wizard.convert_stratigraphy`` +
  ``xlsx_wizard.enrich_paradata``) is no longer surfaced in any panel;
  its operators remain registered for external scripts.
- **Propagative metadata section collapsed only in Stratigraphy
  Manager**. The Epoch Manager and Document Manager now render the
  section inline (no triangle toggle) — the information is compact
  enough that hiding it adds no value. The shared
  ``scene.em_tools.show_propagative_metadata`` property still drives
  the Stratigraphy Manager's collapse.

- **Propagative metadata (DP-32) in the EM panels**. Each of the three main panels now shows a "Propagative metadata" subsection for the selected context node, resolved through the s3Dgraphy 3-level resolver (node → swimlane → graph), with an inline source tag (`[node]` / `[swimlane]` / `[graph]`) so the user can tell where each value is coming from:
  - **Epochs Manager** — for the active epoch: author, license, embargo (start/end time already shown above, not duplicated).
  - **Stratigraphy Manager** — for the selected US: start time, end time, author, license, embargo.
  - **Document Manager** — for the selected document: author, license, embargo (document-specific chronology already shown).
- Shared helpers in `functions.py`:
  - `resolve_propagative_property(context, node_id, rule_id, default=None)` — safe wrapper around the s3Dgraphy resolver; returns `(value, source_level)` and never raises.
  - `draw_propagative_metadata(layout, context, node_id, ...)` — renders the uniform metadata box, with per-rule toggles so each panel can hide properties it shows elsewhere.
- **Landscape mode (multi-graph)**: manage 2+ archaeological graphs simultaneously in a single Blender scene
- **CronoFilter**: chronological horizons manager for landscape mode — define custom time ranges with colours to filter and visualize across multiple graphs
- **Horizon-based filtering**: Stratigraphy Manager filters nodes by temporal overlap between computed chronology (CALCUL_START_T / CALCUL_END_T) and CronoFilter horizons
- **Horizon-based colouring**: Visual Manager "Horizons" display mode applies CronoFilter colours to 3D proxy objects based on temporal overlap
- **RM visibility sync with horizons**: in landscape mode, Representation Models are shown/hidden based on their epoch's overlap with the active horizon
- **Graph badges in Stratigraphy list**: coloured NODE_SOCKET dot icons and graph code labels differentiate nodes from different graphs
- **Active graph indicator**: Anastylosis Manager and RM Manager show the active graph code with coloured dot in their header row
- **Landscape-aware graph reload**: reloading a GraphML in landscape mode correctly repopulates lists with badges and source_graph tracking
- **Proxy detection in landscape**: uses `GRAPH_CODE.NODE_NAME` naming convention (e.g., `GT16.USM100`) for 3D proxy object resolution
- Support for detecting placeholder dates (XX) in epochs
- Warnings for incomplete or malformed GraphML files in EM Setup
- Flag system for experimental features
- Improved UI synchronization controls in the Paradata Manager panel
- Moved the "Create Collections" button to Utilities & Settings
- Handling of object prefixes based on graph code

### Changed
- Epoch Manager becomes "Horizons" label in Visual Manager when in landscape mode
- Stratigraphy Manager filter label shows "By Horizon" with horizon name in landscape mode
- CronoFilter simplified: removed filter/reset buttons, now purely a chronology/horizon editor
- `EM_select_from_list_item` resolves target objects via `source_graph` property in landscape mode
- `SET_materials_using_epoch_list` refactored with separate single/landscape execution paths
- `sync_rm_visibility` refactored with separate single/landscape paths and epoch→time-range lookup
- Improved robustness of the GraphML import system
- Optimized Paradata updates (reduced UI overhead)
- Reorganized the Stratigraphy Manager panel
- Separated filter and synchronization controls in the Stratigraphy Manager
- Improved index handling for empty lists
- Renamed panel from "US/USV Manager" to "Stratigraphy Manager"

### Removed
- EMviq exporter from the main UI (moved to experimental features)
- Proxy inflation tool from the main UI (moved to experimental features)
- 3D GIS mode from 1.5.0 (moved to 1.6.0)
- Soloing functionality, toggle reconstruction, and toggle selectable from the Epoch Manager

### Hidden in Landscape Mode
- Activity Manager panel (not yet multi-graph aware)
- "By Activity" filter option in Stratigraphy Manager
- Proxy Box Creator panels (operates on single-graph proxy geometry)

### Fixed
- `RuntimeError: Object cannot be hidden because it is not in View Layer` — wrapped all `hide_set()` calls in try/except
- `IndexError` when disabling horizon filter with stale list index — added upper bounds check in `draw_documents_section`
- GraphML import bug with "XX" date format
- Index handling errors in empty lists
- Memory Error during UI updates
- Label visibility for collections with proxies
- Infinite UI update loops in the Paradata Manager

## [1.5.0.dev71] - 2025-01-20

### Added
- Conversion from Blender add-on to Blender Extension
- Automatic dependency management via wheels
- GitHub Actions workflow for automated releases
- Heriverse export functionality with texture optimization
- GPU instancing support for improved performance
- Advanced export options (Draco compression, separate textures)
- Export of ParaData objects (Documents, Extractors, Combiners)
- Special Finds model export capability
- Development scripts: `setup_development.py`, `switch_dev_mode.py`
- Full installation documentation

### Changed
- Configuration migrated to `blender_manifest.toml` format
- Simplified installation process – no manual pip install required
- Minimum Blender version updated to 4.0
- Updated Python dependencies (pandas 2.x, numpy 1.26.x)
- Refactored core code for better maintainability
- Improved export dialog with collapsible sections

### Removed
- Manual UI installation of dependencies (EmPreferences)
- External module installer (`external_modules_install.py`)
- Legacy pip install methods
- Redundant dependency check code

### Fixed
- Compatibility issues with Blender 4.x series
- Dependency conflicts with system Python installations
- Export errors with large archaeological datasets
- Memory issues during batch exports

## [1.4.0] - 2024-05-20

### Added
- XLSX import for stratigraphic data
- Batch export capabilities
- Volume calculation tools


### Changed
- Improved performance of GraphML parser
- Better memory handling for large projects
- Updated CIDOC-CRM mapping

### Fixed
- Synchronization issues in period manager
- Label creation in orthographic views
- Visibility toggle for proxy models

## [1.3.2] - 2024-02-15

### Fixed
- Critical bug in epoch handling
- GraphML import for complex hierarchies
- Memory leak in paradata streaming

## [1.3.1] - 2024-01-10

### Added
- Paradata streaming mode
- Real-time graph synchronization
- Improved error reporting

### Changed
- Optimized 3D view updates
- Improved collection management

## [1.3.0] - 2023-11-30

### Added
- EMviq web export functionality
- ATON framework integration
- Reconstruction uncertainty visualization
- Multi-graph support (experimental)

### Changed
- Redesigned export manager interface
- Improved period visualization system
- Improved proxy-EM synchronization

### Deprecated
- Old EMviq export format (to be removed in 2.0)

## [1.2.0] - 2023-07-15

### Added
- Support for negative stratigraphic units
- DosCo folder integration
- Custom material system for Epochs
- Soloing mode for epochs

### Changed
- Visual manager refactored
- Updated for Blender 3.6 support
- Improved GraphML compatibility

## [1.1.0] - 2023-03-20

### Added
- Basic GraphML import/export
- US/USV manager
- Period manager
- Basic visualization tools

### Fixed
- Initial stability issues
- Basic functionality bugs

## [1.0.0] - 2022-12-01

### Added
- Initial release
- Core Extended Matrix functionality
- Basic 3D visualization
- Simple export capabilities

## Version Naming Convention

- MAJOR version: Incompatible API changes
- MINOR version: New features (backward compatible)
- PATCH version: Bug fixes (backward compatible)

[Unreleased]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.5.0...HEAD  
[1.5.0]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.4.0...v1.5.0  
[1.4.0]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.3.2...v1.4.0  
[1.3.2]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.3.1...v1.3.2  
[1.3.1]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.3.0...v1.3.1  
[1.3.0]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.2.0...v1.3.0  
[1.2.0]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.1.0...v1.2.0  
[1.1.0]: https://github.com/zalmoxes-laran/EM-blender-tools/compare/v1.0.0...v1.1.0  
[1.0.0]: https://github.com/zalmoxes-laran/EM-blender-tools/releases/tag/v1.0.0
