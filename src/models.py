"""Validated data contracts shared by every pipeline stage.

Pydantic v1 is pinned deliberately: it installs on Android/Termux without a
Rust toolchain, while behaving identically on the Ubuntu GitHub runner.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field, root_validator, validator

# Canonical Phase B story archetypes. Every generated story must use one of
# these; legacy names are normalised through ``ARCHETYPE_ALIASES``.
NARRATIVE_ARCHETYPES = [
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
]

ARCHETYPE_ALIASES = {
    "funny_misunderstanding": "comedy",
    "emotional": "emotional_story",
    "unexpected_twist": "unexpected_consequences",
}

# Kept for callers that still import the old union (templates, tooling).
ARCHETYPES = list(NARRATIVE_ARCHETYPES) + [
    name for name in ARCHETYPE_ALIASES if name not in NARRATIVE_ARCHETYPES
]

ENVIRONMENT_TYPES = [
    "town",
    "school",
    "classroom",
    "kitchen",
    "bedroom",
    "house",
    "street",
    "park",
    "shop",
    "town_square",
]

EMOTIONS = [
    "neutral",
    "happy",
    "shocked",
    "smug",
    "angry",
    "sad",
    "crying",
    "talking",
    "surprised",
]

ACTIONS = [
    "idle",
    "walk",
    "run",
    "sit",
    "talk",
    "jump",
    "point",
    "wave",
    "shock",
    "cry",
    "laugh",
    "nod",
    "shake_head",
    "celebrate",
    "sad_walk",
]

SHOTS = [
    "wide",
    "medium",
    "closeup",
    "reaction",
    "over_shoulder",
    "low_angle",
    "high_angle",
    "tracking",
    "orbit",
]

CAMERA_MOVES = ["static", "push_in", "pull_out", "pan_left", "pan_right", "orbit", "follow"]

SFX_NAMES = [
    "zip_shrink",
    "boing_grow",
    "poof_teleport",
    "whoosh",
    "ding",
    "pop",
    "impact",
    "sparkle",
]

TRANSITIONS = ["cut", "fade", "whip"]

HEX_COLOUR = re.compile(r"^#[0-9a-fA-F]{6}$")


class Vec2(BaseModel):
    x: float = Field(..., ge=-30, le=30)
    y: float = Field(..., ge=-30, le=30)


class Character(BaseModel):
    id: str = Field(..., regex=r"^[a-z][a-z0-9_]*$", max_length=32)
    name: str = Field(..., min_length=1, max_length=40)
    role: str = Field("supporting", max_length=40)
    skin: str = "#F2C14E"
    shirt: str = "#3B82F6"
    pants: str = "#1F2937"
    hair: str = "#3B2314"
    hair_style: Literal["none", "short", "spiky", "bob", "bun", "cap", "curly"] = "short"
    accessory: Literal["none", "cap", "glasses", "headphones", "crown", "backpack"] = "none"
    height: float = Field(1.0, ge=0.8, le=1.2)
    voice: str = "en-US-GuyNeural"
    seed: int = 0

    @validator("skin", "shirt", "pants", "hair")
    def _valid_colour(cls, value: str) -> str:
        if not HEX_COLOUR.match(value):
            raise ValueError(f"Colour must be #RRGGBB, got {value!r}")
        return value.lower()


class Environment(BaseModel):
    id: str = Field(..., regex=r"^[a-z][a-z0-9_]*$", max_length=32)
    type: Literal[
        "town",
        "school",
        "classroom",
        "kitchen",
        "bedroom",
        "house",
        "street",
        "park",
        "shop",
        "town_square",
    ]
    palette: List[str] = Field(..., min_items=2, max_items=6)
    time_of_day: Literal["day", "sunset", "night"] = "day"

    @validator("palette")
    def _valid_palette(cls, value: List[str]) -> List[str]:
        for colour in value:
            if not HEX_COLOUR.match(colour):
                raise ValueError(f"Invalid palette colour {colour!r}")
        return [colour.lower() for colour in value]


class ActionSpec(BaseModel):
    character: str
    action: Literal[
        "idle",
        "walk",
        "run",
        "sit",
        "talk",
        "jump",
        "point",
        "wave",
        "shock",
        "cry",
        "laugh",
        "nod",
        "shake_head",
        "celebrate",
        "sad_walk",
    ]
    start: float = Field(..., ge=0)
    duration: float = Field(..., gt=0)
    target: Optional[Vec2] = None
    emotion: Optional[str] = None

    @validator("emotion")
    def _valid_emotion(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in EMOTIONS:
            raise ValueError(f"Unknown emotion {value!r}")
        return value


class CameraShot(BaseModel):
    shot: Literal[
        "wide",
        "medium",
        "closeup",
        "reaction",
        "over_shoulder",
        "low_angle",
        "high_angle",
        "tracking",
        "orbit",
    ]
    target: str = "scene"
    start: float = Field(..., ge=0)
    duration: float = Field(..., gt=0)
    move: Literal["static", "push_in", "pull_out", "pan_left", "pan_right", "orbit", "follow"] = "static"
    side: float = Field(1.0, ge=-1.0, le=1.0)


class DialogueLine(BaseModel):
    character: str
    text: str = Field(..., min_length=1, max_length=220)
    start: float = Field(..., ge=0)
    end: float = Field(..., gt=0)
    emotion: str = "talking"
    voice: Optional[str] = None

    @validator("emotion")
    def _valid_emotion(cls, value: str) -> str:
        if value not in EMOTIONS:
            raise ValueError(f"Unknown emotion {value!r}")
        return value

    @validator("end")
    def _end_after_start(cls, value: float, values: Dict) -> float:
        start = values.get("start", 0.0)
        if value <= start:
            raise ValueError("dialogue end must be after start")
        return value


class SFXEvent(BaseModel):
    name: Literal[
        "zip_shrink",
        "boing_grow",
        "poof_teleport",
        "whoosh",
        "ding",
        "pop",
        "impact",
        "sparkle",
    ]
    start: float = Field(..., ge=0)
    gain: float = Field(0.5, ge=0.05, le=1.5)


class NarrativeEvent(BaseModel):
    """One causal story event.

    The five questions are explicit so a validator can reject a story whose
    scenes are not connected by cause and effect.
    """

    scene: int = Field(..., ge=0)
    what: str = Field(..., min_length=3, max_length=240)
    why: str = Field(..., min_length=3, max_length=240)
    cause_scene: Optional[int] = Field(None, ge=0)
    actor: str = Field(..., min_length=1, max_length=32)
    decision: str = Field("", max_length=240)
    change: str = Field(..., min_length=3, max_length=240)
    next: str = Field(..., min_length=3, max_length=240)


class TwistClue(BaseModel):
    clue: str = Field(..., min_length=3, max_length=240)
    planted_scene: int = Field(..., ge=0)
    payoff_scene: Optional[int] = Field(None, ge=0)


class Twist(BaseModel):
    reveal: str = Field(..., min_length=3, max_length=300)
    reveal_scene: int = Field(..., ge=0)
    clues: List[TwistClue] = Field(..., min_items=1)
    resolves_conflict: bool = True


class Scene(BaseModel):
    index: int = Field(..., ge=0)
    beat: Literal["hook", "context", "escalation", "climax", "ending"]
    title: str = Field(..., min_length=1, max_length=80)
    environment: str
    duration: float = Field(..., ge=2.0, le=35.0)
    narration: str = Field(..., min_length=10)
    characters: List[str] = Field(..., min_items=1)
    emotion: Literal[
        "neutral",
        "happy",
        "shocked",
        "smug",
        "angry",
        "sad",
        "crying",
        "talking",
        "surprised",
    ] = "neutral"
    actions: List[ActionSpec] = Field(default_factory=list)
    camera: List[CameraShot] = Field(..., min_items=1)
    dialogue: List[DialogueLine] = Field(default_factory=list)
    sound_effects: List[SFXEvent] = Field(default_factory=list)
    transition: Literal["cut", "fade", "whip"] = "cut"
    # Phase B narrative fields. They describe story intent only; the renderer
    # does not need them, but every later phase reads them.
    purpose: str = Field("", max_length=240)
    decision: str = Field("", max_length=240)
    consequence: str = Field("", max_length=240)

    @validator("narration")
    def _narration_clean(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not any(char.isalpha() for char in cleaned):
            raise ValueError("narration must contain words")
        return cleaned

    @validator("camera")
    def _camera_inside_scene(cls, value: List[CameraShot], values: Dict) -> List[CameraShot]:
        duration = values.get("duration", 60.0)
        for shot in value:
            if shot.start >= duration + 0.01:
                raise ValueError("camera shot starts after scene ends")
        return value


class SceneTiming(BaseModel):
    index: int
    title: str
    start: float = Field(..., ge=0)
    end: float = Field(..., gt=0)
    duration: float = Field(..., gt=0)


class Story(BaseModel):
    schema_version: str = "1.1"
    title: str = Field(..., min_length=3, max_length=90)
    topic: str = Field(..., min_length=1, max_length=200)
    hook_thumbnail_text: str = Field(..., min_length=3, max_length=70)
    duration: float = Field(..., ge=20.0, le=90.0)
    target_duration: float = Field(60.0, ge=20.0, le=90.0)
    story_archetype: str = "unexpected_consequences"
    # Phase B narrative contract. These are optional at the schema level so
    # older story.json files still load; the narrative gate in
    # ``src/narrative.py`` enforces them for every newly generated story.
    narrative_archetype: str = ""
    premise: str = ""
    protagonist_id: str = ""
    objective: str = ""
    obstacle: str = ""
    stakes: str = ""
    resolution: str = ""
    twist: Optional[Twist] = None
    narrative_events: List[NarrativeEvent] = Field(default_factory=list)
    narration_budget_words: Optional[int] = None
    narration_wpm: float = 0.0
    narration: str = Field(..., min_length=20)
    characters: List[Character] = Field(..., min_items=1, max_items=8)
    environments: List[Environment] = Field(..., min_items=1, max_items=10)
    scenes: List[Scene] = Field(..., min_items=3, max_items=8)
    dialogue: List[DialogueLine] = Field(default_factory=list)
    camera_directions: List[str] = Field(default_factory=list)
    animation_actions: List[str] = Field(default_factory=list)
    emotion: str = "neutral"
    sound_effects: List[str] = Field(default_factory=list)
    scene_timing: List[SceneTiming] = Field(..., min_items=3)
    keywords: List[str] = Field(default_factory=list)
    seed: int = 0
    generator: str = "template"
    created_utc: str = ""

    @root_validator(skip_on_failure=True)
    def _cross_references(cls, values: Dict) -> Dict:
        characters = {character.id for character in values.get("characters", [])}
        environments = {environment.id for environment in values.get("environments", [])}
        scenes: List[Scene] = values.get("scenes", [])

        if len(characters) != len(values.get("characters", [])):
            raise ValueError("character ids must be unique")
        if len(environments) != len(values.get("environments", [])):
            raise ValueError("environment ids must be unique")

        for expected_index, scene in enumerate(scenes):
            if scene.index != expected_index:
                raise ValueError(
                    f"scenes must be ordered 0..n, found index {scene.index} at position {expected_index}"
                )
            if scene.environment not in environments:
                raise ValueError(f"scene {scene.index} references unknown environment {scene.environment}")
            for character_id in scene.characters:
                if character_id not in characters:
                    raise ValueError(f"scene {scene.index} references unknown character {character_id}")
            for action in scene.actions:
                if action.character not in characters:
                    raise ValueError(f"action references unknown character {action.character}")
                if action.start > scene.duration + 1.0:
                    raise ValueError(f"action starts outside scene {scene.index}")
                if action.target is not None and action.action not in {"walk", "run", "sad_walk"}:
                    raise ValueError("only movement actions may have a target")
            for shot in scene.camera:
                if shot.target not in characters and shot.target not in {"scene", "hero"}:
                    raise ValueError(f"camera targets unknown character {shot.target}")
                if shot.start > scene.duration + 1.0:
                    raise ValueError(f"camera shot starts outside scene {scene.index}")
            for line in scene.dialogue:
                if line.character not in characters:
                    raise ValueError(f"dialogue references unknown character {line.character}")
                if line.start > scene.duration + 1.0:
                    raise ValueError(f"dialogue starts outside scene {scene.index}")

        protagonist_id = values.get("protagonist_id", "")
        if protagonist_id and protagonist_id not in characters:
            raise ValueError(f"protagonist_id references unknown character {protagonist_id}")

        for event in values.get("narrative_events", []):
            if event.scene >= len(scenes):
                raise ValueError(f"narrative event references unknown scene {event.scene}")
            if event.actor not in characters:
                raise ValueError(f"narrative event references unknown actor {event.actor}")
            if event.cause_scene is not None:
                if event.cause_scene >= len(scenes):
                    raise ValueError(f"narrative event cause references unknown scene {event.cause_scene}")
                if event.cause_scene >= event.scene:
                    raise ValueError(
                        f"narrative event in scene {event.scene} has a cause in scene "
                        f"{event.cause_scene}; causes must come earlier"
                    )

        twist = values.get("twist")
        if twist is not None:
            if twist.reveal_scene >= len(scenes):
                raise ValueError(f"twist reveal references unknown scene {twist.reveal_scene}")
            for clue in twist.clues:
                if clue.planted_scene >= len(scenes):
                    raise ValueError(f"twist clue references unknown scene {clue.planted_scene}")
                if clue.planted_scene >= twist.reveal_scene:
                    raise ValueError(
                        f"twist clue in scene {clue.planted_scene} must be planted before "
                        f"the reveal in scene {twist.reveal_scene}"
                    )

        total_scene_time = sum(scene.duration for scene in scenes)
        if abs(total_scene_time - values.get("duration", 0.0)) > 1.0:
            raise ValueError(
                f"story duration {values.get('duration')} does not match scene total {total_scene_time:.2f}"
            )

        timings = values.get("scene_timing", [])
        if len(timings) != len(scenes):
            raise ValueError("scene_timing must contain one entry per scene")
        cursor = 0.0
        for scene, timing in zip(scenes, timings):
            if timing.index != scene.index:
                raise ValueError("scene_timing order must match scenes")
            if abs(timing.start - cursor) > 0.05:
                raise ValueError("scene_timing is not contiguous")
            if abs(timing.duration - scene.duration) > 0.05:
                raise ValueError("scene_timing duration mismatch")
            cursor += scene.duration
        if abs(cursor - values.get("duration", 0.0)) > 0.1:
            raise ValueError("scene_timing does not cover the story duration")

        flat_dialogue = [line for scene in scenes for line in scene.dialogue]
        if len(flat_dialogue) != len(values.get("dialogue", [])):
            raise ValueError("top-level dialogue must mirror all scene dialogue")

        if not values.get("narration", "").strip():
            raise ValueError("story narration is empty")
        return values

    def save(self, path: Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.dict(), handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        return path

    @classmethod
    def load(cls, path: Path) -> "Story":
        with open(path, "r", encoding="utf-8") as handle:
            return cls.parse_obj(json.load(handle))

    def retimed(self) -> "Story":
        """Rebuild derived top-level fields after scene durations change."""
        cursor = 0.0
        timings: List[SceneTiming] = []
        for scene in self.scenes:
            timings.append(
                SceneTiming(
                    index=scene.index,
                    title=scene.title,
                    start=round(cursor, 3),
                    end=round(cursor + scene.duration, 3),
                    duration=round(scene.duration, 3),
                )
            )
            cursor += scene.duration
        data = self.dict()
        data["duration"] = round(cursor, 3)
        data["scene_timing"] = [timing.dict() for timing in timings]
        data["dialogue"] = [line for scene in self.scenes for line in scene.dialogue]
        data["narration"] = " ".join(scene.narration for scene in self.scenes)
        data["camera_directions"] = [
            f"scene {scene.index}: {shot.shot} / {shot.move} on {shot.target}"
            for scene in self.scenes
            for shot in scene.camera
        ]
        data["animation_actions"] = [
            f"scene {scene.index}: {action.character} {action.action} @ {action.start:.1f}s"
            for scene in self.scenes
            for action in scene.actions
        ]
        data["sound_effects"] = [
            event.name for scene in self.scenes for event in scene.sound_effects
        ]
        return Story.parse_obj(data)


def validate_story_dict(data: dict) -> Story:
    """Parse arbitrary (possibly AI-generated) data into a Story."""
    return Story.parse_obj(data)
