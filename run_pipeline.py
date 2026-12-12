#!/usr/bin/env python3
"""End-to-end Roblox story short generator.

Stages:
1. story      - generate/validate story.json
2. faces      - render procedural face PNGs
3. voice      - synthesize narration/dialogue and retime scenes
4. subtitles  - build ASS from real/estimated word timings
5. audio      - generate SFX/music and mix the final bed
6. render     - render frames with Blender (headless)
7. assemble   - burn subtitles + mux audio into final_short.mp4
8. qc         - ffprobe/ffmpeg quality checks

The pipeline is designed to be honest: if Blender is unavailable or rendering
fails, it reports that failure instead of claiming a finished video.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.assemble_video import assemble, generate_cover, mix_audio, render_video
from src.config import PipelineConfig
from src.face_generator import generate_all_faces, generate_all_outfits, generate_all_pants, generate_contact_sheet
from src.models import Story
from src.multimodal_analysis import analyze_reference, render_style_brief_markdown
from src.quality_control import run_quality_checks, write_quality_report
from src.sfx_generator import generate_all_sfx, generate_music_for_story
from src.story_generator import generate_story
from src.storyboard import StoryboardContractError, generate_storyboard
from src.hyperframes_stage import apply_hyperframes, hyperframes_available, mux_audio
from src.threejs_stage import build_project as build_threejs_project
from src.threejs_stage import render_threejs
from src.production import (
    build_audio_timeline,
    build_character_manifest,
    build_shot_plan,
    normalize_voice_timing,
    representative_shot_frames,
)
from src.storyboard_models import Storyboard
from src.subtitle_generator import generate_ass
from src.utils import ensure_ffmpeg, find_font, json_dump, json_load, setup_logging, utc_now, which
from src.voice_and_timing import synthesize_story_voice
from src.visual_qc import analyze_frame_paths, build_contact_sheet, evaluate_categories, motion_report_for_video
from src.youtube_upload import build_upload_metadata
from src.youtube_upload import upload_video as youtube_upload


STAGES = ["story", "storyboard", "faces", "voice", "subtitles", "audio", "render", "assemble", "qc", "all"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a 3D Roblox story short")
    parser.add_argument("--topic", default=os.environ.get("TOPIC", "random"), help="Story topic or 'random'")
    parser.add_argument("--mode", default=os.environ.get("MODE", "preview"), choices=["preview", "final", "gate"])
    parser.add_argument("--duration", type=int, default=int(os.environ.get("DURATION", "30")))
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--output-dir", default=os.environ.get("OUTPUT_DIR", "output"))
    parser.add_argument("--stage", default=os.environ.get("STAGE", "all"), choices=STAGES)
    parser.add_argument("--skip-render", action="store_true", help="Run everything except Blender render")
    parser.add_argument("--skip-assemble", action="store_true", help="Run up to audio/subtitles and stop before ffmpeg assembly")
    parser.add_argument("--reference-url", default=os.environ.get("REFERENCE_URL", "https://youtu.be/IJT0jXZidkY"))
    parser.add_argument("--analyze-reference", action="store_true")
    parser.add_argument("--allow-network", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--strict-qc", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Generate story/assets/timing only; do not render or assemble")
    parser.add_argument("--upload", default=os.environ.get("YOUTUBE_UPLOAD", "none"), choices=["none", "unlisted", "private", "public"], help="YouTube privacy if uploading after QC (default: none). Credentials come from YOUTUBE_* env vars; never from flags.")
    parser.add_argument("--no-contact-gate", action="store_true", help="Skip the pre-render contact-sheet visual gate")
    parser.add_argument("--hyperframes", default=os.environ.get("HYPERFRAMES", "none"), choices=["none", "full"], help="Render code-generated caption/title overlays with HyperFrames over the Blender footage (ASS burn becomes fallback)")
    parser.add_argument("--preview-seconds", type=int, default=0, help="Testing only: render/assemble just the first N seconds (0 = full)")
    parser.add_argument("--engine", default=os.environ.get("ENGINE", "blender"), choices=["blender", "threejs"], help="3D renderer: Blender (default) or code-only Three.js via HyperFrames")
    return parser.parse_args()


def _load_story(path: Path) -> Story:
    return Story.load(path)


def _write_manifest(path: Path, manifest: Dict[str, Any]) -> None:
    manifest["updated_utc"] = utc_now()
    json_dump(manifest, path)


def _run_blender(
    *,
    config: PipelineConfig,
    story_path: Path,
    faces_manifest_path: Path,
    frames_dir: Path,
    log_file: Path,
    storyboard_path: Optional[Path] = None,
    shot_plan_path: Optional[Path] = None,
    character_manifest_path: Optional[Path] = None,
    outfits_path: Optional[Path] = None,
    pants_path: Optional[Path] = None,
    still_frames: Optional[List[int]] = None,
    end_frame: Optional[int] = None,
    camera_distance_scale: float = 1.0,
    width: Optional[int] = None,
    height: Optional[int] = None,
    samples: Optional[int] = None,
    fps: Optional[int] = None,
    engine: Optional[str] = None,
) -> Dict[str, Any]:
    blender = which(config.blender_bin) or shutil.which("blender")
    if not blender:
        raise FileNotFoundError(
            "Blender is not installed. Install Blender 3.6+ or run this pipeline on GitHub Actions."
        )
    frames_dir.mkdir(parents=True, exist_ok=True)
    script = PROJECT_ROOT / "blender" / "build_scene.py"
    command = [
        blender,
        "--background",
        "--factory-startup",
        "--python",
        str(script),
        "--",
        "--story",
        str(story_path),
        "--faces",
        str(faces_manifest_path),
        "--frames-dir",
        str(frames_dir),
        "--width",
        str(width or config.render.width),
        "--height",
        str(height or config.render.height),
        "--fps",
        str(fps or config.render.fps),
        "--samples",
        str(samples if samples is not None else config.render.samples),
        "--engine",
        engine or config.render.engine,
    ]
    if storyboard_path is not None and Path(storyboard_path).exists():
        command.extend(["--storyboard", str(storyboard_path)])
    if shot_plan_path is not None and Path(shot_plan_path).exists():
        command.extend(["--shot-plan", str(shot_plan_path)])
    if character_manifest_path is not None and Path(character_manifest_path).exists():
        command.extend(["--character-manifest", str(character_manifest_path)])
    if outfits_path is not None and Path(outfits_path).exists():
        command.extend(["--outfits", str(outfits_path)])
    if pants_path is not None and Path(pants_path).exists():
        command.extend(["--pants", str(pants_path)])
    if float(camera_distance_scale or 1.0) != 1.0:
        command.extend(["--camera-distance-scale", str(camera_distance_scale)])
    if still_frames:
        command.extend(["--still-frames", ",".join(str(int(frame)) for frame in still_frames)])
    if end_frame:
        command.extend(["--end-frame", str(int(end_frame))])
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with open(log_file, "w", encoding="utf-8") as handle:
        handle.write("$ " + " ".join(command) + "\n\n")
        handle.flush()
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert process.stdout is not None
        for line in process.stdout:
            sys.stdout.write(line)
            handle.write(line)
        return_code = process.wait()
    if return_code != 0:
        raise RuntimeError(f"Blender render failed with exit code {return_code}. See {log_file}")

    frames = sorted(frames_dir.glob("frame_*.png"))
    frames = [frame for frame in frames if frame.stat().st_size > 0]
    info: Dict[str, Any] = {
        "blender": blender,
        "command": command,
        "frame_count": len(frames),
        "frames_dir": str(frames_dir),
        "log": str(log_file),
        "still_frames": still_frames or [],
        "camera_distance_scale": camera_distance_scale,
    }
    blender_manifest_path = frames_dir.parent / "blender_render_manifest.json"
    if blender_manifest_path.exists():
        try:
            blender_manifest = json_load(blender_manifest_path)
            for key in (
                "storyboard_loaded",
                "shot_plan_shots",
                "props_built",
                "storyboard_acting_used",
                "camera_plan_used",
                "width",
                "height",
                "fps",
                "samples",
                "engine",
            ):
                if key in blender_manifest:
                    info[key] = blender_manifest[key]
        except Exception:
            pass
    return info


def _shot_labels_for_frames(shot_plan: Dict[str, Any], fps: int, frames: List[int]) -> List[str]:
    shots = shot_plan.get("shots", []) if shot_plan else []
    labels: List[str] = []
    for frame in frames:
        moment = frame / float(fps) if fps else 0.0
        match = next(
            (shot for shot in shots if float(shot.get("start", 0.0)) <= moment <= float(shot.get("end", 0.0))),
            shots[-1] if shots else {},
        )
        labels.append(f"{match.get('id', 'shot')} {moment:.1f}s")
    return labels


def _run_contact_gate(
    *,
    config: PipelineConfig,
    story_path: Path,
    faces_manifest_path: Path,
    storyboard_path: Path,
    shot_plan_path: Path,
    character_manifest_path: Path,
    shot_plan: Dict[str, Any],
    logger,
    preview_seconds: int = 0,
) -> Dict[str, Any]:
    """Render representative stills, build a contact sheet and judge pixels.

    This is the mandatory Phase D production gate: it runs BEFORE the full
    render. A first failure triggers one bounded repair retry with the camera
    pulled back (distance scale 1.35); a second failure stops production.
    """
    frames = representative_shot_frames(shot_plan, config.render.fps, max_frames=28)
    if preview_seconds:
        frames = [f for f in frames if f <= int(preview_seconds * config.render.fps)] or frames[:5]
    if not frames:
        raise RuntimeError("contact-sheet gate: shot plan produced no representative frames")
    gate_dir = config.build_dir / "contact_sheet_frames"
    gate_dir.mkdir(parents=True, exist_ok=True)
    gate_w = min(config.render.width, 360)
    gate_h = int(round(gate_w * 16 / 9))
    gate_samples = 3 if config.render.mode == "final" else 2
    labels = _shot_labels_for_frames(shot_plan, config.render.fps, frames)
    attempts: List[Dict[str, Any]] = []
    last_result: Dict[str, Any] = {}
    for attempt, distance_scale in enumerate((1.0, 1.35, 1.7), start=1):
        for old in gate_dir.glob("frame_*.png"):
            old.unlink()
        _run_blender(
            config=config,
            story_path=story_path,
            faces_manifest_path=faces_manifest_path,
            frames_dir=gate_dir,
            log_file=config.build_dir / "logs" / f"blender_contact_gate_{attempt}.log",
            storyboard_path=storyboard_path,
            shot_plan_path=shot_plan_path,
            character_manifest_path=character_manifest_path,
            still_frames=frames,
            outfits_path=config.build_dir / "outfits.json",
            pants_path=config.build_dir / "pants.json",
            camera_distance_scale=distance_scale,
            width=gate_w,
            height=gate_h,
            samples=gate_samples,
        )
        frame_paths = [gate_dir / f"frame_{frame:04d}.png" for frame in frames]
        frame_paths = [path for path in frame_paths if path.exists() and path.stat().st_size > 0]
        if len(frame_paths) < max(1, int(len(frames) * 0.8)):
            raise RuntimeError(
                f"contact-sheet gate rendered only {len(frame_paths)}/{len(frames)} stills"
            )
        sheet_path = config.build_dir / "contact_sheet.jpg"
        build_contact_sheet(frame_paths, sheet_path, labels)
        analysis = analyze_frame_paths(frame_paths, labels)
        last_result = {
            "attempt": attempt,
            "camera_distance_scale": distance_scale,
            "passed": bool(analysis["passed"]),
            "issues": analysis["issues"],
            "warnings": analysis["warnings"],
            "extreme_closeup_count": analysis["extreme_closeup_count"],
            "frame_count": analysis["frame_count"],
            "contact_sheet": str(sheet_path),
        }
        attempts.append(last_result)
        json_dump(analysis, config.build_dir / "visual_qc_gate.json")
        logger.info(
            "Contact-sheet gate attempt %s (scale %.2f): passed=%s extreme=%s issues=%s",
            attempt, distance_scale, analysis["passed"], analysis["extreme_closeup_count"], analysis["issues"],
        )
        if analysis["passed"]:
            shutil.copy2(sheet_path, config.output_dir / "contact_sheet.jpg")
            return {
                "status": "pass",
                "attempts": attempts,
                "passed": True,
                "contact_sheet": str(sheet_path),
                "gate_frames_dir": str(gate_dir),
            }
    sheet_path = config.build_dir / "contact_sheet.jpg"
    if sheet_path.exists():
        shutil.copy2(sheet_path, config.output_dir / "contact_sheet.jpg")
    raise RuntimeError(
        "contact-sheet gate failed after repair retries: " + "; ".join(last_result.get("issues", []))
    )


def _expected_frame_count(duration: float, fps: int) -> int:
    return max(1, int(round(duration * fps)))


def main() -> int:
    args = parse_args()
    config = PipelineConfig.build(
        mode=args.mode,
        output_dir=args.output_dir,
        topic=args.topic,
        duration=args.duration,
        seed=args.seed,
    )
    if args.strict_qc is not None:
        config.qc.strict = bool(args.strict_qc)
    config.ensure_dirs()

    log_file = config.build_dir / "logs" / "pipeline.log"
    logger = setup_logging(log_file, config.log_level)
    ensure_ffmpeg()

    manifest_path = config.build_dir / "manifest.json"
    manifest: Dict[str, Any] = {
        "started_utc": utc_now(),
        "topic": args.topic,
        "mode": args.mode,
        "target_duration": config.target_duration,
        "seed": config.seed,
        "output_dir": str(config.output_dir),
        "build_dir": str(config.build_dir),
        "render": {
            "width": config.render.width,
            "height": config.render.height,
            "fps": config.render.fps,
            "samples": config.render.samples,
            "engine": config.render.engine,
        },
        "stages": {},
        "status": "running",
    }
    _write_manifest(manifest_path, manifest)

    logger.info("Roblox story pipeline starting")
    logger.info("mode=%s topic=%r duration=%ss output=%s", args.mode, args.topic, config.target_duration, config.output_dir)

    try:
        if args.analyze_reference:
            reference_report = analyze_reference(args.reference_url, output_path=config.build_dir / "reference_analysis.json")
            (config.build_dir / "reference_style_brief.md").write_text(render_style_brief_markdown(reference_report), encoding="utf-8")
            manifest["reference_analysis"] = {
                "url": args.reference_url,
                "report": str(config.build_dir / "reference_analysis.json"),
            }
            _write_manifest(manifest_path, manifest)

        # 1) Story
        story_path = config.build_dir / "story.json"
        if args.stage in {"all", "story"} or not story_path.exists():
            result = generate_story(
                topic=args.topic,
                target_duration=config.target_duration,
                seed=args.seed,
                config=config,
                allow_network=args.allow_network,
                save_debug_payload=config.build_dir / "story_provider_payload.json",
            )
            story = result.story
            story.save(story_path)
            manifest["stages"]["story"] = {
                "status": "ok",
                "provider": result.provider,
                "title": story.title,
                "duration": story.duration,
                "path": str(story_path),
            }
            manifest["story_title"] = story.title
            manifest["story_provider"] = result.provider
            _write_manifest(manifest_path, manifest)
            logger.info("Story ready: %s (%s, %.1fs)", story.title, result.provider, story.duration)
        else:
            story = _load_story(story_path)
            logger.info("Reusing story: %s", story_path)

        # 2) Faces
        faces_manifest_path = config.build_dir / "faces.json"
        if args.stage in {"all", "faces"} or not faces_manifest_path.exists():
            face_manifest = generate_all_faces(story.characters, config.build_dir / "faces")
            serialised = {
                character_id: {expression: str(path) for expression, path in expressions.items()}
                for character_id, expressions in face_manifest.items()
            }
            json_dump(serialised, faces_manifest_path)
            outfit_manifest = generate_all_outfits(story.characters, config.build_dir / "outfits")
            outfits_path = config.build_dir / "outfits.json"
            json_dump({cid: str(path) for cid, path in outfit_manifest.items()}, outfits_path)
            pants_manifest = generate_all_pants(story.characters, config.build_dir / "pants")
            pants_path = config.build_dir / "pants.json"
            json_dump({cid: str(path) for cid, path in pants_manifest.items()}, pants_path)
            cover_sheet = generate_contact_sheet(story.characters[0], config.build_dir / "face_sheet.png")
            manifest["stages"]["faces"] = {
                "status": "ok",
                "count": sum(len(v) for v in face_manifest.values()),
                "path": str(faces_manifest_path),
                "contact_sheet": str(cover_sheet),
                "outfits": str(outfits_path),
                "outfit_count": len(outfit_manifest),
            }
            _write_manifest(manifest_path, manifest)
            logger.info("Faces ready: %s files", manifest["stages"]["faces"]["count"])
        else:
            serialised = json_load(faces_manifest_path)
            logger.info("Reusing faces: %s", faces_manifest_path)

        # 3) Voice + timing
        voice_manifest_path = config.build_dir / "voice_manifest.json"
        words_path = config.build_dir / "words.json"
        if args.stage in {"all", "voice"} or not voice_manifest_path.exists() or not words_path.exists():
            voice_result = synthesize_story_voice(story, config.build_dir, config)
            story = voice_result.story
            story.save(story_path)
            manifest["stages"]["voice"] = {
                "status": "ok",
                "provider": voice_result.provider,
                "verified": voice_result.verified,
                "verified_ratio": voice_result.words.get("verified_ratio", 0.0),
                "word_count": voice_result.words.get("word_count", 0),
                "duration": story.duration,
                "manifest": str(voice_manifest_path),
                "words": str(words_path),
            }
            _write_manifest(manifest_path, manifest)
            logger.info("Voice ready: provider=%s verified_ratio=%.2f duration=%.2fs", voice_result.provider, voice_result.words.get("verified_ratio", 0.0), story.duration)
        else:
            voice_manifest = json_load(voice_manifest_path)
            words = json_load(words_path)
            voice_result = None
            logger.info("Reusing voice manifest: %s", voice_manifest_path)

        voice_manifest = json_load(voice_manifest_path)
        words = json_load(words_path)

        # 3b) Storyboard (Phase C). Generated after voice retiming so action
        # timings match the durations the renderer will actually use.
        storyboard_path = config.build_dir / "storyboard.json"
        if args.stage in {"all", "storyboard"} or not storyboard_path.exists():
            try:
                board_result = generate_storyboard(story)
            except StoryboardContractError as exc:
                raise RuntimeError(f"Phase C storyboard rejected the story: {exc}") from exc
            storyboard = board_result.storyboard
            json_dump(storyboard.dict(), storyboard_path)
            shutil.copy2(storyboard_path, config.output_dir / "storyboard.json")
            manifest["stages"]["storyboard"] = {
                "status": "ok",
                "generator": board_result.generator,
                "attempts": board_result.attempts,
                "scenes": len(storyboard.scenes),
                "props": len(storyboard.props),
                "environment_events": len(storyboard.environment_events),
                "twist_clues": len(storyboard.twist_clues),
                "passed": board_result.report.passed,
                "warnings": board_result.report.warnings,
                "path": str(storyboard_path),
            }
            _write_manifest(manifest_path, manifest)
            logger.info(
                "Storyboard ready: %s scenes, %s props, %s events (%s, attempt %s)",
                len(storyboard.scenes),
                len(storyboard.props),
                len(storyboard.environment_events),
                board_result.generator,
                board_result.attempts,
            )
        else:
            storyboard = Storyboard.parse_obj(json_load(storyboard_path))
            logger.info("Reusing storyboard: %s", storyboard_path)

        # 3c) Phase D production planning: voice-first shot plan, character
        # manifest, normalised voice timing and the audio timeline. These
        # artifacts are consumed by Blender (camera/acting/props), the audio
        # mixer and QC/upload below.
        shot_plan_path = config.build_dir / "shot_plan.json"
        audio_timeline_path = config.build_dir / "audio_timeline.json"
        character_manifest_path = config.build_dir / "character_manifest.json"
        voice_timing_path = config.build_dir / "voice_timing.json"
        if args.stage in {"all", "storyboard"} or not shot_plan_path.exists():
            character_manifest = build_character_manifest(story)
            voice_timing = normalize_voice_timing(words, story)
            shot_plan = build_shot_plan(story, words, storyboard)
            audio_timeline = build_audio_timeline(story, words, storyboard, shot_plan)
            json_dump(character_manifest, character_manifest_path)
            json_dump(voice_timing, voice_timing_path)
            json_dump(shot_plan, shot_plan_path)
            json_dump(audio_timeline, audio_timeline_path)
            for _source in (shot_plan_path, audio_timeline_path, character_manifest_path, voice_timing_path):
                shutil.copy2(_source, config.output_dir / _source.name)
            manifest["stages"]["production_plan"] = {
                "status": "ok",
                "shots": len(shot_plan.get("shots", [])),
                "characters": len(character_manifest.get("characters", [])),
                "music_segments": len(audio_timeline.get("music_segments", [])),
                "sfx_events": len(audio_timeline.get("sfx_events", [])),
                "shot_plan": str(shot_plan_path),
                "audio_timeline": str(audio_timeline_path),
                "character_manifest": str(character_manifest_path),
                "voice_timing": str(voice_timing_path),
            }
            _write_manifest(manifest_path, manifest)
            logger.info(
                "Production plan ready: %s shots, %s music segments, %s SFX events",
                len(shot_plan.get("shots", [])),
                len(audio_timeline.get("music_segments", [])),
                len(audio_timeline.get("sfx_events", [])),
            )
        else:
            shot_plan = json_load(shot_plan_path)
            audio_timeline = json_load(audio_timeline_path) if audio_timeline_path.exists() else {}
            character_manifest = json_load(character_manifest_path) if character_manifest_path.exists() else {}
            voice_timing = json_load(voice_timing_path) if voice_timing_path.exists() else words
            logger.info("Reusing production plan: %s", shot_plan_path)

        # 4) Subtitles
        ass_path = config.build_dir / "subtitles.ass"
        if args.stage in {"all", "subtitles"} or not ass_path.exists():
            ass_result = generate_ass(
                words.get("words", []),
                ass_path,
                config.subtitles,
                config.render.width,
                config.render.height,
                story.duration,
                keywords=story.keywords,
                title=story.title,
                verified_ratio=float(words.get("verified_ratio", 0.0)),
                assets_fonts=config.assets_dir / "fonts",
            )
            manifest["stages"]["subtitles"] = {
                "status": "ok",
                "captions": len(ass_result.captions),
                "font": ass_result.font_name,
                "font_path": str(ass_result.font_path) if ass_result.font_path else None,
                "path": str(ass_path),
            }
            _write_manifest(manifest_path, manifest)
        else:
            ass_result = None
            logger.info("Reusing subtitles: %s", ass_path)

        # 5) Audio bed assets (music/SFX pre-generation). Final mix happens at assemble.
        music_path = config.build_dir / "music.wav"
        if args.stage in {"all", "audio"} or not music_path.exists():
            sfx_paths = generate_all_sfx(config.assets_dir / "sound_effects")
            generate_music_for_story(story.story_archetype, story.duration + 1.0, music_path, seed=story.seed)
            manifest["stages"]["audio_assets"] = {
                "status": "ok",
                "music": str(music_path),
                "sfx_count": len(sfx_paths),
            }
            _write_manifest(manifest_path, manifest)
            logger.info("Audio assets ready: %s sfx, music=%s", len(sfx_paths), music_path)
        else:
            logger.info("Reusing music: %s", music_path)

        # dry-run stops here.
        if args.dry_run or args.stage in {"story", "storyboard", "faces", "voice", "subtitles", "audio"}:
            manifest["status"] = "ok"
            manifest["finished_utc"] = utc_now()
            _write_manifest(manifest_path, manifest)
            logger.info("Dry run / stage complete. Manifest: %s", manifest_path)
            return 0

        # 6) Render
        frames_dir = config.build_dir / "render" / "frames"
        render_manifest_path = config.build_dir / "render_manifest.json"
        effective_duration = float(args.preview_seconds) if args.preview_seconds else float(story.duration)
        expected_frames = _expected_frame_count(effective_duration, config.render.fps)
        existing_frames = [p for p in sorted(frames_dir.glob("frame_*.png")) if p.stat().st_size > 0]
        needs_render = args.stage in {"all", "render"} or len(existing_frames) < max(1, expected_frames - 2)
        if args.skip_render:
            manifest["stages"]["render"] = {"status": "skipped", "reason": "--skip-render"}
            _write_manifest(manifest_path, manifest)
        elif needs_render:
            if getattr(args, "engine", "blender") == "threejs":
                if not hyperframes_available():
                    raise RuntimeError("threejs engine requires node/npx (install Node 22 in CI)")
                tj_summary = build_threejs_project(
                    config.build_dir / "threejs",
                    story=story.dict(),
                    storyboard=storyboard.dict() if storyboard else {},
                    shot_plan=shot_plan or {},
                    words_payload=words or {},
                    character_manifest=character_manifest if character_manifest else None,
                    width=config.render.width,
                    height=config.render.height,
                    fps=config.render.fps,
                    duration_override=effective_duration if args.preview_seconds else None,
                )
                hf_video = config.build_dir / "threejs_render.mp4"
                render_threejs(config.build_dir / "threejs", hf_video, fps=config.render.fps)
                frames_dir.mkdir(parents=True, exist_ok=True)
                for old_frame in frames_dir.glob("frame_*.png"):
                    old_frame.unlink()
                subprocess.run(
                    ["ffmpeg", "-y", "-v", "error", "-i", str(hf_video), str(frames_dir / "frame_%04d.png")],
                    check=True, timeout=1200,
                )
                extracted = [p for p in sorted(frames_dir.glob("frame_*.png")) if p.stat().st_size > 0]
                render_info = {
                    "status": "ok",
                    "engine": "threejs",
                    "threejs_video": str(hf_video),
                    "frame_count": len(extracted),
                    "expected_frames": expected_frames,
                    "frames_dir": str(frames_dir),
                    **tj_summary,
                }
                json_dump(render_info, render_manifest_path)
                manifest["stages"]["render"] = render_info
                _write_manifest(manifest_path, manifest)
                logger.info("Three.js render complete: %s frames (%s captions)", len(extracted), tj_summary.get("captions"))
            else:
                if not args.no_contact_gate and shot_plan:
                    gate_result = _run_contact_gate(
                        config=config,
                        story_path=story_path,
                        faces_manifest_path=faces_manifest_path,
                        storyboard_path=storyboard_path,
                        shot_plan_path=shot_plan_path,
                        character_manifest_path=character_manifest_path,
                        shot_plan=shot_plan,
                        logger=logger,
                        preview_seconds=int(args.preview_seconds or 0),
                    )
                    manifest["stages"]["contact_sheet_gate"] = gate_result
                    _write_manifest(manifest_path, manifest)
                    if config.render.mode == "gate":
                        manifest["status"] = "ok"
                        manifest["finished_utc"] = utc_now()
                        _write_manifest(manifest_path, manifest)
                        logger.info("Gate-only mode complete (contact sheet + visual QC). Manifest: %s", manifest_path)
                        return 0
                render_info = _run_blender(
                    config=config,
                    story_path=story_path,
                    faces_manifest_path=faces_manifest_path,
                    frames_dir=frames_dir,
                    log_file=config.build_dir / "logs" / "blender.log",
                    storyboard_path=storyboard_path,
                    shot_plan_path=shot_plan_path,
                    character_manifest_path=character_manifest_path,
                    outfits_path=config.build_dir / "outfits.json",
                    pants_path=config.build_dir / "pants.json",
                    end_frame=int(effective_duration * config.render.fps) if args.preview_seconds else None,
                    engine="eevee" if args.preview_seconds else None,
                )
                render_info["status"] = "ok"
                render_info["expected_frames"] = expected_frames
                json_dump(render_info, render_manifest_path)
                manifest["stages"]["render"] = render_info
                _write_manifest(manifest_path, manifest)
                logger.info("Render complete: %s frames", render_info["frame_count"])
        else:
            manifest["stages"]["render"] = {
                "status": "reused",
                "frame_count": len(existing_frames),
                "frames_dir": str(frames_dir),
            }
            _write_manifest(manifest_path, manifest)
            logger.info("Reusing rendered frames: %s", len(existing_frames))

        if args.skip_assemble or args.stage == "render":
            manifest["status"] = "ok"
            manifest["finished_utc"] = utc_now()
            _write_manifest(manifest_path, manifest)
            return 0

        # 7) Assemble
        video_path = config.output_dir / "final_short.mp4"
        cover_path = config.output_dir / "cover.png"
        needs_assemble = args.stage in {"all", "assemble"} or not video_path.exists()
        if needs_assemble:
            if getattr(args, "engine", "blender") == "threejs":
                audio_report = mix_audio(
                    story, voice_manifest, config.build_dir, config,
                    audio_timeline=audio_timeline if audio_timeline else None,
                    duration_override=effective_duration if args.preview_seconds else None,
                )
                hf_video_path = Path(manifest["stages"]["render"].get("threejs_video", ""))
                tmp_muxed = config.build_dir / "threejs_muxed.mp4"
                mux_audio(hf_video_path, Path(audio_report["path"]), tmp_muxed, encode_audio=True)
                shutil.copy2(tmp_muxed, video_path)
                frame_list = [p for p in sorted(frames_dir.glob("frame_*.png")) if p.stat().st_size > 0]
                cover_frame = frame_list[min(len(frame_list) - 1, max(0, int(effective_duration * 0.16 * config.render.fps)))] if frame_list else cover_path
                if frame_list:
                    generate_cover(cover_frame, story, cover_path, config, width=720, height=1280)
                result = {
                    "video": str(video_path),
                    "cover": str(cover_path),
                    "audio": audio_report,
                    "frame_count": len(frame_list),
                    "fps": config.render.fps,
                    "width": config.render.width,
                    "height": config.render.height,
                }
                manifest["stages"]["assemble"] = {"status": "ok", **result}
                _write_manifest(manifest_path, manifest)
                logger.info("Assembled (threejs): %s", result["video"])
            else:
                # Use the subtitle file on disk (works for reuse flows too).
                class _Ass:
                    path = ass_path

                hf_requested = bool(getattr(args, "hyperframes", "none") == "full")
                hf_available = hyperframes_available()
                hf_enabled = hf_requested and hf_available
                result = assemble(
                    story=story,
                    build_dir=config.build_dir,
                    output_dir=config.output_dir,
                    voice_manifest=voice_manifest,
                    ass_result=_Ass(),
                    config=config,
                    audio_timeline=audio_timeline if audio_timeline else None,
                    burn_subtitles=not hf_enabled,
                    duration_override=effective_duration if args.preview_seconds else None,
                )
                if hf_requested and not hf_available:
                    manifest["stages"]["hyperframes"] = {"status": "unavailable_fallback_ass", "reason": "node/npx not found"}
                    logger.warning("HyperFrames requested but node/npx unavailable; using ASS captions")
                elif hf_enabled:
                    try:
                        hf_result = apply_hyperframes(
                            project_dir=config.build_dir / "hyperframes",
                            source_video=config.output_dir / "final_short.mp4",
                            final_video=config.output_dir / "final_short.mp4",
                            story=story.dict(),
                            storyboard=storyboard.dict() if storyboard else {},
                            words_payload=words or {},
                            shot_plan=shot_plan if shot_plan else None,
                            width=config.render.width,
                            height=config.render.height,
                            fps=config.render.fps,
                            duration_override=effective_duration if args.preview_seconds else None,
                        )
                        manifest["stages"]["hyperframes"] = {"status": "ok", **hf_result}
                        logger.info("HyperFrames overlays applied: %s captions, %s chips", hf_result.get("captions"), hf_result.get("prop_chips"))
                    except Exception as hf_exc:
                        logger.warning("HyperFrames stage failed (%s); falling back to ASS assembly", hf_exc)
                        manifest["stages"]["hyperframes"] = {"status": "fallback_ass", "error": str(hf_exc)[:300]}
                        result = assemble(
                            story=story,
                            build_dir=config.build_dir,
                            output_dir=config.output_dir,
                            voice_manifest=voice_manifest,
                            ass_result=_Ass(),
                            config=config,
                            audio_timeline=audio_timeline if audio_timeline else None,
                            burn_subtitles=True,
                            duration_override=effective_duration if args.preview_seconds else None,
                        )
                manifest["stages"]["assemble"] = {"status": "ok", **result}
            _write_manifest(manifest_path, manifest)
            logger.info("Assembled: %s", result["video"])
        else:
            logger.info("Reusing assembled video: %s", video_path)

        # 8) QC
        report = run_quality_checks(
            video_path,
            settings=config.qc,
            expected_duration=effective_duration,
            expected_width=config.render.width,
            expected_height=config.render.height,
            expected_fps=config.render.fps,
        )
        # Phase D visual QC: contact sheet from representative full-render
        # frames + categorised report (technical/visual/story/audio/captions).
        try:
            gate_frames_dir = config.build_dir / "contact_sheet_frames"
            selected = representative_shot_frames(shot_plan, config.render.fps, max_frames=28) if shot_plan else []
            selected_paths = [frames_dir / f"frame_{frame:04d}.png" for frame in selected]
            selected_paths = [path for path in selected_paths if path.exists() and path.stat().st_size > 0]
            labels = _shot_labels_for_frames(shot_plan, config.render.fps, selected) if shot_plan else []
            if selected_paths:
                sheet_out = config.output_dir / "contact_sheet.jpg"
                build_contact_sheet(selected_paths, sheet_out, labels)
                visual_analysis = analyze_frame_paths(selected_paths, labels)
            elif (config.build_dir / "contact_sheet.jpg").exists():
                sheet_out = config.output_dir / "contact_sheet.jpg"
                shutil.copy2(config.build_dir / "contact_sheet.jpg", sheet_out)
                gate_paths = sorted(gate_frames_dir.glob("frame_*.png"))
                visual_analysis = analyze_frame_paths(gate_paths, labels) if gate_paths else {"passed": True, "issues": [], "warnings": [], "frames": [], "frame_count": 0}
            else:
                sheet_out = config.output_dir / "contact_sheet.jpg"
                visual_analysis = {"passed": True, "issues": [], "warnings": [], "frames": [], "frame_count": 0}
            motion_analysis = None
            if shot_plan:
                try:
                    motion_analysis = motion_report_for_video(
                        video_path, shot_plan, config.build_dir / "motion_frames"
                    )
                except Exception as motion_exc:
                    logger.warning("Motion QC could not run: %s", motion_exc)
            categories = evaluate_categories(
                technical_report=report,
                visual_report=visual_analysis,
                shot_plan=shot_plan if shot_plan else None,
                storyboard=storyboard.dict() if storyboard else None,
                audio_timeline=audio_timeline if audio_timeline else None,
                voice_timing=voice_timing if voice_timing else None,
                motion_report=motion_analysis,
                character_manifest=character_manifest if character_manifest else None,
            )
            report["visual_qc"] = visual_analysis
            if motion_analysis is not None:
                report["motion_qc"] = motion_analysis
                json_dump(motion_analysis, config.build_dir / "motion_qc.json")
                if not motion_analysis.get("passed", True):
                    for issue in motion_analysis.get("issues", []):
                        if issue not in report["issues"]:
                            report["issues"].append(f"animation: {issue}")
                    report["passed"] = False
            report["categories"] = categories
            report["contact_sheet"] = str(sheet_out)
            if not visual_analysis.get("passed", True):
                for issue in visual_analysis.get("issues", []):
                    if issue not in report["issues"]:
                        report["issues"].append(f"visual: {issue}")
                report["passed"] = False
            if categories["story_to_visual"]["status"] == "fail":
                for issue in categories["story_to_visual"]["issues"]:
                    if issue not in report["issues"]:
                        report["issues"].append(f"story-to-visual: {issue}")
                report["passed"] = False
            report["summary"]["issues"] = len(report["issues"])
            report["summary"]["warnings"] = len(report["warnings"])
            json_dump(visual_analysis, config.build_dir / "visual_qc.json")
        except Exception as exc:
            logger.exception("Visual QC failed to run: %s", exc)
            report.setdefault("issues", []).append(f"visual QC error: {exc}")
            report["passed"] = False

        report_path = config.output_dir / "quality_report.json"
        write_quality_report(report, report_path)

        # Phase D metadata + guarded YouTube upload (never on QC failure).
        cover_source = config.output_dir / "cover.png"
        thumbnail_path = config.output_dir / "thumbnail.png"
        if cover_source.exists():
            shutil.copy2(cover_source, thumbnail_path)
            shutil.copy2(thumbnail_path, config.build_dir / "thumbnail.png")
        youtube_metadata = build_upload_metadata(story, shot_plan if shot_plan else None)
        json_dump(youtube_metadata, config.build_dir / "youtube_metadata.json")
        json_dump(youtube_metadata, config.output_dir / "youtube_metadata.json")
        manifest["youtube_metadata"] = {"title": youtube_metadata.get("title"), "path": str(config.output_dir / "youtube_metadata.json")}
        upload_result: Dict[str, Any] = {"status": "not_requested", "privacy": args.upload}
        if args.upload and args.upload != "none":
            upload_result = youtube_upload(
                video_path,
                youtube_metadata,
                privacy=args.upload,
                qc_passed=bool(report.get("passed")),
                state_path=config.build_dir / "youtube_upload_state.json",
                thumbnail_path=thumbnail_path if thumbnail_path.exists() else None,
            )
            json_dump(upload_result, config.build_dir / "youtube_upload.json")
            json_dump(upload_result, config.output_dir / "youtube_upload.json")
            manifest["stages"]["youtube_upload"] = upload_result
            logger.info("YouTube upload: %s", upload_result.get("status"))

        manifest["stages"]["qc"] = {
            "status": "pass" if report["passed"] else "fail",
            "path": str(report_path),
            "issues": report.get("issues", []),
            "warnings": report.get("warnings", []),
            "categories": report.get("categories", {}),
            "contact_sheet": report.get("contact_sheet"),
        }
        manifest["status"] = "ok" if report["passed"] or not config.qc.strict else "failed_qc"
        manifest["finished_utc"] = utc_now()
        _write_manifest(manifest_path, manifest)

        # Copy the canonical artifacts to output for convenience.
        shutil.copy2(story_path, config.output_dir / "story.json")
        shutil.copy2(words_path, config.output_dir / "words.json")
        shutil.copy2(storyboard_path, config.output_dir / "storyboard.json")
        for _name in ("shot_plan.json", "audio_timeline.json", "character_manifest.json", "voice_timing.json", "youtube_metadata.json", "youtube_upload.json"):
            _candidate = config.build_dir / _name
            if _candidate.exists():
                shutil.copy2(_candidate, config.output_dir / _name)
        if thumbnail_path.exists():
            pass  # already in output
        shutil.copy2(manifest_path, config.output_dir / "manifest.json")

        if not report["passed"] and config.qc.strict:
            logger.error("Quality control failed: %s", report.get("issues"))
            return 2

        logger.info("Pipeline finished successfully")
        return 0

    except Exception as exc:
        logger.error("Pipeline failed: %s", exc)
        manifest["status"] = "failed"
        manifest["error"] = str(exc)
        manifest["traceback"] = traceback.format_exc()
        manifest["finished_utc"] = utc_now()
        _write_manifest(manifest_path, manifest)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
