"""Phase D production tests: shot plan, audio timeline, visual QC, upload.

These tests use the real Phase B generator + Phase C storyboard planner and
synthetic word timings aligned to the retimed scenes. Blender itself is not
imported (no bpy on the phone); renderer sync is asserted structurally here
and proven for real by the GitHub Actions render + contact sheet.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from src.models import Story
from src.production import (
    ACTION_TO_POSE,
    build_audio_timeline,
    build_character_manifest,
    build_shot_plan,
    normalize_voice_timing,
    representative_shot_frames,
    validate_shot_plan,
)
from src.story_generator import generate_story
from src.storyboard import generate_storyboard
from src.storyboard_models import ACTION_TYPES
from src.visual_qc import analyze_frame_paths, build_contact_sheet
from src.youtube_upload import _stored_refresh_token, build_upload_metadata, upload_video

ROOT = Path(__file__).parents[1]


def _story(archetype="mystery", seed=104, duration=60):
    return generate_story("random", duration, seed=seed, allow_network=False, archetype=archetype).story


def _synthetic_words(story):
    words = []
    cursor = 0.0
    for scene in story.scenes:
        tokens = scene.narration.split()
        step = scene.duration / max(1, len(tokens))
        for index, token in enumerate(tokens):
            start = cursor + index * step
            words.append(
                {
                    "word": token,
                    "start": round(start, 3),
                    "end": round(start + step * 0.92, 3),
                    "scene": scene.index,
                    "speaker": "Narrator",
                    "provider": "synthetic",
                    "verified": True,
                }
            )
        cursor += scene.duration
    return {
        "duration": round(cursor, 3),
        "provider": "synthetic",
        "verified_ratio": 1.0,
        "word_count": len(words),
        "words": words,
    }


def _production_inputs(archetype="mystery", seed=104, duration=60):
    story = _story(archetype, seed=seed, duration=duration)
    board = generate_storyboard(story).storyboard
    words = _synthetic_words(story)
    plan = build_shot_plan(story, words, board)
    timeline = build_audio_timeline(story, words, board, plan)
    return story, board, words, plan, timeline


def test_shot_plan_covers_timeline_without_gaps():
    story, _board, _words, plan, _timeline = _production_inputs()
    assert validate_shot_plan(story, plan) == []
    assert plan["shot_count"] >= 5
    starts = {scene.index: 0.0 for scene in story.scenes}
    cursor = 0.0
    for scene in story.scenes:
        starts[scene.index] = cursor
        cursor += scene.duration
    for scene in story.scenes:
        scene_shots = [s for s in plan["shots"] if s["scene"] == scene.index]
        assert scene_shots
        assert abs(scene_shots[0]["start"] - starts[scene.index]) <= 0.6
        assert abs(scene_shots[-1]["end"] - (starts[scene.index] + scene.duration)) <= 0.6
        for previous, current in zip(scene_shots, scene_shots[1:]):
            assert abs(current["start"] - previous["end"]) <= 0.05
        for shot in scene_shots:
            assert shot["duration"] > 0
            assert shot["narration"]
            assert shot["camera"]["framing"]
            assert shot["blocking"]
            assert shot["environment"] == scene.environment


def test_shot_plan_is_voice_first_and_deterministic():
    story, board, words, plan, _timeline = _production_inputs("fantasy", seed=7, duration=30)
    again = build_shot_plan(story, words, board)
    assert again == plan
    timing = normalize_voice_timing(words, story)
    assert timing["word_count"] == len(words["words"])
    assert timing["words"][0]["scene_relative_start"] == timing["words"][0]["start"]
    joined = " ".join(shot["narration"] for shot in plan["shots"])
    assert "door" in joined.lower()


def test_reveal_scene_gets_reveal_framing():
    story, _board, _words, plan, _timeline = _production_inputs("mystery", seed=104, duration=60)
    reveal = story.twist.reveal_scene
    reveal_shots = [shot for shot in plan["shots"] if shot["scene"] == reveal]
    assert reveal_shots
    assert any(
        shot["camera"]["framing"] in {"reveal", "insert"} or shot["camera"]["needs_reveal"]
        for shot in reveal_shots
    )


def test_audio_timeline_music_sfx_and_reveal_cues():
    story, _board, _words, _plan, timeline = _production_inputs("mystery", seed=104, duration=60)
    assert len(timeline["music_segments"]) == len(story.scenes)
    assert {segment["mood"] for segment in timeline["music_segments"]} >= {"curiosity", "relief"}
    names = {event["name"] for event in timeline["sfx_events"]}
    assert "sparkle" in names  # twist reveal
    assert "pop" in names  # door/locker interaction
    assert timeline["pauses"]
    assert timeline["narration"]


def test_character_manifest_is_stable():
    story = _story("fantasy", seed=7, duration=30)
    manifest = build_character_manifest(story)
    again = build_character_manifest(story)
    assert manifest == again
    by_id = {character["id"]: character for character in manifest["characters"]}
    assert by_id[story.protagonist_id]["is_protagonist"] is True
    for character in story.characters:
        entry = by_id[character.id]
        assert entry["skin"] == character.skin
        assert entry["shirt"] == character.shirt
        assert entry["identity_hash"]


def test_representative_frames_are_bounded():
    _story_obj, _board, _words, plan, _timeline = _production_inputs("comedy", seed=105, duration=60)
    frames = representative_shot_frames(plan, fps=15, max_frames=28)
    assert 1 <= len(frames) <= 28
    assert frames == sorted(frames)


def test_visual_qc_flags_extreme_closeup_and_builds_sheet(tmp_path):
    normal = tmp_path / "normal.png"
    image = Image.new("RGB", (360, 640), (120, 180, 240))
    # Small skin-tone head in an otherwise wide frame.
    for x in range(160, 200):
        for y in range(180, 240):
            image.putpixel((x, y), (242, 193, 78))
    image.save(normal)

    extreme = tmp_path / "extreme.png"
    Image.new("RGB", (360, 640), (242, 193, 78)).save(extreme)

    report = analyze_frame_paths([normal, extreme], ["normal", "extreme"])
    by_label = {frame.get("label"): frame for frame in report["frames"]}
    assert "extreme_closeup" in by_label["extreme"]["flags"]
    assert "extreme_closeup" not in by_label["normal"]["flags"]
    assert report["passed"] is False

    sheet = build_contact_sheet([normal, extreme], tmp_path / "contact_sheet.jpg", ["normal", "extreme"])
    assert sheet.exists() and sheet.stat().st_size > 0


def test_visual_qc_passes_wide_frames(tmp_path):
    paths = []
    for index in range(3):
        path = tmp_path / f"wide_{index}.png"
        image = Image.new("RGB", (360, 640), (110 + index * 20, 170, 230))
        for x in range(165, 195):
            for y in range(200, 245):
                image.putpixel((x, y), (242, 193, 78))
        image.save(path)
        paths.append(path)
    report = analyze_frame_paths(paths)
    assert report["passed"] is True
    assert report["extreme_closeup_count"] == 0


class _FakeResponse:
    def __init__(self, payload=None, headers=None):
        self._payload = payload or {}
        self.headers = headers or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeHttp:
    def post(self, url, **kwargs):
        if "oauth2" in url:
            return _FakeResponse({"access_token": "fake-token"})
        return _FakeResponse({}, headers={"Location": "https://upload.example/session"})

    def put(self, url, **kwargs):
        return _FakeResponse({"id": "fake-video-id"})


def _clear_youtube_env(monkeypatch):
    for name in (
        "CLIENT_ID", "YOUTUBE_CLIENT_ID", "GOOGLE_CLIENT_ID",
        "CLIENT_SECRET", "YOUTUBE_CLIENT_SECRET", "GOOGLE_CLIENT_SECRET",
        "REFRESH_TOKEN", "YOUTUBE_REFRESH_TOKEN", "GOOGLE_REFRESH_TOKEN",
    ):
        monkeypatch.delenv(name, raising=False)


def test_youtube_metadata_and_guards(tmp_path, monkeypatch):
    story = _story("fantasy", seed=7, duration=30)
    metadata = build_upload_metadata(story)
    assert 0 < len(metadata["title"]) <= 100
    assert metadata["tags"]
    assert metadata["hashtags"]
    assert "roblox" in " ".join(metadata["tags"]).lower()

    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake-mp4-bytes")

    refused = upload_video(video, metadata, qc_passed=False, http_client=_FakeHttp())
    assert refused["status"] == "skipped_failed_qc"

    _clear_youtube_env(monkeypatch)
    missing = upload_video(video, metadata, http_client=_FakeHttp())
    assert missing["status"] == "skipped_missing_credentials"
    assert "CLIENT_ID" in missing["missing_env"]

    dry = upload_video(video, metadata, dry_run=True, http_client=_FakeHttp())
    assert dry["status"] == "dry_run"


def test_youtube_upload_success_and_duplicate_prevention(tmp_path, monkeypatch):
    _clear_youtube_env(monkeypatch)
    monkeypatch.setenv("CLIENT_ID", "client")
    monkeypatch.setenv("CLIENT_SECRET", "secret")
    monkeypatch.setenv("REFRESH_TOKEN", "refresh")
    video = tmp_path / "video.mp4"
    video.write_bytes(b"fake-mp4-bytes-for-upload")
    metadata = {"title": "A Test Story", "description": "desc", "tags": ["roblox"], "category_id": "24"}
    state = tmp_path / "upload_state.json"

    first = upload_video(video, metadata, privacy="unlisted", state_path=state, http_client=_FakeHttp())
    assert first["status"] == "uploaded"
    assert first["video_id"] == "fake-video-id"
    assert state.exists()
    assert "secret" not in state.read_text()

    second = upload_video(video, metadata, privacy="unlisted", state_path=state, http_client=_FakeHttp())
    assert second["status"] == "skipped_duplicate"


def test_storyboard_action_pose_mapping_matches_blender():
    animate_text = (ROOT / "blender" / "animate.py").read_text(encoding="utf-8")
    for action in ACTION_TYPES:
        assert action in ACTION_TO_POSE, action
        pose = ACTION_TO_POSE[action]
        assert f'"{action}": "{pose}"' in animate_text or f'"{action}":' in animate_text
        assert f'action == "{pose}"' in animate_text


def test_renderer_consumes_storyboard_and_shot_plan():
    build_scene = (ROOT / "blender" / "build_scene.py").read_text(encoding="utf-8")
    camera_text = (ROOT / "blender" / "camera.py").read_text(encoding="utf-8")
    pipeline_text = (ROOT / "run_pipeline.py").read_text(encoding="utf-8")
    workflow_text = (ROOT / ".github/workflows/generate-roblox-short.yml").read_text(encoding="utf-8")

    for token in ("--storyboard", "--shot-plan", "--still-frames", "animate_character_scene_from_plan", "build_props", "animate_camera_from_plan"):
        assert token in build_scene, token
    # The old extreme close-up distance must stay gone.
    assert "cy - 2.55" not in camera_text
    assert '"closeup": 5.4' in camera_text
    for token in ("shot_plan.json", "audio_timeline.json", "contact_sheet.jpg", "youtube_metadata.json", "_run_contact_gate"):
        assert token in pipeline_text, token
    for token in ("output/shot_plan.json", "output/contact_sheet.jpg", "output/youtube_metadata.json", "secrets.CLIENT_ID", "roblox-auto-shorts/main/analytics/token.enc"):
        assert token in workflow_text, token


def test_legacy_story_still_loads():
    legacy = Story.load(Path(__file__).parent / "fixtures" / "legacy_story_v1.json")
    assert legacy.schema_version == "1.0"
    manifest = build_character_manifest(legacy)
    assert manifest["characters"]

def test_stored_token_decrypts_like_roblox_auto_shorts(tmp_path, monkeypatch):
    """analytics/token.enc: openssl AES-256-CBC/PBKDF2, passphrase=client secret."""
    import shutil
    import subprocess

    if shutil.which("openssl") is None:
        pytest.skip("openssl not available in this environment (present on GitHub runners)")
    analytics = tmp_path / "analytics"
    analytics.mkdir()
    token_path = analytics / "token.enc"
    proc = subprocess.run(
        ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-a",
         "-pass", "pass:test-client-secret", "-out", str(token_path)],
        input=b"test-refresh-token-value", capture_output=True, timeout=30,
    )
    assert proc.returncode == 0
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("IGNORE_STORED_TOKEN", raising=False)
    assert _stored_refresh_token("test-client-secret") == "test-refresh-token-value"
    assert _stored_refresh_token("wrong-secret") is None
    monkeypatch.setenv("IGNORE_STORED_TOKEN", "1")
    assert _stored_refresh_token("test-client-secret") is None



def test_short_line_with_long_silence_tail_is_still_cut_to_the_pacing_cap():
    """A 2.4 s line inside a 3.5 s scene used to stay one 3.5 s shot.

    The splitter only measured the spoken words, but a shot runs to the end of
    the scene, so the silence after the last word counted against the 3.4 s
    pacing cap and the whole run failed validation.
    """
    from src.production import _segment_scene_words

    scene_start = 10.0
    scene_duration = 3.478
    words = [
        {"word": text, "start": scene_start + 0.1 + i * 0.3, "end": scene_start + 0.35 + i * 0.3}
        for i, text in enumerate("On the desk is a diary in my handwriting".split())
    ]
    # deliberately trim the final word so the words end ~1 s before the scene
    words[-1]["end"] = scene_start + 2.52
    words[-1]["start"] = scene_start + 2.32

    segments = _segment_scene_words(words, scene_duration, scene_start, [])
    starts = [float(seg[0]["start"]) for seg in segments]
    boundaries = [scene_start] + starts[1:] + [scene_start + scene_duration]
    durations = [b - a for a, b in zip(boundaries, boundaries[1:])]
    assert len(segments) >= 2
    assert max(durations) <= 3.4
