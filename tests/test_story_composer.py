"""Novel story composer tests (branch experiment)."""

from __future__ import annotations

import pytest

from src.config import PipelineConfig
from src.narrative import validate_narrative
from src.story_composer import compose_payload
from src.story_generator import _loads_provider_json, generate_story
from src.storyboard import generate_storyboard


def test_composer_is_deterministic_per_seed():
    first = compose_payload(topic="random", target_duration=60, seed=42, archetype="mystery", budget_words=147)
    second = compose_payload(topic="random", target_duration=60, seed=42, archetype="mystery", budget_words=147)
    assert first == second


def test_composer_varies_across_seeds():
    titles = set()
    premises = set()
    for seed in (104, 201, 555, 777, 31337):
        payload = compose_payload(topic="random", target_duration=60, seed=seed, archetype="mystery", budget_words=147)
        titles.add(payload["title"])
        premises.add(payload["premise"])
    assert len(premises) >= 4


@pytest.mark.parametrize("seed", [104, 201, 555, 777, 2026])
def test_novel_generate_story_passes_gates(seed):
    config = PipelineConfig.build(mode="preview", duration=60, seed=seed, topic="random")
    config.novel_stories = True
    result = generate_story("random", 60, seed=seed, config=config, allow_network=False)
    assert result.provider == "composer"
    assert validate_narrative(result.story).passed
    board_result = generate_storyboard(result.story)
    assert board_result.report.passed


def test_provider_json_repair_handles_trailing_commas_and_fences():
    payload = _loads_provider_json('```json\n{"a": [1, 2,], "b": "x",}\n```')
    assert payload == {"a": [1, 2], "b": "x"}


def test_novel_flag_off_keeps_template_path():
    config = PipelineConfig.build(mode="preview", duration=60, seed=104, topic="random")
    assert config.novel_stories is False
    result = generate_story("random", 60, seed=104, config=config, allow_network=False)
    assert result.provider == "template"


def test_pitch_factor_positive_semitones():
    from src.voice_and_timing import pitch_factor

    assert pitch_factor(0) == 1.0
    assert abs(pitch_factor(1.5) - 1.0905) < 0.001
