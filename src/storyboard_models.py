"""Phase C storyboard data contract.

A storyboard turns a validated Phase B story into an explicit visual plan:
scene objectives, character blocking, structured actions, props with
continuity, environmental events, camera intent and twist-clue coverage.

Nothing in this module touches Blender, audio or subtitles. It is pure data
that later phases (D-G) can consume. Coordinates are stage-relative, not
Blender world coordinates: ``x`` runs left (-6) to right (+6) and ``y`` runs
upstage (-3.5) to downstage/audience (+3.5). Degrees use 0 = facing the
audience and 90 = facing stage right.

Pydantic v1 is used to match the rest of the project (Android-friendly).
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field, root_validator, validator

STORYBOARD_SCHEMA_VERSION = "1.0"

COORDINATE_SYSTEM = {
    "units": "stage-metres",
    "x": [-6.0, 6.0],
    "y": [-3.5, 3.5],
    "facing": "degrees, 0=toward audience, 90=stage right, 180=upstage, 270=stage left",
    "layers": {
        "foreground": "y >= 1.0",
        "midground": "-1.0 < y < 1.0",
        "background": "y <= -1.0",
    },
}

ACTION_TYPES = [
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
]

# Actions that are meaningless without a target character or prop.
TARGETED_ACTIONS = {
    "point",
    "reach",
    "grab",
    "hold",
    "push",
    "pull",
    "lift",
    "drop",
    "give",
    "receive",
    "follow",
    "protect",
    "interact_prop",
}

FRAMINGS = ["wide", "medium", "closeup", "insert", "reaction", "reveal", "tracking"]

ENVIRONMENT_EVENT_TYPES = [
    "ground_crack",
    "door_open",
    "door_close",
    "lights_off",
    "lights_on",
    "building_tilt",
    "object_fall",
    "weather_change",
    "bridge_break",
    "machine_activate",
    "environment_transform",
    "fire",
    "flood",
    "other",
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

IDENTIFIER = r"^[a-z][a-z0-9_]*$"


class StagePoint(BaseModel):
    """A point in the documented storyboard coordinate system."""

    x: float = Field(..., ge=-6.0, le=6.0)
    y: float = Field(..., ge=-3.5, le=3.5)

    def as_tuple(self):
        return (self.x, self.y)


class CharacterBlocking(BaseModel):
    character: str = Field(..., regex=IDENTIFIER, max_length=32)
    start: StagePoint
    end: StagePoint
    facing: float = Field(..., ge=0.0, lt=360.0)
    orientation: Literal["front", "three_quarter", "profile", "back"] = "front"
    path: List[StagePoint] = Field(default_factory=list, max_items=6)
    interaction_distance: Optional[float] = Field(None, ge=0.0, le=6.0)
    layer: Literal["foreground", "midground", "background"] = "midground"
    attention_target: str = Field(..., min_length=1, max_length=48)
    emotion_start: Literal["neutral", "happy", "shocked", "smug", "angry", "sad", "crying", "talking", "surprised"] = "neutral"
    emotion_end: Literal["neutral", "happy", "shocked", "smug", "angry", "sad", "crying", "talking", "surprised"] = "neutral"
    start_state: str = Field(..., min_length=2, max_length=160)
    end_state: str = Field(..., min_length=2, max_length=160)

    @validator("layer")
    def _layer_matches_position(cls, value: str, values) -> str:
        end = values.get("end")
        if end is None:
            return value
        expected = layer_for_y(end.y)
        if value != expected:
            raise ValueError(
                f"blocking layer {value!r} contradicts end y={end.y:.2f} ({expected})"
            )
        return value


class StoryboardAction(BaseModel):
    id: str = Field(..., regex=IDENTIFIER, max_length=40)
    actor: str = Field(..., regex=IDENTIFIER, max_length=32)
    action: Literal[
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
    ]
    target_character: Optional[str] = Field(None, regex=IDENTIFIER, max_length=32)
    target_prop: Optional[str] = Field(None, regex=IDENTIFIER, max_length=40)
    start: float = Field(..., ge=0.0)
    end: float = Field(..., gt=0.0)
    start_state: str = Field(..., min_length=2, max_length=160)
    end_state: str = Field(..., min_length=2, max_length=160)
    purpose: str = Field(..., min_length=4, max_length=240)
    expected_result: str = Field(..., min_length=3, max_length=240)

    @validator("end")
    def _end_after_start(cls, value: float, values) -> float:
        start = values.get("start", 0.0)
        if value <= start:
            raise ValueError("storyboard action end must be after start")
        return value

    @validator("target_character")
    def _not_self(cls, value: Optional[str], values) -> Optional[str]:
        if value is not None and value == values.get("actor"):
            raise ValueError("action cannot target its own actor")
        return value

    @root_validator(skip_on_failure=True)
    def _targeted_action_needs_target(cls, values):
        action = values.get("action")
        if action in TARGETED_ACTIONS and not (
            values.get("target_character") or values.get("target_prop")
        ):
            raise ValueError(f"action {action!r} requires a target character or prop")
        return values


class PropAppearance(BaseModel):
    scene: int = Field(..., ge=0)
    holder: Optional[str] = Field(None, regex=IDENTIFIER, max_length=32)
    position: StagePoint
    state: str = Field(..., min_length=2, max_length=120)
    transition: str = Field("", max_length=200)


class PropStateChange(BaseModel):
    scene: int = Field(..., ge=0)
    state: str = Field(..., min_length=2, max_length=120)
    note: str = Field(..., min_length=3, max_length=200)


class StoryboardProp(BaseModel):
    id: str = Field(..., regex=IDENTIFIER, max_length=40)
    name: str = Field(..., min_length=2, max_length=80)
    description: str = Field(..., min_length=4, max_length=240)
    importance: Literal["critical", "supporting", "background"] = "supporting"
    first_appearance: int = Field(..., ge=0)
    appearances: List[PropAppearance] = Field(..., min_items=1)
    state_changes: List[PropStateChange] = Field(default_factory=list)
    holder: Optional[str] = Field(None, regex=IDENTIFIER, max_length=32)
    twist_related: bool = False

    @validator("first_appearance")
    def _first_matches(cls, value: int, values) -> int:
        appearances = values.get("appearances", [])
        if appearances and value != min(item.scene for item in appearances):
            raise ValueError("first_appearance must equal the first listed appearance")
        return value

    @validator("appearances")
    def _ordered(cls, value: List[PropAppearance]) -> List[PropAppearance]:
        scenes = [item.scene for item in value]
        if scenes != sorted(scenes):
            raise ValueError("prop appearances must be ordered by scene")
        if len(set(scenes)) != len(scenes):
            raise ValueError("prop cannot have duplicate appearances in one scene")
        return value


class EnvironmentEvent(BaseModel):
    id: str = Field(..., regex=IDENTIFIER, max_length=40)
    type: Literal[
        "ground_crack",
        "door_open",
        "door_close",
        "lights_off",
        "lights_on",
        "building_tilt",
        "object_fall",
        "weather_change",
        "bridge_break",
        "machine_activate",
        "environment_transform",
        "fire",
        "flood",
        "other",
    ]
    trigger: str = Field(..., min_length=4, max_length=200)
    scene: int = Field(..., ge=0)
    affected: str = Field(..., regex=IDENTIFIER, max_length=32)
    visual_change: str = Field(..., min_length=6, max_length=240)
    narrative_consequence: str = Field(..., min_length=4, max_length=240)
    persists: bool = True
    state_after: str = Field(..., min_length=2, max_length=120)


class CameraIntent(BaseModel):
    id: str = Field(..., regex=IDENTIFIER, max_length=40)
    shot_purpose: str = Field(..., min_length=6, max_length=200)
    main_subject: str = Field(..., min_length=3, max_length=80)
    reveal: str = Field(..., min_length=3, max_length=240)
    framing: Literal["wide", "medium", "closeup", "insert", "reaction", "reveal", "tracking"]
    required_details: List[str] = Field(..., min_items=1, max_items=6)
    needs_reveal: bool = False
    focus: Literal["character", "prop", "environment", "scene"] = "scene"
    focus_id: str = Field(..., min_length=1, max_length=48)

    @root_validator(skip_on_failure=True)
    def _subject_matches_focus(cls, values):
        focus = values.get("focus")
        focus_id = values.get("focus_id")
        subject = values.get("main_subject", "")
        if focus == "scene":
            if subject not in {"scene", "environment:scene"}:
                raise ValueError("scene focus must use main_subject 'scene'")
        else:
            expected = f"{focus}:{focus_id}"
            if subject != expected:
                raise ValueError(
                    f"main_subject {subject!r} must match focus {focus!r} as {expected!r}"
                )
        return values


class SceneObjective(BaseModel):
    audience_understanding: str = Field(..., min_length=8, max_length=240)
    focus: str = Field(..., min_length=3, max_length=160)
    change: str = Field(..., min_length=3, max_length=240)
    narrative_event_scene: int = Field(..., ge=0)
    why_scene_exists: str = Field(..., min_length=8, max_length=240)
    relation_previous: str = Field("", max_length=200)
    relation_next: str = Field("", max_length=200)
    visual_objective: str = Field(..., min_length=8, max_length=240)
    emotional_effect: str = Field(..., min_length=3, max_length=120)


class SceneStoryboard(BaseModel):
    index: int = Field(..., ge=0)
    beat: Literal["hook", "context", "escalation", "climax", "ending"]
    environment: str = Field(..., regex=IDENTIFIER, max_length=32)
    objective: SceneObjective
    blocking: List[CharacterBlocking] = Field(..., min_items=1)
    actions: List[StoryboardAction] = Field(..., min_items=1)
    visible_props: List[str] = Field(default_factory=list)
    environment_events: List[str] = Field(default_factory=list)
    camera: List[CameraIntent] = Field(..., min_items=1)
    visual_summary: str = Field(..., min_length=12, max_length=500)

    @validator("index")
    def _index_matches(cls, value: int, values) -> int:
        objective = values.get("objective")
        if objective is not None and objective.narrative_event_scene != value:
            raise ValueError("objective event scene must match the scene index")
        return value


class VisualClue(BaseModel):
    clue: str = Field(..., min_length=3, max_length=240)
    planted_scene: int = Field(..., ge=0)
    visual: str = Field(..., min_length=8, max_length=240)
    payoff_scene: int = Field(..., ge=0)
    evidence: List[str] = Field(..., min_items=1, max_items=6)

    @validator("payoff_scene")
    def _payoff_after_plant(cls, value: int, values) -> int:
        planted = values.get("planted_scene", 0)
        if value <= planted:
            raise ValueError("visual clue payoff must be after the planted scene")
        return value


class Storyboard(BaseModel):
    schema_version: str = STORYBOARD_SCHEMA_VERSION
    story_title: str = Field(..., min_length=3, max_length=90)
    story_schema_version: str = ""
    story_seed: int = 0
    story_duration: float = Field(..., gt=0)
    archetype: str = Field(..., min_length=2, max_length=40)
    protagonist_id: str = Field(..., regex=IDENTIFIER, max_length=32)
    coordinate_system: dict = Field(default_factory=lambda: dict(COORDINATE_SYSTEM))
    scenes: List[SceneStoryboard] = Field(..., min_items=3)
    props: List[StoryboardProp] = Field(default_factory=list)
    environment_events: List[EnvironmentEvent] = Field(default_factory=list)
    twist_clues: List[VisualClue] = Field(default_factory=list)
    notes: str = ""
    generator: str = "storyboard-template"
    created_utc: str = ""

    @root_validator(skip_on_failure=True)
    def _unique_ids_and_order(cls, values):
        scenes = values.get("scenes", [])
        for expected, scene in enumerate(scenes):
            if scene.index != expected:
                raise ValueError(
                    f"storyboard scenes must be ordered 0..n; found {scene.index} at {expected}"
                )
        prop_ids = [prop.id for prop in values.get("props", [])]
        if len(prop_ids) != len(set(prop_ids)):
            raise ValueError("prop ids must be unique")
        event_ids = [event.id for event in values.get("environment_events", [])]
        if len(event_ids) != len(set(event_ids)):
            raise ValueError("environment event ids must be unique")
        action_ids = [action.id for scene in scenes for action in scene.actions]
        if len(action_ids) != len(set(action_ids)):
            raise ValueError("action ids must be globally unique")
        camera_ids = [camera.id for scene in scenes for camera in scene.camera]
        if len(camera_ids) != len(set(camera_ids)):
            raise ValueError("camera intent ids must be globally unique")

        props_by_id = {prop.id: prop for prop in values.get("props", [])}
        events_by_id = {event.id: event for event in values.get("environment_events", [])}
        for scene in scenes:
            for prop_id in scene.visible_props:
                if prop_id not in props_by_id:
                    raise ValueError(f"scene {scene.index} references unknown visible prop {prop_id}")
            for event_id in scene.environment_events:
                if event_id not in events_by_id:
                    raise ValueError(f"scene {scene.index} references unknown environment event {event_id}")
            for action in scene.actions:
                if action.target_prop and action.target_prop not in props_by_id:
                    raise ValueError(
                        f"action {action.id} references unknown prop {action.target_prop}"
                    )
                if action.target_prop and action.target_prop not in scene.visible_props:
                    raise ValueError(
                        f"action {action.id} targets prop {action.target_prop} not visible in scene {scene.index}"
                    )
        for clue in values.get("twist_clues", []):
            if clue.planted_scene >= len(scenes) or clue.payoff_scene >= len(scenes):
                raise ValueError("visual clue references an unknown scene")
        return values


def layer_for_y(y: float) -> str:
    if y >= 1.0:
        return "foreground"
    if y <= -1.0:
        return "background"
    return "midground"


def validate_storyboard_dict(data: dict) -> Storyboard:
    return Storyboard.parse_obj(data)
