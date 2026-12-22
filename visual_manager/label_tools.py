"""
Label and Camera Tools for Visual Manager - SAFE VERSION
Questo modulo contiene gli operatori per le label con nomi unici per evitare conflitti.
"""

import bpy
from bpy.types import Operator
from bpy.props import StringProperty, BoolProperty
from bpy_extras.object_utils import world_to_camera_view


def update_camera_list_safe(context):
    """Update the camera list with cameras in CAMS collection - SAFE VERSION"""
    scene = context.scene
    
    # Clear existing camera list
    scene.camera_em_list.clear()
    
    # Get CAMS collection
    cams_collection = bpy.data.collections.get("Layouts") or bpy.data.collections.get("CAMS")
    if not cams_collection:
        print("CAMS collection not found")
        return
    
    
    # Find cameras in CAMS collection
    cameras_found = 0
    for obj in cams_collection.objects:
        if obj.type == 'CAMERA':
            # Add to camera list
            item = scene.camera_em_list.add()
            item.name = obj.name
            
            # Count labels for this camera
            label_count = 0
            for label_obj in cams_collection.objects:
                if label_obj.name.startswith(f'_generated.{obj.name}.'):
                    label_count += 1
            
            item.label_count = label_count
            item.has_labels = label_count > 0
            cameras_found += 1
    
    
    # Also check for cameras in the scene collection
    scene_cameras = []
    for obj in scene.objects:
        if obj.type == 'CAMERA' and obj.name not in [item.name for item in scene.camera_em_list]:
            scene_cameras.append(obj.name)
    
    if scene_cameras:
        pass


# ====================================================================
# OPERATOR CLASSES - SAFE VERSIONS WITH UNIQUE NAMES
# ====================================================================

