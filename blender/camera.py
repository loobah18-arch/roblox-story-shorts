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
        camera = Vector((cx * 0.25, -10.6 * squeeze, 5.3))
    elif shot_type == "medium":
        look = Vector((cx, cy, 3.0 * height))
        camera = Vector((cx + side * 0.45, cy - 6.6 * squeeze, 3.9 * height))
    elif shot_type == "closeup":
        look = Vector((cx, cy, 4.32 * height))
        camera = Vector((cx + side * 0.4, cy - 2.55 * squeeze, 4.32 * height))
    elif shot_type == "reaction":
        look = Vector((cx, cy, 3.9 * height))
        camera = Vector((cx + side * 2.1, cy - 4.1 * squeeze, 4.2 * height))
    elif shot_type == "over_shoulder":
        look = Vector((0.0, -0.7, 2.9))
        camera = Vector((cx + side * 1.7, cy + 2.3, 4.15 * height))
    elif shot_type == "low_angle":
        look = Vector((cx, cy, 3.7 * height))
        camera = Vector((cx + side * 0.35, cy - 5.4 * squeeze, 0.85))
    elif shot_type == "high_angle":
        look = Vector((cx, cy, 2.45))
        camera = Vector((cx + side * 0.4, cy - 5.0 * squeeze, 9.2))
    elif shot_type == "tracking":
        look = Vector((cx, cy, 3.25 * height))
        camera = Vector((cx + side * 5.5 * squeeze, cy - 2.2, 3.6 * height))
    elif shot_type == "orbit":
        radius = 5.8 * squeeze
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
        camera = camera + direction * 0.24 * progress
    elif move == "pull_out":
        camera = camera - direction * 0.22 * progress
    elif move in {"pan_left", "pan_right"}:
        perp = Vector((-direction.y, direction.x, 0.0))
        if perp.length > 0.001:
            perp.normalize()
        sign = 1.0 if move == "pan_right" else -1.0
        camera = camera + perp * 2.1 * sign * progress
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
                    base_camera = Vector((character_pos.x, character_pos.y - 5.8 * squeeze, 3.8 * height))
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
