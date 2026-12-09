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

from src.assemble_video import assemble, mix_audio, render_video
from src.config import PipelineConfig
from src.face_generator import generate_all_faces, generate_contact_sheet
from src.models import Story
from src.multimodal_analysis import analyze_reference, render_style_brief_markdown
from src.quality_control import run_quality_checks, write_quality_report
from src.sfx_generator import generate_all_sfx, generate_music_for_story
from src.story_generator import generate_story
from src.storyboard import StoryboardContractError, generate_storyboard
from src.storyboard_models import Storyboard
from src.subtitle_generator import generate_ass
from src.utils import ensure_ffmpeg, find_font, json_dump, json_load, setup_logging, utc_now, which
from src.voice_and_timing import synthesize_story_voice


STAGES = ["story", "storyboard", "faces", "voice", "subtitles", "audio", "render", "assemble", "qc", "all"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate a 3D Roblox story short")
    parser.add_argument("--topic", default=os.environ.get("TOPIC", "random"), help="Story topic or 'random'")
    parser.add_argument("--mode", default=os.environ.get("MODE", "preview"), choices=["preview", "final"])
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
        str(config.render.width),
        "--height",
        str(config.render.height),
        "--fps",
        str(config.render.fps),
        "--samples",
        str(config.render.samples),
        "--engine",
        config.render.engine,
    ]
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
    return {
        "blender": blender,
        "command": command,
        "frame_count": len(frames),
        "frames_dir": str(frames_dir),
        "log": str(log_file),
    }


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
            cover_sheet = generate_contact_sheet(story.characters[0], config.build_dir / "face_sheet.png")
            manifest["stages"]["faces"] = {
                "status": "ok",
                "count": sum(len(v) for v in face_manifest.values()),
                "path": str(faces_manifest_path),
                "contact_sheet": str(cover_sheet),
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
        expected_frames = _expected_frame_count(story.duration, config.render.fps)
        existing_frames = [p for p in sorted(frames_dir.glob("frame_*.png")) if p.stat().st_size > 0]
        needs_render = args.stage in {"all", "render"} or len(existing_frames) < max(1, expected_frames - 2)
        if args.skip_render:
            manifest["stages"]["render"] = {"status": "skipped", "reason": "--skip-render"}
            _write_manifest(manifest_path, manifest)
        elif needs_render:
            render_info = _run_blender(
                config=config,
                story_path=story_path,
                faces_manifest_path=faces_manifest_path,
                frames_dir=frames_dir,
                log_file=config.build_dir / "logs" / "blender.log",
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
            # Use the subtitle file on disk (works for reuse flows too).
            class _Ass:
                path = ass_path

            result = assemble(
                story=story,
                build_dir=config.build_dir,
                output_dir=config.output_dir,
                voice_manifest=voice_manifest,
                ass_result=_Ass(),
                config=config,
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
            expected_duration=story.duration,
            expected_width=config.render.width,
            expected_height=config.render.height,
            expected_fps=config.render.fps,
        )
        report_path = config.output_dir / "quality_report.json"
        write_quality_report(report, report_path)
        manifest["stages"]["qc"] = {
            "status": "pass" if report["passed"] else "fail",
            "path": str(report_path),
            "issues": report.get("issues", []),
            "warnings": report.get("warnings", []),
        }
        manifest["status"] = "ok" if report["passed"] or not config.qc.strict else "failed_qc"
        manifest["finished_utc"] = utc_now()
        _write_manifest(manifest_path, manifest)

        # Copy the canonical artifacts to output for convenience.
        shutil.copy2(story_path, config.output_dir / "story.json")
        shutil.copy2(words_path, config.output_dir / "words.json")
        shutil.copy2(storyboard_path, config.output_dir / "storyboard.json")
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
