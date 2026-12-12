"""Procedural blocky R6 characters for Blender (stdlib + bpy only).

Blender's bundled Python does not have pydantic or Pillow, so these scripts
receive a plain story JSON plus pre-rendered face PNGs. Geometry is built from
unit cubes scaled to Roblox-like R6 proportions (5 studs tall), with limb
origins placed at the shoulder/hip so rotations look like real R6 joints.
"""

from __future__ import annotations

import math
import os
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Matrix, Vector

# 1 Blender unit = 1 stud. R6 is 5 studs tall.
LEG_HEIGHT = 1.98
TORSO_HEIGHT = 2.0
HEAD_HEIGHT = 1.12
TORSO_CENTER_Z = 2.0 + TORSO_HEIGHT / 2.0
SHOULDER_Z = 4.0
HIP_Z = 2.0
HEAD_BASE_Z = 4.0

_MATERIALS: Dict[Tuple[str, float, float, float], bpy.types.Material] = {}


def srgb_to_linear(channel: float) -> float:
    if channel <= 0.04045:
        return channel / 12.92
    return ((channel + 0.055) / 1.055) ** 2.4


def hex_rgba(value: str, alpha: float = 1.0) -> Tuple[float, float, float, float]:
    raw = (value or "#ffffff").lstrip("#")
    if len(raw) == 3:
        raw = "".join(char * 2 for char in raw)
    if len(raw) != 6:
        raw = "ffffff"
    red, green, blue = (int(raw[index : index + 2], 16) / 255.0 for index in (0, 2, 4))
    return srgb_to_linear(red), srgb_to_linear(green), srgb_to_linear(blue), alpha


def darken(value: str, factor: float) -> str:
    raw = (value or "#ffffff").lstrip("#")
    components = [max(0, min(255, int(int(raw[index : index + 2], 16) * factor))) for index in (0, 2, 4)]
    return "#{:02x}{:02x}{:02x}".format(*components)


def lighten(value: str, factor: float) -> str:
    raw = (value or "#ffffff").lstrip("#")
    components = [max(0, min(255, int(int(raw[index : index + 2], 16) + (255 - int(raw[index : index + 2], 16)) * factor))) for index in (0, 2, 4)]
    return "#{:02x}{:02x}{:02x}".format(*components)


def material(
    name: str,
    colour: str,
    *,
    roughness: float = 0.82,
    metallic: float = 0.0,
    emission: float = 0.0,
    emission_colour: Optional[str] = None,
) -> bpy.types.Material:
    key = (colour.lower(), round(roughness, 3), round(metallic, 3), round(emission, 3))
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    existing = _MATERIALS.get(key)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    rgba = hex_rgba(colour)
    shader.inputs["Base Color"].default_value = rgba
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if emission > 0.0:
        emit_colour = hex_rgba(emission_colour or colour)
        if "Emission Color" in shader.inputs:
            shader.inputs["Emission Color"].default_value = emit_colour
        elif "Emission" in shader.inputs:
            shader.inputs["Emission"].default_value = emit_colour
        if "Emission Strength" in shader.inputs:
            shader.inputs["Emission Strength"].default_value = emission
    links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    mat.diffuse_color = rgba
    _MATERIALS[key] = mat
    return mat



def textured_material(name: str, image_path: str, fallback_colour: str) -> bpy.types.Material:
    """Torso material from a generated outfit PNG (falls back to flat colour)."""
    if not image_path or not os.path.exists(image_path):
        return material(name, fallback_colour, roughness=0.85)
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    shader = nodes.new("ShaderNodeBsdfPrincipled")
    shader.inputs["Roughness"].default_value = 0.85
    texture = nodes.new("ShaderNodeTexImage")
    image = bpy.data.images.load(image_path, check_existing=True)
    image.colorspace_settings.name = "sRGB"
    texture.image = image
    texture.interpolation = "Linear"
    links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    links.new(shader.outputs["BSDF"], output.inputs["Surface"])
    mat.diffuse_color = hex_rgba(fallback_colour)
    return mat

