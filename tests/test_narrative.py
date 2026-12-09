"""Phase B tests: narrative contract, causality, rotation and duration budgets.

These tests are deliberately behavioural. They use the same deterministic
template generator the pipeline uses and then attack the result (remove a
protagonist, break a cause, move a clue after its reveal) to prove the gate
actually rejects bad stories rather than merely accepting good ones.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import PipelineConfig
from src.models import NARRATIVE_ARCHETYPES, Story
from src.narrative import (
    NarrativeError,
    NarrationPolicy,
    canonical_archetype,
    choose_archetype,
    estimate_speech_seconds,
    measured_speech_seconds,
    select_template,
    spoken_words,
    validate_narrative,
)
from src.story_generator import _assemble_story, build_from_template, generate_story
from src.story_templates import NARRATIVE_CONTRACTS, TEMPLATES
from src.utils import count_words

FIXTURES = Path(__file__).parent / "fixtures"

EXPECTED_ARCHETYPES = {
    "in_this_world",
    "in_this_town",
    "school_drama",
    "friendship_betrayal",
    "poor_vs_rich",
    "mystery",
    "comedy",
    "emotional_story",
    "fantasy",
    "social_experiment",
    "unexpected_consequences",
    "secret_identity",
}

INVALID_AI_PAYLOAD = {
    "title": "The Locker That Lied",
    "hook_thumbnail_text": "THE LOCKER LIED",
    "story_archetype": "mystery",
    "characters": [
        {
            "id": "nia",
            "name": "Nia",
            "role": "protagonist",
            "skin": "#C68642",
            "shirt": "#3A86FF",
            "pants": "#1B263B",
            "hair": "#1B1B1B",
        },
        {
            "id": "jan",
            "name": "Janitor",
            "role": "supporting",
            "skin": "#E0AC69",
            "shirt": "#6A4C93",
            "pants": "#212529",
            "hair": "#B0B0B0",
        },
    ],
    "environments": [
        {"id": "hall", "type": "school", "palette": ["#111111", "#333333", "#555555"]},
    ],
    "scenes": [
        {
            "beat": "hook",
            "title": "The Locker",
            "environment": "hall",
            "narration": "Locker thirteen should not exist, but it opened for me today.",
            "emotion": "shocked",
            "characters": ["nia"],
        },
        {
            "beat": "context",
            "title": "The Warning",
            "environment": "hall",
            "narration": "The janitor told me not to look inside and then walked away fast.",
            "emotion": "neutral",
            "characters": ["nia", "jan"],
        },
        {
            "beat": "escalation",
            "title": "The Noise",
            "environment": "hall",
            "narration": "A music box started playing from inside the closed metal door.",
            "emotion": "surprised",
            "characters": ["nia"],
        },
        {
            "beat": "climax",
            "title": "The Letter",
            "environment": "hall",
            "narration": "I found my mother's letter and understood she had not abandoned me.",
            "emotion": "crying",
            "characters": ["nia"],
        },
        {
            "beat": "ending",
            "title": "The Door",
            "environment": "hall",
            "narration": "I closed the locker and walked home knowing where to wait for her.",
            "emotion": "happy",
            "characters": ["nia"],
        },
    ],
}


@pytest.fixture(scope="module")
def story_60() -> Story:
    return generate_story("random", 60, seed=17, allow_network=False).story


@pytest.fixture(scope="module")
def story_30() -> Story:
    return generate_story("random", 30, seed=17, allow_network=False).story


# ---------------------------------------------------------------------------
# Schema and archetype contract
# ---------------------------------------------------------------------------


def test_canonical_archetype_names_and_legacy_aliases():
    assert set(NARRATIVE_ARCHETYPES) == EXPECTED_ARCHETYPES
    assert len(NARRATIVE_ARCHETYPES) == 12
    assert canonical_archetype("funny_misunderstanding") == "comedy"
    assert canonical_archetype("emotional") == "emotional_story"
    assert canonical_archetype("unexpected_twist") == "unexpected_consequences"
    assert canonical_archetype("School Drama") == "school_drama"
    assert canonical_archetype("not_a_real_archetype") == ""


def test_every_template_implements_one_of_the_twelve_archetypes():
    implemented = {canonical_archetype(template["archetype"]) for template in TEMPLATES}
    assert implemented == EXPECTED_ARCHETYPES
    assert all(template["archetype"] in NARRATIVE_ARCHETYPES for template in TEMPLATES)


def test_every_template_has_a_complete_narrative_contract():
    assert set(NARRATIVE_CONTRACTS) == {template["id"] for template in TEMPLATES}
    for template_id, contract in NARRATIVE_CONTRACTS.items():
        for key in ("premise", "protagonist_id", "objective", "obstacle", "stakes", "resolution"):
            assert contract.get(key), f"{template_id} is missing {key}"
        assert len(contract["events"]) == 5, template_id
        twist = contract["twist"]
        assert twist["resolves_conflict"] is True
        assert twist["clues"], template_id
        for clue in twist["clues"]:
            assert clue["planted_scene"] < twist["reveal_scene"], template_id


def test_legacy_v1_story_still_loads_but_fails_the_new_contract():
    legacy = Story.parse_file(FIXTURES / "legacy_story_v1.json")
    assert legacy.schema_version == "1.0"
    assert legacy.story_archetype == "unexpected_twist"
    assert legacy.narrative_events == []
    report = validate_narrative(legacy)
    assert report.passed is False
    assert report.checks["premise"] is False
    assert report.checks["twist_present"] is False


def test_generated_story_populates_the_full_narrative_contract(story_60: Story):
    assert story_60.schema_version == "1.1"
    assert story_60.story_archetype in NARRATIVE_ARCHETYPES
    assert story_60.narrative_archetype == story_60.story_archetype
    assert story_60.premise
    assert story_60.objective
    assert story_60.obstacle
    assert story_60.stakes
    assert story_60.resolution
    assert story_60.twist is not None
    assert len(story_60.narrative_events) == len(story_60.scenes)
    assert story_60.narration_budget_words and story_60.narration_budget_words > 0
    assert story_60.narration_wpm > 0
    for scene in story_60.scenes:
        assert scene.purpose
        assert scene.consequence
    protagonist = next(c for c in story_60.characters if c.id == story_60.protagonist_id)
    assert protagonist.role == "protagonist"


# ---------------------------------------------------------------------------
# Causality, character consistency and foreshadowing
# ---------------------------------------------------------------------------


def test_every_event_answers_the_causal_questions(story_60: Story):
    events = story_60.narrative_events
    assert len(events) == len(story_60.scenes)
    assert [event.scene for event in events] == list(range(len(story_60.scenes)))
    assert events[0].cause_scene is None
    for event in events[1:]:
        assert event.cause_scene is not None
        assert event.cause_scene < event.scene
        assert event.what and event.why and event.change and event.next
    protagonist_choices = [
        event
        for event in events
        if event.actor == story_60.protagonist_id and event.decision
    ]
    assert len(protagonist_choices) >= 2


def test_protagonist_is_present_and_decides_in_the_story(story_60: Story):
    assert story_60.protagonist_id
    for scene in story_60.scenes:
        assert story_60.protagonist_id in scene.characters
    decisions = [scene for scene in story_60.scenes if scene.decision]
    assert len(decisions) >= 2


def test_twist_clues_are_planted_before_the_reveal(story_60: Story):
    twist = story_60.twist
    assert twist is not None
    assert twist.resolves_conflict is True
    assert twist.clues
    for clue in twist.clues:
        assert clue.planted_scene < twist.reveal_scene
        assert twist.reveal_scene < len(story_60.scenes)


def test_gate_rejects_an_unforeshadowed_twist(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.twist.clues[0].planted_scene = broken.twist.reveal_scene
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["twist_foreshadowed"] is False


def test_gate_rejects_a_twist_that_does_not_resolve_the_conflict(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.twist.resolves_conflict = False
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["twist_resolves"] is False


def test_gate_rejects_a_missing_protagonist_in_a_scene(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.scenes[2].characters = [
        character
        for character in broken.scenes[2].characters
        if character != broken.protagonist_id
    ]
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["protagonist_scene_2"] is False


def test_gate_rejects_broken_causal_ordering(story_60: Story):
    broken = story_60.copy(deep=True)
    event = next(item for item in broken.narrative_events if item.scene == 2)
    event.cause_scene = 3
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["event_cause"] is False


def test_gate_rejects_an_empty_scene(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.scenes[1].narration = "a"
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["scene_not_empty_1"] is False


def test_gate_rejects_a_story_without_objective_or_resolution(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.objective = ""
    broken.resolution = ""
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["objective"] is False
    assert report.checks["resolution"] is False


def test_gate_rejects_a_protagonist_without_agency(story_60: Story):
    broken = story_60.copy(deep=True)
    for scene in broken.scenes:
        scene.decision = ""
    for event in broken.narrative_events:
        event.decision = ""
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["protagonist_decisions"] is False
    assert report.checks["causal_agency"] is False


def test_gate_rejects_a_repeated_archetype(story_60: Story):
    report = validate_narrative(
        story_60,
        recent_archetypes=[story_60.story_archetype],
    )
    assert report.passed is False
    assert report.checks["archetype_not_repeated"] is False


def test_model_rejects_invalid_references_and_clue_order(story_60: Story):
    bad_actor = story_60.dict()
    bad_actor["narrative_events"][1]["actor"] = "ghost"
    with pytest.raises(ValidationError):
        Story.parse_obj(bad_actor)

    bad_clue = story_60.dict()
    bad_clue["twist"]["clues"][0]["planted_scene"] = bad_clue["twist"]["reveal_scene"]
    with pytest.raises(ValidationError):
        Story.parse_obj(bad_clue)

    bad_cause = story_60.dict()
    bad_cause["narrative_events"][2]["cause_scene"] = 2
    with pytest.raises(ValidationError):
        Story.parse_obj(bad_cause)


# ---------------------------------------------------------------------------
# Duration-aware narration budget
# ---------------------------------------------------------------------------


def test_narration_budget_matches_the_documented_windows():
    policy = NarrationPolicy()
    assert policy.budget(30).words == 74
    assert policy.budget(50).words == 123
    assert policy.budget(60).words == 147
    assert policy.budget(30).min_words <= policy.budget(30).words <= policy.budget(30).max_words


@pytest.mark.parametrize(
    "duration,expected",
    [
        (30, 74),
        (50, 123),
        (60, 147),
    ],
)
def test_generated_stories_stay_inside_the_spoken_word_budget(duration: int, expected: int):
    story = generate_story("random", duration, seed=23, allow_network=False).story
    budget = NarrationPolicy().budget(duration)
    spoken = spoken_words(story)
    assert budget.words == expected
    assert budget.min_words <= spoken <= budget.max_words
    assert story.narration_budget_words == expected


def test_gate_rejects_narration_that_is_too_long(story_60: Story):
    broken = story_60.copy(deep=True)
    broken.narration = (broken.narration + " ") + ("extra words " * 120)
    report = validate_narrative(broken)
    assert report.passed is False
    assert report.checks["narration_not_too_long"] is False


def test_measured_narration_uses_real_word_timings(story_60: Story):
    words = {
        "words": [
            {"start": 1.0, "end": 1.5},
            {"start": 1.6, "end": 2.0},
            {"start": 2.3, "end": 2.4},
        ]
    }
    measured = measured_speech_seconds(words)
    assert measured["span"] == 1.4
    assert measured["speech"] == 1.0
    assert measured["first_start"] == 1.0
    assert measured["last_end"] == 2.4
    assert estimate_speech_seconds(100, NarrationPolicy()) == pytest.approx(37.45, abs=0.01)


def test_gate_accepts_measured_narration_that_fits(story_60: Story):
    words = {"words": [{"start": 0.2, "end": 40.0}]}
    report = validate_narrative(story_60, measured_words=words)
    assert report.passed is True
    assert report.measured["span"] == 39.8


def test_gate_rejects_measured_narration_that_overruns_the_target(story_60: Story):
    words = {"words": [{"start": 0.0, "end": story_60.target_duration + 5.0}]}
    report = validate_narrative(story_60, measured_words=words)
    assert report.passed is False
    assert report.checks["measured_narration_fits"] is False


# ---------------------------------------------------------------------------
# Rotation and topic relevance
# ---------------------------------------------------------------------------


def test_rotation_avoids_the_two_most_recent_archetypes_deterministically():
    recent = ["mystery", "comedy"]
    for seed in range(12):
        chosen = choose_archetype(seed, NARRATIVE_ARCHETYPES, recent=recent)
        assert chosen not in recent
        assert chosen == choose_archetype(seed, NARRATIVE_ARCHETYPES, recent=recent)


def test_rotation_selection_is_stable_across_calls():
    first = select_template("random", 3, TEMPLATES, recent_archetypes=["mystery", "comedy"])
    second = select_template("random", 3, TEMPLATES, recent_archetypes=["mystery", "comedy"])
    assert first.template["id"] == second.template["id"]
    assert first.archetype == second.archetype
    assert first.reason == "rotation"
    assert first.archetype not in {"mystery", "comedy"}


def test_topic_relevance_beats_rotation():
    selection = select_template(
        "The locker that should not exist",
        0,
        TEMPLATES,
        recent_archetypes=["mystery"],
    )
    assert selection.archetype == "mystery"
    assert selection.reason == "topic_relevance"


def test_explicit_archetype_overrides_topic_and_rotation():
    selection = select_template(
        "The locker that should not exist",
        0,
        TEMPLATES,
        requested_archetype="comedy",
        recent_archetypes=["comedy"],
    )
    assert selection.archetype == "comedy"
    assert selection.reason == "explicit_archetype"


def test_unknown_explicit_archetype_is_rejected():
    with pytest.raises(ValueError):
        select_template("random", 0, TEMPLATES, requested_archetype="not_real")


def test_topic_matching_picks_a_topical_template_not_just_a_seed():
    poor = generate_story(
        "A poor boy becomes the richest kid in town",
        60,
        seed=1,
        allow_network=False,
    ).story
    locker = generate_story(
        "The locker that should not exist",
        60,
        seed=1,
        allow_network=False,
    ).story
    assert poor.story_archetype == "poor_vs_rich"
    assert locker.story_archetype == "mystery"


def test_generation_is_deterministic_for_the_same_seed():
    first = generate_story("random", 60, seed=99, allow_network=False).story
    second = generate_story("random", 60, seed=99, allow_network=False).story
    assert first.title == second.title
    assert first.story_archetype == second.story_archetype
    assert [event.dict() for event in first.narrative_events] == [
        event.dict() for event in second.narrative_events
    ]
    assert [scene.narration for scene in first.scenes] == [
        scene.narration for scene in second.scenes
    ]


# ---------------------------------------------------------------------------
# Invalid AI stories and template fallback
# ---------------------------------------------------------------------------


def test_incomplete_ai_story_is_rejected_by_the_narrative_gate():
    with pytest.raises(NarrativeError) as excinfo:
        _assemble_story(
            INVALID_AI_PAYLOAD,
            topic="The locker that should not exist",
            target_duration=60,
            seed=5,
            provider="groq",
        )
    report = excinfo.value.report
    assert report.checks["premise"] is False
    assert report.checks["events_cover_scenes"] is False
    assert report.checks["twist_present"] is False


def test_invalid_ai_story_falls_back_to_a_valid_template(monkeypatch):
    config = PipelineConfig.build(duration=60, topic="random", seed=5)
    config.groq_api_key = "test-key"
    config.pollinations_enabled = False

    monkeypatch.setattr(
        "src.story_generator._call_groq",
        lambda prompt, cfg: dict(INVALID_AI_PAYLOAD),
    )
    result = generate_story(
        "random",
        60,
        seed=5,
        config=config,
        allow_network=True,
    )
    assert result.provider == "template"
    assert result.story.story_archetype in NARRATIVE_ARCHETYPES
    assert validate_narrative(result.story).passed is True


def test_provider_exception_falls_back_to_a_valid_template(monkeypatch):
    config = PipelineConfig.build(duration=50, topic="random", seed=6)
    config.groq_api_key = "test-key"
    config.pollinations_enabled = False

    def explode(prompt, cfg):
        raise RuntimeError("provider down")

    monkeypatch.setattr("src.story_generator._call_groq", explode)
    result = generate_story("random", 50, seed=6, config=config, allow_network=True)
    assert result.provider == "template"
    assert validate_narrative(result.story).passed is True


def test_build_from_template_requires_no_network_and_validates():
    result = build_from_template("random", 30, 11)
    assert result.provider == "template"
    assert "reason=" in result.notes
    assert validate_narrative(result.story).passed is True
    assert count_words(result.story.narration) >= 20


def test_source_documents_exist_for_phase_b():
    # Documentation is part of the deliverable, not an afterthought.
    assert (Path(__file__).parents[1] / "docs" / "PHASE_B_REPORT.md").exists()
