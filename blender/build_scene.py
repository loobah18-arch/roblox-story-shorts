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

from animate import animate_character_scene, animate_character_scene_from_plan, finalise_interpolation, scene_positions  # noqa: E402
from camera import animate_camera, animate_camera_from_plan, create_camera  # noqa: E402
from environment import INTERIORS, build_environment  # noqa: E402
from props import build_props  # noqa: E402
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
    parser.add_argument("--storyboard", default="")
    parser.add_argument("--shot-plan", default="")
    parser.add_argument("--character-manifest", default="")
    parser.add_argument("--outfits", default="")
    parser.add_argument("--pants", default="")
    parser.add_argument("--still-frames", default="", help="Comma-separated frame numbers to render as stills instead of the full animation")
    parser.add_argument("--camera-distance-scale", type=float, default=1.0)
    parser.add_argument("--end-frame", type=int, default=0, help="Render only up to this frame (0 = full timeline)")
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


def configure_scene(scene, width: int, height: int, fps: int, samples: int, frames_dir: str, engine: str = "cycles"):
    if str(engine).lower().startswith("eevee"):
        try:
            scene.render.engine = "BLENDER_EEVEE_NEXT"
        except Exception:
            try:
                scene.render.engine = "BLENDER_EEVEE"
            except Exception:
                scene.render.engine = "CYCLES"
    else:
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
    if str(scene.render.engine).startswith("BLENDER_EEVEE"):
        try:
            scene.eevee.taa_render_samples = max(1, int(samples))
        except Exception:
            pass
        for _attr, _val in (("use_raytracing", True), ("use_shadows", True)):
            try:
                setattr(scene.eevee, _attr, _val)
            except Exception:
                pass
    scene.view_settings.exposure = 0.0
    scene.frame_start = 1
    scene.frame_end = max(1, int(round(float(scene.get("story_duration", 60.0)) * fps)))


SKY_MOODS = {
    "day": ("#B8D9FF", "#3378F7"),
    "sunset": ("#FFD9A0", "#7A86C8"),
    "night": ("#1B2A4A", "#0B1026"),
}