def face_material(name: str, image_path: str) -> bpy.types.Material:
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    output = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Strength"].default_value = 1.0
    texture = nodes.new("ShaderNodeTexImage")
    image = bpy.data.images.load(image_path, check_existing=True)
    image.colorspace_settings.name = "sRGB"
    texture.image = image
    texture.interpolation = "Linear"
    links.new(texture.outputs["Color"], emission.inputs["Color"])
    links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return mat


def _new_object(name: str, mesh_data, material_data: Optional[bpy.types.Material], parent=None):
    obj = bpy.data.objects.new(name, mesh_data)
    bpy.context.collection.objects.link(obj)
    if material_data is not None and hasattr(obj.data, "materials"):
        obj.data.materials.append(material_data)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def parent_keep(child, parent) -> None:
    """Parent without moving the child (parents are unrotated at build time)."""
    child.parent = parent
    child.matrix_parent_inverse = Matrix.Translation(-Vector(parent.location))


def parent_local(child, parent) -> None:
    """Parent and keep the child's existing local coordinates.

    Used for parts built relative to a limb origin (sleeves, shoes).
    """
    child.parent = parent
    child.matrix_parent_inverse = Matrix.Identity(4)


def add_cube(
    name: str,
    size: Tuple[float, float, float],
    location: Tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    origin: str = "center",
    parent=None,
    bevel: float = 0.0,
):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 0.0, 0.0))
    obj = bpy.context.object
    obj.name = name
    # "top" origin: limb hangs DOWN from the joint (shoulder/hip).
    # "bottom" origin: head rises UP from its base.
    if origin == "top":
        obj.data.transform(Matrix.Translation((0.0, 0.0, -0.5)))
    elif origin == "bottom":
        obj.data.transform(Matrix.Translation((0.0, 0.0, 0.5)))
    obj.scale = size
    obj.location = location
    if bevel > 0.0:
        try:
            modifier = obj.modifiers.new("soften", type="BEVEL")
            modifier.width = float(bevel)
            modifier.segments = 2
        except Exception:
            pass
    if mat is not None:
        obj.data.materials.append(mat)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def add_cylinder(
    name: str,
    radius: float,
    depth: float,
    location: Tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    vertices: int = 16,
    parent=None,
):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def add_cone(
    name: str,
    radius: float,
    depth: float,
    location: Tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    vertices: int = 12,
    parent=None,
):
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=0.0, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.data.materials.append(mat)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def add_sphere(
    name: str,
    radius: float,
    location: Tuple[float, float, float],
    mat: bpy.types.Material,
    *,
    scale: Optional[Tuple[float, float, float]] = None,
    parent=None,
):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=14, ring_count=9, radius=radius, location=location)
    obj = bpy.context.object
    obj.name = name
    if scale:
        obj.scale = scale
    obj.data.materials.append(mat)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def _face_planes(character_id: str, faces: Dict[str, str], head, height: float) -> Dict[str, object]:
    planes: Dict[str, object] = {}
    for expression, image_path in faces.items():
        if not os.path.exists(image_path):
            continue
        mat = face_material(f"face_{character_id}_{expression}", image_path)
        bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0.0, 0.0, 0.0))
        obj = bpy.context.object
        obj.name = f"{character_id}_face_{expression}"
        obj.data.materials.append(mat)
        obj.scale = (1.22 * height, 1.02 * height, 1.0)
        obj.rotation_euler = (math.pi / 2.0, 0.0, 0.0)
        obj.location = (0.0, -0.54 * height, HEAD_BASE_Z * height + HEAD_HEIGHT * height / 2.0)
        try:
            obj.visible_shadow = False
        except Exception:
            pass
        parent_keep(obj, head)
        obj.hide_render = True
        obj.hide_viewport = True
        planes[expression] = obj
    return planes


