"""Sync Manager — live selection bridge EMtools ⇄ EMStudio (ADR-002 phase 1).

EMtools is the HOST: it runs a WebSocket server (``sync_bridge.ws_server``)
that EMStudio connects to as a client, and exchanges only the ephemeral
selection channel (no graph mutation → no data ownership concern). Clicking
an EM proxy in Blender highlights the node in EMStudio and vice versa.

Modules:
- operators   : server lifecycle, the bpy.app.timers main-thread pump, toggle op
- panel       : «Where you work», the first row of the EM Data Tree (a chip
                that opens EM ▸ Mode) and the commands of the place in that
                menu (MICRO-EMTOOLS-PANNELLO, 30 Oct 2026; a panel 5–30 Oct)
- where       : the four zones, pure (where you work, who you are, message, log)
- windows     : the windows the panel opens: Change…, Choose the node, Enter a
                collaborative room…, Permissions…, Log…, Room settings…, The
                .blend in the room…
- room_access : C1 · members, invitations, who sees the study (the node's doors)
- scene_sync  : P2 · what «Sync the scene…» offers to send, and the sending
- entry       : J1 · entering a room with a file that is not empty: the question
- study       : S1 · the study of this scene as a room holds it (em.json whole)
- materialise : DP-76's consuming half — the room's geometry into this scene
- rooms_list  : R1 · the node's rooms (`GET /v1/rooms`), grouped; the id rule
- rooms_ui    : R1 · the room list in the panel: cache, UIList, refresh/pick/new
- scene_check : S1 · the scene as a cache of the graph: here / missing (fetched) /
                changed / external / only here (marked, never uploaded)
- bring       : P3 · «Bring into a room…»: the dialog around s3Dgraphy's room
                importer (`s3dgraphy.room_import`: the room, the plan, the
                uploads, the seeding), the scene's models, entering the room.
                The inventory, the node's doors (HEAD, streamed PUT, resumable
                door), the access renewal and TLS live in s3Dgraphy since
                15 Oct 2026 (`room_import.{inventory,node,access,trust}`)
- asset_versions: A1–A3 · an asset and its versions: one library .blend per
                asset, ONE object whose mesh changes («LOD ▸»), the cache checked
                mesh by mesh
- project_files: the proxies and the models as files of the EM project
                (EM/proxies, RM/<container>), so the graph names them outside
                Blender (23 Oct 2026)
- scene_package: B1 · the .blend as a starter package, a room attachment
- backups     : the `.blend` safety archive — opaque snapshots into the room's
                store, on demand (NOT versioning of the shared data, which is
                content-addressed already)
"""

from __future__ import annotations

from . import (asset_versions, backups, blend_compose, blend_detail, blend_lease, blend_officina, bring, entry, file_states, files_list, materialise, node_choice,
               open_in_emstudio, signin_ui,
               operators, panel, prepare_diagnosis, project_files, proxy_hook, room, rooms_ui,
               scene_check, scene_package, study_offer, windows)


def register():
    room.register_access()
    operators.register()
    materialise.register()
    scene_check.register()
    backups.register()
    rooms_ui.register()
    bring.register()
    asset_versions.register()
    prepare_diagnosis.register()
    blend_officina.register()
    blend_detail.register()
    blend_compose.register()
    study_offer.register()
    blend_lease.register()
    project_files.register()
    file_states.register()
    files_list.register()
    proxy_hook.register()
    node_choice.register()
    open_in_emstudio.register()
    signin_ui.register()
    scene_package.register()
    windows.register()
    entry.register()
    panel.register()


def unregister():
    panel.unregister()
    entry.unregister()
    windows.unregister()
    scene_package.unregister()
    signin_ui.unregister()
    open_in_emstudio.unregister()
    node_choice.unregister()
    proxy_hook.unregister()
    files_list.unregister()
    file_states.unregister()
    project_files.unregister()
    blend_lease.unregister()
    study_offer.unregister()
    blend_compose.unregister()
    blend_detail.unregister()
    blend_officina.unregister()
    prepare_diagnosis.unregister()
    asset_versions.unregister()
    bring.unregister()
    rooms_ui.unregister()
    backups.unregister()
    scene_check.unregister()
    materialise.unregister()
    operators.unregister()
    room.unregister_access()
