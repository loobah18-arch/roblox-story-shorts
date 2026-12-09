"""Procedural R6 acting, movement, and expression keys.

The pipeline pre-computes verified narration timing, so every scene already has
a real duration by the time Blender runs. Animation is sampled at roughly 12 Hz
and keyed with linear interpolation; because R6 is intentionally blocky this
reads as snappy stop-motion-style acting rather than robotic interpolation.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import bpy

PRESET_POSITIONS = [(-1.75, 0.0), (1.75, 0.0), (0.0, 1.35), (-3.1, 0.9), (3.1, 0.9)]
REST = (0.0, 0.0, 0.0)


def _smoothstep(edge0: float, edge1: float, value: float) -> float:
    if edge1 <= edge0:
        return 1.0 if value >= edge1 else 0.0
    x = max(0.0, min(1.0, (value - edge0) / (edge1 - edge0)))
    return x * x * (3.0 - 2.0 * x)


def _envelope(time: float, start: float, duration: float, fade: float = 0.16) -> float:
    if time < start or time > start + duration:
        return 0.0
    local = time - start
    attack = _smoothstep(0.0, fade, local)
    release = 1.0 - _smoothstep(duration - fade, duration, local)
    return max(0.0, min(1.0, attack * release))


def _phase(time: float, start: float, frequency: float) -> float:
    return 2.0 * math.pi * frequency * max(0.0, time - start)


def _pose(action: Optional[str], time: float, start: float, duration: float) -> Tuple[Dict[str, Tuple[float, float, float]], float]:
    """Return limb rotations and a vertical root offset for an action."""
    env = _envelope(time, start, duration) if action else 0.0
    pose = {key: list(REST) for key in ("l_arm", "r_arm", "l_leg", "r_leg", "head", "torso")}
    root_z = 0.0
    if not action or env <= 0.0:
        # Always-on idle breathing so no shot is perfectly frozen.
        sway = math.sin(time * 1.4)
        pose["l_arm"][0] = 0.035 * sway
        pose["r_arm"][0] = -0.035 * sway
        pose["head"][2] = 0.025 * math.sin(time * 0.8)
        return {key: tuple(value) for key, value in pose.items()}, 0.0

    phase = _phase(time, start, 1.0)
    if action == "walk":
        swing = math.sin(phase * 1.7) * 0.58 * env
        pose["l_leg"][0] = swing
        pose["r_leg"][0] = -swing
        pose["l_arm"][0] = -swing * 0.8
        pose["r_arm"][0] = swing * 0.8
        root_z = 0.035 * abs(math.sin(phase * 1.7)) * env
    elif action == "run":
        swing = math.sin(phase * 2.6) * 1.0 * env
        pose["l_leg"][0] = swing
        pose["r_leg"][0] = -swing
        pose["l_arm"][0] = -swing * 0.9
        pose["r_arm"][0] = swing * 0.9
        pose["torso"][0] = 0.24 * env
        root_z = 0.11 * abs(math.sin(phase * 2.6)) * env
    elif action == "sad_walk":
        swing = math.sin(phase * 1.05) * 0.32 * env
        pose["l_leg"][0] = swing
        pose["r_leg"][0] = -swing
        pose["l_arm"][0] = -swing * 0.5
        pose["r_arm"][0] = swing * 0.5
        pose["head"][0] = 0.34 * env
        pose["torso"][0] = 0.12 * env
    elif action == "talk":
        gesture = math.sin(phase * 3.1)
        pose["r_arm"][0] = -0.72 * env
        pose["r_arm"][2] = -0.22 * env
        pose["r_arm"][1] = 0.22 * env * gesture
        pose["l_arm"][0] = -0.12 * env
        pose["head"][0] = 0.06 * env * gesture
    elif action == "point":
        pose["r_arm"][0] = -1.5 * env
        pose["r_arm"][2] = -0.12 * env
        pose["head"][2] = -0.08 * env
    elif action == "wave":
        pose["r_arm"][1] = -1.65 * env
        pose["r_arm"][0] = 0.28 * math.sin(phase * 5.0) * env
    elif action == "shock":
        pose["l_arm"][1] = -1.25 * env
        pose["r_arm"][1] = 1.25 * env
        pose["l_arm"][0] = -0.35 * env
        pose["r_arm"][0] = -0.35 * env
        pose["head"][0] = -0.24 * env
        root_z = 0.55 * math.sin(math.pi * min(1.0, max(0.0, (time - start) / max(0.01, duration)))) * env
    elif action == "cry":
        pose["l_arm"][0] = -1.35 * env
        pose["r_arm"][0] = -1.35 * env
        pose["l_arm"][2] = 0.42 * env
        pose["r_arm"][2] = -0.42 * env
        pose["head"][0] = 0.38 * env
        pose["torso"][0] = 0.16 * env
    elif action == "laugh":
        pose["torso"][0] = -0.16 * env
        pose["head"][0] = -0.28 * env
        pose["l_arm"][0] = -0.32 * env
        pose["r_arm"][0] = -0.32 * env
        root_z = 0.09 * abs(math.sin(phase * 7.0)) * env
    elif action == "nod":
        pose["head"][0] = 0.25 * math.sin(phase * 2.6) * env
    elif action == "shake_head":
        pose["head"][2] = 0.38 * math.sin(phase * 3.2) * env
    elif action == "celebrate":
        pose["l_arm"][1] = -2.35 * env
        pose["r_arm"][1] = 2.35 * env
        pose["head"][0] = -0.18 * env
        root_z = 0.22 * abs(math.sin(phase * 3.8)) * env
    elif action == "jump":
        progress = min(1.0, max(0.0, (time - start) / max(0.01, duration)))
        pose["l_arm"][1] = -1.1 * env
        pose["r_arm"][1] = 1.1 * env
        pose["l_leg"][0] = -0.3 * env
        pose["r_leg"][0] = 0.3 * env
        root_z = 1.25 * math.sin(math.pi * progress) * env
    elif action == "sit":
        pose["l_leg"][0] = -1.35 * env
        pose["r_leg"][0] = -1.35 * env
        pose["l_arm"][0] = -0.18 * env
        pose["r_arm"][0] = -0.18 * env
        root_z = -1.05 * env
    else:  # idle
        sway = math.sin(phase * 1.4)
        pose["l_arm"][0] = 0.04 * sway
        pose["r_arm"][0] = -0.04 * sway
        pose["head"][2] = 0.03 * math.sin(phase * 0.8)

    return {key: tuple(value) for key, value in pose.items()}, root_z


def _active_action(scene: Dict, time: float) -> Optional[Dict]:
    active = None
    for action in scene.get("actions", []):
        start = float(action.get("start", 0.0))
        duration = float(action.get("duration", 0.0))
        if start <= time <= start + duration:
            if active is None or start >= float(active.get("start", 0.0)):
                active = action
    return active


def _movement_offset(scene: Dict, character_id: str, base: Tuple[float, float], time: float) -> Tuple[float, float, float]:
    """Walk/run target interpolation; returns dx, dy and facing angle."""
    chosen = None
    for action in scene.get("actions", []):
        if action.get("character") != character_id:
            continue
        target = action.get("target")
        if not target:
            continue
        if action.get("action") not in {"walk", "run", "sad_walk"}:
            continue
        start = float(action.get("start", 0.0))
        if time < start:
            continue
        if chosen is None or start >= float(chosen.get("start", 0.0)):
            chosen = action
    if chosen is None:
        return 0.0, 0.0, 0.0
    start = float(chosen.get("start", 0.0))
    duration = max(0.1, float(chosen.get("duration", 0.1)))
    progress = _smoothstep(0.0, 1.0, min(1.0, max(0.0, (time - start) / duration)))
    target_x = float(chosen["target"]["x"])
    target_y = float(chosen["target"]["y"])
    dx = (target_x - base[0]) * progress
    dy = (target_y - base[1]) * progress
    full_dx = target_x - base[0]
    full_dy = target_y - base[1]
    facing = math.atan2(full_dx, -full_dy) if abs(full_dx) + abs(full_dy) > 0.05 else 0.0
    return dx, dy, facing


def _dialogue_active(scene: Dict, character_id: str, time: float) -> bool:
    for line in scene.get("dialogue", []):
        if line.get("character") == character_id and float(line.get("start", 0.0)) <= time <= float(line.get("end", -1.0)):
            return True
    return False


def _expression(scene: Dict, character_id: str, time: float) -> str:
    base = scene.get("emotion", "neutral")
    chosen = base
    for action in scene.get("actions", []):
        if action.get("character") != character_id:
            continue
        emotion = action.get("emotion")
        if not emotion:
            continue
        start = float(action.get("start", 0.0))
        if start <= time <= start + float(action.get("duration", 0.0)):
            chosen = emotion
    if _dialogue_active(scene, character_id, time):
        # Alternate open/closed mouth states while the line is spoken.
        return "talking" if int(time / 0.14) % 2 == 0 else base
    return chosen


def animate_character_scene(
    rig: Dict,
    scene: Dict,
    scene_start_frame: int,
    scene_end_frame: int,
    fps: int,
    base_position: Tuple[float, float],
) -> None:
    step = max(1, int(round(fps / 12.0)))
    frames = list(range(scene_start_frame, scene_end_frame + 1, step))
    if frames[-1] != scene_end_frame:
        frames.append(scene_end_frame)

    root = rig["root"]
    root.rotation_euler = (0.0, 0.0, 0.0)
    root.keyframe_insert(data_path="rotation_euler", frame=scene_start_frame)
    root.location = (base_position[0], base_position[1], 0.0)
    root.keyframe_insert(data_path="location", frame=scene_start_frame)
    rig["faces"].set_expression(_expression(scene, rig["id"], 0.0), scene_start_frame)

    for frame in frames:
        time = max(0.0, (frame - scene_start_frame) / float(fps))
        action = _active_action(scene, time)
        if action is not None and action.get("character") == rig["id"]:
            pose, root_z = _pose(
                action.get("action"),
                time,
                float(action.get("start", 0.0)),
                float(action.get("duration", 0.1)),
            )
        else:
            pose, root_z = _pose(None, time, 0.0, 0.1)

        # Keep a gentle idle layer underneath active actions.
        idle = math.sin(time * 1.3)
        pose["head"] = (pose["head"][0], pose["head"][1], pose["head"][2] + 0.018 * idle)
        pose["torso"] = (pose["torso"][0], pose["torso"][1], pose["torso"][2] + 0.01 * idle)

        rig["left_arm"].rotation_euler = pose["l_arm"]
        rig["right_arm"].rotation_euler = pose["r_arm"]
        rig["left_leg"].rotation_euler = pose["l_leg"]
        rig["right_leg"].rotation_euler = pose["r_leg"]
        rig["head"].rotation_euler = pose["head"]
        rig["torso"].rotation_euler = pose["torso"]
        for key in ("left_arm", "right_arm", "left_leg", "right_leg", "head", "torso"):
            rig[key].keyframe_insert(data_path="rotation_euler", frame=frame)

        dx, dy, facing = _movement_offset(scene, rig["id"], base_position, time)
        root.location = (base_position[0] + dx, base_position[1] + dy, root_z)
        root.rotation_euler = (0.0, 0.0, facing)
        root.keyframe_insert(data_path="location", frame=frame)
        root.keyframe_insert(data_path="rotation_euler", frame=frame)

        rig["faces"].set_expression(_expression(scene, rig["id"], time), frame)


def scene_positions(scene_characters: Sequence[str]) -> Dict[str, Tuple[float, float]]:
    return {
        character_id: PRESET_POSITIONS[index % len(PRESET_POSITIONS)]
        for index, character_id in enumerate(scene_characters)
    }


def _iter_fcurves(action):
    """Blender 3.x/4.x legacy actions and Blender 4+/5+ layered actions."""
    if hasattr(action, "fcurves"):
        return list(action.fcurves)
    curves = []
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            channelbags = getattr(strip, "channelbags", None)
            if channelbags is not None:
                for bag in channelbags:
                    curves.extend(list(getattr(bag, "fcurves", [])))
                continue
            for bag in getattr(strip, "channel_bags", []):
                curves.extend(list(getattr(bag, "fcurves", [])))
    return curves


def finalise_interpolation() -> None:
    """Linear motion, constant visibility/scale, constant face swaps."""
    for action in bpy.data.actions:
        for fcurve in _iter_fcurves(action):
            constant = (
                "hide_render" in fcurve.data_path
                or "hide_viewport" in fcurve.data_path
                or fcurve.data_path == "scale"
            )
            interpolation = "CONSTANT" if constant else "LINEAR"
            for point in fcurve.keyframe_points:
                point.interpolation = interpolation
