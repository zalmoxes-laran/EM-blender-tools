# operators/__init__.py

# EMT-B (22 Dec 2026) · `update_graph` (em.update_graph) and `save_template`
# (emtools.save_stratigraphy_template, emtools.save_em_paradata_template) are
# in _dead_code: registered and called by nothing (PX4 § B.3).

# Now import the help_popup module
from .help_popup import *

# Import XLSX to GraphML converter

# G1 · «Bake Paradata into GraphML» (bake_paradata) is in _dead_code: it
# overwrote a GraphML, and a GraphML is read once and never written again.

# U4 · the xlsx → GraphML wizard and converter (xlsx_wizard, xlsx_to_graphml)
# are in _dead_code: «Import from tables» makes the graph and saves it as
# em.json in one gesture (import_operators/import_EMdb.py). What stays here is
# what touches the ACTIVE graph: see `merge_conflict_ui`.

# Import Hybrid-C auxiliary-lifecycle operators (orphan list + bake)
from .aux_lifecycle import *

from .addon_prefix_helpers import (
    get_active_graph_code,
    get_graph_code_from_graph,
    node_name_to_proxy_name,
    proxy_name_to_node_name,
    should_use_prefix_in_ui,
    get_proxy_from_node,
    get_node_from_proxy
)

# Update the __all__ list to include the new class
__all__ = [
    "EM_help_popup",
    "EM_open_docs",
    "XLSX_OT_to_graphml",
    "XLSX_WIZARD_OT_convert_stratigraphy",
    "XLSX_WIZARD_OT_export_graphml",
    "AUX_OT_create_host_for_orphan",
    "AUX_OT_revert_injector",
    "AUX_OT_bake_to_graphml",
    "get_active_graph_code",
    "get_graph_code_from_graph",
    "node_name_to_proxy_name",
    "proxy_name_to_node_name",
    "should_use_prefix_in_ui",
    "get_proxy_from_node",
    "get_node_from_proxy"
]



def register():
    """Register all operators in this module."""
    # Import submodules that have register() functions
    from . import help_popup
    from . import aux_lifecycle
    from . import merge_conflict_ui

    # Register each submodule
    help_popup.register()
    aux_lifecycle.register()
    merge_conflict_ui.register()


def unregister():
    """Unregister all operators in this module."""
    # Import submodules
    from . import help_popup
    from . import aux_lifecycle
    from . import merge_conflict_ui

    # Unregister in reverse order
    merge_conflict_ui.unregister()
    aux_lifecycle.unregister()
    help_popup.unregister()
