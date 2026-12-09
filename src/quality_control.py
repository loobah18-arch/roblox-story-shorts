"""Video quality control: format checks plus ffmpeg black/freeze/silence probes."""

from __future__ import annotations

import json
import logging
import math
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import QCSettings
from .utils import audio_duration, ffprobe_json, json_dump, media_duration

LOG = logging.getLogger("roblox_story.qc")


def _run(cmd: List[str], timeout: int = 300) -> str:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return (result.stdout or "") + "\n" + (result.stderr or "")


def _parse_silence(output: str, total_duration: float) -> List[Dict[str, float]]:
    intervals: List[Dict[str, float]] = []
    current: Dict[str, float] = {}
    for line in output.splitlines():
        start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if start:
            current = {"start": float(start.group(1))}
        end = re.search(r"silence_end:\s*([0-9.]+)(?:\s*\|\s*silence_duration:\s*([0-9.]+))?", line)
        if end and current:
            current["end"] = float(end.group(1))
            if end.group(2):
                current["duration"] = float(end.group(2))
            else:
                current["duration"] = max(0.0, current["end"] - current.get("start", current["end"]))
            intervals.append(current)
            current = {}
    # Open-ended silence at the tail.
    if current and "start" in current:
        end = total_duration
        intervals.append({"start": current["start"], "end": end, "duration": max(0.0, end - current["start"])})
    return intervals


def _parse_black_or_freeze(output: str, prefix: str) -> List[Dict[str, float]]:
    intervals: List[Dict[str, float]] = []
    for line in output.splitlines():
        start = re.search(rf"{prefix}_start:([0-9.]+)", line)
        end = re.search(rf"{prefix}_end:([0-9.]+)", line)
        duration = re.search(rf"{prefix}_duration:([0-9.]+)", line)
        if start and end:
            intervals.append(
                {
                    "start": float(start.group(1)),
                    "end": float(end.group(1)),
                    "duration": float(duration.group(1)) if duration else float(end.group(1)) - float(start.group(1)),
                }
            )
    # Fallback for freeze lines that only carry freeze_duration.
    if not intervals and prefix == "freeze":
        for line in output.splitlines():
            duration = re.search(r"freeze_duration:([0-9.]+)", line)
            if duration:
                intervals.append({"start": 0.0, "end": float(duration.group(1)), "duration": float(duration.group(1))})
    return intervals


def _longest(intervals: List[Dict[str, float]]) -> float:
    if not intervals:
        return 0.0
    return max(float(item.get("duration", 0.0)) for item in intervals)


def _probe_media(path: Path) -> Dict[str, Any]:
    probe = ffprobe_json(path)
    streams = probe.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), {})
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
    format_info = probe.get("format", {})
    duration = float(format_info.get("duration", 0.0) or 0.0)
    rate = str(video.get("r_frame_rate", "0/1"))
    try:
        num, den = rate.split("/")
        fps = float(num) / float(den) if float(den) else 0.0
    except Exception:
        fps = 0.0
    return {
        "duration": duration,
        "size": int(format_info.get("size", 0) or 0),
        "bit_rate": int(format_info.get("bit_rate", 0) or 0),
        "format_name": format_info.get("format_name", ""),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "width": int(video.get("width", 0) or 0),
        "height": int(video.get("height", 0) or 0),
        "fps": fps,
        "pix_fmt": video.get("pix_fmt"),
        "sample_rate": int(audio.get("sample_rate", 0) or 0),
        "channels": int(audio.get("channels", 0) or 0),
    }


def _volume_stats(path: Path) -> Dict[str, Any]:
    output = _run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(path),
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ]
    )
    mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", output)
    peak = re.search(r"max_volume:\s*([-\d.]+)\s*dB", output)
    return {
        "mean_volume_db": float(mean.group(1)) if mean else None,
        "max_volume_db": float(peak.group(1)) if peak else None,
        "raw": "\n".join(line for line in output.splitlines() if "volume" in line.lower())[-2000:],
    }


