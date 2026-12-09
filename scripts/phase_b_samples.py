"""Generate the fixed-seed Phase B sample stories used in the report.

Run from the repository root:

    python3 scripts/phase_b_samples.py

The output is deterministic and committed so reviewers can inspect the exact
story text without running the pipeline. No network or paid API is used.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.narrative import spoken_words, validate_narrative
from src.story_generator import generate_story
from src.utils import count_words

DOCS = ROOT / "docs"

SAMPLES = [
    ("in_this_world", 101, "In This World"),
    ("in_this_town", 102, "In This Town"),
    ("school_drama", 103, "School Drama"),
    ("mystery", 104, "Mystery"),
    ("comedy", 105, "Comedy"),
]


def summarise(story) -> dict:
    report = validate_narrative(story)
    return {
        "archetype": story.story_archetype,
        "title": story.title,
        "seed": story.seed,
        "target_duration": story.target_duration,
        "produced_duration_estimate": story.duration,
        "narration_words": count_words(story.narration),
        "spoken_words": spoken_words(story),
        "narration_budget_words": story.narration_budget_words,
        "premise": story.premise,
        "protagonist": story.protagonist_id,
        "objective": story.objective,
        "obstacle": story.obstacle,
        "stakes": story.stakes,
        "twist": story.twist.reveal if story.twist else "",
        "twist_reveal_scene": story.twist.reveal_scene if story.twist else None,
        "clues": [
            {"clue": clue.clue, "planted_scene": clue.planted_scene}
            for clue in (story.twist.clues if story.twist else [])
        ],
        "resolution": story.resolution,
        "scenes": [
            {
                "index": scene.index,
                "beat": scene.beat,
                "title": scene.title,
                "narration": scene.narration,
                "purpose": scene.purpose,
                "decision": scene.decision,
                "consequence": scene.consequence,
            }
            for scene in story.scenes
        ],
        "events": [
            {
                "scene": event.scene,
                "what": event.what,
                "why": event.why,
                "cause_scene": event.cause_scene,
                "actor": event.actor,
                "decision": event.decision,
                "change": event.change,
                "next": event.next,
            }
            for event in story.narrative_events
        ],
        "validation": report.as_dict(),
    }


def main() -> None:
    samples = []
    for archetype, seed, label in SAMPLES:
        result = generate_story(
            "random",
            60,
            seed=seed,
            allow_network=False,
            archetype=archetype,
        )
        story = result.story
        assert story.story_archetype == archetype, (story.story_archetype, archetype)
        samples.append({"label": label, "notes": result.notes, **summarise(story)})

    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "PHASE_B_SAMPLES.json").write_text(
        json.dumps({"samples": samples}, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Phase B sample stories",
        "",
        "Generated deterministically with `python3 scripts/phase_b_samples.py`.",
        "All five use built-in templates (no network, no paid API), target 60s,",
        "and are validated by the Phase B narrative gate before writing.",
        "",
        "| Archetype | Seed | Title | Spoken words | Budget | Target | Gate |",
        "| --- | ---: | --- | ---: | ---: | ---: | --- |",
    ]
    for sample in samples:
        lines.append(
            "| {archetype} | {seed} | {title} | {spoken_words} | "
            "{narration_budget_words} | {target_duration:.0f}s | {gate} |".format(
                gate="pass" if sample["validation"]["passed"] else "FAIL",
                **sample,
            )
        )
    lines.append("")
    for sample in samples:
        lines.extend(
            [
                f"## {sample['label']} — {sample['title']}",
                "",
                f"- Archetype: `{sample['archetype']}`",
                f"- Seed: `{sample['seed']}`",
                f"- Premise: {sample['premise']}",
                f"- Protagonist: `{sample['protagonist']}`",
                f"- Objective: {sample['objective']}",
                f"- Obstacle: {sample['obstacle']}",
                f"- Stakes: {sample['stakes']}",
                f"- Twist (scene {sample['twist_reveal_scene']}): {sample['twist']}",
                f"- Resolution: {sample['resolution']}",
                "",
                "Scenes:",
            ]
        )
        for scene in sample["scenes"]:
            lines.append(
                f"{scene['index']}. **{scene['beat']} — {scene['title']}**: "
                f"{scene['narration']}"
            )
        lines.extend(
            [
                "",
                "Clues:",
            ]
        )
        for clue in sample["clues"]:
            lines.append(f"- Scene {clue['planted_scene']}: {clue['clue']}")
        lines.append("")

    (DOCS / "PHASE_B_SAMPLES.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(samples)} samples to docs/PHASE_B_SAMPLES.json and .md")


if __name__ == "__main__":
    main()
