from src.story_generator import generate_story
from src.utils import count_words


def test_template_story_schema_and_timing():
    result = generate_story("The Boy Who Broke the World's Rule", 60, seed=7, allow_network=False)
    story = result.story
    assert result.provider == "template"
    assert 3 <= len(story.scenes) <= 8
    assert abs(story.duration - sum(scene.duration for scene in story.scenes)) < 0.01
    assert story.scene_timing[0].start == 0
    assert story.scene_timing[-1].end == story.duration
    assert 20 <= count_words(story.narration) <= 260
    assert story.hook_thumbnail_text
    assert story.camera_directions
    assert story.animation_actions


def test_topic_matching_is_deterministic():
    a = generate_story("A Poor Boy Became the Richest Kid", 60, seed=1, allow_network=False).story
    b = generate_story("A Poor Boy Became the Richest Kid", 60, seed=1, allow_network=False).story
    assert a.title == b.title
    assert a.story_archetype == b.story_archetype
    assert [scene.beat for scene in a.scenes] == [scene.beat for scene in b.scenes]
