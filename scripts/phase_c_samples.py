"""Generate the fixed-seed Phase C storyboard samples used in the report.

Run from the repository root:

    python3 scripts/phase_c_samples.py

The output is deterministic and committed so reviewers can inspect the visual
plan without running Blender, TTS or any paid API.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.story_generator import generate_story
from src.storyboard import generate_storyboard

DOCS = ROOT / "docs"

SAMPLES = [
    ("in_this_world", 101, "In This World"),
    ("in_this_town", 102, "In This Town"),
    ("school_drama", 103, "School Drama"),
    ("mystery", 104, "Mystery"),
    ("comedy", 105, "Comedy"),
]


def summarise(story, storyboard, report, generator: str, attempts: int) -> dict:
    return {
        "archetype": story.story_archetype,
        "title": story.title,
        "seed": story.seed,
        "target_duration": story.target_duration,
        "storyboard_schema_version": storyboard.schema_version,
        "generator": generator,
        "attempts": attempts,
        "coordinate_system": storyboard.coordinate_system,
        "protagonist": storyboard.protagonist_id,
        "twist_reveal_scene": story.twist.reveal_scene if story.twist else None,
        "scenes": [
            {
                "index": board.index,
                "beat": board.beat,
                "environment": board.environment,
                "objective": board.objective.dict(),
                "blocking": [
                    {
                        "character": item.character,
                        "start": item.start.dict(),
                        "end": item.end.dict(),
                        "facing": item.facing,
                        "orientation": item.orientation,
                        "layer": item.layer,
                        "attention_target": item.attention_target,
                        "emotion_end": item.emotion_end,
                    }
                    for item in board.blocking
                ],
                "actions": [action.dict() for action in board.actions],
                "visible_props": board.visible_props,
                "environment_events": board.environment_events,
                "camera": [camera.dict() for camera in board.camera],
                "visual_summary": board.visual_summary,
            }
            for board in storyboard.scenes
        ],
        "props": [
            {
                "id": prop.id,
                "name": prop.name,
                "importance": prop.importance,
                "first_appearance": prop.first_appearance,
                "holder": prop.holder,
                "twist_related": prop.twist_related,
                "appearances": [appearance.dict() for appearance in prop.appearances],
                "state_changes": [change.dict() for change in prop.state_changes],
            }
            for prop in storyboard.props
        ],
        "environment_events": [event.dict() for event in storyboard.environment_events],
        "twist_clues": [clue.dict() for clue in storyboard.twist_clues],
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
        board_result = generate_storyboard(story)
        assert board_result.report.passed, board_result.report.issues
        samples.append(
            {
                "label": label,
                "notes": result.notes,
                **summarise(
                    story,
                    board_result.storyboard,
                    board_result.report,
                    board_result.generator,
                    board_result.attempts,
                ),
            }
        )

    DOCS.mkdir(parents=True, exist_ok=True)
    (DOCS / "PHASE_C_SAMPLES.json").write_text(
        json.dumps({"samples": samples}, indent=2) + "\n",
        encoding="utf-8",
    )

    lines = [
        "# Phase C storyboard samples",
        "",
        "Generated deterministically with `python3 scripts/phase_c_samples.py`.",
        "All five use the real Phase B stories (no network, no paid API), target 60s,",
        "and pass the Phase C storyboard gate before writing.",
        "",
        "Coordinate system: stage metres, x ∈ [-6, 6], y ∈ [-3.5, 3.5];",
        "facing 0° = toward the audience, 90° = stage right, 180° = upstage,",
        "270° = stage left; foreground `y >= 1.0`, midground `-1.0 < y < 1.0`,",
        "background `y <= -1.0`.",
        "",
        "| Archetype | Seed | Title | Scenes | Props | Env events | Clue visuals | Gate |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for sample in samples:
        lines.append(
            "| {archetype} | {seed} | {title} | {scene_count} | {prop_count} | "
            "{event_count} | {clue_count} | {gate} |".format(
                scene_count=len(sample["scenes"]),
                prop_count=len(sample["props"]),
                event_count=len(sample["environment_events"]),
                clue_count=len(sample["twist_clues"]),
                gate="pass" if sample["validation"]["passed"] else "FAIL",
                archetype=sample["archetype"],
                seed=sample["seed"],
                title=sample["title"],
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
                f"- Generator: `{sample['generator']}` (attempt {sample['attempts']})",
                f"- Protagonist: `{sample['protagonist']}`",
                f"- Twist reveal scene: `{sample['twist_reveal_scene']}`",
                "",
                "### Scenes",
                "",
            ]
        )
        for scene in sample["scenes"]:
            lines.append(
                f"#### {scene['index']}. {scene['beat']} — {scene['objective']['focus']}"
            )
            lines.extend(
                [
                    "",
                    f"- Environment: `{scene['environment']}`",
                    f"- Audience understanding: {scene['objective']['audience_understanding']}",
                    f"- Visual objective: {scene['objective']['visual_objective']}",
                    f"- Change: {scene['objective']['change']}",
                    f"- Relation to previous: {scene['objective']['relation_previous']}",
                    f"- Relation to next: {scene['objective']['relation_next']}",
                    "",
                    "Blocking:",
                ]
            )
            for item in scene["blocking"]:
                lines.append(
                    f"- `{item['character']}` ({item['layer']}, facing {item['facing']}°): "
                    f"({item['start']['x']}, {item['start']['y']}) → "
                    f"({item['end']['x']}, {item['end']['y']}), "
                    f"attention `{item['attention_target']}`, emotion `{item['emotion_end']}`"
                )
            lines.append("")
            lines.append("Actions:")
            for action in scene["actions"]:
                target = action.get("target_prop") or action.get("target_character") or "scene"
                lines.append(
                    f"- `{action['id']}` {action['actor']} {action['action']} → "
                    f"`{target}` ({action['start']}–{action['end']}s): "
                    f"{action['purpose']}"
                )
            lines.append("")
            lines.append(f"Camera: {scene['camera'][0]['framing']} on "
                         f"`{scene['camera'][0]['main_subject']}`")
            for camera in scene["camera"][1:]:
                lines.append(
                    f"- Extra angle: {camera['framing']} on `{camera['main_subject']}` "
                    f"({camera['shot_purpose']})"
                )
            if scene["visible_props"]:
                lines.append(
                    f"- Visible props: {', '.join('`' + prop + '`' for prop in scene['visible_props'])}"
                )
            if scene["environment_events"]:
                lines.append(
                    f"- Environment events: {', '.join('`' + event + '`' for event in scene['environment_events'])}"
                )
            lines.append(f"- Visual summary: {scene['visual_summary']}")
            lines.append("")
        lines.extend(["### Props", ""])
        for prop in sample["props"]:
            lines.append(
                f"- `{prop['id']}` — {prop['name']} ({prop['importance']}, "
                f"first scene {prop['first_appearance']}, holder `{prop['holder']}`, "
                f"twist-related {prop['twist_related']})"
            )
            for appearance in prop["appearances"]:
                lines.append(
                    f"  - Scene {appearance['scene']}: holder `{appearance['holder']}`, "
                    f"state \"{appearance['state']}\", transition \"{appearance['transition']}\""
                )
        lines.extend(["", "### Environment events", ""])
        for event in sample["environment_events"]:
            lines.append(
                f"- `{event['id']}` scene {event['scene']} ({event['type']}, "
                f"affects `{event['affected']}`): {event['visual_change']} "
                f"→ {event['state_after']}"
            )
        lines.extend(["", "### Twist clue visuals", ""])
        for clue in sample["twist_clues"]:
            lines.append(
                f"- Scene {clue['planted_scene']} → payoff {clue['payoff_scene']}: "
                f"{clue['visual']}"
            )
            lines.append(f"  - Evidence: {', '.join(clue['evidence'])}")
        lines.append("")

    (DOCS / "PHASE_C_SAMPLES.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {len(samples)} samples to docs/PHASE_C_SAMPLES.json and .md")


if __name__ == "__main__":
    main()