def _hair(character: Dict, head, height: float) -> List[object]:
    style = character.get("hair_style", "short")
    colour = character.get("hair", "#3B2314")
    mat = material(f"hair_{character['id']}", colour, roughness=0.9)
    objects: List[object] = []
    top = HEAD_BASE_Z * height + HEAD_HEIGHT * height
    head_center = HEAD_BASE_Z * height + HEAD_HEIGHT * height / 2.0

    if style in {"cap"}:
        style = "short"

    if style == "none":
        return objects
    if style == "short":
        objects.append(add_cube(f"{character['id']}_hair_top", (1.42 * height, 1.12 * height, 0.24 * height), (0.0, 0.02 * height, top + 0.08 * height), mat))
        objects.append(add_cube(f"{character['id']}_hair_back", (1.36 * height, 0.24 * height, 0.9 * height), (0.0, 0.5 * height, head_center + 0.05 * height), mat, bevel=0.04))
        for side in (-1, 1):
            objects.append(add_cube(f"{character['id']}_hair_side_{side}", (0.16 * height, 0.5 * height, 0.55 * height), (side * 0.68 * height, -0.18 * height, head_center + 0.28 * height), mat, bevel=0.03))
    elif style == "spiky":
        objects.append(add_cube(f"{character['id']}_hair_base", (1.4 * height, 1.12 * height, 0.2 * height), (0.0, 0.0, top + 0.05 * height), mat))
        positions = [(-0.38, -0.2), (-0.14, 0.15), (0.1, -0.18), (0.36, 0.12), (0.0, 0.38), (-0.28, 0.4)]
        for index, (dx, dy) in enumerate(positions):
            objects.append(add_cone(f"{character['id']}_spike_{index}", 0.22 * height, 0.5 * height, (dx * height, dy * height, top + 0.32 * height), mat, vertices=5))
    elif style == "bob":
        objects.append(add_cube(f"{character['id']}_hair_top", (1.42 * height, 1.12 * height, 0.24 * height), (0.0, 0.0, top + 0.08 * height), mat))
        for side in (-1, 1):
            objects.append(add_cube(f"{character['id']}_bob_{side}", (0.18 * height, 1.0 * height, 1.0 * height), (side * 0.68 * height, 0.05 * height, head_center), mat))
        objects.append(add_cube(f"{character['id']}_hair_back", (1.36 * height, 0.2 * height, 1.05 * height), (0.0, 0.5 * height, head_center), mat))
    elif style == "bun":
        objects.append(add_cube(f"{character['id']}_hair_top", (1.96 * height, 1.04 * height, 0.24 * height), (0.0, 0.0, top + 0.06 * height), mat))
        objects.append(add_sphere(f"{character['id']}_bun", 0.34 * height, (0.0, 0.5 * height, top + 0.18 * height), mat))
    else:  # curly: clustered beveled boxes read as sculpted curls, not blobs
        objects.append(add_cube(f"{character['id']}_hair_base", (1.42 * height, 1.12 * height, 0.22 * height), (0.0, 0.0, top + 0.06 * height), mat, bevel=0.05))
        curls = [(-0.42, -0.18, 0.42), (-0.14, -0.3, 0.38), (0.16, -0.28, 0.4), (0.44, -0.1, 0.36), (0.0, 0.08, 0.44), (-0.3, 0.3, 0.34), (0.32, 0.3, 0.34)]
        for index, (dx, dy, size) in enumerate(curls):
            objects.append(add_cube(f"{character['id']}_curl_{index}", (size * height, size * 0.85 * height, size * 0.8 * height), (dx * height, dy * height, top + 0.22 * height), mat, bevel=0.08))

    if style in {"short", "bob", "curly", "spiky"}:
        objects.append(add_cube(f"{character['id']}_hair_fringe", (1.34 * height, 0.16 * height, 0.3 * height), (0.0, -0.5 * height, top - 0.12 * height), mat))
    for obj in objects:
        parent_keep(obj, head)
    return objects


