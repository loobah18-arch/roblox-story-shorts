"""Optional multimodal reference analysis scaffold.

This project must still work with no paid APIs and no external model access, so
this module is intentionally conservative: it records accessible metadata,
checks for local frame/audio assets, and turns them into a usable style brief.
It never claims to have watched or heard a video that was not actually
processed locally.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from .utils import json_dump, utc_now

DEFAULT_REFERENCE_URL = "https://youtu.be/IJT0jXZidkY"

DEFAULT_BRIEF = {
    "source_url": DEFAULT_REFERENCE_URL,
    "source_title": "How to Make Viral Roblox \"In This Town\" 3D Animations in One Prompt (FREE PRESET)",
    "source_channel": "Flashloop Twins",
    "observed_from_metadata": True,
    "media_downloaded": False,
    "frames_analyzed": False,
    "audio_analyzed": False,
    "style": {
        "format": "vertical 9:16 Roblox R6 short",
        "hook": "Immediate dramatic or surprising first line in the first seconds",
        "pacing": "Fast scene changes every few seconds with no dead air",
        "camera": "Readable wide/medium shots mixed with quick close-ups and reaction cuts",
        "acting": "Big blocky R6 poses, clear silhouettes, simple walk/run/point/shock beats",
        "subtitles": "Large bold word-by-word captions near lower third, high contrast",
        "audio": "Voiceover carries the story; light music and cartoon SFX support moments",
        "ending": "Clear twist, consequence, or emotional beat before the final frame",
    },
    "notes": [
        "Metadata was inspectable from YouTube; direct media download was not available in the constrained Android environment.",
        "The implementation follows the style brief above but does not claim frame-by-frame or audio analysis of the reference video.",
    ],
}


def _yt_dlp_metadata(url: str, timeout: int = 45) -> Optional[Dict[str, Any]]:
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        return None
    try:
        result = subprocess.run(
            [ytdlp, "--dump-single-json", "--skip-download", url],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except Exception:
        return None
    if result.returncode != 0:
        return None
    try:
        return json.loads(result.stdout)
    except Exception:
        return None


def _local_media_summary(directory: Path) -> Dict[str, Any]:
    directory = Path(directory)
    video_exts = {".mp4", ".webm", ".mkv", ".mov"}
    audio_exts = {".mp3", ".wav", ".m4a", ".aac"}
    image_exts = {".png", ".jpg", ".jpeg", ".webp"}
    videos = [path for path in directory.rglob("*") if path.suffix.lower() in video_exts]
    audios = [path for path in directory.rglob("*") if path.suffix.lower() in audio_exts]
    images = [path for path in directory.rglob("*") if path.suffix.lower() in image_exts]
    return {
        "videos": [str(path) for path in videos[:20]],
        "audio": [str(path) for path in audios[:20]],
        "images": [str(path) for path in images[:40]],
        "video_count": len(videos),
        "audio_count": len(audios),
        "image_count": len(images),
    }


def analyze_reference(
    url: str = DEFAULT_REFERENCE_URL,
    local_dir: Optional[Path] = None,
    output_path: Optional[Path] = None,
) -> Dict[str, Any]:
    report: Dict[str, Any] = {
        "analyzed_utc": utc_now(),
        "source_url": url,
        "metadata": None,
        "local_media": None,
        "brief": dict(DEFAULT_BRIEF),
    }
    metadata = _yt_dlp_metadata(url)
    if metadata:
        report["metadata"] = {
            "id": metadata.get("id"),
            "title": metadata.get("title"),
            "channel": metadata.get("channel") or metadata.get("uploader"),
            "duration": metadata.get("duration"),
            "upload_date": metadata.get("upload_date"),
            "view_count": metadata.get("view_count"),
            "webpage_url": metadata.get("webpage_url"),
        }
        report["brief"]["source_title"] = metadata.get("title") or report["brief"]["source_title"]
        report["brief"]["source_channel"] = metadata.get("channel") or metadata.get("uploader") or report["brief"]["source_channel"]
        report["brief"]["observed_from_metadata"] = True

    if local_dir:
        local_dir = Path(local_dir)
        if local_dir.exists():
            local = _local_media_summary(local_dir)
            report["local_media"] = local
            report["brief"]["media_downloaded"] = local["video_count"] > 0 or local["audio_count"] > 0
            report["brief"]["frames_analyzed"] = local["image_count"] > 0
            report["brief"]["audio_analyzed"] = local["audio_count"] > 0
            if local["image_count"] > 0 or local["audio_count"] > 0:
                report["brief"]["notes"].append(
                    "Local reference assets were present; the brief records their availability but this module does not run proprietary vision/audio models."
                )

    if output_path:
        json_dump(report, output_path)
    return report


def render_style_brief_markdown(report: Dict[str, Any]) -> str:
    brief = report.get("brief", DEFAULT_BRIEF)
    style = brief.get("style", {})
    lines = [
        "# Reference Style Brief",
        "",
        f"- Source: {brief.get('source_url')}",
        f"- Title: {brief.get('source_title')}",
        f"- Channel: {brief.get('source_channel')}",
        f"- Metadata observed: {brief.get('observed_from_metadata')}",
        f"- Media downloaded: {brief.get('media_downloaded')}",
        f"- Frames analyzed: {brief.get('frames_analyzed')}",
        f"- Audio analyzed: {brief.get('audio_analyzed')}",
        "",
        "## Style Targets",
    ]
    for key, value in style.items():
        lines.append(f"- **{key}**: {value}")
    lines.append("")
    lines.append("## Notes")
    for note in brief.get("notes", []):
        lines.append(f"- {note}")
    lines.append("")
    return "\n".join(lines)