def run_quality_checks(
    video_path: Path,
    *,
    settings: QCSettings,
    expected_duration: Optional[float] = None,
    expected_width: int = 720,
    expected_height: int = 1280,
    expected_fps: int = 24,
) -> Dict[str, Any]:
    video_path = Path(video_path)
    report: Dict[str, Any] = {
        "video": str(video_path),
        "passed": True,
        "issues": [],
        "warnings": [],
    }
    if not video_path.exists():
        report["passed"] = False
        report["issues"].append("video file does not exist")
        return report

    media = _probe_media(video_path)
    report["media"] = media
    duration = media["duration"]

    def fail(message: str) -> None:
        report["passed"] = False
        report["issues"].append(message)

    def warn(message: str) -> None:
        report["warnings"].append(message)

    if duration <= 0.5:
        fail(f"duration is invalid ({duration:.2f}s)")
    if expected_duration:
        ratio = duration / float(expected_duration)
        report["duration_ratio"] = round(ratio, 4)
        if ratio < settings.min_duration_ratio or ratio > settings.max_duration_ratio:
            fail(
                f"duration {duration:.2f}s is outside expected range for target {expected_duration:.2f}s (ratio {ratio:.2f})"
            )
    if media["video_codec"] not in {"h264"}:
        fail(f"video codec is {media['video_codec']!r}, expected h264")
    if media["audio_codec"] not in {"aac"}:
        fail(f"audio codec is {media['audio_codec']!r}, expected aac")
    if media["width"] != expected_width or media["height"] != expected_height:
        fail(f"resolution is {media['width']}x{media['height']}, expected {expected_width}x{expected_height}")
    if media["fps"] <= 0 or abs(media["fps"] - expected_fps) > 0.6:
        fail(f"frame rate is {media['fps']:.3f}, expected about {expected_fps}")
    if "mp4" not in (media["format_name"] or ""):
        fail(f"container is {media['format_name']!r}, expected mp4")
    if media["sample_rate"] and media["sample_rate"] != 48000:
        warn(f"audio sample rate is {media['sample_rate']} Hz (expected 48000 Hz)")

    # Detect black/frozen video segments.
    black_output = _run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(video_path),
            "-vf",
            f"blackdetect=d={settings.max_black_seconds}:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    freeze_output = _run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(video_path),
            "-vf",
            "freezedetect=n=-60dB:d=2",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    silence_output = _run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(video_path),
            "-af",
            "silencedetect=noise=-35dB:d=2.5",
            "-f",
            "null",
            "-",
        ]
    )
    black = _parse_black_or_freeze(black_output, "black")
    freeze = _parse_black_or_freeze(freeze_output, "freeze")
    silence = _parse_silence(silence_output, duration)
    report["black"] = {"intervals": black, "longest_seconds": round(_longest(black), 3)}
    report["freeze"] = {"intervals": freeze, "longest_seconds": round(_longest(freeze), 3)}
    report["silence"] = {"intervals": silence, "longest_seconds": round(_longest(silence), 3)}

    if report["black"]["longest_seconds"] > settings.max_black_seconds:
        fail(f"black segment detected ({report['black']['longest_seconds']:.2f}s)")
    if report["freeze"]["longest_seconds"] > settings.max_freeze_seconds:
        fail(f"frozen segment detected ({report['freeze']['longest_seconds']:.2f}s)")
    if report["silence"]["longest_seconds"] > 3.0:
        fail(f"long silence detected ({report['silence']['longest_seconds']:.2f}s)")
    elif report["silence"]["longest_seconds"] > 1.5:
        warn(f"noticeable silence detected ({report['silence']['longest_seconds']:.2f}s)")

    volume = _volume_stats(video_path)
    report["volume"] = volume
    mean_db = volume.get("mean_volume_db")
    peak_db = volume.get("max_volume_db")
    if mean_db is None or peak_db is None:
        warn("could not parse volume stats")
    else:
        if mean_db < settings.min_audio_mean_db:
            fail(f"audio is too quiet (mean {mean_db:.1f} dB)")
        if peak_db > settings.max_audio_peak_db:
            warn(f"audio peak is hot ({peak_db:.1f} dB)")

    report["audio_duration"] = round(audio_duration(video_path), 3)
    report["summary"] = {
        "duration": round(duration, 3),
        "resolution": f"{media['width']}x{media['height']}",
        "fps": round(media["fps"], 3),
        "issues": len(report["issues"]),
        "warnings": len(report["warnings"]),
    }
    LOG.info(
        "QC %s: duration=%.2fs res=%sx%s fps=%.2f issues=%s warnings=%s",
        "PASS" if report["passed"] else "FAIL",
        duration,
        media["width"],
        media["height"],
        media["fps"],
        len(report["issues"]),
        len(report["warnings"]),
    )
    return report


def write_quality_report(report: Dict[str, Any], output_path: Path) -> Path:
    return json_dump(report, output_path)
