"""HyperFrames stage tests: generated composition + audio mux (no network)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from src.hyperframes_stage import build_project, hyperframes_available, mux_audio
from src.story_generator import generate_story
from src.face_generator import render_outfit
from src.models import Character
from src.storyboard import generate_storyboard


def _inputs(tmp_path: Path):
    story = generate_story("random", 30, seed=104, allow_network=False, archetype="fantasy").story
    board = generate_storyboard(story).storyboard
    cursor = 0.0
    words = []
    for scene in story.scenes:
        tokens = scene.narration.split()
        step = scene.duration / max(1, len(tokens))
        for index, token in enumerate(tokens):
            start = cursor + index * step
            words.append({"word": token, "start": round(start, 3), "end": round(start + step * 0.92, 3), "scene": scene.index, "speaker": "Narrator"})
        cursor += scene.duration
    payload = {"duration": cursor, "provider": "synthetic", "verified_ratio": 1.0, "word_count": len(words), "words": words}
    source = tmp_path / "source.mp4"
    source.write_bytes(b"fake-video-bytes-for-build-test")
    return story, board, payload, source


def test_hyperframes_project_structure(tmp_path):
    story, board, payload, source = _inputs(tmp_path)
    project = tmp_path / "hf"
    summary = build_project(
        project,
        source_video=source,
        story=story.dict(),
        storyboard=board.dict(),
        words_payload=payload,
        width=720,
        height=1280,
        fps=24,
    )
    document = (project / "index.html").read_text(encoding="utf-8")
    assert 'data-composition-id="main"' in document
    assert "window.__timelines.main" in document
    assert "gsap.min.js" in document
    assert 'id="w0"' in document
    assert 'id="hook-title"' in document
    assert 'src="./assets/source.mp4"' in document
    assert "muted" in document
    assert summary["captions"] > 20  # one clip per spoken word in v3
    assert "top:64%" in document and "#EC1C24" in document and "Montserrat" in document
    assert summary["prop_chips"] >= 1
    assert (project / "assets" / "source.mp4").exists()
    assert (project / "assets" / "Bangers-Regular.ttf").exists()
    assert (project / "hyperframes_project.json").exists()


def test_hyperframes_availability_is_bool():
    assert isinstance(hyperframes_available(), bool)



def test_mux_audio_copies_video_and_audio(tmp_path):
    video_only = tmp_path / "v.mp4"
    with_audio = tmp_path / "av.mp4"
    out = tmp_path / "out.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=180x320:d=1:r=24",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video_only)],
        check=True, timeout=120,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=180x320:d=1:r=24",
         "-f", "lavfi", "-i", "sine=frequency=440:d=1",
         "-c:v", "libx264", "-c:a", "aac", "-shortest", str(with_audio)],
        check=True, timeout=120,
    )
    mux_audio(video_only, with_audio, out)
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True, check=True, timeout=60,
    )
    assert "video" in probe.stdout and "audio" in probe.stdout


def test_outfit_has_name_tag():
    character = Character(id="theo", name="Theo", skin="#F1C27D", shirt="#06D6A0", pants="#1D3557", seed=1)
    image = render_outfit(character)
    # Tag background near its left edge should be near-white.
    pixel = image.getpixel((84, 98))
    assert all(channel > 235 for channel in pixel), pixel


def test_build_project_duration_override(tmp_path):
    story, board, payload, source = _inputs(tmp_path)
    project = tmp_path / "hf10"
    summary = build_project(
        project,
        source_video=source,
        story=story.dict(),
        storyboard=board.dict(),
        words_payload=payload,
        width=480,
        height=854,
        fps=15,
        duration_override=10.0,
    )
    document = (project / "index.html").read_text(encoding="utf-8")
    assert summary["duration"] == 10.0
    assert 'data-duration="10.000"' in document


def test_threejs_project_builds(tmp_path):
    from src.production import build_shot_plan
    from src.threejs_stage import build_project as build_threejs_project

    story, board, payload, source = _inputs(tmp_path)
    plan = build_shot_plan(story, payload, board)
    project = tmp_path / "tj"
    summary = build_threejs_project(
        project,
        story=story.dict(),
        storyboard=board.dict(),
        shot_plan=plan,
        words_payload=payload,
        width=720,
        height=1280,
        fps=30,
        duration_override=10.0,
    )
    document = (project / "index.html").read_text(encoding="utf-8")
    assert summary["captions"] > 0
    assert summary["duration"] == 10.0
    assert (project / "engine.js").exists()
    assert "window.__DATA__" in document
    assert 'id="gl"' in document
    assert "three.module.js" in document