class VISUAL_OT_label_creation_safe(Operator):
    """Create labels for objects (Safe version)"""
    bl_idname = "visual.label_creation_safe"
    bl_label = "Create labels for objects"
    bl_description = "Create labels for selected objects using the active camera"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        cam = scene.camera
        label_settings = scene.label_settings
        
        # Check if there's an active camera
        if not cam:
            self.report({'ERROR'}, "No active camera found. Please set an active camera first.")
            return {'CANCELLED'}
        
        
        # Switch to camera view
        try:
            # Find a 3D view and switch to camera view
            for area in context.screen.areas:
                if area.type == 'VIEW_3D':
                    for space in area.spaces:
                        if space.type == 'VIEW_3D':
                            space.region_3d.view_perspective = 'CAMERA'
                            break
                    break
        except:
            # If we can't switch to camera view, continue anyway
            pass
        
        # Ensure CAMS collection exists
        cams_collection = bpy.data.collections.get("Layouts") or bpy.data.collections.get("CAMS")
        if not cams_collection:
            cams_collection = bpy.data.collections.new("Layouts")
            context.scene.collection.children.link(cams_collection)
        
        # Move camera to CAMS collection if auto_move_cameras is enabled
        if label_settings.auto_move_cameras:
            # Remove camera from all other collections
            for collection in cam.users_collection:
                if collection != cams_collection:
                    collection.objects.unlink(cam)
            
            # Add to CAMS if not already there
            if cam.name not in cams_collection.objects:
                cams_collection.objects.link(cam)
        
        # Set up label collection name
        label_collection_name = f"generated_labels_{cam.name}"
        
        # Get or create the specific label collection for this camera
        label_collection = bpy.data.collections.get(label_collection_name)
        if not label_collection:
            label_collection = bpy.data.collections.new(label_collection_name)
            # Link to CAMS collection instead of scene collection
            cams_collection.children.link(label_collection)
        
        # Set active layer collection to the label collection
        try:
            # Find the layer collection of the camera collection found above
            # («Layouts», or the legacy «CAMS» of older .blend files),
            # wherever it sits in the view layer
            cams_layer_collection = None
            stack = list(context.view_layer.layer_collection.children)
            while stack:
                layer_col = stack.pop()
                if layer_col.collection == cams_collection:
                    cams_layer_collection = layer_col
                    break
                stack.extend(layer_col.children)
            
            if cams_layer_collection:
                # Find the specific label collection within CAMS
                for layer_col in cams_layer_collection.children:
                    if layer_col.name == label_collection_name:
                        context.view_layer.active_layer_collection = layer_col
                        break
        except Exception as e:
            print(f"Warning: Could not set active layer collection: {e}")
        
        # Get or create label material
        mat = bpy.data.materials.get("_generated.Label")
        if not mat:
            mat = bpy.data.materials.new(name="_generated.Label")
            self.setup_label_material(mat, label_settings)
        else:
            # Update existing material with current settings
            self.setup_label_material(mat, label_settings)
        
        # Get selected objects - EXCLUDE CAMERAS
        selection = [obj for obj in context.selected_objects if obj.type != 'CAMERA']
        
        if not selection:
            self.report({'WARNING'}, "No valid objects selected. Cameras are excluded from label creation.")
            return {'CANCELLED'}
        
        
        # ✅ OPTIMIZED: Use object cache for lookups
        from ..object_cache import get_object_cache
        cache = get_object_cache()

        # Remove old labels for selected objects
        labels_removed = 0
        for obj in selection:
            obj_generated = f'_generated.{cam.name}.{obj.name}'
            old_label = cache.get_object(obj_generated)
            if old_label:
                bpy.data.objects.remove(old_label, do_unlink=True)
                labels_removed += 1
        
        # Create new labels
        labels_created = 0
        for obj in selection:
            # Create text object
            bpy.ops.object.text_add()
            text_obj = context.object
            
            # Set name and text content
            text_obj.name = f'_generated.{cam.name}.{obj.name}'
            text_obj.data.body = obj.name
            
            # Position label between camera and object
            self.position_label(text_obj, cam, obj, label_settings)
            
            # Assign material
            if text_obj.data.materials:
                text_obj.data.materials[0] = mat
            else:
                text_obj.data.materials.append(mat)
            
            labels_created += 1
        
        # Update camera list
        update_camera_list_safe(context)
        
        # Report results
        if labels_removed > 0:
            self.report({'INFO'}, f"Replaced {labels_removed} existing labels, created {labels_created} new labels")
        else:
            self.report({'INFO'}, f"Created {labels_created} labels for camera '{cam.name}'")
        
        return {'FINISHED'}
    
    def setup_label_material(self, material, label_settings):
        """Set up the label material with BRDF and emission"""
        material.use_nodes = True
        material.node_tree.nodes.clear()
        
        # Create nodes
        links = material.node_tree.links
        nodes = material.node_tree.nodes
        
        # Output node
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (300, 0)
        
        # Principled BSDF node
        principled = nodes.new('ShaderNodeBsdfPrincipled')
        principled.location = (0, 0)
        
        # Set base color and emission
        principled.inputs['Base Color'].default_value = (*label_settings.material_color, 1.0)
        principled.inputs['Emission Color'].default_value = (*label_settings.material_color, 1.0)
        principled.inputs['Emission Strength'].default_value = label_settings.emission_strength
        
        # Connect nodes
        links.new(principled.outputs['BSDF'], output.inputs['Surface'])
    
    def position_label(self, text_obj, camera, target_obj, label_settings):
        """Position the label between camera and target object."""
        _apply_label_position(text_obj, camera, target_obj, label_settings)


# ────────────────────────────────────────────────────────────────────
# Module-level helpers — used both by the creation operator above and
# by the Distance / Scale slider live-refresh callbacks in `data.py`
# (issue #17). Kept here so the creation path and the refresh path
# share one definition of "where a label goes".
#
# TODO(label-tool): name-parsing in ``_split_label_name`` is fragile if
# a camera or proxy gets renamed between label-creation and slider
# refresh. That's the structural reason a future Development Project
# will move label positioning to a clipping-plane-based scheme (same
# pattern as ``document_manager`` for RM-doc quads, see
# ``document_manager/operators.py`` ``RMDOC_OT_autocrop_near`` / ``_far``).
# Until that lands, this minimal path is what backs issue #17.
# ────────────────────────────────────────────────────────────────────

_LABEL_NAME_PREFIX = "_generated."


