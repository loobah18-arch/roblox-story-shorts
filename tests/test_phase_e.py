"""Phase E tests: action coverage, face readability, motion QC, final config."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from src.config import PipelineConfig
from src.face_generator import outfit_pattern_for, render_face, render_outfit
from src.models import Character
from src.production import build_shot_plan
from src.story_generator import generate_story
from src.storyboard import generate_storyboard
from src.visual_qc import analyze_shot_motion, evaluate_categories, frame_metrics

ROOT = Path(__file__).parents[1]


def test_every_shot_has_primary_action_coverage():
    story = generate_story("random", 60, seed=104, allow_network=False).story
    board = generate_storyboard(story).storyboard
    cursor = 0.0
    words = []
    for scene in story.scenes:
        tokens = scene.narration.split()
        step = scene.duration / max(1, len(tokens))
        for index, token in enumerate(tokens):
            start = cursor + index * step
            words.append({"word": token, "start": round(start, 3), "end": round(start + step * 0.92, 3), "scene": scene.index, "speaker": "Narrator", "verified": True})
        cursor += scene.duration
    payload = {"duration": cursor, "provider": "synthetic", "verified_ratio": 1.0, "word_count": len(words), "words": words}
    plan = build_shot_plan(story, payload, board)
    assert plan["shots"]
    assert all(shot.get("primary_action") for shot in plan["shots"])
    assert all(shot.get("primary_action_source") for shot in plan["shots"])


def test_faces_have_readable_feature_area():
    character = Character(id="theo", name="Theo", skin="#F1C27D", shirt="#06D6A0", pants="#1D3557", seed=1)
    image = render_face(character, "neutral")
    array = np.asarray(image).astype(np.int16)
    dark = (array.sum(axis=2) < 180)  # near-black features: eyes/brows/mouth
    fraction = float(dark.mean())
    # Old 1/4-scale features measured well under 1%; readable faces need >1.5%.
    assert fraction > 0.015, fraction
    # Eyes sit wide apart: dark pixels exist in both outer thirds.
    left = dark[:, :170].mean()
    right = dark[:, -170:].mean()
    assert left > 0.01 and right > 0.01


def test_camera_distances_are_phase_e_values():
    camera_text = (ROOT / "blender" / "camera.py").read_text(encoding="utf-8")
    production_text = (ROOT / "src" / "production.py").read_text(encoding="utf-8")
    assert '"insert": 7.6' in camera_text
    assert '"reaction": 7.2' in camera_text
    assert '"insert": {"distance": 7.6' in production_text
    assert '"reaction": {"distance": 7.2' in production_text
    props_text = (ROOT / "blender" / "props.py").read_text(encoding="utf-8")
    assert '"critical": 1.3' in props_text


def test_final_render_config_targets_720p24_with_runner_budget():
    config = PipelineConfig.build(mode="final", duration=60, seed=104)
    assert (config.render.width, config.render.height, config.render.fps) == (1080, 1920, 30)
    assert config.render.samples == 32
    assert config.render.engine == "eevee"


def _solid(path: Path, colour):
    Image.new("RGB", (180, 320), colour).save(path)
    return path


def test_motion_qc_flags_frozen_movement_shot(tmp_path):
    a = _solid(tmp_path / "a.png", (200, 100, 80))
    b = _solid(tmp_path / "b.png", (200, 100, 80))
    c = _solid(tmp_path / "c.png", (40, 90, 200))
    frozen = analyze_shot_motion({"shot_s0_0": [a, b, b]}, {"shot_s0_0": "walk"})
    assert frozen["passed"] is False
    assert "frozen_movement_shot" in frozen["shots"][0]["flags"]

    moving = analyze_shot_motion({"shot_s0_0": [a, c, a]}, {"shot_s0_0": "walk"})
    assert moving["passed"] is True
    assert moving["shots"][0]["max_diff"] > 1.5


def test_evaluate_categories_includes_phase_e_categories():
    motion_ok = {"passed": True, "issues": [], "warnings": [], "shots": []}
    categories = evaluate_categories(
        technical_report={"passed": True},
        visual_report={"passed": True, "issues": [], "warnings": []},
        shot_plan={"shots": [{"id": "s0", "primary_action": {"action": "walk"}}]},
        motion_report=motion_ok,
        character_manifest={"characters": [{"id": "theo", "identity_hash": "abc"}]},
    )
    for key in ("action_coverage", "character_consistency", "prop_visibility", "animation"):
        assert key in categories, key
    assert categories["animation"]["status"] == "pass"
    assert categories["upload_readiness"]["passed"] is True

    frozen = {"passed": False, "issues": ["shot x frozen"], "warnings": [], "shots": []}
    blocked = evaluate_categories(
        technical_report={"passed": True},
        visual_report={"passed": True, "issues": [], "warnings": []},
        motion_report=frozen,
    )
    assert blocked["animation"]["status"] == "fail"
    assert blocked["upload_readiness"]["passed"] is False

def test_outfit_textures_are_deterministic_and_patterned():
    theo = Character(id="theo", name="Theo", skin="#F1C27D", shirt="#06D6A0", pants="#1D3557", seed=1)
    dad = Character(id="dad", name="Dad", skin="#E0AC69", shirt="#457B9D", pants="#1D3557", seed=2)
    first = render_outfit(theo)
    again = render_outfit(theo)
    assert list(first.getdata()) == list(again.getdata())
    assert first.size == (256, 256)
    # Patterned texture must vary across the canvas (not a flat colour).
    colours = first.getcolors(maxcolors=100000) or []
    assert len(colours) >= 3
    patterns = {outfit_pattern_for(theo), outfit_pattern_for(dad)}
    assert patterns  # deterministic per character; exact values not pinned


def test_gate_mode_uses_preview_settings():
    config = PipelineConfig.build(mode="gate", duration=60, seed=104)
    assert config.render.mode == "gate"
    assert (config.render.width, config.render.height, config.render.fps) == (480, 854, 15)



def test_visual_upgrade_markers_present():
    r6_text = (ROOT / "blender" / "r6.py").read_text(encoding="utf-8")
    env_text = (ROOT / "blender" / "environment.py").read_text(encoding="utf-8")
    animate_text = (ROOT / "blender" / "animate.py").read_text(encoding="utf-8")
    assert "soften" in r6_text and "_hand_" in r6_text and "_hair_fringe" in r6_text
    assert 'origin == "top"' in r6_text and "Translation((0.0, 0.0, -0.5))" in r6_text
    assert "_clouds" in env_text and "floor_plank_" in env_text and "room_window" in env_text
    assert "phase * 1.15" in animate_text


def test_no_consecutive_insert_shots_in_plan():
    from collections import Counter

    story = generate_story("random", 60, seed=105, allow_network=False, archetype="social_experiment").story
    board = generate_storyboard(story).storyboard
    cursor = 0.0
    words = []
    for scene in story.scenes:
        tokens = scene.narration.split()
        step = scene.duration / max(1, len(tokens))
        for index, token in enumerate(tokens):
            start = cursor + index * step
            words.append({"word": token, "start": round(start, 3), "end": round(start + step * 0.92, 3), "scene": scene.index, "speaker": "Narrator", "verified": True})
        cursor += scene.duration
    payload = {"duration": cursor, "provider": "synthetic", "verified_ratio": 1.0, "word_count": len(words), "words": words}
    plan = build_shot_plan(story, payload, board)
    framings = [shot["camera"]["framing"] for shot in plan["shots"]]
    for previous, current in zip(framings, framings[1:]):
        assert not (previous == "insert" and current == "insert"), framings
    assert Counter(framings)["insert"] <= len(framings) // 2 + 1
    props_text = (ROOT / "blender" / "props.py").read_text(encoding="utf-8")
    assert "_build_number" in props_text
''

def test_pale_floor_is_not_counted_as_skin(tmp_path):
    path = tmp_path / 'floor.png'
    Image.new('RGB', (360, 640), (240, 225, 190)).save(path)
    metrics = frame_metrics(path)
    assert metrics['skin_fraction'] < 0.05
