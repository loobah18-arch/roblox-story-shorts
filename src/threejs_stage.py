"""Three.js engine stage: build a HyperFrames project from pipeline JSON.

The composition (``threejs_engine/engine.js``) rebuilds characters,
environments, props, camera and animation from the same artifacts the
Blender path consumes (story / storyboard / shot_plan / words / manifest),
so any story the pipeline generates can be rendered code-only in the
browser. Captions use the same one-word timing model as the HyperFrames
overlay stage.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from .hyperframes_stage import _caption_groups, _scene_starts, hyperframes_available, mux_audio, render_project

_ENGINE_SRC = Path(__file__).resolve().parent / "threejs_engine.js"

_CSS_EXTRA = """
#gl { position: absolute; inset: 0; z-index: 1; }
#gl canvas { display: block; width: 100%; height: 100%; }
"""


def build_project(
    project_dir: Path,
    *,
    story: Dict[str, Any],
    storyboard: Dict[str, Any],
    shot_plan: Dict[str, Any],
    words_payload: Dict[str, Any],
    character_manifest: Optional[Dict[str, Any]] = None,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
    duration_override: Optional[float] = None,
) -> Dict[str, Any]:
    project_dir = Path(project_dir)
    assets = project_dir / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    shutil.copy2(_ENGINE_SRC, project_dir / "engine.js")
    fonts_dir = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    for name in ("Bangers-Regular.ttf", "Montserrat.ttf"):
        src = fonts_dir / name
        if src.exists():
            shutil.copy2(src, assets / name)

    duration = float(duration_override or story.get("duration", 0.0) or 0.0)
    scale = height / 1280.0
    font_px = max(22, int(round(104 * scale)))
    stroke_px = max(2, int(round(13 * scale)))
    shadow_x = max(1, int(round(4 * scale)))
    shadow_y = max(2, int(round(7 * scale)))
    chip_bottom = int(round(300 * scale)) + int(round(230 * scale))

    indexed_words: List[Dict[str, Any]] = []
    for word in sorted(words_payload.get("words", []), key=lambda w: float(w.get("start", 0.0))):
        copied = dict(word)
        copied["_hf_index"] = len(indexed_words)
        indexed_words.append(copied)
    words_by_scene: Dict[int, List[Dict[str, Any]]] = {}
    for word in indexed_words:
        words_by_scene.setdefault(int(word.get("scene", 0)), []).append(word)

    from .hyperframes_stage import _CSS

    caption_sections: List[str] = []
    caption_count = 0
    for scene in story.get("scenes", []):
        scene_words = words_by_scene.get(int(scene.get("index", 0)), [])
        groups = _caption_groups(scene_words, list(story.get("keywords") or []))
        for group_index, group in enumerate(groups):
            word = group["words"][0]
            start = max(0.0, float(word.get("start", 0.0)) - 0.03)
            if group_index + 1 < len(groups):
                end = max(0.0, float(groups[group_index + 1]["words"][0].get("start", group["end"])) - 0.03)
            else:
                end = float(word.get("end", group["end"])) + 0.25
            dur = max(0.12, end - start)
            word_text = str(word.get("word", "")).strip(".,!?;:\"'()[]")
            fit_factor = max(0.62, min(1.0, 7.5 / max(1, len(word_text))))
            caption_font_px = max(18, int(round(font_px * fit_factor)))
            caption_stroke_px = max(2, int(round(stroke_px * fit_factor)))
            caption_sections.append(
                f'<div id="cap-{caption_count}" class="clip caption" data-start="{start:.3f}" '
                f'data-duration="{dur:.3f}" data-track-index="2" '
                f'style="top:64%;transform:translateY(-50%);font-size:{caption_font_px}px;line-height:1.05;'
                f'-webkit-text-stroke:{caption_stroke_px}px #000;paint-order:stroke fill;'
                f'text-shadow:{shadow_x}px {shadow_y}px 0 rgba(0,0,0,0.6);">{group["html"]}</div>'
            )
            caption_count += 1

    starts = _scene_starts(story)
    chip_sections: List[str] = []
    chip_count = 0
    for prop in storyboard.get("props", []):
        first_scene = int(prop.get("first_appearance", 0))
        if not (0 <= first_scene < len(starts)):
            continue
        start = starts[first_scene] + 0.35
        if start >= duration - 1.0:
            continue
        label = str(prop.get("name", prop.get("id", ""))).upper()
        chip_sections.append(
            f'<div id="chip-{chip_count}" class="clip prop-chip" data-start="{start:.3f}" '
            f'data-duration="1.8" data-track-index="3" '
            f'style="bottom:{chip_bottom}px;font-size:{max(18, int(round(font_px * 0.62)))}px;">{label}</div>'
        )
        chip_count += 1

    reveal_section = ""
    twist = story.get("twist") if isinstance(story.get("twist"), dict) else None
    if twist and twist.get("reveal") and isinstance(twist.get("reveal_scene"), int):
        reveal_idx = int(twist["reveal_scene"])
        if 0 <= reveal_idx < len(starts) and starts[reveal_idx] + 2.4 < duration:
            reveal_start = starts[reveal_idx] + 0.1
            reveal_text = str(twist["reveal"])
            reveal_section = (
                f'<section id="reveal-card" class="clip reveal-card" data-start="{reveal_start:.3f}" '
                f'data-duration="2.4" data-track-index="5" style="font-size:{max(24, int(round(font_px * 0.72)))}px;">{reveal_text}</section>'
            )

    raw_hook = str(story.get("title") or "A Roblox Story").upper()
    if len(raw_hook) > 44:
        raw_hook = raw_hook[:44].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    hook_dur = min(1.6, max(0.9, duration * 0.03)) if duration else 1.4

    data = {
        "story": story,
        "storyboard": storyboard,
        "shotPlan": shot_plan,
        "words": indexed_words,
        "manifest": character_manifest or {},
        "width": width,
        "height": height,
        "fps": fps,
        "duration": duration,
    }
    data_json = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")

    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width={width}, height={height}" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script>
<style>{_CSS}{_CSS_EXTRA}</style>
<script type="importmap">
{{ "imports": {{ "three": "https://unpkg.com/three@0.160.0/build/three.module.js" }} }}
</script>
</head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{duration:.3f}" data-width="{width}" data-height="{height}" data-fps="{fps}" style="width:{width}px;height:{height}px;">
  <div id="gl" class="clip" data-start="0" data-duration="{duration:.3f}" data-track-index="0"></div>
  <section id="hook-title" class="clip" data-start="0" data-duration="{hook_dur:.3f}" data-track-index="4" style="font-size:{max(28, int(round(font_px * 0.85)))}px;line-height:1.02;">{raw_hook}</section>
{chr(10).join(caption_sections)}
{chr(10).join(chip_sections)}
{reveal_section}
</div>
<script>window.__DATA__ = {data_json};</script>
<script type="module" src="./engine.js"></script>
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
        "engine": "threejs",
    }
    (project_dir / "threejs_project.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def render_threejs(
    project_dir: Path,
    output_path: Path,
    fps: int = 24,
) -> Path:
    """Render the composition (muted video) via HyperFrames; returns MP4 path."""
    return render_project(Path(project_dir), Path(output_path), fps=fps)


__all__ = ["build_project", "render_threejs", "mux_audio", "hyperframes_available"]