def _accessory(character: Dict, head, torso, height: float) -> List[object]:
    accessory = character.get("accessory", "none")
    if accessory == "none":
        return []
    objects: List[Tuple[object, object]] = []
    top = HEAD_BASE_Z * height + HEAD_HEIGHT * height
    head_center = HEAD_BASE_Z * height + HEAD_HEIGHT * height / 2.0
    if accessory == "cap":
        cap_mat = material(f"cap_{character['id']}", character.get("shirt", "#EF476F"), roughness=0.8)
        brim_mat = material(f"capbrim_{character['id']}", darken(character.get("shirt", "#EF476F"), 0.75), roughness=0.8)
        objects.append((add_cube(f"{character['id']}_cap", (1.46 * height, 1.16 * height, 0.18 * height), (0.0, 0.0, top + 0.22 * height), cap_mat), head))
        objects.append((add_cube(f"{character['id']}_brim", (1.34 * height, 0.5 * height, 0.07 * height), (0.0, -0.64 * height, top + 0.14 * height), brim_mat), head))
    elif accessory == "glasses":
        glass_mat = material(f"glasses_{character['id']}", "#141821", roughness=0.25, metallic=0.4)
        for side in (-1, 1):
            objects.append((add_cube(f"{character['id']}_lens_{side}", (0.4 * height, 0.05 * height, 0.32 * height), (side * 0.3 * height, -0.56 * height, head_center + 0.12 * height), glass_mat), head))
        objects.append((add_cube(f"{character['id']}_bridge", (0.2 * height, 0.05 * height, 0.07 * height), (0.0, -0.56 * height, head_center + 0.14 * height), glass_mat), head))
    elif accessory == "headphones":
        band_mat = material(f"headphones_{character['id']}", "#222831", roughness=0.5)
        objects.append((add_cube(f"{character['id']}_band", (1.54 * height, 0.18 * height, 0.14 * height), (0.0, 0.1 * height, top + 0.14 * height), band_mat), head))
        for side in (-1, 1):
            objects.append((add_cube(f"{character['id']}_cup_{side}", (0.2 * height, 0.42 * height, 0.5 * height), (side * 0.74 * height, 0.05 * height, head_center + 0.02 * height), band_mat), head))
            objects.append((add_cylinder(f"{character['id']}_cushion_{side}", 0.22 * height, 0.14 * height, (side * 0.84 * height, 0.05 * height, head_center + 0.02 * height), material(f"cushion_{character['id']}", "#EF476F"), vertices=12), head))
    elif accessory == "crown":
        crown_mat = material(f"crown_{character['id']}", "#FFD700", roughness=0.3, metallic=0.9, emission=0.25)
        objects.append((add_cone(f"{character['id']}_crown", 0.52 * height, 0.38 * height, (0.0, 0.0, top + 0.26 * height), crown_mat, vertices=6), head))
    elif accessory == "backpack":
        pack_mat = material(f"backpack_{character['id']}", "#2A9D8F", roughness=0.85)
        objects.append((add_cube(f"{character['id']}_backpack", (1.35 * height, 0.5 * height, 1.4 * height), (0.0, 0.68 * height, 3.15 * height), pack_mat), torso))
    for obj, parent in objects:
        parent_keep(obj, parent)
    return [obj for obj, _ in objects]


class FaceRig:
    """Toggle nine face planes with constant-interpolated visibility keys."""

    def __init__(self, planes: Dict[str, object], height: float):
        self.planes = planes
        self.current: Optional[str] = None

    def set_expression(self, expression: str, frame: int) -> None:
        if not self.planes:
            return
        if expression not in self.planes:
            expression = "neutral" if "neutral" in self.planes else next(iter(self.planes))
        if expression == self.current:
            return
        for name, plane in self.planes.items():
            hidden = name != expression
            plane.hide_render = hidden
            plane.hide_viewport = hidden
            plane.keyframe_insert(data_path="hide_render", frame=frame)
            plane.keyframe_insert(data_path="hide_viewport", frame=frame)
        self.current = expression


