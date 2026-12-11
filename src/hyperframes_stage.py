"""HyperFrames code-rendered overlay stage (Phase E/F pilot).

Builds a HyperFrames HTML composition that plays the Blender-rendered video
as its background track and layers code-generated graphics on top: a hook
title card, timed phrase captions from the real TTS word timings, and prop
callout chips at storyboard first-appearance times.

Design constraints (from the HyperFrames HTML schema):

- timed DOM clips carry ``data-start`` / ``data-duration`` — no imperative
  playback calls, no wall-clock/randomness (deterministic renders);
- one paused GSAP timeline (``window.__timelines.main``) drives word-by-word
  karaoke highlights, hook/reveal/chip pops and camera punch-in zooms —
  all seekable tweens at absolute timeline times, no repeats/randomness;
- the source video is **muted** in the composition; the final audio is muxed
  back from the assembled MP4 with ffmpeg stream copy, so HF audio mixing
  is never on the critical path;
- if Node/HF is unavailable or the render fails, the caller falls back to
  the proven ASS-burned assembly.
"""

from __future__ import annotations

import html
import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

LOG = logging.getLogger("roblox_story.hyperframes")

_CSS = """
@font-face {
  font-family: "Bangers";
  src: url("./assets/Bangers-Regular.ttf") format("truetype");
}
html, body { margin: 0; padding: 0; background: #000; overflow: hidden; }
#root { position: relative; overflow: hidden; isolation: isolate; }
#bg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; transform-origin: 50% 45%; }
.reveal-card {
  left: 8%; right: 8%; top: 34%; text-align: center;
  font-family: "Bangers", sans-serif; color: #ffffff;
  background: rgba(10, 12, 20, 0.82); border: 5px solid #ffd23f; border-radius: 22px;
  padding: 26px 28px; z-index: 35; line-height: 1.08;
  text-shadow: 2px 2px 0 #000;
}
.clip { position: absolute; }
#hook-title {
  left: 6%; right: 6%; top: 12%; text-align: center;
  font-family: "Bangers", sans-serif; color: #ffffff;
  text-shadow: 0 4px 0 rgba(0,0,0,0.85), 0 0 22px rgba(0,0,0,0.55);
  z-index: 30;
}
.caption {
  left: 4%; right: 4%; text-align: center;
  font-family: "Bangers", sans-serif; color: #ffffff;
  text-shadow: 2px 2px 0 #000, -2px 2px 0 #000, 2px -2px 0 #000, -2px -2px 0 #000, 0 3px 8px rgba(0,0,0,0.8);
  z-index: 20;
}
.caption .kw { color: #ffd23f; }
.prop-chip {
  left: 5%; font-family: "Bangers", sans-serif; color: #111318;
  background: #ffd23f; border: 4px solid #111318; border-radius: 14px;
  padding: 10px 18px; z-index: 25; letter-spacing: 0.04em;
  box-shadow: 0 4px 0 rgba(0,0,0,0.65);
}
"""


def _scene_starts(story: Dict[str, Any]) -> List[float]:
    starts: List[float] = []
    cursor = 0.0
    for scene in story.get("scenes", []):
        starts.append(cursor)
        cursor += float(scene.get("duration", 0.0))
    return starts


def _caption_groups(words: List[Dict[str, Any]], keywords: List[str]) -> List[Dict[str, Any]]:
    """Group timed words into 1–3 word caption clips ending at sentence ends."""
    ordered = sorted(words, key=lambda w: float(w.get("start", 0.0)))
    keyword_set = {str(k).lower().strip(".,!?") for k in keywords or []}
    groups: List[Dict[str, Any]] = []
    current: List[Dict[str, Any]] = []
    for word in ordered:
        current.append(word)
        text = str(word.get("word", "")).rstrip("\"'”’)")
        sentence_end = text.endswith((".", "!", "?", "…"))
        speaker_change = False  # grouping is per-scene via caller slices
        if len(current) >= 2 or sentence_end or speaker_change:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    result: List[Dict[str, Any]] = []
    for group in groups:
        parts = []
        for word in group:
            token = str(word.get("word", ""))
            clean = token.strip(".,!?;:\"'()[]").lower()
            word_id = int(word.get("_hf_index", -1))
            span_open = f'<span id="w{word_id}"' if word_id >= 0 else "<span"
            if clean in keyword_set:
                parts.append(f'{span_open} class="kw">{html.escape(token)}</span>')
            else:
                parts.append(f"{span_open}>{html.escape(token)}</span>")
        result.append(
            {
                "start": float(group[0].get("start", 0.0)),
                "end": float(group[-1].get("end", group[0].get("start", 0.0))),
                "html": " ".join(parts),
                "words": group,
            }
        )
    return result