def _apply_label_position(text_obj, camera, target_obj, label_settings):
    """Position a single label between its source camera and target object."""
    diff_loc = target_obj.location - camera.location
    distance = diff_loc.length

    if distance == 0:
        text_obj.location = camera.location
    else:
        normalized_dir = diff_loc.normalized()
        text_obj.location = camera.location + (normalized_dir * label_settings.label_distance)

    # Match camera rotation so the label faces the camera.
    text_obj.rotation_euler = camera.rotation_euler

    # Scale follows the user-tunable label_scale vector.
    text_obj.scale = label_settings.label_scale


def _split_label_name(label_name):
    """Parse ``_generated.<camera>.<target>`` into ``(camera_name, target_name)``.

    Camera and target names may both contain dots (Blender duplicates
    are ``Foo.001``, ``Foo.002``, …), so we resolve the boundary by
    trying every possible split point against actually existing objects.
    Longest matching camera-name wins (greedy). Returns ``(None, None)``
    if no plausible split is found.
    """
    if not label_name.startswith(_LABEL_NAME_PREFIX):
        return None, None
    rest = label_name[len(_LABEL_NAME_PREFIX):]
    if not rest:
        return None, None

    cams_collection = bpy.data.collections.get("Layouts") or bpy.data.collections.get("CAMS")
    cams_objs = cams_collection.objects if cams_collection else None

    parts = rest.split(".")
    for i in range(len(parts) - 1, 0, -1):
        cam_candidate = ".".join(parts[:i])
        tgt_candidate = ".".join(parts[i:])
        cam_obj = cams_objs.get(cam_candidate) if cams_objs else None
        if cam_obj and cam_obj.type == 'CAMERA':
            return cam_candidate, tgt_candidate
    return None, None


def _reposition_label_by_name(label_obj, label_settings):
    """Resolve a ``_generated.*`` label back to its camera+target and
    re-apply position / scale / rotation using the current settings.

    Returns ``True`` on success; ``False`` when the boundary parse
    fails, the camera is no longer in the CAMS collection, or the
    target object has been renamed / deleted. Callers handle the
    failure case (e.g. silently skip).
    """
    cam_name, target_name = _split_label_name(label_obj.name)
    if not cam_name or not target_name:
        return False

    cams_collection = bpy.data.collections.get("Layouts") or bpy.data.collections.get("CAMS")
    if cams_collection is None:
        return False

    camera = cams_collection.objects.get(cam_name)
    if camera is None or camera.type != 'CAMERA':
        return False

    target_obj = bpy.data.objects.get(target_name)
    if target_obj is None:
        return False

    _apply_label_position(label_obj, camera, target_obj, label_settings)
    return True


class VISUAL_OT_update_camera_list_safe(Operator):
    """Update the camera list (Safe version)"""
    bl_idname = "visual.update_camera_list_safe"
    bl_label = "Update Camera List"
    bl_description = "Refresh the list of cameras in the Layouts collection (legacy name: CAMS)"

    def execute(self, context):
        try:
            update_camera_list_safe(context)
            
            scene = context.scene
            camera_count = len(scene.camera_em_list)
            self.report({'INFO'}, f"Camera list updated - found {camera_count} cameras")
            return {'FINISHED'}
        except Exception as e:
            print(f"Error updating camera list: {e}")
            self.report({'ERROR'}, f"Error updating camera list: {str(e)}")
            return {'CANCELLED'}


class VISUAL_OT_delete_camera_labels_safe(Operator):
    """Delete all labels for a specific camera (Safe version)"""
    bl_idname = "visual.delete_camera_labels_safe"
    bl_label = "Delete Camera Labels"
    bl_description = "Delete all generated labels for the selected camera"
    bl_options = {'REGISTER', 'UNDO'}
    
    camera_name: StringProperty(
        name="Camera Name",
        description="Name of the camera whose labels to delete"
    )

    def execute(self, context):
        if not self.camera_name:
            # Use active camera if no specific camera name provided
            if context.scene.camera:
                self.camera_name = context.scene.camera.name
            else:
                self.report({'ERROR'}, "No camera specified and no active camera")
                return {'CANCELLED'}
        
        # Find and delete all labels for this camera
        labels_deleted = 0
        objects_to_delete = []
        
        for obj in bpy.data.objects:
            if obj.name.startswith(f'_generated.{self.camera_name}.'):
                objects_to_delete.append(obj)
        
        for obj in objects_to_delete:
            bpy.data.objects.remove(obj, do_unlink=True)
            labels_deleted += 1
        
        # Update camera list
        update_camera_list_safe(context)
        
        self.report({'INFO'}, f"Deleted {labels_deleted} labels for camera '{self.camera_name}'")
        return {'FINISHED'}


