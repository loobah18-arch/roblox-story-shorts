"""Headless Blender entry point for the Roblox story renderer.

Usage:
    blender --background --factory-startup --python blender/build_scene.py -- \
        --story story.json --faces faces.json --frames-dir frames \
        --width 720 --height 1280 --fps 24 --samples 20 --engine cycles

All inputs are plain JSON generated outside Blender; no pydantic or Pillow is
needed inside Blender's bundled Python.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from typing import Dict, List, Tuple

import bpy

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from animate import animate_character_scene, finalise_interpolation, scene_positions  # noqa: E402
from camera import animate_camera, create_camera  # noqa: E402
from environment import INTERIORS, build_environment  # noqa: E402
from r6 import build_character, hex_rgba  # noqa: E402

MOOD_STRENGTH = {"day": 0.55, "sunset": 0.38, "night": 0.13}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    parser = argparse.ArgumentParser(description="Render a Roblox story short in Blender")
    parser.add_argument("--story", required=True)
    parser.add_argument("--faces", required=True)
    parser.add_argument("--frames-dir", required=True)
    parser.add_argument("--width", type=int, default=720)
    parser.add_argument("--height", type=int, default=1280)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--engine", default="cycles")
    parser.add_argument("--blend", default="")
    return parser.parse_args(argv)


def load_json(path: str):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def scene_bounds(story: Dict, fps: int) -> List[Tuple[int, int]]:
    bounds: List[Tuple[int, int]] = []
    cursor = 0.0
    start = 1
    for scene in story["scenes"]:
        cursor += float(scene["duration"])
        end = int(round(cursor * fps))
        bounds.append((start, end))
        start = end + 1
    return bounds


def configure_scene(scene, width: int, height: int, fps: int, samples: int, frames_dir: str):
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.055
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 4
    scene.cycles.use_denoising = True
    try:
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
    except Exception:
        pass
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.fps = fps
    scene.render.fps_base = 1.0
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 20
    scene.render.filepath = os.path.join(frames_dir, "frame_")
    scene.render.use_file_extension = True
    scene.render.use_overwrite = True
    scene.render.use_placeholder = False
    scene.render.film_transparent = False
    scene.render.use_persistent_data = True
    scene.render.use_motion_blur = False
    try:
        scene.view_settings.view_transform = "Standard"
        scene.view_settings.look = "None"
    except Exception:
        pass
    scene.view_settings.exposure = 0.0
    scene.frame_start = 1
    scene.frame_end = max(1, int(round(float(scene.get("story_duration", 60.0)) * fps)))


def configure_world(scene, first_colour: str):
    world = bpy.data.worlds.new("StoryWorld")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background is None:
        background = world.node_tree.nodes.new("ShaderNodeBackground")
        output = world.node_tree.nodes.get("World Output")
        world.node_tree.links.new(background.outputs["Background"], output.inputs["Surface"])
    background.inputs[0].default_value = hex_rgba(first_colour)
    background.inputs[1].default_value = 0.55
    return world


def key_visibility(objects: List, frame: int, visible: bool) -> None:
    for obj in objects:
        obj.hide_render = not visible
        obj.keyframe_insert(data_path="hide_render", frame=frame)


def main() -> int:
    args = parse_args()
    os.makedirs(args.frames_dir, exist_ok=True)
    story = load_json(args.story)
    face_manifest = load_json(args.faces)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fps = int(args.fps)
    scene["story_duration"] = float(story["duration"])
    configure_scene(scene, args.width, args.height, fps, args.samples, args.frames_dir)

    environments_by_id = {env["id"]: env for env in story["environments"]}
    first_env = environments_by_id.get(story["scenes"][0]["environment"]) or story["environments"][0]
    world = configure_world(scene, first_env["palette"][0])

    bounds = scene_bounds(story, fps)
    total_frames = bounds[-1][1]
    scene.frame_end = total_frames
    print(f"[scene] {len(story['scenes'])} scenes, {total_frames} frames at {fps} fps")

    # Build every unique environment once.
    environment_groups: Dict[str, Dict] = {}
    for env in story["environments"]:
        group = build_environment(env, env.get("time_of_day", "day"))
        environment_groups[env["id"]] = group
        print(f"[env] {env['id']} ({env['type']}): {len(group['geometry'])} objects, {len(group['lights'])} lights")

    # Environment + light visibility per scene cut.
    for frame_index, (start_frame, _) in enumerate(bounds):
        active_env = story["scenes"][frame_index]["environment"]
        for env_id, group in environment_groups.items():
            visible = env_id == active_env
            key_visibility(group["geometry"] + group["lights"], start_frame, visible)

    # Characters are built once and repositioned per scene.
    rigs: Dict[str, Dict] = {}
    for character in story["characters"]:
        rig = build_character(character, face_manifest.get(character["id"], {}), (0.0, 0.0, 0.0))
        rigs[character["id"]] = rig
        print(f"[char] {character['id']} ({character.get('name')})")

    for frame_index, (start_frame, _) in enumerate(bounds):
        present = set(story["scenes"][frame_index]["characters"])
        for character_id, rig in rigs.items():
            scale = 1.0 if character_id in present else 0.001
            rig["root"].scale = (scale, scale, scale)
            rig["root"].keyframe_insert(data_path="scale", frame=start_frame)

    # Acting.
    for scene_data, (start_frame, end_frame) in zip(story["scenes"], bounds):
        positions = scene_positions(scene_data["characters"])
        for character_id in scene_data["characters"]:
            rig = rigs.get(character_id)
            if rig is None:
                continue
            base = positions[character_id]
            animate_character_scene(rig, scene_data, start_frame, end_frame, fps, base)
    print("[anim] character animation keyed")

    # Camera.
    camera, camera_target = create_camera(args.width, args.height)
    animate_camera(story, camera, camera_target, rigs, bounds, fps)
    print("[camera] shot animation keyed")

    # World mood per scene.
    background = world.node_tree.nodes.get("Background")
    for scene_data, (start_frame, _) in zip(story["scenes"], bounds):
        env = environments_by_id.get(scene_data["environment"]) or first_env
        colour = env["palette"][0]
        background.inputs[0].default_value = hex_rgba(colour)
        background.inputs[1].default_value = MOOD_STRENGTH.get(env.get("time_of_day", "day"), 0.55)
        background.inputs[0].keyframe_insert(data_path="default_value", frame=start_frame)
        background.inputs[1].keyframe_insert(data_path="default_value", frame=start_frame)

    finalise_interpolation()
    # World background should snap at scene cuts, not blend across the short.
    from animate import _iter_fcurves
    for action in bpy.data.actions:
        for fcurve in _iter_fcurves(action):
            if "Background" in str(getattr(fcurve, 'data_path', '')):
                for point in fcurve.keyframe_points:
                    point.interpolation = "CONSTANT"

    scene.frame_set(1)
    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.blend))
        print(f"[blend] saved {args.blend}")

    manifest = {
        "engine": args.engine,
        "width": args.width,
        "height": args.height,
        "fps": fps,
        "samples": args.samples,
        "frame_count": total_frames,
        "duration": story["duration"],
        "blender_version": bpy.app.version_string,
        "scenes": len(story["scenes"]),
        "characters": len(story["characters"]),
        "environments": len(story["environments"]),
    }
    with open(os.path.join(os.path.dirname(os.path.abspath(args.frames_dir)), "blender_render_manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    print(f"[render] frames 1..{total_frames} -> {args.frames_dir}")
    bpy.ops.render.render(animation=True)
    print("[done] render finished")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        traceback.print_exc()
        sys.exit(1)