def build_character(character: Dict, faces: Dict[str, str], root_location: Tuple[float, float, float], outfit_texture: str = "", pants_texture: str = "") -> Dict:
    height = float(character.get("height", 1.0) or 1.0)
    root = bpy.data.objects.new(f"root_{character['id']}", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.4
    bpy.context.collection.objects.link(root)
    root.location = root_location

    skin_mat = material(f"skin_{character['id']}", character["skin"], roughness=0.78)
    shirt_mat = textured_material(f"outfit_{character['id']}", outfit_texture, character["shirt"])
    pants_mat = textured_material(f"pants_{character['id']}", pants_texture, character["pants"])
    shoe_mat = material(f"shoe_{character['id']}", "#20242C", roughness=0.6)

    torso = add_cube(
        f"{character['id']}_torso",
        (2.0 * height, 0.94 * height, TORSO_HEIGHT * height),
        (0.0, 0.0, TORSO_CENTER_Z * height),
        shirt_mat,
        parent=root,
        bevel=0.05,
    )
    # Simple shirt detail: a lighter collar block.
    add_cube(
        f"{character['id']}_collar",
        (1.2 * height, 0.98 * height, 0.2 * height),
        (0.0, 0.0, 3.9 * height),
        material(f"collar_{character['id']}", lighten(character["shirt"], 0.22)),
        parent=root,
    )

    head = add_cube(
        f"{character['id']}_head",
        (1.32 * height, 1.05 * height, HEAD_HEIGHT * height),
        (0.0, 0.0, HEAD_BASE_Z * height),
        skin_mat,
        origin="bottom",
        parent=root,
        bevel=0.05,
    )
    add_cube(
        f"{character['id']}_neck",
        (0.62 * height, 0.62 * height, 0.2 * height),
        (0.0, 0.0, 3.94 * height),
        skin_mat,
        parent=root,
    )

    left_arm = add_cube(
        f"{character['id']}_arm_l",
        (0.9 * height, 0.9 * height, LEG_HEIGHT * height),
        (-1.45 * height, 0.0, SHOULDER_Z * height),
        skin_mat,
        origin="top",
        parent=root,
        bevel=0.04,
    )
    right_arm = add_cube(
        f"{character['id']}_arm_r",
        (0.9 * height, 0.9 * height, LEG_HEIGHT * height),
        (1.45 * height, 0.0, SHOULDER_Z * height),
        skin_mat,
        origin="top",
        parent=root,
        bevel=0.04,
    )
    # Short sleeves, built in the arm's local space so they rotate with it.
    for name, arm in (("l", left_arm), ("r", right_arm)):
        sleeve = add_cube(
            f"{character['id']}_sleeve_{name}",
            (0.94 * height, 0.94 * height, 0.62 * height),
            (0.0, 0.0, 0.03 * height),
            shirt_mat,
            origin="top",
        )
        parent_local(sleeve, arm)
        # NOTE: children inherit the arm's non-uniform scale, so local
        # offsets/sizes are pre-divided by it (world = parent_scale * local).
        hand = add_cube(
            f"{character['id']}_hand_{name}",
            (1.02, 1.02, 0.19),
            (0.0, -0.04, -0.90),
            material(f"hand_{character['id']}", darken(character["skin"], 0.85), roughness=0.8),
            origin="top",
        )
        parent_local(hand, arm)

    left_leg = add_cube(
        f"{character['id']}_leg_l",
        (0.94 * height, 0.94 * height, LEG_HEIGHT * height),
        (-0.5 * height, 0.0, HIP_Z * height),
        pants_mat,
        origin="top",
        parent=root,
        bevel=0.04,
    )
    right_leg = add_cube(
        f"{character['id']}_leg_r",
        (0.94 * height, 0.94 * height, LEG_HEIGHT * height),
        (0.5 * height, 0.0, HIP_Z * height),
        pants_mat,
        origin="top",
        parent=root,
        bevel=0.04,
    )
    for name, leg in (("l", left_leg), ("r", right_leg)):
        # Leg children inherit leg scale (see hand note): pre-divide locals.
        shoe = add_cube(
            f"{character['id']}_shoe_{name}",
            (1.04, 1.23, 0.12),
            (0.0, -0.1, -0.94),
            shoe_mat,
            origin="bottom",
        )
        parent_local(shoe, leg)

    _hair(character, head, height)
    _accessory(character, head, torso, height)
    planes = _face_planes(character["id"], faces, head, height)
    rig = FaceRig(planes, height)

    return {
        "id": character["id"],
        "name": character.get("name", character["id"]),
        "height": height,
        "root": root,
        "torso": torso,
        "head": head,
        "left_arm": left_arm,
        "right_arm": right_arm,
        "left_leg": left_leg,
        "right_leg": right_leg,
        "faces": rig,
        "objects": [root, torso, head, left_arm, right_arm, left_leg, right_leg],
    }