class VISUAL_OT_set_active_camera_safe(Operator):
    """Set the specified camera as active (Safe version)"""
    bl_idname = "visual.set_active_camera_safe"
    bl_label = "Set Active Camera"
    bl_description = "Set the specified camera as the active scene camera"
    bl_options = {'REGISTER', 'UNDO'}

    camera_name: StringProperty(
        name="Camera Name",
        description="Name of the camera to set as active"
    )

    def execute(self, context):
        if not self.camera_name:
            self.report({'ERROR'}, "No camera name specified")
            return {'CANCELLED'}

        # ✅ OPTIMIZED: Use object cache
        from ..object_cache import get_object_cache
        camera = get_object_cache().get_object(self.camera_name)

        if not camera or camera.type != 'CAMERA':
            self.report({'ERROR'}, f"Camera '{self.camera_name}' not found")
            return {'CANCELLED'}
        
        # Set as active camera
        context.scene.camera = camera
        
        self.report({'INFO'}, f"Set '{self.camera_name}' as active camera")
        return {'FINISHED'}


class VISUAL_OT_move_camera_to_cams_safe(Operator):
    """Move selected camera to CAMS collection (Safe version)"""
    bl_idname = "visual.move_camera_to_cams_safe"
    bl_label = "Move to Layouts"
    bl_description = "Move the selected camera to the Layouts collection (legacy name: CAMS)"
    bl_options = {'REGISTER', 'UNDO'}

    camera_name: StringProperty(
        name="Camera Name",
        description="Name of the camera to move"
    )

    def execute(self, context):
        if not self.camera_name:
            self.report({'ERROR'}, "No camera name specified")
            return {'CANCELLED'}

        # ✅ OPTIMIZED: Use object cache
        from ..object_cache import get_object_cache
        camera = get_object_cache().get_object(self.camera_name)

        if not camera or camera.type != 'CAMERA':
            self.report({'ERROR'}, f"Camera '{self.camera_name}' not found")
            return {'CANCELLED'}
        
        # Ensure CAMS collection exists
        cams_collection = bpy.data.collections.get("Layouts") or bpy.data.collections.get("CAMS")
        if not cams_collection:
            cams_collection = bpy.data.collections.new("Layouts")
            context.scene.collection.children.link(cams_collection)
        
        # Remove from other collections
        for collection in camera.users_collection:
            if collection != cams_collection:
                collection.objects.unlink(camera)
        
        # Add to CAMS
        if camera.name not in cams_collection.objects:
            cams_collection.objects.link(camera)
        
        # Update camera list
        update_camera_list_safe(context)
        
        self.report({'INFO'}, f"Moved camera '{self.camera_name}' to CAMS collection")
        return {'FINISHED'}


# ====================================================================
# REGISTRATION
# ====================================================================

def register_label_tools():
    """Register label tool classes with safe names."""
    classes = [
        VISUAL_OT_label_creation_safe,
        VISUAL_OT_update_camera_list_safe,
        VISUAL_OT_delete_camera_labels_safe,
        VISUAL_OT_set_active_camera_safe,
        VISUAL_OT_move_camera_to_cams_safe,
    ]
    
    for cls in classes:
        try:
            # Try to unregister first (in case of reload)
            try:
                bpy.utils.unregister_class(cls)
            except:
                pass

            # Register
            bpy.utils.register_class(cls)
        except Exception as e:
            print(f"[LabelTools] Error: failed to register {cls.__name__}: {e}")


def unregister_label_tools():
    """Unregister label tool classes."""
    classes = [
        VISUAL_OT_move_camera_to_cams_safe,
        VISUAL_OT_set_active_camera_safe,
        VISUAL_OT_delete_camera_labels_safe,
        VISUAL_OT_update_camera_list_safe,
        VISUAL_OT_label_creation_safe,
    ]
    
    for cls in reversed(classes):
        try:
            bpy.utils.unregister_class(cls)
        except RuntimeError:
            pass