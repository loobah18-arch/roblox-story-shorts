from pathlib import Path

from PIL import Image

from src.face_generator import EXPRESSIONS, generate_all_faces
from src.story_generator import generate_story


def test_face_generator_outputs_all_expressions(tmp_path: Path):
    story = generate_story("random", 30, seed=11, allow_network=False).story
    manifest = generate_all_faces(story.characters[:2], tmp_path)
    assert len(manifest) == 2
    for character in story.characters[:2]:
        assert set(manifest[character.id].keys()) == set(EXPRESSIONS)
        for expression in EXPRESSIONS:
            path = manifest[character.id][expression]
            assert path.exists()
            with Image.open(path) as image:
                assert image.size == (512, 512)
                assert image.mode == "RGB"
