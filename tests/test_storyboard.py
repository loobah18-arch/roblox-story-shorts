"""Phase C tests: storyboard schema, planning, continuity and rejection.

The tests use the real Phase B generator and the real deterministic storyboard
planner. They then mutate valid storyboards to prove the gate rejects broken
coverage instead of trusting the planner.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import src.storyboard as storyboard_module
from src.models import NARRATIVE_ARCHETYPES, Story
from src.story_generator import generate_story
from src.storyboard import (
    StoryboardContractError,
    generate_storyboard,
    validate_storyboard,
)
from src.storyboard_models import (
    ACTION_TYPES,
    CharacterBlocking,
    SceneStoryboard,
    StagePoint,
    Storyboard,
    StoryboardAction,
)

ROOT = Path(__file__).parents[1]
REQUIRED_SAMPLES = [
    ("in_this_world", 101),
    ("in_this_town", 102),
    ("school_drama", 103),
    ("mystery", 104),
    ("comedy", 105),
]


def sample_story(archetype: str, seed: int = 101, duration: int = 60) -> Story:
    return generate_story(
        "random",
        duration,
        seed=seed,
        allow_network=False,
        archetype=archetype,
    ).story


def sample_board(archetype: str = "mystery", seed: int = 104, duration: int = 60):
    story = sample_story(archetype, seed=seed, duration=duration)
    result = generate_storyboard(story)
    assert result.report.passed
    return story, result.storyboard


def _copy(board: Storyboard) -> Storyboard:
    return Storyboard.parse_obj(json.loads(board.json()))


def _assert_failed(report, key: str) -> None:
    assert report.passed is False
    assert report.checks.get(key) is False, f"expected {key} to fail; checks={report.checks}"


def test_storyboard_schema_round_trips():
    story, board = sample_board()
    assert board.schema_version == "1.0"
    assert board.story_title == story.title
    assert board.story_seed == story.seed
    assert board.archetype == story.story_archetype
    assert len(board.scenes) == len(story.scenes)
    assert board.coordinate_system["x"] == [-6.0, 6.0]
    raw = json.loads(board.json())
    again = Storyboard.parse_obj(raw)
    assert again.dict() == board.dict()


def test_phase_b_contract_is_carried_into_every_scene():
    story, board = sample_board()
    for scene, board_scene in zip(story.scenes, board.scenes):
        objective = board_scene.objective
        assert objective.narrative_event_scene == scene.index
        assert objective.audience_understanding
        assert objective.visual_objective
        assert objective.change
        assert scene.purpose
        assert board_scene.visual_summary
    assert len(board.twist_clues) == len(story.twist.clues)
    for clue in board.twist_clues:
        assert clue.payoff_scene == story.twist.reveal_scene
        assert clue.visual


def test_character_and_prop_references_are_valid():
    _, board = sample_board("comedy", seed=105)
    character_ids = {character for scene in board.scenes for character in [item.character for item in scene.blocking]}
    prop_ids = {prop.id for prop in board.props}
    for scene in board.scenes:
        assert scene.blocking
        for item in scene.blocking:
            assert item.character in character_ids
            assert item.attention_target in character_ids | prop_ids | {"scene"}
        for action in scene.actions:
            assert action.actor in [item.character for item in scene.blocking]
            if action.target_prop:
                assert action.target_prop in prop_ids
                assert action.target_prop in scene.visible_props
        for prop_id in scene.visible_props:
            assert prop_id in prop_ids


def test_coordinate_bounds_are_enforced():
    with pytest.raises(ValidationError):
        StagePoint(x=9, y=0)
    with pytest.raises(ValidationError):
        StagePoint(x=0, y=-9)
    point = StagePoint(x=2.5, y=1.5)

    # A foreground y must not be labelled background.
    with pytest.raises(ValidationError):
        CharacterBlocking(
            character="nia",
            start=point,
            end=point,
            facing=0,
            layer="background",
            attention_target="scene",
            start_state="start",
            end_state="end",
        )


def test_action_validation_rejects_bad_targets_and_timing():
    with pytest.raises(ValidationError):
        StoryboardAction(
            id="act_bad",
            actor="nia",
            action="grab",
            start=1,
            end=2,
            start_state="a",
            end_state="b",
            purpose="Grab the thing",
            expected_result="It is grabbed",
        )
    with pytest.raises(ValidationError):
        StoryboardAction(
            id="act_bad",
            actor="nia",
            action="look",
            start=3,
            end=2,
            start_state="a",
            end_state="b",
            purpose="Look at the thing",
            expected_result="It is seen",
        )
    with pytest.raises(ValidationError):
        StoryboardAction(
            id="act_bad",
            actor="nia",
            action="push",
            target_character="nia",
            start=1,
            end=2,
            start_state="a",
            end_state="b",
            purpose="Push herself",
            expected_result="Nothing good",
        )


def test_interaction_target_must_be_present():
    story, board = sample_board("comedy", seed=105)
    broken = _copy(board)
    scene = next(scene for scene in broken.scenes if len(scene.blocking) > 1)
    action = scene.actions[0]
    action.target_character = "ghost_character"
    action.actor = scene.blocking[0].character
    report = validate_storyboard(story, broken)
    _assert_failed(report, "action_targets")


def test_narrative_event_without_visual_coverage_is_rejected():
    story, board = sample_board("comedy", seed=105)
    broken = _copy(board)
    for event in story.narrative_events:
        scene = broken.scenes[event.scene]
        if len(scene.blocking) > 1:
            other = next(item.character for item in scene.blocking if item.character != event.actor)
            for action in scene.actions:
                action.actor = other
            scene.environment_events = []
            break
    report = validate_storyboard(story, broken)
    _assert_failed(report, "narrative_event_coverage")


def test_teleportation_is_rejected():
    story, board = sample_board("mystery", seed=104)
    broken = _copy(board)
    target = broken.scenes[2].blocking[0]
    target.start.x = StagePoint(x=min(6.0, target.start.x + 2.0), y=target.start.y).x
    report = validate_storyboard(story, broken)
    _assert_failed(report, "blocking_continuity")


def test_prop_reappearance_needs_a_transition():
    story, board = sample_board("comedy", seed=105)
    broken = _copy(board)
    prop = next(
        prop
        for prop in broken.props
        if len(prop.appearances) >= 2
        and prop.appearances[-1].scene - prop.appearances[0].scene > 1
    )
    prop.appearances = [prop.appearances[0], prop.appearances[-1]]
    prop.appearances[-1].transition = ""
    report = validate_storyboard(story, broken)
    _assert_failed(report, "prop_continuity")


def test_unannounced_visible_prop_is_rejected():
    story, board = sample_board("mystery", seed=104)
    broken = _copy(board)
    broken.scenes[2].visible_props.append("ghost_prop")
    report = validate_storyboard(story, broken)
    _assert_failed(report, "prop_continuity")


def test_environment_contradiction_is_rejected():
    story, board = sample_board("in_this_town", seed=102)
    broken = _copy(board)
    event = next(event for event in broken.environment_events if event.type == "lights_off")
    event.state_after = "lights_off"
    clone = event.copy(deep=True)
    clone.id = "ev_contradiction"
    clone.scene = event.scene
    clone.state_after = "lights_on"
    position = broken.environment_events.index(event) + 1
    broken.environment_events.insert(position, clone)
    broken.scenes[clone.scene].environment_events.append(clone.id)
    report = validate_storyboard(story, broken)
    _assert_failed(report, "environment_contradictions")


def test_camera_intent_and_reveal_framing():
    story, board = sample_board("mystery", seed=104)
    reveal_scene = story.twist.reveal_scene
    assert any(camera.needs_reveal for camera in board.scenes[reveal_scene].camera)
    assert any(
        camera.framing in {"reveal", "insert"}
        for camera in board.scenes[reveal_scene].camera
        if camera.needs_reveal
    )
    for scene in board.scenes:
        assert scene.camera
        for camera in scene.camera:
            assert camera.shot_purpose
            assert camera.required_details
    # Remove the reveal marker and prove the gate notices.
    broken = _copy(board)
    for camera in broken.scenes[reveal_scene].camera:
        camera.needs_reveal = False
    report = validate_storyboard(story, broken)
    _assert_failed(report, "reveal_framing")


def test_twist_clue_order_and_evidence():
    story, board = sample_board("mystery", seed=104)
    for clue in board.twist_clues:
        assert clue.planted_scene < clue.payoff_scene == story.twist.reveal_scene
        assert clue.evidence
    broken = _copy(board)
    broken.twist_clues.pop()
    report = validate_storyboard(story, broken)
    _assert_failed(report, "twist_coverage")
    broken = _copy(board)
    broken.twist_clues[0].evidence = []
    report = validate_storyboard(story, broken)
    _assert_failed(report, "twist_coverage")


def test_empty_scene_and_missing_protagonist_are_rejected():
    story, board = sample_board("in_this_world", seed=101)
    broken = _copy(board)
    broken.scenes[1].actions = []
    report = validate_storyboard(story, broken)
    _assert_failed(report, "empty_scenes")

    broken = _copy(board)
    broken.scenes[2].blocking = [
        item for item in broken.scenes[2].blocking if item.character != story.protagonist_id
    ]
    report = validate_storyboard(story, broken)
    _assert_failed(report, "protagonist_presence")


def test_storyboard_is_deterministic():
    story = sample_story("fantasy", seed=7)
    first = generate_storyboard(story).storyboard
    second = generate_storyboard(story).storyboard
    assert first.dict() == second.dict()
    assert first.generator == second.generator


def test_generic_fallback_without_curated_hints(monkeypatch):
    story = sample_story("secret_identity", seed=11)
    monkeypatch.setattr(storyboard_module, "_template_id_for_story", lambda _story: None)
    result = generate_storyboard(story)
    assert result.report.passed
    assert result.generator == "storyboard-generic"
    assert result.storyboard.props or result.storyboard.environment_events


def test_legacy_story_loads_but_storyboard_rejects_with_actionable_error():
    legacy = Story.load(Path(__file__).parent / "fixtures" / "legacy_story_v1.json")
    assert legacy.schema_version == "1.0"
    with pytest.raises(StoryboardContractError) as exc:
        generate_storyboard(legacy)
    assert "narrative contract" in str(exc.value)


@pytest.mark.parametrize("archetype", NARRATIVE_ARCHETYPES)
@pytest.mark.parametrize("duration", [30, 60])
def test_every_archetype_and_duration_is_storyboarded(archetype: str, duration: int):
    story = sample_story(archetype, seed=5, duration=duration)
    result = generate_storyboard(story)
    assert result.report.passed
    assert len(result.storyboard.scenes) == len(story.scenes)
    assert result.attempts <= 2


@pytest.mark.parametrize("archetype,seed", REQUIRED_SAMPLES)
def test_required_phase_c_samples(archetype: str, seed: int):
    story, board = sample_board(archetype, seed=seed)
    assert board.story_title == story.title
    assert board.schema_version == "1.0"
    assert board.props or board.environment_events
    assert board.twist_clues


def test_action_type_catalogue_covers_required_categories():
    required = {
        "walk",
        "run",
        "stop",
        "turn",
        "look",
        "point",
        "reach",
        "grab",
        "hold",
        "push",
        "pull",
        "lift",
        "drop",
        "sit",
        "stand",
        "react",
        "give",
        "receive",
        "follow",
        "escape",
        "protect",
        "interact_prop",
    }
    assert required.issubset(set(ACTION_TYPES))


def test_phase_c_source_documents_exist():
    assert (ROOT / "docs" / "PHASE_C_REPORT.md").exists()
    assert (ROOT / "docs" / "PHASE_C_SAMPLES.md").exists()
    assert (ROOT / "docs" / "PHASE_C_SAMPLES.json").exists()
