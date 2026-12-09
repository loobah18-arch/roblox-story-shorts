from pathlib import Path

from src.config import PipelineConfig
from src.subtitle_generator import generate_ass, parse_ass_events


def test_subtitle_generation_and_no_overlap(tmp_path: Path):
    cfg = PipelineConfig.build(mode="final", output_dir=str(tmp_path), duration=30, seed=1)
    words = []
    t = 0.1
    for token in "EVERY SCHOOL HAS ONE RULE YOU NEVER BREAK IN THE HALLWAY".split():
        words.append({"word": token, "start": t, "end": t + 0.18, "scene": 0, "verified": True})
        t += 0.22
    result = generate_ass(
        words,
        tmp_path / "subtitles.ass",
        cfg.subtitles,
        720,
        1280,
        10.0,
        keywords=["SCHOOL", "RULE", "HALLWAY"],
        title="Test",
        verified_ratio=1.0,
        assets_fonts=Path("assets/fonts"),
    )
    events = parse_ass_events(result.path)
    assert events
    assert result.font_name == "Bangers"
    assert any("\\c&H0000D7FF" in event["raw"] for event in events)
    for previous, current in zip(events, events[1:]):
        assert current["start"] >= previous["end"] - 0.01
        clean = previous["text"]
        assert len(clean) <= 20
