"""Storyboard props built as simple, readable blocky Blender objects.

The Phase C storyboard tracks prop appearances, holders and state changes.
This module makes those props real geometry: each prop gets a root at its
storyboard stage position (scene-mapped), visibility keys for its appearance
scenes, position keys per appearance, a scale pulse on state changes, and a
swinging panel for doors/lockers when their state opens or closes.

Shapes are chosen from keywords in the prop id/name/description so curated
template props (door, guitar, locker, teddy...) and generic inferred props
(phone, key, trophy...) both render as recognisable blocky objects.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import bpy

from animate import stage_to_blender
from r6 import add_cone, add_cube, add_cylinder, add_sphere, material, parent_keep


def _mat(prop_id: str, suffix: str, colour: str, roughness: float = 0.8, emission: float = 0.0):
    return material(f"prop_{prop_id}_{suffix}", colour, roughness=roughness, emission=emission)


def _box(name, size, location, mat, root, rotation_z=0.0):
    obj = add_cube(name, size, location, mat)
    if rotation_z:
        obj.rotation_euler = (0.0, 0.0, rotation_z)
    parent_keep(obj, root)
    return obj


def _cyl(name, radius, depth, location, mat, root, rotation_x=0.0, vertices=16):
    obj = add_cylinder(name, radius, depth, location, mat, vertices=vertices)
    if rotation_x:
        obj.rotation_euler = (rotation_x, 0.0, 0.0)
    parent_keep(obj, root)
    return obj


def _sph(name, radius, location, mat, root, scale=None):
    obj = add_sphere(name, radius, location, mat, scale=scale)
    parent_keep(obj, root)
    return obj


def _cone(name, radius, depth, location, mat, root, vertices=10):
    obj = add_cone(name, radius, depth, location, mat, vertices=vertices)
    parent_keep(obj, root)
    return obj


def _build_door(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    frame_mat = _mat(pid, "frame", "#6B4226", 0.85)
    panel_mat = _mat(pid, "panel", "#8A5A33", 0.85)
    accent_mat = _mat(pid, "accent", "#FFD166", 0.4, emission=0.15)
    h = 3.3 * scale
    for side in (-1, 1):
        _box(f"{pid}_post_{side}", (0.22 * scale, 0.24 * scale, h), (x + side * 0.95 * scale, y, h / 2), frame_mat, root)
    _box(f"{pid}_lintel", (2.15 * scale, 0.24 * scale, 0.24 * scale), (x, y, h + 0.1), frame_mat, root)
    hinge = bpy.data.objects.new(f"{pid}_hinge", None)
    bpy.context.collection.objects.link(hinge)
    hinge.location = (x - 0.85 * scale, y, 0.0)
    parent_keep(hinge, root)
    panel = _box(f"{pid}_panel", (1.65 * scale, 0.14 * scale, h - 0.25 * scale), (x, y, h / 2), panel_mat, hinge)
    _box(f"{pid}_panel_inset", (1.15 * scale, 0.06 * scale, (h - 0.9) * scale), (x, y - 0.1 * scale, h / 2), accent_mat, hinge)
    knob = _sph(f"{pid}_knob", 0.11 * scale, (x + 0.62 * scale, y - 0.16 * scale, 1.55 * scale), accent_mat, hinge)
    return hinge


def _build_guitar(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    body_mat = _mat(pid, "body", "#B5651D", 0.7)
    dark_mat = _mat(pid, "dark", "#2B1B12", 0.8)
    _sph(f"{pid}_body", 0.78 * scale, (x, y, 1.05 * scale), body_mat, root, scale=(1.0, 0.42, 1.3))
    _cyl(f"{pid}_hole", 0.24 * scale, 0.12 * scale, (x, y - 0.32 * scale, 1.25 * scale), dark_mat, root, rotation_x=math.pi / 2)
    neck = _box(f"{pid}_neck", (0.3 * scale, 0.16 * scale, 1.6 * scale), (x + 0.52 * scale, y, 2.05 * scale), dark_mat, root, rotation_z=-0.42)
    return None


def _build_booklike(prop, root, center, scale, colour="#EF476F"):
    pid = prop["id"]
    x, y, _ = center
    _box(f"{pid}_plinth", (1.7 * scale, 1.1 * scale, 0.45 * scale), (x, y, 0.22 * scale), _mat(pid, "plinth", "#7A5230", 0.9), root)
    _box(f"{pid}_pages", (1.15 * scale, 0.78 * scale, 0.16 * scale), (x, y, 0.58 * scale), _mat(pid, "pages", "#FFF6E5", 0.95), root, rotation_z=0.12)
    _box(f"{pid}_cover", (1.25 * scale, 0.85 * scale, 0.1 * scale), (x, y, 0.52 * scale), _mat(pid, "cover", colour, 0.8), root, rotation_z=0.12)
    _box(f"{pid}_pages_top", (1.05 * scale, 0.7 * scale, 0.08 * scale), (x, y, 0.69 * scale), _mat(pid, "pages2", "#FFF6E5", 0.95), root, rotation_z=0.12)
    return None


def _build_locker(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    body_mat = _mat(pid, "body", "#3A86FF", 0.55)
    dark_mat = _mat(pid, "dark", "#1D3557", 0.7)
    h = 3.1 * scale
    _box(f"{pid}_body", (1.25 * scale, 0.85 * scale, h), (x, y, h / 2), body_mat, root)
    hinge = bpy.data.objects.new(f"{pid}_hinge", None)
    bpy.context.collection.objects.link(hinge)
    hinge.location = (x - 0.58 * scale, y - 0.46 * scale, 0.0)
    parent_keep(hinge, root)
    _box(f"{pid}_door", (1.15 * scale, 0.1 * scale, h - 0.2 * scale), (x, y - 0.5 * scale, h / 2), body_mat, hinge)
    _sph(f"{pid}_handle", 0.09 * scale, (x + 0.5 * scale, y - 0.6 * scale, 1.5 * scale), dark_mat, hinge)
    for index in range(3):
        _box(f"{pid}_vent_{index}", (0.9 * scale, 0.05 * scale, 0.14 * scale), (x, y - 0.56 * scale, h - 0.45 * scale - index * 0.3), dark_mat, hinge)
    return hinge


def _build_small(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    _box(f"{pid}_plinth", (1.6 * scale, 1.05 * scale, 0.45 * scale), (x, y, 0.22 * scale), _mat(pid, "plinth", "#7A5230", 0.9), root)
    body_mat = _mat(pid, "body", "#FFD166", 0.5, emission=0.12)
    _cyl(f"{pid}_coin", 0.42 * scale, 0.12 * scale, (x, y, 0.72 * scale), body_mat, root, rotation_x=math.pi / 2, vertices=20)
    return None


def _build_teddy(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    fur = _mat(pid, "fur", "#A97142", 0.95)
    light = _mat(pid, "belly", "#E8C39E", 0.95)
    _sph(f"{pid}_body", 0.55 * scale, (x, y, 0.7 * scale), fur, root, scale=(1.0, 0.8, 1.15))
    _sph(f"{pid}_belly", 0.34 * scale, (x, y - 0.34 * scale, 0.68 * scale), light, root, scale=(1.0, 0.5, 1.1))
    _sph(f"{pid}_head", 0.42 * scale, (x, y, 1.55 * scale), fur, root)
    for side in (-1, 1):
        _sph(f"{pid}_ear_{side}", 0.17 * scale, (x + side * 0.34 * scale, y, 1.9 * scale), fur, root)
        _sph(f"{pid}_arm_{side}", 0.18 * scale, (x + side * 0.55 * scale, y, 1.0 * scale), fur, root, scale=(0.7, 0.7, 1.5))
    _sph(f"{pid}_snout", 0.18 * scale, (x, y - 0.36 * scale, 1.45 * scale), light, root, scale=(1.2, 0.7, 0.8))
    return None


def _build_cat(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    fur = _mat(pid, "fur", "#F4A261", 0.9)
    _sph(f"{pid}_body", 0.5 * scale, (x, y, 0.55 * scale), fur, root, scale=(1.25, 0.85, 0.85))
    _sph(f"{pid}_head", 0.34 * scale, (x + 0.55 * scale, y, 0.95 * scale), fur, root)
    for side in (-1, 1):
        _cone(f"{pid}_ear_{side}", 0.13 * scale, 0.3 * scale, (x + (0.55 + side * 0.2) * scale, y, 1.28 * scale), fur, root, vertices=6)
    _cyl(f"{pid}_tail", 0.07 * scale, 0.9 * scale, (x - 0.7 * scale, y, 0.9 * scale), fur, root, rotation_x=0.5)
    return None


def _build_lamp(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    pole = _mat(pid, "pole", "#2B2D42", 0.6)
    glow = _mat(pid, "glow", "#FFD166", 0.35, emission=0.9)
    _cyl(f"{pid}_pole", 0.09 * scale, 3.4 * scale, (x, y, 1.7 * scale), pole, root, vertices=10)
    _box(f"{pid}_head", (0.55 * scale, 0.55 * scale, 0.45 * scale), (x, y, 3.55 * scale), glow, root)
    return None


def _build_phone(prop, root, center, scale):
    pid = prop["id"]
    x, y, _ = center
    _box(f"{pid}_plinth", (1.3 * scale, 0.9 * scale, 0.45 * scale), (x, y, 0.22 * scale), _mat(pid, "plinth", "#7A5230", 0.9), root)
    _box(f"{pid}_body", (0.62 * scale, 0.1 * scale, 1.1 * scale), (x, y, 1.07 * scale), _mat(pid, "body", "#141821", 0.35), root)
    _box(f"{pid}_screen", (0.5 * scale, 0.04 * scale, 0.92 * scale), (x, y - 0.07 * scale, 1.10 * scale), _mat(pid, "screen", "#8ED1FC", 0.2, emission=0.7), root)
    return None


def _build_generic(prop, root, center, scale, colour="#06D6A0"):
    pid = prop["id"]
    x, y, _ = center
    main = _mat(pid, "main", colour, 0.75)
    accent = _mat(pid, "accent", "#FFD166", 0.5, emission=0.18)
    _box(f"{pid}_body", (1.25 * scale, 0.85 * scale, 1.05 * scale), (x, y, 0.55 * scale), main, root)
    _box(f"{pid}_top", (1.35 * scale, 0.9 * scale, 0.18 * scale), (x, y, 1.16 * scale), accent, root)
    _box(f"{pid}_stripe", (1.3 * scale, 0.06 * scale, 0.22 * scale), (x, y - 0.45 * scale, 0.62 * scale), accent, root)
    return None




def _build_number(prop, root, center, scale):
    """Floating score panel for kindness-number style props (dark, readable)."""
    pid = prop["id"]
    x, y, _ = center
    panel_mat = _mat(pid, "panel", "#1B2432", 0.5)
    glow_mat = _mat(pid, "glow", "#FFFFFF", 0.3, emission=0.85)
    _cyl(f"{pid}_pole", 0.05 * scale, 4.0 * scale, (x, y + 0.3 * scale, 2.0 * scale), _mat(pid, "pole", "#2B2D42", 0.6), root, vertices=8)
    _box(f"{pid}_panel", (1.35 * scale, 0.14 * scale, 0.72 * scale), (x, y, 4.15 * scale), panel_mat, root)
    for index, dx in enumerate((-0.36, 0.0, 0.36)):
        _box(f"{pid}_digit_{index}", (0.16 * scale, 0.06 * scale, 0.42 * scale), (x + dx * scale, y - 0.1 * scale, 4.15 * scale), glow_mat, root)
    return None


def _build_prop(prop: Dict, root, center: Tuple[float, float, float], scale: float):
    text = f"{prop.get('id','')} {prop.get('name','')} {prop.get('description','')}".lower()
    pid = str(prop.get("id", "prop"))
    if "door" in text:
        return _build_door(prop, root, center, scale)
    if "locker" in text or "locker" in pid:
        return _build_locker(prop, root, center, scale)
    if "guitar" in text:
        return _build_guitar(prop, root, center, scale)
    if "teddy" in text or "bear" in text:
        return _build_teddy(prop, root, center, scale)
    if "cat" in text:
        return _build_cat(prop, root, center, scale)
    if "streetlamp" in text or "lamp" in text:
        return _build_lamp(prop, root, center, scale)
    if "phone" in text:
        return _build_phone(prop, root, center, scale)
    if "number" in text:
        return _build_number(prop, root, center, scale)
    if any(word in text for word in ("coin", "robux")):
        return _build_small(prop, root, center, scale)
    if any(word in text for word in ("diary", "letter", "envelope", "card", "notebook", "note", "book")):
        colour = "#EF476F"
        if "letter" in text or "note" in text:
            colour = "#F7F3EE"
        return _build_booklike(prop, root, center, scale, colour)
    if "key" in text:
        x, y, _ = center
        gold = _mat(pid, "gold", "#FFD700", 0.3, emission=0.2)
        _box(f"{pid}_plinth", (1.45 * scale, 1.0 * scale, 0.45 * scale), (x, y, 0.22 * scale), _mat(pid, "plinth", "#7A5230", 0.9), root)
        _cyl(f"{pid}_ring", 0.3 * scale, 0.1 * scale, (x - 0.25 * scale, y, 0.62 * scale), gold, root, rotation_x=math.pi / 2, vertices=18)
        _box(f"{pid}_shaft", (0.85 * scale, 0.12 * scale, 0.16 * scale), (x + 0.45 * scale, y, 0.62 * scale), gold, root)
        _box(f"{pid}_tooth", (0.16 * scale, 0.12 * scale, 0.34 * scale), (x + 0.72 * scale, y, 0.47 * scale), gold, root)
        return None
    if "trophy" in text:
        x, y, _ = center
        gold = _mat(pid, "gold", "#FFD700", 0.3, emission=0.25)
        _box(f"{pid}_base", (0.9 * scale, 0.7 * scale, 0.3 * scale), (x, y, 0.85 * scale), _mat(pid, "base", "#3B2314", 0.8), root)
        _cyl(f"{pid}_cup", 0.45 * scale, 0.85 * scale, (x, y, 1.45 * scale), gold, root, vertices=18)
        return None
    if "microphone" in text or "mic" in pid:
        x, y, _ = center
        _cyl(f"{pid}_handle", 0.09 * scale, 1.15 * scale, (x, y, 1.15 * scale), _mat(pid, "handle", "#141821", 0.5), root, vertices=10)
        _sph(f"{pid}_head", 0.3 * scale, (x, y, 1.85 * scale), _mat(pid, "head", "#8D99AE", 0.45), root)
        return None
    if "bench" in text:
        x, y, _ = center
        wood = _mat(pid, "wood", "#7A5230", 0.9)
        _box(f"{pid}_seat", (3.0 * scale, 1.0 * scale, 0.16 * scale), (x, y, 0.95 * scale), wood, root)
        _box(f"{pid}_back", (3.0 * scale, 0.16 * scale, 1.0 * scale), (x, y + 0.5 * scale, 1.55 * scale), wood, root)
        for side in (-1, 1):
            _box(f"{pid}_leg_{side}", (0.2 * scale, 0.85 * scale, 0.9 * scale), (x + side * 1.25 * scale, y, 0.45 * scale), wood, root)
        return None
    if "shadow" in text:
        x, y, _ = center
        dark = _mat(pid, "shadow", "#15151D", 1.0)
        _sph(f"{pid}_shadow", 0.8 * scale, (x, y, 0.12 * scale), dark, root, scale=(1.0, 0.7, 0.18))
        _sph(f"{pid}_shadow_head", 0.42 * scale, (x, y, 0.35 * scale), dark, root, scale=(1.0, 0.8, 0.5))
        return None
    if "cart" in text:
        x, y, _ = center
        metal = _mat(pid, "metal", "#8D99AE", 0.4)
        _box(f"{pid}_basket", (2.0 * scale, 1.2 * scale, 0.9 * scale), (x, y, 1.15 * scale), metal, root)
        for dx in (-0.8, 0.8):
            for dy in (-0.5, 0.5):
                _cyl(f"{pid}_wheel_{dx}_{dy}", 0.28 * scale, 0.14 * scale, (x + dx * scale, y + dy * scale, 0.3 * scale), metal, root, rotation_x=math.pi / 2, vertices=14)
        return None
    colours = {
        "medicine": "#E63946",
        "grocer": "#06D6A0",
        "bread": "#DEB887",
        "blanket": "#9B5DE5",
        "shirt": "#F15BB5",
        "rope": "#C9A227",
        "number": "#FFD166",
        "box": "#B08968",
    }
    colour = next((value for key, value in colours.items() if key in text), "#06D6A0")
    return _build_generic(prop, root, center, scale, colour)


def _key_visibility(objects: List, frame: int, visible: bool) -> None:
    for obj in objects:
        obj.hide_render = not visible
        obj.hide_viewport = not visible
        obj.keyframe_insert(data_path="hide_render", frame=frame)
        obj.keyframe_insert(data_path="hide_viewport", frame=frame)



def _puff_at(position, start_frame: int, fps: int, objects_out: List):
    """White puff + spinning stars marking a transformation (direction spec)."""
    x, y = position
    group = bpy.data.objects.new("puff_group", None)
    bpy.context.collection.objects.link(group)
    group.location = (x, y, 0.0)
    created = [group]
    objects_out.append(group)
    puff_mat = material("puff_white", "#FFFFFF", roughness=0.4, emission=1.3)
    try:
        principled = next(n for n in puff_mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        principled.inputs["Alpha"].default_value = 0.72
        puff_mat.blend_method = "BLEND"
    except Exception:
        pass
    star_mat = material("puff_star", "#FFD23F", roughness=0.35, emission=0.9)
    centre_z = 1.5
    for index in range(9):
        angle = index * (2.0 * math.pi / 9.0)
        px = x + 0.55 * math.cos(angle)
        py = y + 0.55 * math.sin(angle)
        puff = _sph(f"puff_{start_frame}_{index}", 0.34, (px, py, centre_z + 0.18 * math.sin(angle * 2)), puff_mat, group)
        created.append(puff)
        objects_out.append(puff)
    star_group = bpy.data.objects.new("puff_stars", None)
    bpy.context.collection.objects.link(star_group)
    star_group.location = (x, y, centre_z)
    parent_keep(star_group, group)
    created.append(star_group)
    objects_out.append(star_group)
    for index in range(7):
        angle = index * (2.0 * math.pi / 7.0)
        sx = x + 0.95 * math.cos(angle)
        sy = y + 0.95 * math.sin(angle)
        star = _cone(f"puff_star_{start_frame}_{index}", 0.13, 0.34, (sx, sy, centre_z), star_mat, star_group, vertices=5)
        created.append(star)
        objects_out.append(star)
    grow_end = start_frame + max(1, int(round(0.14 * fps)))
    gone_frame = start_frame + max(2, int(round(0.55 * fps)))
    group.scale = (0.01, 0.01, 0.01)
    group.keyframe_insert(data_path="scale", frame=start_frame)
    group.scale = (1.0, 1.0, 1.0)
    group.keyframe_insert(data_path="scale", frame=grow_end)
    group.scale = (2.6, 2.6, 2.6)
    group.keyframe_insert(data_path="scale", frame=gone_frame)
    star_group.rotation_euler = (0.0, 0.0, 0.0)
    star_group.keyframe_insert(data_path="rotation_euler", frame=start_frame)
    star_group.rotation_euler = (0.0, 0.0, 6.2832)
    star_group.keyframe_insert(data_path="rotation_euler", frame=start_frame + max(2, int(round(0.6 * fps))))
    for obj in created:
        if start_frame > 1:
            obj.hide_render = True
            obj.hide_viewport = True
            obj.keyframe_insert(data_path="hide_render", frame=start_frame - 1)
        obj.hide_render = False
        obj.keyframe_insert(data_path="hide_render", frame=start_frame)
        obj.hide_render = True
        obj.keyframe_insert(data_path="hide_render", frame=gone_frame + 1)

def build_props(storyboard: Dict, scene_bounds: List[Tuple[int, int]], fps: int):
    """Build all storyboard props and key their visibility/state.

    Returns ``({prop_id: root}, all_objects)``.
    """
    roots: Dict[str, bpy.types.Object] = {}
    all_objects: List = []
    if not storyboard:
        return roots, all_objects
    props = storyboard.get("props", [])
    events_by_scene: Dict[int, List[Dict]] = {}
    for event in storyboard.get("environment_events", []):
        events_by_scene.setdefault(int(event.get("scene", -1)), []).append(event)

    for prop in props:
        prop_id = str(prop.get("id", "prop"))
        appearances = sorted(prop.get("appearances", []), key=lambda a: int(a.get("scene", 0)))
        if not appearances:
            continue
        first = appearances[0]
        fx, fy = stage_to_blender(first.get("position", {"x": 0.0, "y": 0.0}))
        root = bpy.data.objects.new(f"prop_root_{prop_id}", None)
        bpy.context.collection.objects.link(root)
        root.location = (fx, fy, 0.0)
        roots[prop_id] = root
        scale_by_importance = {"critical": 1.3, "supporting": 1.1, "background": 0.85}
        scale = scale_by_importance.get(str(prop.get("importance", "supporting")), 1.0)
        before = set(bpy.data.objects)
        hinge = _build_prop(prop, root, (fx, fy, 0.0), scale)
        created = [obj for obj in bpy.data.objects if obj not in before]
        all_objects.extend(created)
        all_objects.append(root)

        appearance_by_scene = {int(a.get("scene", -1)): a for a in appearances}
        # Visibility + position per scene.
        _key_visibility(created + [root], 1, 0 in appearance_by_scene)
        for scene_index, (start_frame, _end_frame) in enumerate(scene_bounds):
            if scene_index == 0:
                continue
            _key_visibility(created + [root], start_frame, scene_index in appearance_by_scene)
        for appearance in appearances:
            scene_index = int(appearance.get("scene", 0))
            if not (0 <= scene_index < len(scene_bounds)):
                continue
            frame = scene_bounds[scene_index][0]
            px, py = stage_to_blender(appearance.get("position", {"x": fx, "y": fy}))
            root.location = (px, py, 0.0)
            root.keyframe_insert(data_path="location", frame=frame)
            state = str(appearance.get("state", "")).lower()
            if hinge is not None:
                hinge.rotation_euler = (0.0, 0.0, -1.85 if "open" in state else 0.0)
                hinge.keyframe_insert(data_path="rotation_euler", frame=frame)

        # Door/locker swing from environment events in appearance scenes.
        if hinge is not None:
            for scene_index, scene_events in events_by_scene.items():
                if scene_index not in appearance_by_scene or not (0 <= scene_index < len(scene_bounds)):
                    continue
                frame = scene_bounds[scene_index][0]
                for event in scene_events:
                    if event.get("type") == "door_open":
                        hinge.rotation_euler = (0.0, 0.0, -1.85)
                        hinge.keyframe_insert(data_path="rotation_euler", frame=frame + max(1, int(fps * 0.5)))
                    elif event.get("type") == "door_close":
                        hinge.rotation_euler = (0.0, 0.0, 0.0)
                        hinge.keyframe_insert(data_path="rotation_euler", frame=frame + max(1, int(fps * 0.5)))

        # State-change pulse so a payoff/reveal reads on screen.
        for change in prop.get("state_changes", []) or []:
            scene_index = int(change.get("scene", -1))
            if not (0 <= scene_index < len(scene_bounds)):
                continue
            frame = scene_bounds[scene_index][0]
            pulse = max(2, int(fps * 0.18))
            root.scale = (1.0, 1.0, 1.0)
            root.keyframe_insert(data_path="scale", frame=frame)
            root.scale = (1.14, 1.14, 1.14)
            root.keyframe_insert(data_path="scale", frame=frame + pulse)
            root.scale = (1.0, 1.0, 1.0)
            root.keyframe_insert(data_path="scale", frame=frame + pulse * 2)
    # Transformation puffs: environment transforms + reveal-scene state changes.
    try:
        reveal_scenes = {int(c.get("payoff_scene", -1)) for c in storyboard.get("twist_clues", [])}
        puff_seen = set()
        for prop in props:
            appearances = {int(a.get("scene", -1)): a for a in prop.get("appearances", [])}
            for change in prop.get("state_changes", []) or []:
                scene_idx = int(change.get("scene", -1))
                state_text = str(change.get("state", "")).lower()
                transformative = scene_idx in reveal_scenes or any(
                    word in state_text for word in ("gone", "disappear", "vanish", "transform", "payoff")
                )
                if not transformative or scene_idx not in appearances or not (0 <= scene_idx < len(scene_bounds)):
                    continue
                pos = stage_to_blender(appearances[scene_idx].get("position", {"x": 0, "y": 0}))
                key = (scene_idx, round(pos[0], 1), round(pos[1], 1))
                if key in puff_seen:
                    continue
                puff_seen.add(key)
                _puff_at(pos, scene_bounds[scene_idx][0] + max(1, int(fps * 0.3)), fps, all_objects)
        for event in storyboard.get("environment_events", []):
            if event.get("type") != "environment_transform":
                continue
            scene_idx = int(event.get("scene", -1))
            if not (0 <= scene_idx < len(scene_bounds)):
                continue
            pos = stage_to_blender({"x": 0.0, "y": 0.0})
            key = (scene_idx, round(pos[0], 1), round(pos[1], 1))
            if key in puff_seen:
                continue
            puff_seen.add(key)
            _puff_at(pos, scene_bounds[scene_idx][0] + max(1, int(fps * 0.3)), fps, all_objects)
    except Exception as exc:
        print(f"[props] WARNING puff FX failed: {exc}")

    return roots, all_objects