def build_project(
    project_dir: Path,
    *,
    source_video: Path,
    story: Dict[str, Any],
    storyboard: Dict[str, Any],
    words_payload: Dict[str, Any],
    shot_plan: Optional[Dict[str, Any]] = None,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
    font_size: int = 84,
    margin_v: int = 300,
) -> Dict[str, Any]:
    """Write a deterministic HyperFrames project into ``project_dir``."""
    project_dir = Path(project_dir)
    assets = project_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_video, assets / "source.mp4")
    font_src = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "Bangers-Regular.ttf"
    if font_src.exists():
        shutil.copy2(font_src, assets / "Bangers-Regular.ttf")

    duration = float(story.get("duration", 0.0) or 0.0)
    scale = height / 1280.0
    font_px = max(22, int(round(font_size * scale)))
    margin_px = max(40, int(round(margin_v * scale)))
    title_font_px = max(30, int(round(font_px * 1.15)))
    chip_font_px = max(20, int(round(font_px * 0.62)))
    chip_bottom = margin_px + int(round(92 * scale))

    words_by_scene: Dict[int, List[Dict[str, Any]]] = {}
    for word in words_payload.get("words", []):
        words_by_scene.setdefault(int(word.get("scene", 0)), []).append(word)

    # Global word indexes (GSAP targets) in timeline order.
    indexed_words: List[Dict[str, Any]] = []
    for word in sorted(words_payload.get("words", []), key=lambda w: float(w.get("start", 0.0))):
        copied = dict(word)
        copied["_hf_index"] = len(indexed_words)
        indexed_words.append(copied)
    words_by_indexed_scene: Dict[int, List[Dict[str, Any]]] = {}
    for word in indexed_words:
        words_by_indexed_scene.setdefault(int(word.get("scene", 0)), []).append(word)

    caption_sections: List[str] = []
    caption_count = 0
    tween_lines: List[str] = []
    for scene in story.get("scenes", []):
        scene_words = words_by_indexed_scene.get(int(scene.get("index", 0)), [])
        for group in _caption_groups(scene_words, list(story.get("keywords") or [])):
            start = max(0.0, group["start"])
            dur = max(0.12, group["end"] - start)
            caption_sections.append(
                f'<div id="cap-{caption_count}" class="clip caption" data-start="{start:.3f}" '
                f'data-duration="{dur:.3f}" data-track-index="2" '
                f'style="bottom:{margin_px}px;font-size:{font_px}px;line-height:1.05;">{group["html"]}</div>'
            )
            caption_count += 1
            for word in group.get("words", []):
                wid = int(word.get("_hf_index", -1))
                if wid < 0:
                    continue
                w_start = float(word.get("start", start))
                w_end = float(word.get("end", w_start + 0.1))
                tween_lines.append(
                    f'tl.to("#w{wid}", {{color:"#ffd23f", scale:1.22, duration:0.07, ease:"power2.out"}}, {w_start:.3f});'
                )
                tween_lines.append(
                    f'tl.to("#w{wid}", {{scale:1.0, duration:0.12, ease:"power1.out"}}, {max(w_start + 0.07, w_end - 0.05):.3f});'
                )

    starts = _scene_starts(story)
    props_by_id = {p.get("id"): p for p in storyboard.get("props", [])} if storyboard else {}
    chip_sections: List[str] = []
    chip_count = 0
    for prop_id, prop in props_by_id.items():
        first_scene = int(prop.get("first_appearance", 0))
        if not (0 <= first_scene < len(starts)):
            continue
        start = starts[first_scene] + 0.35
        if start >= duration - 1.0:
            continue
        label = html.escape(str(prop.get("name", prop_id)).upper())
        chip_sections.append(
            f'<div id="chip-{chip_count}" class="clip prop-chip" data-start="{start:.3f}" '
            f'data-duration="1.8" data-track-index="3" '
            f'style="bottom:{chip_bottom}px;font-size:{chip_font_px}px;">{label}</div>'
        )
        chip_count += 1

    chip_tweens: List[str] = []
    import re as _re
    for chip_section in chip_sections:
        m_start = _re.search(r'data-start="([0-9.]+)"', chip_section)
        m_id = _re.search(r'id="(chip-\d+)"', chip_section)
        if m_start and m_id:
            chip_tweens.append(
                f'tl.fromTo("#{m_id.group(1)}", {{y:26, opacity:0}}, {{y:0, opacity:1, duration:0.35, ease:"back.out(2)"}}, {float(m_start.group(1)):.3f});'
            )
    zoom_tweens: List[str] = []
    if shot_plan:
        for shot in shot_plan.get("shots", []):
            framing = str((shot.get("camera") or {}).get("framing", ""))
            if framing in {"closeup", "reaction", "reveal", "insert"}:
                z_start = float(shot.get("start", 0.0))
                z_dur = max(0.2, float(shot.get("duration", 1.0)))
                zoom_tweens.append(
                    f'tl.fromTo("#bg", {{scale:1.0}}, {{scale:1.12, duration:{z_dur:.3f}, ease:"none"}}, {z_start:.3f});'
                )
                zoom_tweens.append(f'tl.set("#bg", {{scale:1.0}}, {z_start + z_dur:.3f});')
    reveal_section = ""
    reveal_tweens: List[str] = []
    twist = story.get("twist") if isinstance(story.get("twist"), dict) else None
    if twist and twist.get("reveal") and isinstance(twist.get("reveal_scene"), int):
        reveal_idx = int(twist["reveal_scene"])
        if 0 <= reveal_idx < len(starts) and starts[reveal_idx] + 2.4 < duration:
            reveal_start = starts[reveal_idx] + 0.1
            reveal_text = html.escape(str(twist["reveal"]))
            reveal_section = (
                f'<section id="reveal-card" class="clip reveal-card" data-start="{reveal_start:.3f}" '
                f'data-duration="2.4" data-track-index="5" style="font-size:{max(24, int(round(font_px * 0.72)))}px;">{reveal_text}</section>'
            )
            reveal_tweens.append(
                f'tl.fromTo("#reveal-card", {{scale:0.7, opacity:0}}, {{scale:1.0, opacity:1, duration:0.45, ease:"back.out(1.8)"}}, {reveal_start:.3f});'
            )
    hook_text = html.escape(str(story.get("title") or "A Roblox Story").upper())
    hook_dur = min(2.2, max(0.8, duration * 0.04)) if duration else 2.0
    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={width}, height={height}" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<style>{_CSS}</style>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{duration:.3f}" data-width="{width}" data-height="{height}" data-fps="{fps}" style="width:{width}px;height:{height}px;">
  <video id="bg" src="./assets/source.mp4" data-start="0" data-duration="{duration:.3f}" data-track-index="0" muted playsinline style="z-index:1;"></video>
  <section id="hook-title" class="clip" data-start="0" data-duration="{hook_dur:.3f}" data-track-index="4" style="font-size:{title_font_px}px;line-height:1.02;">{hook_text}</section>
{chr(10).join(caption_sections)}
{chr(10).join(chip_sections)}
{reveal_section}
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{ paused: true }});
tl.fromTo("#hook-title", {{scale:0.55, opacity:0}}, {{scale:1.0, opacity:1, duration:0.55, ease:"back.out(2.2)"}}, 0.05);
{chr(10).join(tween_lines)}
{chr(10).join(chip_tweens)}
{chr(10).join(zoom_tweens)}
{chr(10).join(reveal_tweens)}
window.__timelines.main = tl;
</script>
</body>
</html>
"""
    (project_dir / "index.html").write_text(document, encoding="utf-8")
    summary = {
        "project_dir": str(project_dir),
        "duration": duration,
        "captions": caption_count,
        "prop_chips": chip_count,
        "width": width,
        "height": height,
        "fps": fps,
    }
    (project_dir / "hyperframes_project.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def hyperframes_available() -> bool:
    return shutil.which("npx") is not None and shutil.which("node") is not None


def render_project(project_dir: Path, output_path: Path, fps: int = 24, timeout: int = 1800) -> Path:
    project_dir = Path(project_dir)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "npx", "--yes", "hyperframes", "render",
        "--output", str(output_path),
        "--fps", str(fps),
    ]
    LOG.info("HyperFrames render: %s", " ".join(command))
    result = subprocess.run(
        command, cwd=str(project_dir), capture_output=True, text=True, timeout=timeout
    )
    log_path = project_dir / "hyperframes_render.log"
    log_path.write_text(
        "$ " + " ".join(command) + "\n\n" + (result.stdout or "") + "\n" + (result.stderr or ""),
        encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(f"HyperFrames render failed ({result.returncode}); see {log_path}")
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise RuntimeError(f"HyperFrames render produced no output at {output_path}")
    return output_path


def mux_audio(video_only: Path, source_with_audio: Path, output_path: Path) -> Path:
    """Stream-copy video from the HF render + audio from the assembled MP4."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        "ffmpeg", "-y", "-v", "error",
        "-i", str(video_only), "-i", str(source_with_audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "copy",
        "-movflags", "+faststart",
        str(output_path),
    ]
    result = subprocess.run(command, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError("ffmpeg audio mux failed: " + (result.stderr or "")[-500:])
    return output_path


def apply_hyperframes(
    *,
    project_dir: Path,
    source_video: Path,
    final_video: Path,
    story: Dict[str, Any],
    storyboard: Dict[str, Any],
    words_payload: Dict[str, Any],
    shot_plan: Optional[Dict[str, Any]] = None,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
) -> Dict[str, Any]:
    """Render HF overlays over ``source_video`` and write ``final_video``."""
    if not hyperframes_available():
        raise RuntimeError("node/npx not available for HyperFrames render")
    summary = build_project(
        project_dir,
        source_video=source_video,
        story=story,
        storyboard=storyboard,
        words_payload=words_payload,
        shot_plan=shot_plan,
        width=width,
        height=height,
        fps=fps,
    )
    rendered = render_project(project_dir, project_dir / "hyperframes_render.mp4", fps=fps)
    tmp_final = project_dir / "final_with_audio.mp4"
    mux_audio(rendered, source_video, tmp_final)
    shutil.copy2(tmp_final, final_video)
    summary["status"] = "ok"
    summary["output"] = str(final_video)
    return summary
