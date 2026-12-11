"""Shot-based camera direction with push-ins, pull-outs, pans and orbits."""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import bpy
from mathutils import Vector

INTERIORS = {"classroom", "kitchen", "bedroom", "shop"}
SCENE_CENTER = Vector((0.0, 0.8, 2.4))


def create_camera(width: int, height: int):
    camera_data = bpy.data.cameras.new("StoryCamera")
    camera_data.lens = 30.0
    camera_data.sensor_fit = "VERTICAL"
    camera_data.sensor_height = 32.0
    camera_data.clip_start = 0.1
    camera_data.clip_end = 220.0
    camera = bpy.data.objects.new("StoryCamera", camera_data)
    bpy.context.collection.objects.link(camera)
    bpy.context.scene.camera = camera

    target = bpy.data.objects.new("CameraTarget", None)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.25
    bpy.context.collection.objects.link(target)

    constraint = camera.constraints.new(type="TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"
    return camera, target


def _character_state(rigs: Dict, character_id: str) -> Tuple[Vector, float]:
    rig = rigs.get(character_id)
    if rig is None:
        return SCENE_CENTER.copy(), 1.0
    location = rig["root"].matrix_world.translation.copy()
    return location, float(rig["height"])


def _shot_pose(shot: Dict, rigs: Dict, interior: bool) -> Tuple[Vector, Vector]:
    shot_type = shot.get("shot", "medium")
    target_id = shot.get("target", "scene")
    side = float(shot.get("side", 1.0) or 1.0)
    character_pos, height = _character_state(rigs, target_id)
    if target_id not in rigs:
        character_pos = SCENE_CENTER.copy()
        height = 1.0
    cx, cy = character_pos.x, character_pos.y
    squeeze = 0.78 if interior else 1.0

    if shot_type == "wide":
        look = Vector((cx * 0.4, 0.8, 2.35))
        camera = Vector((cx * 0.25, -11.5 * squeeze, 5.6))
    elif shot_type == "medium":
        look = Vector((cx, cy, 3.0 * height))
        camera = Vector((cx + side * 0.45, cy - 7.2 * squeeze, 3.9 * height))
    elif shot_type == "closeup":
        look = Vector((cx, cy, 4.05 * height))
        camera = Vector((cx + side * 0.4, cy - 4.6 * squeeze, 4.05 * height))
    elif shot_type == "reaction":
        look = Vector((cx, cy, 3.9 * height))
        camera = Vector((cx + side * 2.1, cy - 5.4 * squeeze, 4.2 * height))
    elif shot_type == "over_shoulder":
        look = Vector((0.0, -0.7, 2.9))
        camera = Vector((cx + side * 1.7, cy + 2.3, 4.15 * height))
    elif shot_type == "low_angle":
        look = Vector((cx, cy, 3.7 * height))
        camera = Vector((cx + side * 0.35, cy - 6.0 * squeeze, 0.85))
    elif shot_type == "high_angle":
        look = Vector((cx, cy, 2.45))
        camera = Vector((cx + side * 0.4, cy - 5.6 * squeeze, 9.2))
    elif shot_type == "tracking":
        look = Vector((cx, cy, 3.25 * height))
        camera = Vector((cx + side * 3.2 * squeeze, cy - 3.6, 3.6 * height))
    elif shot_type == "orbit":
        radius = 6.6 * squeeze
        angle = side * 0.62
        look = Vector((cx, cy, 3.15 * height))
        camera = Vector((cx + math.sin(angle) * radius, cy - math.cos(angle) * radius, 3.8 * height))
    else:
        look = Vector((cx, cy, 3.1 * height))
        camera = Vector((cx, cy - 6.0 * squeeze, 3.8 * height))
    return camera, look


def _apply_move(camera: Vector, look: Vector, move: str, progress: float, side: float) -> Tuple[Vector, Vector]:
    direction = look - camera
    if direction.length < 0.001:
        return camera, look
    if move == "push_in":
        camera = camera + direction * 0.12 * progress
    elif move == "pull_out":
        camera = camera - direction * 0.12 * progress
    elif move in {"pan_left", "pan_right"}:
        perp = Vector((-direction.y, direction.x, 0.0))
        if perp.length > 0.001:
            perp.normalize()
        sign = 1.0 if move == "pan_right" else -1.0
        camera = camera + perp * 1.1 * sign * progress
    elif move == "orbit":
        offset = camera - look
        angle = 1.15 * side * progress
        cos_a, sin_a = math.cos(angle), math.sin(angle)
        rotated = Vector(
            (
                offset.x * cos_a - offset.y * sin_a,
                offset.x * sin_a + offset.y * cos_a,
                offset.z,
            )
        )
        camera = look + rotated
    return camera + Vector((0.0, 0.0, 0.04 * progress)), look


def animate_camera(
    story: Dict,
    camera,
    target,
    rigs: Dict,
    scene_bounds: List[Tuple[int, int]],
    fps: int,
) -> None:
    for scene, (start_frame, end_frame) in zip(story["scenes"], scene_bounds):
        interior = scene.get("environment", "") in INTERIORS or any(
            env["id"] == scene.get("environment") and env["type"] in INTERIORS
            for env in story.get("environments", [])
        )
        total = max(1, end_frame - start_frame)
        for shot in scene.get("camera", []):
            shot_start = start_frame + int(round(float(shot.get("start", 0.0)) * fps))
            shot_end = min(
                end_frame,
                shot_start + max(1, int(round(float(shot.get("duration", 1.0)) * fps))),
            )
            shot_start = max(start_frame, min(shot_start, end_frame))
            frames = list(range(shot_start, shot_end + 1, 3))
            if frames[-1] != shot_end:
                frames.append(shot_end)
            for frame in frames:
                bpy.context.scene.frame_set(frame)
                base_camera, base_look = _shot_pose(shot, rigs, interior)
                progress = 0.0 if shot_end == shot_start else (frame - shot_start) / float(shot_end - shot_start)
                move = shot.get("move", "static")
                if move == "follow":
                    character_pos, height = _character_state(rigs, shot.get("target", "scene"))
                    base_look = Vector((character_pos.x, character_pos.y, 3.25 * height))
                    squeeze = 0.78 if interior else 1.0
                    base_camera = Vector((character_pos.x, character_pos.y - 6.6 * squeeze, 3.8 * height))
                camera_pos, look_pos = _apply_move(
                    base_camera.copy(),
                    base_look.copy(),
                    move,
                    progress,
                    float(shot.get("side", 1.0) or 1.0),
                )
                camera.location = camera_pos
                camera.keyframe_insert(data_path="location", frame=frame)
                target.location = look_pos
                target.keyframe_insert(data_path="location", frame=frame)
    bpy.context.scene.frame_set(1)

# ---------------------------------------------------------------------------
# Phase D: camera directed by the voice-first shot plan / storyboard.
# Distances are deliberately generous: even the tightest framing keeps a
# full head + shoulders in frame instead of filling the screen with a face.
# ---------------------------------------------------------------------------

FRAMING_DISTANCE = {
    "wide": 10.8,
    "medium": 7.6,
    "closeup": 5.4,
    "reaction": 7.2,
    "insert": 7.6,
    "reveal": 6.4,
    "tracking": 6.8,
    "over_shoulder": 5.8,
    "low_angle": 6.4,
    "high_angle": 7.6,
    "orbit": 7.4,
}
FRAMING_LOOK_HEIGHT = {
    "wide": 0.52,
    "medium": 0.58,
    "closeup": 0.78,
    "reaction": 0.62,
    "insert": 0.30,
    "reveal": 0.55,
    "tracking": 0.62,
    "over_shoulder": 0.66,
    "low_angle": 0.70,
    "high_angle": 0.45,
    "orbit": 0.60,
}


def _focus_point(shot, rigs, prop_roots, interior):
    camera_info = shot.get("camera") or {}
    focus_kind = camera_info.get("focus", "scene")
    focus_id = camera_info.get("focus_id", "scene")
    framing = camera_info.get("framing", "medium")
    if focus_kind == "prop" and focus_id in (prop_roots or {}):
        obj = prop_roots[focus_id]
        position = obj.location.copy()
        # Blend toward the nearest present character so an insert frames the
        # prop WITH its holder instead of a character looming behind it.
        best = None
        best_distance = None
        for character_id in shot.get("characters") or []:
            if character_id in rigs:
                char_pos, char_height = _character_state(rigs, character_id)
                distance = (char_pos - position).length
                if best_distance is None or distance < best_distance:
                    best_distance = distance
                    best = (char_pos, char_height)
        if best is not None:
            char_pos, char_height = best
            # facing returned via rig lookup by caller when needed
            position = Vector((
                position.x * 0.55 + char_pos.x * 0.45,
                position.y * 0.55 + char_pos.y * 0.45,
                2.3,
            ))
            return position, char_height
        position.z = 2.3
        return position, 1.0
    if focus_kind == "character" and focus_id in rigs:
        position, height = _character_state(rigs, focus_id)
        return position, height
    # Scene/environment focus: average the characters present in this shot.
    frame_context = shot.get("characters") or []
    positions = []
    height = 1.0
    for character_id in frame_context:
        if character_id in rigs:
            pos, h = _character_state(rigs, character_id)
            positions.append(pos)
            height = h
    if positions:
        average = positions[0].copy()
        for pos in positions[1:]:
            average += pos
        average /= len(positions)
        return Vector((average.x, average.y, 0.0)), height
    primary = (shot.get("primary_action") or {}).get("actor")
    if primary in rigs:
        return _character_state(rigs, primary)
    return SCENE_CENTER.copy(), height


def animate_camera_from_plan(camera, target, rigs, prop_roots, shot_plan, story, fps, total_frames, distance_scale=1.0):
    shots = (shot_plan or {}).get("shots", [])
    if not shots:
        raise ValueError("shot plan has no shots")
    environments = {env.get("id"): env for env in story.get("environments", [])}
    for shot_index, shot in enumerate(shots):
        start_frame = max(1, min(total_frames, 1 + int(round(float(shot.get("start", 0.0)) * fps))))
        end_frame = max(start_frame, min(total_frames, 1 + int(round(float(shot.get("end", 0.0)) * fps))))
        camera_info = shot.get("camera") or {}
        framing = camera_info.get("framing", "medium")
        move = camera_info.get("move", "static")
        distance = FRAMING_DISTANCE.get(framing, 7.2) * float(distance_scale or 1.0)
        look_fraction = FRAMING_LOOK_HEIGHT.get(framing, 0.58)
        side = 1.0 if shot_index % 2 == 0 else -1.0
        frames = list(range(start_frame, end_frame + 1, 3))
        if frames[-1] != end_frame:
            frames.append(end_frame)
        for frame in frames:
            bpy.context.scene.frame_set(frame)
            focus_pos, height = _focus_point(shot, rigs, prop_roots, False)
            look = Vector((focus_pos.x, focus_pos.y, look_fraction * 5.0 * height))
            if framing == "insert":
                look.z = 2.3
            progress = 0.0 if end_frame == start_frame else (frame - start_frame) / float(end_frame - start_frame)
            effective_distance = distance
            if move == "push_in":
                effective_distance = distance * (1.0 - 0.12 * progress)
            elif move == "pull_out":
                effective_distance = distance * (1.0 + 0.12 * progress)
            side_factor = 0.34 if framing == "tracking" else 0.5 if framing == "insert" else 0.16
            # Bias the camera toward the focus character's front quadrant so
            # faces are visible instead of backs (blend audience direction
            # with the character's facing direction, max ~55 degrees).
            facing_theta = None
            focus_rig = rigs.get(camera_info.get("focus_id"))
            if focus_rig is None:
                actor_id = (shot.get("primary_action") or {}).get("actor")
                focus_rig = rigs.get(actor_id)
            if focus_rig is not None:
                try:
                    facing_theta = float(focus_rig["root"].rotation_euler[2])
                except Exception:
                    facing_theta = None
            audience_dir = Vector((side * side_factor, -1.0, 0.0))
            if audience_dir.length > 0.001:
                audience_dir.normalize()
            if facing_theta is not None:
                front = Vector((math.sin(facing_theta), -math.cos(facing_theta), 0.0))
                perp = Vector((front.y, -front.x, 0.0))
                desired = front * 0.72 + perp * (0.62 * side)
                if desired.length > 0.001:
                    desired.normalize()
                    blended = audience_dir * 0.45 + desired * 0.75
                    if blended.length > 0.001:
                        blended.normalize()
                        audience_dir = blended
            camera_pos = Vector((
                look.x + audience_dir.x * effective_distance,
                look.y + audience_dir.y * effective_distance,
                look.z + (1.7 if framing == "wide" else 0.55 if framing in {"medium", "tracking"} else 0.25) * height,
            ))
            if move == "pan_left":
                look.x -= 0.8 * progress
            elif move == "pan_right":
                look.x += 0.8 * progress
            elif move == "orbit":
                angle = 0.35 * side * progress
                offset = camera_pos - look
                rotated = Vector((
                    offset.x * math.cos(angle) - offset.y * math.sin(angle),
                    offset.x * math.sin(angle) + offset.y * math.cos(angle),
                    offset.z,
                ))
                camera_pos = look + rotated
            camera.location = camera_pos
            camera.keyframe_insert(data_path="location", frame=frame)
            target.location = look
            target.keyframe_insert(data_path="location", frame=frame)
    bpy.context.scene.frame_set(1)