def configure_world(scene, first_colour: str):
    world = bpy.data.worlds.new("StoryWorld")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background is None:
        background = world.node_tree.nodes.new("ShaderNodeBackground")
        output = world.node_tree.nodes.get("World Output")
        world.node_tree.links.new(background.outputs["Background"], output.inputs["Surface"])
    # Sky gradient: horizon colour at/below eye level -> zenith overhead,
    # driven by world direction Z. Falls back to flat colour on any error.
    try:
        nodes = world.node_tree.nodes
        links = world.node_tree.links
        texcoord = nodes.new("ShaderNodeTexCoord")
        separate = nodes.new("ShaderNodeSeparateXYZ")
        maprange = nodes.new("ShaderNodeMapRange")
        maprange.inputs["From Min"].default_value = -0.05
        maprange.inputs["From Max"].default_value = 0.55
        maprange.inputs["To Min"].default_value = 0.0
        maprange.inputs["To Max"].default_value = 1.0
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.name = "SkyRamp"
        horizon_hex, zenith_hex = SKY_MOODS["day"]
        ramp.color_ramp.elements[0].position = 0.0
        ramp.color_ramp.elements[0].color = hex_rgba(horizon_hex)
        ramp.color_ramp.elements[1].position = 1.0
        ramp.color_ramp.elements[1].color = hex_rgba(zenith_hex)
        links.new(texcoord.outputs["Normal"], separate.inputs["Vector"])
        links.new(separate.outputs["Z"], maprange.inputs["Value"])
        links.new(maprange.outputs["Result"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], background.inputs["Color"])
    except Exception as exc:
        print(f"[world] sky gradient unavailable, using flat colour ({exc})")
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
    storyboard = load_json(args.storyboard) if args.storyboard and os.path.exists(args.storyboard) else None
    shot_plan = load_json(args.shot_plan) if args.shot_plan and os.path.exists(args.shot_plan) else None
    character_manifest = load_json(args.character_manifest) if args.character_manifest and os.path.exists(args.character_manifest) else None
    outfits = load_json(args.outfits) if args.outfits and os.path.exists(args.outfits) else {}
    pants = load_json(args.pants) if args.pants and os.path.exists(args.pants) else {}
    if character_manifest:
        manifest_by_id = {c.get("id"): c for c in character_manifest.get("characters", [])}
        for character in story.get("characters", []):
            entry = manifest_by_id.get(character.get("id"))
            if entry:
                for field in ("skin", "shirt", "pants", "hair", "hair_style", "accessory", "height"):
                    if entry.get(field) is not None:
                        character[field] = entry[field]
        print(f"[production] character manifest applied: {len(manifest_by_id)} characters")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    fps = int(args.fps)
    scene["story_duration"] = float(story["duration"])
    configure_scene(scene, args.width, args.height, fps, args.samples, args.frames_dir, engine=args.engine)

    environments_by_id = {env["id"]: env for env in story["environments"]}
    first_env = environments_by_id.get(story["scenes"][0]["environment"]) or story["environments"][0]
    world = configure_world(scene, first_env["palette"][0])

    bounds = scene_bounds(story, fps)
    total_frames = bounds[-1][1]
    if int(args.end_frame or 0) > 0:
        total_frames = min(total_frames, int(args.end_frame))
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
        rig = build_character(character, face_manifest.get(character["id"], {}), (0.0, 0.0, 0.0), outfit_texture=outfits.get(character["id"], ""), pants_texture=pants.get(character["id"], ""))
        rigs[character["id"]] = rig
        print(f"[char] {character['id']} ({character.get('name')})")

    for frame_index, (start_frame, _) in enumerate(bounds):
        present = set(story["scenes"][frame_index]["characters"])
        for character_id, rig in rigs.items():
            scale = 1.0 if character_id in present else 0.001
            rig["root"].scale = (scale, scale, scale)
            rig["root"].keyframe_insert(data_path="scale", frame=start_frame)

    # Phase D props + environment-event lighting from the storyboard.
    prop_roots = {}
    if storyboard:
        try:
            prop_roots, _prop_objects = build_props(storyboard, bounds, fps)
            print(f"[props] built {len(prop_roots)} storyboard props: {sorted(prop_roots)}")
        except Exception as exc:
            print(f"[props] WARNING storyboard prop build failed, continuing without props: {exc}")
            prop_roots = {}
        try:
            base_energy = {}
            for group in environment_groups.values():
                for light_obj in group["lights"]:
                    base_energy[id(light_obj.data)] = float(light_obj.data.energy)
            for event in storyboard.get("environment_events", []):
                if event.get("type") not in {"lights_off", "lights_on"}:
                    continue
                scene_index = int(event.get("scene", -1))
                if not (0 <= scene_index < len(bounds)):
                    continue
                group = environment_groups.get(event.get("affected"))
                if group is None:
                    continue
                factor = 0.15 if event["type"] == "lights_off" else 1.0
                frame = bounds[scene_index][0] + max(1, int(fps * 0.3))
                for light_obj in group["lights"]:
                    base = base_energy.get(id(light_obj.data), float(light_obj.data.energy))
                    light_obj.data.energy = base * factor
                    try:
                        light_obj.data.keyframe_insert(data_path="energy", frame=frame)
                    except Exception:
                        pass
            print("[env-events] storyboard light events keyed")
        except Exception as exc:
            print(f"[env-events] WARNING light-event keying failed: {exc}")

    # Acting. Phase D: storyboard blocking/actions when available; the
    # legacy story actions remain as a per-character fallback.
    board_by_index = {int(scene.get("index", -1)): scene for scene in (storyboard or {}).get("scenes", [])}
    storyboard_acting_used = False
    for scene_data, (start_frame, end_frame) in zip(story["scenes"], bounds):
        positions = scene_positions(scene_data["characters"])
        board_scene = board_by_index.get(int(scene_data.get("index", -1))) if storyboard else None
        blocking_by_character = {
            item.get("character"): item for item in (board_scene or {}).get("blocking", [])
        }
        for character_id in scene_data["characters"]:
            rig = rigs.get(character_id)
            if rig is None:
                continue
            blocking = blocking_by_character.get(character_id)
            if board_scene is not None and blocking is not None:
                try:
                    animate_character_scene_from_plan(rig, scene_data, board_scene, blocking, start_frame, end_frame, fps)
                    storyboard_acting_used = True
                    continue
                except Exception as exc:
                    print(f"[anim] WARNING storyboard acting failed for {character_id} scene {scene_data.get('index')}: {exc}")
            base = positions[character_id]
            animate_character_scene(rig, scene_data, start_frame, end_frame, fps, base)
    print(f"[anim] character animation keyed (storyboard_acting={storyboard_acting_used})")

    # Camera. Phase D: directed by the shot plan (voice-first timing) with
    # storyboard prop focus; legacy story camera shots are the fallback.
    camera, camera_target = create_camera(args.width, args.height)
    camera_plan_used = False
    plan_to_use = shot_plan
    if plan_to_use is None and storyboard:
        pseudo_shots = []
        cursor = 0.0
        for scene_data in story["scenes"]:
            scene_index = int(scene_data.get("index", 0))
            board_scene = board_by_index.get(scene_index, {})
            duration_s = float(scene_data.get("duration", 0.0))
            for intent_index, intent in enumerate(board_scene.get("camera", [])):
                share = duration_s / max(1, len(board_scene.get("camera") or [intent]))
                pseudo_shots.append({
                    "id": f"shot_s{scene_index}_{intent_index}",
                    "scene": scene_index,
                    "start": cursor + intent_index * share,
                    "end": cursor + (intent_index + 1) * share,
                    "characters": scene_data.get("characters", []),
                    "camera": {
                        "framing": intent.get("framing", "medium"),
                        "focus": intent.get("focus", "scene"),
                        "focus_id": intent.get("focus_id", "scene"),
                        "move": "push_in" if intent.get("needs_reveal") else "static",
                    },
                })
            cursor += duration_s
        plan_to_use = {"shots": pseudo_shots}
    if plan_to_use:
        try:
            animate_camera_from_plan(camera, camera_target, rigs, prop_roots, plan_to_use, story, fps, total_frames, distance_scale=float(args.camera_distance_scale or 1.0))
            camera_plan_used = True
            print(f"[camera] shot-plan camera keyed: {len(plan_to_use.get('shots', []))} shots, distance_scale={args.camera_distance_scale}")
        except Exception as exc:
            print(f"[camera] WARNING shot-plan camera failed, falling back to story camera: {exc}")
    if not camera_plan_used:
        animate_camera(story, camera, camera_target, rigs, bounds, fps)
        print("[camera] legacy story camera keyed")

    # World mood per scene: sky-ramp colours (gradient) + strength.
    background = world.node_tree.nodes.get("Background")
    sky_ramp = world.node_tree.nodes.get("SkyRamp") if world and world.node_tree else None
    for scene_data, (start_frame, _) in zip(story["scenes"], bounds):
        env = environments_by_id.get(scene_data["environment"]) or first_env
        colour = env["palette"][0]
        background.inputs[1].default_value = MOOD_STRENGTH.get(env.get("time_of_day", "day"), 0.55)
        background.inputs[1].keyframe_insert(data_path="default_value", frame=start_frame)
        if sky_ramp is not None:
            horizon_hex, zenith_hex = SKY_MOODS.get(env.get("time_of_day", "day"), SKY_MOODS["day"])
            for element, hex_colour in ((sky_ramp.color_ramp.elements[0], horizon_hex), (sky_ramp.color_ramp.elements[1], zenith_hex)):
                element.color = hex_rgba(hex_colour)
                try:
                    element.keyframe_insert(data_path="color", frame=start_frame)
                except Exception:
                    pass
        else:
            background.inputs[0].default_value = hex_rgba(colour)
            background.inputs[0].keyframe_insert(data_path="default_value", frame=start_frame)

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
        "storyboard_loaded": bool(storyboard),
        "shot_plan_shots": len((shot_plan or {}).get("shots", [])) if shot_plan else 0,
        "props_built": sorted(prop_roots.keys()),
        "outfits_used": sorted(outfits.keys()) if isinstance(outfits, dict) else [],
        "storyboard_acting_used": bool(storyboard_acting_used),
        "camera_plan_used": bool(camera_plan_used),
        "camera_distance_scale": float(args.camera_distance_scale or 1.0),
        "still_frames": args.still_frames or "",
    }
    with open(os.path.join(os.path.dirname(os.path.abspath(args.frames_dir)), "blender_render_manifest.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)

    if args.still_frames:
        still_list = [int(part) for part in str(args.still_frames).split(",") if part.strip()]
        for frame_number in still_list:
            scene.frame_set(max(1, min(total_frames, frame_number)))
            scene.render.filepath = os.path.join(args.frames_dir, f"frame_{frame_number:04d}")
            bpy.ops.render.render(write_still=True)
            print(f"[still] frame {frame_number} -> {scene.render.filepath}.png")
        print("[done] still contact-sheet frames rendered")
        return 0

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
