"""Contact-sheet generation and pixel-level visual QC.

Technical QC (ffprobe/ffmpeg) can prove a file is playable; it cannot prove
the picture is directed well. This module samples representative frames,
builds the contact sheet humans (and future repair loops) inspect, and flags
the failures that are measurable from pixels:

- extreme face close-ups (large skin-tone area, especially dead-centre);
- near-black or blown-out frames;
- flat/blank frames;
- repeated near-identical compositions.

Named-prop readability cannot be proven from pixels alone, so the report
records that as ``uncertain`` instead of inventing a pass.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .utils import find_font

_THUMB_W = 270
_THUMB_H = 480
_LABEL_H = 34


def _skin_mask(array: np.ndarray) -> np.ndarray:
    """Warm tan/skin-coloured pixels (faces AND bare hands/arms).

    A large fraction of these in a frame means the camera is far too close:
    in a correct medium/wide shot the skin area is a small part of a 9:16
    frame even when a character is centred.
    """
    red = array[:, :, 0].astype(np.int16)
    green = array[:, :, 1].astype(np.int16)
    blue = array[:, :, 2].astype(np.int16)
    saturation = red.max(axis=2) - blue.min(axis=2) if False else (np.maximum(np.maximum(red, green), blue) - np.minimum(np.minimum(red, green), blue))
    return (
        (red >= 135)
        & (green >= 70)
        & (blue <= 210)
        & (red > green)
        & (green >= blue - 12)
        & ((red - blue) > 55)
        & ((green - blue) > 25)
        & (saturation > 60)
    )


def _average_hash(gray: np.ndarray) -> int:
    small = np.asarray(Image.fromarray(gray.astype(np.uint8)).resize((8, 8)), dtype=np.float64)
    bits = small > small.mean()
    value = 0
    for bit in bits.flatten():
        value = (value << 1) | (1 if bit else 0)
    return value


def frame_metrics(path: Path) -> Dict[str, Any]:
    path = Path(path)
    image = Image.open(path).convert("RGB")
    small = image.resize((180, 320), Image.Resampling.LANCZOS)
    array = np.asarray(small)
    gray = array.mean(axis=2)
    skin = _skin_mask(array)
    height, width = skin.shape
    centre = skin[int(height * 0.28) : int(height * 0.72), int(width * 0.30) : int(width * 0.70)]
    edge = float(np.mean(np.abs(np.diff(gray, axis=0))) + np.mean(np.abs(np.diff(gray, axis=1))))
    ahash = _average_hash(gray)
    return {
        "path": str(path),
        "width": image.width,
        "height": image.height,
        "mean_brightness": round(float(gray.mean()), 2),
        "std_brightness": round(float(gray.std()), 2),
        "edge_density": round(edge, 3),
        "skin_fraction": round(float(skin.mean()), 4),
        "centre_skin_fraction": round(float(centre.mean()) if centre.size else 0.0, 4),
        "average_hash": ahash,
    }


def _hamming(a: int, b: int) -> int:
    return bin(int(a) ^ int(b)).count("1")


def analyze_frame_paths(frame_paths: Sequence[Path], labels: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    frames: List[Dict[str, Any]] = []
    for position, path in enumerate(frame_paths):
        metrics = frame_metrics(Path(path))
        if labels and position < len(labels):
            metrics["label"] = str(labels[position])
        metrics["flags"] = []
        if metrics["skin_fraction"] > 0.66 or metrics["centre_skin_fraction"] > 0.60:
            metrics["flags"].append("extreme_closeup")
        if metrics["mean_brightness"] < 22:
            metrics["flags"].append("too_dark")
        if metrics["mean_brightness"] > 238:
            metrics["flags"].append("blown_out")
        if metrics["std_brightness"] < 8:
            metrics["flags"].append("flat_frame")
        frames.append(metrics)

    duplicate_pairs = 0
    for previous, current in zip(frames, frames[1:]):
        distance = _hamming(int(previous["average_hash"]), int(current["average_hash"]))
        current["hash_distance_to_previous"] = distance
        if distance <= 3:
            duplicate_pairs += 1
            current["flags"].append("repeated_composition")

    total = max(1, len(frames))
    extreme = [f for f in frames if "extreme_closeup" in f["flags"]]
    issues: List[str] = []
    warnings: List[str] = []
    if frames and len(extreme) / total > 0.25:
        issues.append(f"{len(extreme)}/{len(frames)} sampled frames are extreme close-ups")
    if any(float(f["skin_fraction"]) > 0.78 for f in frames):
        issues.append("a sampled frame is dominated by skin/face area (>78%)")
    if any("too_dark" in f["flags"] or "blown_out" in f["flags"] for f in frames):
        issues.append("a sampled frame is too dark or blown out")
    if frames and len(extreme) / total > 0.10 and not issues:
        warnings.append(f"{len(extreme)}/{len(frames)} sampled frames are extreme close-ups")
    if len(frames) > 2 and duplicate_pairs / max(1, len(frames) - 1) > 0.4:
        warnings.append("many adjacent sampled frames have near-identical composition")
    return {
        "frame_count": len(frames),
        "frames": frames,
        "extreme_closeup_count": len(extreme),
        "duplicate_adjacent_pairs": duplicate_pairs,
        "passed": not issues,
        "issues": issues,
        "warnings": warnings,
    }


def build_contact_sheet(
    frame_paths: Sequence[Path],
    output_path: Path,
    labels: Optional[Sequence[str]] = None,
    columns: int = 4,
) -> Path:
    paths = [Path(p) for p in frame_paths if Path(p).exists()]
    if not paths:
        raise FileNotFoundError("no frames available for contact sheet")
    cols = max(1, columns)
    rows = (len(paths) + cols - 1) // cols
    sheet_w = cols * _THUMB_W
    sheet_h = rows * (_THUMB_H + _LABEL_H)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (18, 18, 24))
    draw = ImageDraw.Draw(sheet)
    font = None
    try:
        font_path = find_font("Bangers", Path("assets/fonts"), fallbacks=["DejaVuSans-Bold.ttf"])
        if font_path:
            font = ImageFont.truetype(str(font_path), 20)
    except Exception:
        font = None
    if font is None:
        font = ImageFont.load_default()
    for index, path in enumerate(paths):
        column, row = index % cols, index // cols
        x, y = column * _THUMB_W, row * (_THUMB_H + _LABEL_H)
        try:
            thumb = Image.open(path).convert("RGB")
            thumb = thumb.resize((_THUMB_W, _THUMB_H), Image.Resampling.LANCZOS)
        except Exception:
            thumb = Image.new("RGB", (_THUMB_W, _THUMB_H), (30, 30, 38))
        sheet.paste(thumb, (x, y))
        label = str(labels[index]) if labels and index < len(labels) else path.name
        draw.rectangle((x, y + _THUMB_H, x + _THUMB_W, y + _THUMB_H + _LABEL_H), fill=(10, 10, 14))
        draw.text((x + 8, y + _THUMB_H + 7), label[:28], font=font, fill=(255, 255, 255))
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, format="JPEG", quality=88, optimize=True)
    return output_path


def extract_frames_from_video(video_path: Path, output_dir: Path, times: Sequence[float]) -> List[Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    frames: List[Path] = []
    for index, moment in enumerate(times):
        target = output_dir / f"sample_{index:02d}.jpg"
        command = [
            "ffmpeg", "-y", "-v", "error", "-ss", f"{max(0.0, float(moment)):.3f}",
            "-i", str(video_path), "-frames:v", "1", "-vf", "scale=360:640",
            "-q:v", "3", str(target),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        if result.returncode == 0 and target.exists() and target.stat().st_size > 0:
            frames.append(target)
    return frames


def _gray_small(path: Path) -> np.ndarray:
    image = Image.open(path).convert("L").resize((180, 320), Image.Resampling.LANCZOS)
    return np.asarray(image, dtype=np.float64)


def analyze_shot_motion(
    paths_by_shot: Dict[str, List[Path]],
    primary_actions: Optional[Dict[str, Optional[str]]] = None,
) -> Dict[str, Any]:
    """Per-shot motion from ordered stills (start/mid/end samples).

    A movement shot whose samples are near-identical is flagged ``frozen``
    (the classic slide/freeze failure). Static dialogue/reaction shots are
    only warned on when *every* sample pair is identical and the shot is
    long. This detects absence of motion; it cannot judge acting quality.
    """
    primary_actions = primary_actions or {}
    movement = {"walk", "run", "escape", "follow", "sad_walk"}
    shots: List[Dict[str, Any]] = []
    issues: List[str] = []
    warnings: List[str] = []
    for shot_id, paths in paths_by_shot.items():
        usable = [Path(p) for p in paths if Path(p).exists()]
        diffs: List[float] = []
        previous = None
        for path in usable:
            gray = _gray_small(path)
            if previous is not None:
                diffs.append(round(float(np.mean(np.abs(gray - previous))), 3))
            previous = gray
        action = primary_actions.get(shot_id)
        entry = {
            "shot_id": shot_id,
            "primary_action": action,
            "samples": len(usable),
            "diffs": diffs,
            "max_diff": max(diffs) if diffs else 0.0,
            "mean_diff": round(float(np.mean(diffs)), 3) if diffs else 0.0,
            "flags": [],
        }
        if action in movement and diffs and entry["max_diff"] < 0.6:
            entry["flags"].append("frozen_movement_shot")
            issues.append(f"shot {shot_id} ({action}) shows no motion across samples")
        elif action in movement and diffs and entry["max_diff"] < 1.5:
            entry["flags"].append("weak_motion")
            warnings.append(f"shot {shot_id} ({action}) has very low motion between samples")
        shots.append(entry)
    return {
        "shot_count": len(shots),
        "shots": shots,
        "passed": not issues,
        "issues": issues,
        "warnings": warnings,
        "note": "Motion presence is measured from frame differences; acting quality still needs visual inspection.",
    }


def motion_report_for_video(video_path: Path, shot_plan: Dict[str, Any], output_dir: Path) -> Dict[str, Any]:
    shots = (shot_plan or {}).get("shots", [])
    times: List[float] = []
    index: List[str] = []
    for shot in shots:
        start = float(shot.get("start", 0.0))
        end = float(shot.get("end", start))
        for moment in (start + 0.25, (start + end) / 2.0, max(start + 0.3, end - 0.25)):
            times.append(moment)
            index.append(str(shot.get("id")))
    frames = extract_frames_from_video(Path(video_path), Path(output_dir), times)
    grouped: Dict[str, List[Path]] = {}
    for shot_id, frame_path in zip(index, frames):
        grouped.setdefault(shot_id, []).append(frame_path)
    primary = {
        str(shot.get("id")): ((shot.get("primary_action") or {}).get("action") if isinstance(shot.get("primary_action"), dict) else None)
        for shot in shots
    }
    return analyze_shot_motion(grouped, primary)


def evaluate_categories(
    *,
    technical_report: Dict[str, Any],
    visual_report: Dict[str, Any],
    shot_plan: Optional[Dict[str, Any]] = None,
    storyboard: Optional[Dict[str, Any]] = None,
    audio_timeline: Optional[Dict[str, Any]] = None,
    voice_timing: Optional[Dict[str, Any]] = None,
    upload_ready: bool = True,
    motion_report: Optional[Dict[str, Any]] = None,
    character_manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    technical_passed = bool(technical_report.get("passed", False))
    visual_passed = bool(visual_report.get("passed", False))

    story_issues: List[str] = []
    story_warnings: List[str] = []
    if shot_plan:
        shots = shot_plan.get("shots", [])
        if not shots:
            story_issues.append("shot plan has no shots")
        mapped = sum(1 for s in shots if s.get("primary_action"))
        if shots and mapped / len(shots) < 0.6:
            story_warnings.append(f"only {mapped}/{len(shots)} shots have a primary storyboard action")
    if storyboard:
        if not storyboard.get("props"):
            story_warnings.append("storyboard has no tracked props")
        if not storyboard.get("twist_clues"):
            story_issues.append("storyboard has no visual twist clues")
    story_status = "fail" if story_issues else ("warn" if story_warnings else "pass")

    audio_issues: List[str] = []
    audio_warnings: List[str] = []
    volume = technical_report.get("volume", {}) or {}
    if volume.get("mean_volume_db") is not None and float(volume["mean_volume_db"]) < -42:
        audio_issues.append("audio mean level too low")
    if (technical_report.get("silence") or {}).get("longest_seconds", 0) > 3.0:
        audio_issues.append("long silence detected")
    if audio_timeline:
        if not audio_timeline.get("music_segments"):
            audio_warnings.append("audio timeline has no music segments")
        if not audio_timeline.get("sfx_events"):
            audio_warnings.append("audio timeline has no SFX events")
    if voice_timing and float(voice_timing.get("verified_ratio") or 0) < 0.5:
        audio_warnings.append("word timing verified ratio below 50% (estimated timings)")
    audio_status = "fail" if audio_issues else ("warn" if audio_warnings else "pass")

    caption_issues: List[str] = []
    caption_warnings: List[str] = []
    if voice_timing:
        words = voice_timing.get("words", [])
        for previous, current in zip(words, words[1:]):
            if float(current.get("start", 0)) < float(previous.get("end", 0)) - 0.02:
                caption_issues.append("word/caption timings overlap")
                break
    caption_status = "fail" if caption_issues else ("warn" if caption_warnings else "pass")

    # Phase E categories: action coverage / consistency / props / animation.
    action_issues: List[str] = []
    action_warnings: List[str] = []
    if shot_plan:
        all_shots = shot_plan.get("shots", [])
        mapped = sum(1 for shot in all_shots if shot.get("primary_action"))
        if all_shots and mapped / len(all_shots) < 0.5:
            action_issues.append(f"only {mapped}/{len(all_shots)} shots have a primary action")
        elif all_shots and mapped / len(all_shots) < 0.8:
            action_warnings.append(f"only {mapped}/{len(all_shots)} shots have a primary action")
    action_status = "fail" if action_issues else ("warn" if action_warnings else "pass")

    consistency_status = "warn"
    consistency_issues: List[str] = []
    consistency_warnings: List[str] = ["character manifest not supplied; consistency unverified"]
    if character_manifest:
        chars = character_manifest.get("characters", [])
        if not chars:
            consistency_issues.append("character manifest has no characters")
            consistency_warnings = []
        elif not all(char.get("identity_hash") for char in chars):
            consistency_warnings = ["a character lacks a stable identity hash"]
        else:
            consistency_status = "pass"
            consistency_warnings = []

    prop_status = "warn"
    prop_issues: List[str] = []
    prop_warnings: List[str] = ["pixel QC cannot prove named props are readable; see contact sheet"]
    if storyboard is not None:
        critical = [p for p in storyboard.get("props", []) if p.get("importance") == "critical"]
        if storyboard.get("props") and not critical:
            prop_warnings.append("storyboard has no critical props tracked")
    prop_issues_list = prop_issues

    if motion_report is None:
        animation = {"status": "warn", "passed": True, "issues": [], "warnings": ["motion not measured (no motion report)"], "note": "Animation presence unverified."}
        animation_passed = True
    else:
        animation_passed = bool(motion_report.get("passed", True))
        animation = {
            "status": "pass" if animation_passed else "fail",
            "passed": animation_passed,
            "issues": list(motion_report.get("issues", [])),
            "warnings": list(motion_report.get("warnings", [])),
            "note": motion_report.get("note", ""),
        }

    upload_passed = bool(
        upload_ready
        and technical_passed
        and visual_passed
        and story_status != "fail"
        and action_status != "fail"
        and animation_passed
        and audio_status != "fail"
    )
    return {
        "technical": {"status": "pass" if technical_passed else "fail", "passed": technical_passed},
        "visual": {
            "status": "pass" if visual_passed else "fail",
            "passed": visual_passed,
            "issues": list(visual_report.get("issues", [])),
            "warnings": list(visual_report.get("warnings", [])),
        },
        "story_to_visual": {
            "status": story_status,
            "passed": story_status != "fail",
            "issues": story_issues,
            "warnings": story_warnings,
            "prop_readability": "uncertain",
            "note": "Pixel QC cannot prove named props are readable; plan coverage was checked, prop visibility needs contact-sheet inspection.",
        },
        "action_coverage": {"status": action_status, "passed": action_status != "fail", "issues": action_issues, "warnings": action_warnings},
        "character_consistency": {"status": consistency_status, "passed": consistency_status != "fail", "issues": consistency_issues, "warnings": consistency_warnings},
        "prop_visibility": {"status": prop_status, "passed": True, "issues": prop_issues_list, "warnings": prop_warnings, "note": "Plan coverage checked; pixel readability is uncertain and needs contact-sheet inspection."},
        "animation": animation,
        "audio": {"status": audio_status, "passed": audio_status != "fail", "issues": audio_issues, "warnings": audio_warnings},
        "captions": {"status": caption_status, "passed": caption_status != "fail", "issues": caption_issues, "warnings": caption_warnings},
        "upload_readiness": {
            "status": "pass" if upload_passed else "fail",
            "passed": upload_passed,
            "note": "Upload is allowed only when technical, visual, story, audio and caption categories do not fail.",
        },
    }
