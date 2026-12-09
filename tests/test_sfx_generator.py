from pathlib import Path

from src.sfx_generator import EFFECT_BUILDERS, generate_all_sfx, generate_music, validate_wav


def test_sfx_and_music_generation(tmp_path: Path):
    paths = generate_all_sfx(tmp_path)
    assert set(paths.keys()) == set(EFFECT_BUILDERS.keys())
    for path in paths.values():
        channels, rate, duration = validate_wav(path)
        assert channels == 2
        assert rate == 44100
        assert duration > 0.05

    music = generate_music("comedy", 4.0, tmp_path / "music.wav", seed=3)
    channels, rate, duration = validate_wav(music)
    assert channels == 2
    assert rate == 44100
    assert 3.8 <= duration <= 4.2
