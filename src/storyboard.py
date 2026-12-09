"""Phase C storyboard intelligence.

Turns a validated Phase B ``Story`` into a visual plan, then validates it.
The planner is deterministic and offline: no paid API and no Blender needed.

The important promise is not "every sentence gets an action". It is that every
narrative event has a visible change, every character is somewhere defensible,
story-critical props have a tracked introduction, and every foreshadowed twist
clue is actually shown before it pays off.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from .models import NARRATIVE_ARCHETYPES, Scene, Story
from .story_templates import TEMPLATES
from .storyboard_hints import STORYBOARD_HINTS, hints_for_template
from .storyboard_models import (
    ACTION_TYPES,
    COORDINATE_SYSTEM,
    FRAMINGS,
    STORYBOARD_SCHEMA_VERSION,
    TARGETED_ACTIONS,
    CameraIntent,
    CharacterBlocking,
    EnvironmentEvent,
    PropAppearance,
    PropStateChange,
    SceneObjective,
    SceneStoryboard,
    StagePoint,
    Storyboard,
    StoryboardAction,
    StoryboardProp,
    VisualClue,
    layer_for_y,
)
from .utils import utc_now

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", str(value).lower())


def _tokens(value: str) -> Set[str]:
    return {token for token in _norm(value).split() if len(token) > 2}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _short(value: Any, limit: int, fallback: str = "") -> str:
    text = " ".join(str(value or fallback).split())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return (cut or text[: limit - 1]).rstrip(",;:") + "…"


def _character_label(story: Story, character_id: str) -> str:
    for character in story.characters:
        if character.id == character_id:
            return character.name
    return character_id


def _scene_event(story: Story, scene_index: int):
    for event in story.narrative_events:
        if event.scene == scene_index:
            return event
    return None


def _clue_scenes(story: Story) -> Dict[int, List[str]]:
    found: Dict[int, List[str]] = {}
    if story.twist is None:
        return found
    for clue in story.twist.clues:
        found.setdefault(clue.planted_scene, []).append(clue.clue)
    return found


def _template_id_for_story(story: Story) -> Optional[str]:
    title = _norm(story.title).strip()
    for template in TEMPLATES:
        if _norm(template["title"]).strip() == title:
            return template["id"]
    # Provider stories may append a subtitle; match the leading title unless
    # the wording is too short to be meaningful.
    if len(title) >= 18:
        for template in TEMPLATES:
            candidate = _norm(template["title"]).strip()
            if candidate and candidate in title and template["archetype"] == story.story_archetype:
                return template["id"]
    return None


# Ordered narration cues. First match wins; this keeps action choice explainable.
_CUE_ACTIONS: List[Tuple[Tuple[str, ...], str]] = [
    (("climbed", "climb", "climbing"), "reach"),
    (("grabbed", "grab", "caught", "pulled", "pull"), "pull"),
    (("pushed", "push"), "push"),
    (("picked", "pick up", "lifted", "lift"), "lift"),
    (("dropped", "drop"), "drop"),
    (("gave", "give", "handed", "hand"), "give"),
    (("received", "receive", "took", "take"), "receive"),
    (("ran", "run", "running", "chased", "escape"), "run"),
    (("walked", "walk", "stepped"), "walk"),
    (("opened", "open", "unlocked"), "interact_prop"),
    (("held", "hold", "carrying", "carry"), "hold"),
    (("protected", "protect", "shield"), "protect"),
    (("followed", "follow"), "follow"),
    (("pointed", "point"), "point"),
    (("laughed", "laugh", "cried", "cry", "shake", "shook", "trembl"), "react"),
    (("sat", "sit", "bench"), "sit"),
    (("stood", "stand", "rose"), "stand"),
    (("turned", "turn"), "turn"),
    (("looked", "look", "saw", "stared", "watched"), "look"),
]

_MOVEMENT_ACTIONS = {"walk", "run", "escape", "follow", "sit", "stand"}


def _cue_action(*texts: str) -> str:
    blob = " ".join(str(text or "") for text in texts).lower()
    for words, action in _CUE_ACTIONS:
        for word in words:
            if re.search(rf"\b{re.escape(word)}\b", blob):
                return action
    return "look"


def _action_phrase(action: str, actor_name: str, target_name: str = "") -> str:
    phrases = {
        "walk": "walks toward",
        "run": "runs toward",
        "stop": "stops",
        "turn": "turns",
        "look": "looks at",
        "point": "points at",
        "reach": "reaches for",
        "grab": "grabs",
        "hold": "holds",
        "push": "pushes",
        "pull": "pulls",
        "lift": "lifts",
        "drop": "drops",
        "sit": "sits on",
        "stand": "stands at",
        "react": "reacts to",
        "give": "gives it to",
        "receive": "receives it from",
        "follow": "follows",
        "escape": "escapes toward",
        "protect": "steps in front of",
        "interact_prop": "opens",
    }
    phrase = phrases.get(action, "acts on")
    if target_name:
        return f"{actor_name} {phrase} {target_name}".strip()
    alone = {
        "walk": "walks",
        "run": "runs",
        "stop": "stops",
        "turn": "turns",
        "look": "looks",
        "point": "points",
        "reach": "reaches",
        "grab": "grabs",
        "hold": "holds",
        "push": "pushes",
        "pull": "pulls",
        "lift": "lifts",
        "drop": "drops",
        "sit": "sits",
        "stand": "stands",
        "react": "reacts",
        "follow": "follows",
        "escape": "escapes",
        "protect": "steps forward",
        "interact_prop": "interacts",
        "give": "offers something",
        "receive": "takes something",
    }
    return f"{actor_name} {alone.get(action, 'moves')}".strip()


_ENV_CUES: List[Tuple[Tuple[str, ...], str, str]] = [
    (("caught fire", "on fire", "smoke", "burned", "burnt"), "fire", "Smoke and flame climb through the scene."),
    (("cracked", "cracks", "crack"), "ground_crack", "The ground splits in a visible crack."),
    (("tilted", "tilt", "leans", "leaning"), "building_tilt", "A structure leans out of true."),
    (("flickered", "flicker", "lights went", "dark"), "lights_off", "The lights stutter and dim."),
    (("opened", "opens", "swung open"), "door_open", "A door swings open on screen."),
    (("closed", "closes", "shut"), "door_close", "A door closes with weight."),
    (("stretched", "repeated", "repeating", "stretch"), "environment_transform", "The space itself stretches and repeats."),
    (("floated", "float", "gravity", "drifted"), "environment_transform", "Objects and people drift out of normal gravity."),
    (("shook", "shakes", "settled", "shudder"), "environment_transform", "The environment shudders and settles."),
    (("broke", "broken", "crash", "crashed", "bug", "glitch"), "machine_activate", "Screens and machinery glitch into motion."),
    (("fell", "fall", "dropped", "piled"), "object_fall", "Objects fall through the frame."),
    (("turned into", "transformed", "became a"), "environment_transform", "A visible transformation changes the scene."),
]


def _generic_environment_event(scene: Scene, story: Story, index: int) -> Optional[EnvironmentEvent]:
    blob = " ".join([scene.narration, scene.title]).lower()
    for words, event_type, visual in _ENV_CUES:
        if any(word in blob for word in words):
            event = _scene_event(story, scene.index)
            return EnvironmentEvent(
                id=f"ev_scene_{scene.index}",
                type=event_type,
                scene=scene.index,
                affected=scene.environment,
                trigger=_short(
                    event.why if event is not None else scene.title,
                    190,
                    f"The events of scene {scene.index}",
                ),
                visual_change=visual,
                narrative_consequence=_short(
                    event.change if event is not None else scene.consequence,
                    230,
                    "The scene changes state.",
                ),
                persists=True,
                state_after=f"scene_{scene.index}_{event_type}",
            )
    return None


# Global fallback prop lexicon for provider stories without curated hints.
_PROP_LEXICON: List[Dict[str, Any]] = [
    {"id": "locker", "name": "Locker", "description": "A school locker that matters to the mystery.", "importance": "critical", "keywords": ["locker"]},
    {"id": "teddy_bear", "name": "Teddy bear", "description": "A childhood toy carrying an emotional history.", "importance": "critical", "keywords": ["teddy", "bear"]},
    {"id": "letter", "name": "Letter", "description": "A handwritten letter that changes what the protagonist knows.", "importance": "critical", "keywords": ["letter", "note"]},
    {"id": "music_box", "name": "Music box", "description": "A small object whose sound signals the uncanny.", "importance": "critical", "keywords": ["music box"]},
    {"id": "coin", "name": "Coin", "description": "A coin with a rule that drives the story.", "importance": "critical", "keywords": ["coin"]},
    {"id": "guitar", "name": "Guitar", "description": "An instrument tied to a relationship.", "importance": "critical", "keywords": ["guitar"]},
    {"id": "diary", "name": "Diary", "description": "A written record from another time.", "importance": "critical", "keywords": ["diary", "journal"]},
    {"id": "door", "name": "Door", "description": "A door that should not be there.", "importance": "critical", "keywords": ["door"]},
    {"id": "phone", "name": "Phone", "description": "A phone carrying a message or a cost.", "importance": "supporting", "keywords": ["phone"]},
    {"id": "key", "name": "Key", "description": "A key that unlocks a payoff.", "importance": "critical", "keywords": ["key"]},
    {"id": "badge", "name": "Badge", "description": "An identity token hidden in plain sight.", "importance": "critical", "keywords": ["badge", "backpack"]},
    {"id": "notebook", "name": "Notebook", "description": "Notes that reveal hidden work.", "importance": "supporting", "keywords": ["notebook"]},
    {"id": "trophy", "name": "Trophy", "description": "A prize that someone else claims.", "importance": "supporting", "keywords": ["trophy"]},
    {"id": "microphone", "name": "Microphone", "description": "A microphone that makes a public reveal possible.", "importance": "supporting", "keywords": ["microphone", "mic"]},
    {"id": "envelopes", "name": "Envelopes", "description": "Envelopes that hide the real plan.", "importance": "critical", "keywords": ["envelope"]},
    {"id": "card", "name": "Card", "description": "A card people sign for a hidden reason.", "importance": "supporting", "keywords": ["card"]},
    {"id": "lunch", "name": "Lunch", "description": "A lunch used to show power and compliance.", "importance": "supporting", "keywords": ["lunch"]},
    {"id": "groceries", "name": "Groceries", "description": "Groceries that make a transformation concrete.", "importance": "supporting", "keywords": ["groceries"]},
    {"id": "rope", "name": "Rope", "description": "A rope used to hold someone steady.", "importance": "supporting", "keywords": ["rope"]},
    {"id": "medicine", "name": "Medicine", "description": "Medicine that motivates a sacrifice.", "importance": "critical", "keywords": ["medicine"]},
    {"id": "shadow", "name": "Shadow", "description": "A shadow used as a visual omen.", "importance": "critical", "keywords": ["shadow"]},
    {"id": "number", "name": "Number", "description": "A visible score floating above characters.", "importance": "critical", "keywords": ["number"]},
    {"id": "cat", "name": "Cat", "description": "An animal whose rescue drives the climax.", "importance": "supporting", "keywords": ["cat"]},
    {"id": "bread", "name": "Bread", "description": "Food used to show sharing.", "importance": "supporting", "keywords": ["bread", "roll"]},
]


# ---------------------------------------------------------------------------
# Reports and errors
# ---------------------------------------------------------------------------


@dataclass
class StoryboardReport:
    passed: bool
    checks: Dict[str, bool] = field(default_factory=dict)
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "checks": self.checks,
            "issues": self.issues,
            "warnings": self.warnings,
        }


class StoryboardError(ValueError):
    def __init__(self, report: StoryboardReport) -> None:
        self.report = report
        detail = "; ".join(report.issues[:4]) or "storyboard validation failed"
        super().__init__(detail)


class StoryboardContractError(ValueError):
    """The story is too old/empty to storyboard, with an actionable message."""


@dataclass
class StoryboardResult:
    storyboard: Storyboard
    report: StoryboardReport
    generator: str
    attempts: int


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def _prop_specs(story: Story, template_id: Optional[str], use_hints: bool) -> List[Dict[str, Any]]:
    scene_count = len(story.scenes)
    hints = hints_for_template(template_id) if (template_id and use_hints) else {}
    specs: List[Dict[str, Any]] = []
    seen: Set[str] = set()

    for hint in hints.get("props", []):
        scenes = [int(index) for index in hint.get("scenes", []) if 0 <= int(index) < scene_count]
        if not scenes:
            scenes = [
                scene.index
                for scene in story.scenes
                if any(word in scene.narration.lower() for word in hint.get("keywords", []))
            ]
        if not scenes:
            continue
        prop_id = str(hint["id"])
        if prop_id in seen:
            continue
        seen.add(prop_id)
        specs.append(
            {
                "id": prop_id,
                "name": str(hint["name"]),
                "description": str(hint["description"]),
                "importance": hint.get("importance", "supporting"),
                "twist_related": bool(hint.get("twist_related", False)),
                "holder": hint.get("holder"),
                "scenes": scenes,
                "keywords": list(hint.get("keywords", [])),
                "states": dict(hint.get("states", {})),
            }
        )

    # Curated hints already name the story's important objects. Adding the
    # generic lexicon on top creates duplicate props and false twist objects.
    if specs and use_hints:
        return specs

    for lexicon in _PROP_LEXICON:
        prop_id = lexicon["id"]
        if prop_id in seen:
            continue
        scenes = [
            scene.index
            for scene in story.scenes
            if any(re.search(rf"\b{re.escape(word)}\b", scene.narration.lower()) for word in lexicon["keywords"])
        ]
        # Twist-related clues may name the prop even when narration implies it.
        if story.twist is not None:
            for clue in story.twist.clues:
                if any(word in clue.clue.lower() for word in lexicon["keywords"]):
                    if clue.planted_scene not in scenes:
                        scenes.append(clue.planted_scene)
        if not scenes:
            continue
        seen.add(prop_id)
        reveal_scene = story.twist.reveal_scene if story.twist is not None else -1
        specs.append(
            {
                "id": prop_id,
                "name": lexicon["name"],
                "description": lexicon["description"],
                "importance": lexicon["importance"],
                "twist_related": bool(
                    story.twist
                    and reveal_scene in scenes
                    and min(scenes) < reveal_scene
                ),
                "holder": None,
                "scenes": sorted(set(scenes)),
                "keywords": list(lexicon["keywords"]),
                "states": {},
            }
        )
    return specs


def _scene_anchor(scene: Scene, story: Story, prop_specs: Sequence[Dict[str, Any]]) -> Optional[str]:
    """Pick the prop most likely to be the focus of a scene."""
    visible = [
        spec
        for spec in prop_specs
        if scene.index in spec["scenes"]
    ]
    for spec in visible:
        if spec["importance"] == "critical":
            return spec["id"]
    return visible[0]["id"] if visible else None


def _preset_position(index: int) -> Tuple[float, float]:
    presets = [(-1.6, 0.35), (1.7, 0.15), (0.15, -0.9), (-3.0, 0.7), (3.0, 0.7)]
    return presets[index % len(presets)]


def _prop_anchor(
    prop_id: str,
    scene_index: int,
    blocking: Dict[str, CharacterBlocking],
    prop_specs: Sequence[Dict[str, Any]],
) -> Tuple[float, float]:
    spec = next((item for item in prop_specs if item["id"] == prop_id), None)
    if spec is None:
        return (0.0, 0.0)
    holder = spec.get("holder")
    if holder in blocking:
        end = blocking[holder].end
        return (_clamp(end.x + 0.35, -6.0, 6.0), _clamp(end.y - 0.05, -3.5, 3.5))
    return (_clamp(-2.0 + 0.8 * (scene_index % 5), -6.0, 6.0), _clamp(-0.4 + 0.3 * scene_index, -3.5, 3.5))


def _facing_toward(start: Tuple[float, float], target: Optional[Tuple[float, float]]) -> float:
    if target is None:
        return 0.0
    dx = target[0] - start[0]
    dy = target[1] - start[1]
    if abs(dx) + abs(dy) < 0.01:
        return 0.0
    return round(math.degrees(math.atan2(dx, dy)) % 360.0, 1)


def _orientation(facing: float) -> str:
    delta = min(facing, 360.0 - facing)
    if delta <= 22.5:
        return "front"
    if delta <= 67.5:
        return "three_quarter"
    if delta <= 112.5:
        return "profile"
    return "back"


def _plan_blocking(
    story: Story,
    prop_specs: Sequence[Dict[str, Any]],
) -> Dict[int, List[CharacterBlocking]]:
    positions: Dict[str, Tuple[float, float]] = {}
    all_blocking: Dict[int, List[CharacterBlocking]] = {}
    scene_by_index = {scene.index: scene for scene in story.scenes}

    for scene in story.scenes:
        current: Dict[str, CharacterBlocking] = {}
        event = _scene_event(story, scene.index)
        focus_prop = _scene_anchor(scene, story, prop_specs)
        cue = _cue_action(scene.narration, scene.title, event.what if event else "")
        # Anchor prop positions need holder positions, so use a provisional map.
        provisional = {character_id: value for character_id, value in positions.items()}
        # Pre-create the protagonist so a holder prop can anchor to them.
        if story.protagonist_id not in provisional and scene.characters:
            provisional[story.protagonist_id] = _preset_position(0)

        for order, character_id in enumerate(scene.characters):
            start = positions.get(character_id)
            if start is None:
                if character_id == story.protagonist_id:
                    start = _preset_position(0)
                else:
                    start = _preset_position(order)
            target_anchor: Optional[Tuple[float, float]] = None
            if focus_prop is not None:
                target_anchor = _prop_anchor(focus_prop, scene.index, current, prop_specs)
            if target_anchor is None and character_id == story.protagonist_id and order > 0:
                partner = scene.characters[0]
                if partner in current:
                    target_anchor = current[partner].end.as_tuple()

            moving = character_id == story.protagonist_id and cue in _MOVEMENT_ACTIONS
            if character_id != story.protagonist_id and cue in {"protect", "grab", "give", "receive", "pull"}:
                moving = True
            if event is not None and event.actor == character_id and cue in {"run", "escape", "follow", "walk"}:
                moving = True

            end = start
            if moving and target_anchor is not None:
                dx = target_anchor[0] - start[0]
                dy = target_anchor[1] - start[1]
                distance = math.hypot(dx, dy)
                speed = {"run": 1.1, "escape": 1.1, "follow": 0.9}.get(cue, 0.55)
                limit = min(3.4, max(0.6, speed * scene.duration))
                step = min(distance, limit)
                if distance > 0.01:
                    end = (
                        start[0] + dx / distance * step,
                        start[1] + dy / distance * step,
                    )
            end = (_clamp(end[0], -6.0, 6.0), _clamp(end[1], -3.5, 3.5))

            attention = focus_prop or "scene"
            if character_id != story.protagonist_id and story.protagonist_id in scene.characters:
                attention = story.protagonist_id
            facing = _facing_toward(end, target_anchor)
            if character_id != story.protagonist_id and story.protagonist_id in current:
                facing = _facing_toward(end, current[story.protagonist_id].end.as_tuple())
            elif target_anchor is None:
                facing = 0.0

            path: List[StagePoint] = []
            if math.hypot(end[0] - start[0], end[1] - start[1]) > 0.05:
                path = [
                    StagePoint(x=round(start[0], 2), y=round(start[1], 2)),
                    StagePoint(
                        x=round((start[0] + end[0]) / 2.0, 2),
                        y=round((start[1] + end[1]) / 2.0, 2),
                    ),
                    StagePoint(x=round(end[0], 2), y=round(end[1], 2)),
                ]

            next_scene = scene_by_index.get(scene.index + 1)
            end_emotion = next_scene.emotion if next_scene is not None and character_id == story.protagonist_id else scene.emotion
            decision = _short(scene.decision or (event.decision if event else ""), 120, "the scene changes")
            consequence = _short(scene.consequence or (event.change if event else ""), 120, "the next beat begins")
            blocking = CharacterBlocking(
                character=character_id,
                start=StagePoint(x=round(start[0], 2), y=round(start[1], 2)),
                end=StagePoint(x=round(end[0], 2), y=round(end[1], 2)),
                facing=facing,
                orientation=_orientation(facing),
                path=path,
                interaction_distance=(
                    round(math.dist(end, target_anchor), 2) if target_anchor is not None else None
                ),
                layer=layer_for_y(end[1]),
                attention_target=attention,
                emotion_start=scene.emotion,
                emotion_end=end_emotion,
                start_state=_short(f"before: {scene.title}", 150, "scene start"),
                end_state=_short(f"after: {consequence}", 150, "scene end"),
            )
            current[character_id] = blocking
            positions[character_id] = end

        all_blocking[scene.index] = list(current.values())
    return all_blocking


def _visible_props(scene_index: int, prop_specs: Sequence[Dict[str, Any]]) -> List[str]:
    return [spec["id"] for spec in prop_specs if scene_index in spec["scenes"]]


def _diversify(core: str, history: Sequence[str]) -> str:
    if len(history) >= 2 and history[-1] == history[-2] == core:
        for fallback in ("look", "turn", "reach", "react", "walk"):
            if fallback != core:
                return fallback
    return core


def _plan_actions(
    story: Story,
    scene: Scene,
    visible_props: Sequence[str],
    prop_specs: Sequence[Dict[str, Any]],
    previous_actions: Sequence[str],
    protagonist_history: Sequence[str],
) -> List[StoryboardAction]:
    event = _scene_event(story, scene.index)
    actor = story.protagonist_id
    if event is not None and event.actor in scene.characters:
        actor = event.actor
    other = next((character for character in scene.characters if character != actor), None)
    main_prop = next(
        (
            spec["id"]
            for spec in prop_specs
            if spec["id"] in visible_props and spec.get("importance") == "critical"
        ),
        visible_props[0] if visible_props else None,
    )
    cue = _diversify(
        _cue_action(
            scene.narration,
            scene.title,
            event.what if event else "",
            scene.decision,
        ),
        previous_actions,
    )
    actions: List[StoryboardAction] = []

    def add(
        action_type: str,
        action_actor: str,
        start_fraction: float,
        length_fraction: float,
        target_prop: Optional[str] = None,
        target_character: Optional[str] = None,
        purpose: str = "",
        expected: str = "",
    ) -> None:
        if action_type in TARGETED_ACTIONS and not (target_prop or target_character):
            if main_prop is not None:
                target_prop = main_prop
            elif other is not None and other != action_actor:
                target_character = other
            else:
                action_type = "look"
        start = round(_clamp(scene.duration * start_fraction, 0.05, max(0.05, scene.duration - 0.45)), 2)
        length = _clamp(scene.duration * length_fraction, 0.5, max(0.5, scene.duration - start - 0.05))
        end = round(min(scene.duration - 0.02, start + length), 2)
        if end <= start + 0.15:
            end = round(min(scene.duration - 0.01, start + 0.6), 2)
        scene_change = _short(scene.consequence or (event.change if event else ""), 110, "the beat advances")
        actions.append(
            StoryboardAction(
                id=f"act_s{scene.index}_{len(actions)}",
                actor=action_actor,
                action=action_type,  # type: ignore[arg-type]
                target_character=target_character,
                target_prop=target_prop,
                start=start,
                end=end,
                start_state=f"before {scene.title}",
                end_state=_short(scene_change, 150, "the beat advances"),
                purpose=_short(purpose or (event.what if event else scene.purpose), 230, "Advance the scene"),
                expected_result=_short(expected or scene_change, 230, "The scene changes"),
            )
        )

    add(
        cue,
        actor,
        0.06,
        0.34,
        purpose=_short(scene.purpose or (event.what if event else ""), 230, "Advance the scene"),
        expected=_short(scene.consequence or (event.change if event else ""), 230, "The scene changes"),
    )

    if len(actions) < 3 and other is not None:
        interaction = "give" if any(word in scene.narration.lower() for word in ("gave", "give", "brought", "handed")) else (
            "protect" if any(word in scene.narration.lower() for word in ("protect", "shield", "grabbed")) else "react"
        )
        add(
            interaction,
            other,
            0.5,
            0.24,
            target_character=actor if interaction in {"protect", "give", "receive"} else None,
            target_prop=None if interaction != "react" else main_prop,
            purpose=_short(
                f"Show {_character_label(story, other)} reacting to {_character_label(story, actor)}",
                230,
                "Show a reaction",
            ),
            expected=_short(scene.consequence or "The relationship changes", 230, "The relationship changes"),
        )

    # The protagonist must always visibly act, even when another character is
    # the event actor.
    if not any(action.actor == story.protagonist_id for action in actions):
        add(
            "look",
            story.protagonist_id,
            0.68,
            0.2,
            target_prop=main_prop,
            target_character=None if main_prop else other,
            purpose=_short(
                f"{_character_label(story, story.protagonist_id)} witnesses the turn",
                230,
                "Show the protagonist witnessing the event",
            ),
            expected=_short(scene.consequence or "The protagonist is changed", 230, "The protagonist is changed"),
        )

    # Keep the protagonist's body language specific. Three identical generic
    # reactions in a row are exactly the filler Phase C is meant to reject.
    protagonist_actions = [action for action in actions if action.actor == story.protagonist_id]
    if protagonist_actions and len(protagonist_history) >= 2:
        current = protagonist_actions[0].action
        if current == protagonist_history[-1] == protagonist_history[-2]:
            for fallback in ("turn", "look", "stand", "walk", "point"):
                if fallback not in protagonist_history[-2:]:
                    break
            else:
                fallback = "turn"
            protagonist_actions[0].action = fallback  # type: ignore[assignment]
            if fallback == "point" and not (
                protagonist_actions[0].target_prop or protagonist_actions[0].target_character
            ):
                if main_prop:
                    protagonist_actions[0].target_prop = main_prop
                elif other:
                    protagonist_actions[0].target_character = other
                else:
                    protagonist_actions[0].action = "turn"  # type: ignore[assignment]
    return actions[:3]


def _materialise_props(
    story: Story,
    prop_specs: Sequence[Dict[str, Any]],
    blocking_by_scene: Dict[int, List[CharacterBlocking]],
    hint_data: Dict[str, Any],
) -> Tuple[List[StoryboardProp], Dict[str, List[str]]]:
    props: List[StoryboardProp] = []
    visible: Dict[str, List[str]] = {scene.index: [] for scene in story.scenes}
    reveal_scene = story.twist.reveal_scene if story.twist is not None else None

    for spec in prop_specs:
        appearances: List[PropAppearance] = []
        previous_scene: Optional[int] = None
        previous_holder: Optional[str] = None
        previous_state: Optional[str] = None
        state_changes: List[PropStateChange] = []
        for scene_index in sorted(set(spec["scenes"])):
            scene = story.scenes[scene_index]
            scene_blocking = {item.character: item for item in blocking_by_scene.get(scene_index, [])}
            holder = spec.get("holder")
            if holder and holder not in scene.characters:
                holder = story.protagonist_id if story.protagonist_id in scene.characters else None
            position = _prop_anchor(spec["id"], scene_index, scene_blocking, prop_specs)
            state = str(spec.get("states", {}).get(scene_index) or (previous_state or "present"))
            transition_parts: List[str] = []
            if previous_scene is not None and scene_index - previous_scene > 1:
                transition_parts.append(
                    f"Off-screen between scenes {previous_scene} and {scene_index}; reintroduced here."
                )
            if previous_holder != holder:
                if previous_holder:
                    transition_parts.append(f"Transferred from {previous_holder} to {holder or 'the scene'}.")
                elif holder:
                    transition_parts.append(f"Taken up by {holder}.")
            if previous_state is not None and state != previous_state:
                state_changes.append(
                    PropStateChange(
                        scene=scene_index,
                        state=state,
                        note=_short(f"Changed from {previous_state} to {state}.", 190, "State changed."),
                    )
                )
            appearances.append(
                PropAppearance(
                    scene=scene_index,
                    holder=holder,
                    position=StagePoint(x=round(position[0], 2), y=round(position[1], 2)),
                    state=state,
                    transition=_short(" ".join(transition_parts), 190, ""),
                )
            )
            visible[scene_index].append(spec["id"])
            previous_scene = scene_index
            previous_holder = holder
            previous_state = state

        if (
            reveal_scene is not None
            and spec.get("twist_related")
            and reveal_scene in spec["scenes"]
            and not any(change.scene == reveal_scene for change in state_changes)
        ):
            state_changes.append(
                PropStateChange(
                    scene=reveal_scene,
                    state="payoff",
                    note="The object's meaning is revealed at the twist.",
                )
            )
        props.append(
            StoryboardProp(
                id=spec["id"],
                name=str(spec["name"]),
                description=str(spec["description"]),
                importance=spec.get("importance", "supporting"),
                first_appearance=min(item.scene for item in appearances),
                appearances=appearances,
                state_changes=sorted(state_changes, key=lambda item: item.scene),
                holder=spec.get("holder"),
                twist_related=bool(spec.get("twist_related", False)),
            )
        )
    return props, visible


def _plan_environment_events(
    story: Story,
    hint_data: Dict[str, Any],
    use_hints: bool,
) -> List[EnvironmentEvent]:
    events: List[EnvironmentEvent] = []
    seen: Set[str] = set()
    environment_ids = {environment.id for environment in story.environments}
    if use_hints:
        for hint in hint_data.get("environment_events", []):
            scene_index = int(hint.get("scene", -1))
            if not (0 <= scene_index < len(story.scenes)):
                continue
            event_id = str(hint["id"])
            if event_id in seen:
                continue
            affected = hint.get("affected")
            if affected not in environment_ids:
                affected = story.scenes[scene_index].environment
            events.append(
                EnvironmentEvent(
                    id=event_id,
                    type=hint["type"],
                    trigger=_short(hint["trigger"], 190, "Scene action"),
                    scene=scene_index,
                    affected=affected,
                    visual_change=_short(hint["visual_change"], 230, "The environment changes."),
                    narrative_consequence=_short(hint["narrative_consequence"], 230, "The story changes."),
                    persists=bool(hint.get("persists", True)),
                    state_after=_short(hint["state_after"], 110, "changed"),
                )
            )
            seen.add(event_id)
    if not events:
        for scene in story.scenes:
            event = _generic_environment_event(scene, story, 0)
            if event is not None and event.id not in seen:
                events.append(event)
                seen.add(event.id)
    return events


def _twist_visual(
    story: Story,
    clue_index: int,
    clue_text: str,
    hint_data: Dict[str, Any],
) -> str:
    visuals = hint_data.get("clue_visuals", []) if hint_data else []
    if clue_index < len(visuals):
        return _short(visuals[clue_index], 230, clue_text)
    protagonist = _character_label(story, story.protagonist_id)
    if story.twist is not None and story.twist.reveal_scene == story.twist.clues[clue_index].planted_scene:
        return _short(f"{protagonist} sees the clue in the same beat as the reveal: {clue_text}", 230, clue_text)
    return _short(f"The camera shows the clue, not just the narration: {clue_text}", 230, clue_text)


def _plan_camera(
    story: Story,
    scene: Scene,
    prop_specs: Sequence[Dict[str, Any]],
    visible_props: Sequence[str],
    event,
    clue_texts: Sequence[str],
) -> List[CameraIntent]:
    protagonist = story.protagonist_id
    actor = event.actor if event is not None and event.actor in scene.characters else protagonist
    main_prop = next(
        (prop_id for prop_id in visible_props if any(
            spec["id"] == prop_id and spec.get("importance") == "critical" for spec in prop_specs
        )),
        visible_props[0] if visible_props else None,
    )
    reveal_scene = story.twist.reveal_scene if story.twist is not None else None
    is_reveal = reveal_scene == scene.index
    has_clue = bool(clue_texts)

    if is_reveal:
        focus = "prop" if main_prop else "character"
        focus_id = main_prop or actor
        framing = "insert" if main_prop else "reveal"
        needs_reveal = True
    elif has_clue:
        focus = "prop" if main_prop else "character"
        focus_id = main_prop or protagonist
        framing = "insert" if main_prop else "closeup"
        needs_reveal = False
    elif scene.beat == "hook":
        focus, focus_id, framing = "character", protagonist, "closeup"
        needs_reveal = False
    elif scene.beat == "context":
        focus, focus_id, framing = "environment", scene.environment, "wide"
        needs_reveal = False
    elif scene.beat == "escalation":
        focus, focus_id, framing = "character", actor, "tracking"
        needs_reveal = False
    elif scene.beat == "climax":
        focus, focus_id, framing = ("prop", main_prop, "reveal") if main_prop else ("character", actor, "reaction")
        needs_reveal = False
    else:
        focus, focus_id, framing = "environment", scene.environment, "wide"
        needs_reveal = False

    main_subject = "scene" if focus == "scene" else f"{focus}:{focus_id}"
    details: List[str] = []
    if event is not None:
        details.append(_short(event.what, 170, "the scene event"))
    if main_prop:
        prop_name = next((spec["name"] for spec in prop_specs if spec["id"] == main_prop), main_prop)
        details.append(f"{prop_name} must be visibly present")
    for clue in clue_texts:
        details.append(_short(f"Clue: {clue}", 170, "clue"))
    if not details:
        details = [_short(scene.title, 170, "the scene subject")]

    reveal_text = (
        _short(story.twist.reveal, 230, "The twist lands")
        if is_reveal and story.twist is not None
        else _short(event.change if event is not None else scene.consequence, 230, "The scene changes")
    )
    purpose = (
        _short(f"Reveal the twist: {story.twist.reveal}", 190, "Reveal the twist")
        if is_reveal and story.twist is not None
        else _short(scene.purpose or (event.what if event is not None else scene.title), 190, "Advance the scene")
    )
    camera = [
        CameraIntent(
            id=f"cam_s{scene.index}_0",
            shot_purpose=purpose,
            main_subject=main_subject,
            reveal=reveal_text,
            framing=framing,  # type: ignore[arg-type]
            required_details=details[:6],
            needs_reveal=needs_reveal,
            focus=focus,  # type: ignore[arg-type]
            focus_id=str(focus_id),
        )
    ]

    # Add a second, purposeful angle: a prop insert or a reaction shot.
    if len(camera) < 2:
        if main_prop and main_prop != focus_id:
            prop_name = next((spec["name"] for spec in prop_specs if spec["id"] == main_prop), main_prop)
            camera.append(
                CameraIntent(
                    id=f"cam_s{scene.index}_1",
                    shot_purpose=_short(f"Insert on {prop_name} to anchor the story object", 190, "Prop insert"),
                    main_subject=f"prop:{main_prop}",
                    reveal=_short(event.change if event is not None else scene.consequence, 230, "The object matters"),
                    framing="insert",
                    required_details=[f"{prop_name} in clear view", _short(scene.title, 150, "scene")],
                    needs_reveal=False,
                    focus="prop",
                    focus_id=main_prop,
                )
            )
        elif actor != protagonist:
            camera.append(
                CameraIntent(
                    id=f"cam_s{scene.index}_1",
                    shot_purpose=_short(
                        f"Reaction shot on {_character_label(story, protagonist)} watching {_character_label(story, actor)}",
                        190,
                        "Reaction shot",
                    ),
                    main_subject=f"character:{protagonist}",
                    reveal=_short(scene.consequence or "The protagonist reacts", 230, "The protagonist reacts"),
                    framing="reaction",
                    required_details=[_short(scene.title, 150, "scene"), "The protagonist's face in frame"],
                    needs_reveal=False,
                    focus="character",
                    focus_id=protagonist,
                )
            )
    return camera


def _build_storyboard(
    story: Story,
    *,
    use_hints: bool,
    include_props: bool,
    include_events: bool,
    generator: str,
) -> Storyboard:
    template_id = _template_id_for_story(story)
    if template_id is None and generator == "storyboard-hints":
        generator = "storyboard-generic"
    hint_data = hints_for_template(template_id) if template_id else {}
    prop_specs = _prop_specs(story, template_id, use_hints) if include_props else []
    blocking_by_scene = _plan_blocking(story, prop_specs)
    props, visible_by_scene = _materialise_props(story, prop_specs, blocking_by_scene, hint_data)
    environment_events = _plan_environment_events(story, hint_data, use_hints) if include_events else []
    events_by_scene: Dict[int, List[str]] = {}
    for event in environment_events:
        events_by_scene.setdefault(event.scene, []).append(event.id)
    clues_by_scene = _clue_scenes(story)
    reveal_scene = story.twist.reveal_scene if story.twist is not None else -1

    scenes: List[SceneStoryboard] = []
    previous_action_types: List[str] = []
    protagonist_action_history: List[str] = []
    for scene in story.scenes:
        event = _scene_event(story, scene.index)
        visible_props = visible_by_scene.get(scene.index, [])
        actions = _plan_actions(
            story,
            scene,
            visible_props,
            prop_specs,
            previous_action_types,
            protagonist_action_history,
        )
        previous_action_types.append(actions[0].action)
        protagonist_actions = [action for action in actions if action.actor == story.protagonist_id]
        protagonist_action_history.append(protagonist_actions[0].action if protagonist_actions else "look")
        clue_texts = clues_by_scene.get(scene.index, [])
        camera = _plan_camera(story, scene, prop_specs, visible_props, event, clue_texts)
        # Camera must explicitly carry each clue so the gate can prove the
        # visual clue was planned, not merely implied.
        if clue_texts:
            visuals = [
                _twist_visual(story, index, clue, hint_data)
                for index, clue in enumerate(
                    story.twist.clues if story.twist is not None else []
                )
                if clue.planted_scene == scene.index
            ]
            for visual in visuals:
                details = camera[0].required_details
                if visual not in details and len(details) < 6:
                    details.append(_short(visual, 170, "visual clue"))
        next_scene = story.scenes[scene.index + 1] if scene.index + 1 < len(story.scenes) else None
        previous_scene = story.scenes[scene.index - 1] if scene.index > 0 else None
        relation_previous = (
            "Opening image: establish the world, protagonist and problem."
            if previous_scene is None
            else _short(
                f"Follows scene {previous_scene.index} ('{previous_scene.title}'): {previous_scene.consequence}",
                190,
                "Continues the previous beat",
            )
        )
        relation_next = (
            "Closing image: resolve the conflict and show the new normal."
            if next_scene is None
            else _short(
                f"Sets up scene {next_scene.index} ('{next_scene.title}'): {next_scene.purpose}",
                190,
                "Sets up the next beat",
            )
        )
        focus_name = (
            next((prop.name for prop in props if prop.id in visible_props), "")
            or _character_label(story, event.actor if event else story.protagonist_id)
        )
        objective = SceneObjective(
            audience_understanding=_short(
                scene.purpose or (event.what if event else scene.title), 230, "Understand the scene"
            ),
            focus=_short(f"{focus_name} and the change it causes", 150, "The scene focus"),
            change=_short(scene.consequence or (event.change if event else "The scene changes"), 230, "The scene changes"),
            narrative_event_scene=scene.index,
            why_scene_exists=_short(
                scene.decision or (event.why if event else ""), 230, "The scene exists to advance the story"
            ),
            relation_previous=relation_previous,
            relation_next=relation_next,
            visual_objective=_short(
                f"Show {(event.what if event else scene.title).rstrip('.')} through a visible action, not narration alone",
                230,
                "Show the event visually",
            ),
            emotional_effect=scene.emotion,
        )
        visual_bits: List[str] = []
        if actions:
            primary = actions[0]
            target_name = ""
            if primary.target_prop:
                target_name = next((prop.name for prop in props if prop.id == primary.target_prop), "")
            elif primary.target_character:
                target_name = _character_label(story, primary.target_character)
            visual_bits.append(
                _action_phrase(
                    primary.action,
                    _character_label(story, primary.actor),
                    target_name,
                )
            )
        if events_by_scene.get(scene.index):
            env_event = next(
                event for event in environment_events if event.id == events_by_scene[scene.index][0]
            )
            visual_bits.append(env_event.visual_change)
        visual_bits.append(f"Camera: {camera[0].framing} on {camera[0].main_subject}")
        if scene.index == reveal_scene and story.twist is not None:
            visual_bits.append(f"Reveal: {story.twist.reveal}")
        scenes.append(
            SceneStoryboard(
                index=scene.index,
                beat=scene.beat,
                environment=scene.environment,
                objective=objective,
                blocking=blocking_by_scene[scene.index],
                actions=actions,
                visible_props=visible_props,
                environment_events=events_by_scene.get(scene.index, []),
                camera=camera,
                visual_summary=_short(". ".join(visual_bits), 480, "The scene has a visible beat."),
            )
        )

    twist_clues: List[VisualClue] = []
    if story.twist is not None:
        for index, clue in enumerate(story.twist.clues):
            visual = _twist_visual(story, index, clue.clue, hint_data)
            scene_board = scenes[clue.planted_scene]
            evidence: List[str] = []
            matching_props = [
                prop.id
                for prop in props
                if clue.planted_scene in [item.scene for item in prop.appearances]
                and (
                    any(token in prop.name.lower() or token in prop.description.lower() for token in _tokens(clue.clue))
                    or prop.twist_related
                )
            ]
            if matching_props:
                evidence.append(f"prop:{matching_props[0]}")
            if scene_board.actions:
                evidence.append(f"action:{scene_board.actions[0].id}")
            if scene_board.camera:
                evidence.append(f"camera:{scene_board.camera[0].id}")
            if not evidence:
                raise StoryboardContractError(
                    f"could not attach visual evidence to twist clue {index} in scene {clue.planted_scene}"
                )
            twist_clues.append(
                VisualClue(
                    clue=clue.clue,
                    planted_scene=clue.planted_scene,
                    visual=visual,
                    payoff_scene=story.twist.reveal_scene,
                    evidence=evidence[:6],
                )
            )

    return Storyboard(
        schema_version=STORYBOARD_SCHEMA_VERSION,
        story_title=story.title,
        story_schema_version=story.schema_version,
        story_seed=story.seed,
        story_duration=story.duration,
        archetype=story.story_archetype,
        protagonist_id=story.protagonist_id,
        coordinate_system=dict(COORDINATE_SYSTEM),
        scenes=scenes,
        props=props,
        environment_events=environment_events,
        twist_clues=twist_clues,
        notes=(
            "Phase C planning data only. The current Blender renderer still reads "
            "Phase B actions/camera; blocking, props, environment events and camera "
            "intent are the downstream contract for Phases D-G."
        ),
        generator=generator,
        created_utc=utc_now(),
    )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


_INCOMPATIBLE_STATES: List[Tuple[Set[str], Set[str]]] = [
    ({"lights", "on"}, {"lights", "off"}),
    ({"gravity", "on"}, {"gravity", "off"}),
    ({"hallway", "normal"}, {"hallway", "stretched"}),
    ({"door", "open"}, {"door", "close"}),
    ({"door", "open"}, {"door", "closed"}),
    ({"numbers", "visible"}, {"numbers", "gone"}),
    ({"extra", "door", "present"}, {"extra", "door", "gone"}),
    ({"locker", "open"}, {"locker", "closed"}),
]


def _state_family(state: str) -> Set[str]:
    return {token for token in re.split(r"[^a-z0-9]+", state.lower()) if token}


def _contradicts(first: str, second: str) -> bool:
    a = _state_family(first)
    b = _state_family(second)
    for positive, negative in _INCOMPATIBLE_STATES:
        if (positive <= a and negative <= b) or (negative <= a and positive <= b):
            return True
    return False


def validate_storyboard(story: Story, storyboard: Storyboard) -> StoryboardReport:
    report = StoryboardReport(passed=True)
    checks: Dict[str, bool] = {}

    def require(condition: bool, key: str, message: str) -> None:
        if not condition:
            checks[key] = False
            report.issues.append(message)
        else:
            checks[key] = checks.get(key, True)

    def warn(condition: bool, key: str, message: str) -> None:
        if not condition:
            report.warnings.append(message)

    # 1. Connection to the Phase B contract.
    contract_ok = bool(
        story.narrative_events
        and story.twist is not None
        and story.premise
        and story.objective
        and story.obstacle
        and story.stakes
        and story.resolution
        and story.protagonist_id
    )
    require(
        contract_ok,
        "story_contract",
        "story is missing the Phase B narrative contract (premise/objective/obstacle/stakes/resolution/twist/events)",
    )
    require(
        storyboard.story_title == story.title,
        "story_contract",
        f"storyboard title {storyboard.story_title!r} does not match story title {story.title!r}",
    )
    require(
        abs(storyboard.story_duration - story.duration) < 0.01,
        "story_contract",
        "storyboard duration does not match the story duration",
    )
    require(
        storyboard.story_seed == story.seed,
        "story_contract",
        "storyboard seed does not match the story seed",
    )
    require(
        storyboard.archetype == story.story_archetype,
        "story_contract",
        f"storyboard archetype {storyboard.archetype!r} does not match story archetype {story.story_archetype!r}",
    )
    if not contract_ok:
        report.passed = False
        report.checks = checks
        return report

    character_ids = {character.id for character in story.characters}
    environment_ids = {environment.id for environment in story.environments}
    props = {prop.id: prop for prop in storyboard.props}
    events = {event.id: event for event in storyboard.environment_events}
    actions = {
        action.id: (scene.index, action)
        for scene in storyboard.scenes
        for action in scene.actions
    }
    cameras = {
        camera.id: (scene.index, camera)
        for scene in storyboard.scenes
        for camera in scene.camera
    }

    # 2. Scene correspondence and order.
    require(
        len(storyboard.scenes) == len(story.scenes),
        "scene_mapping",
        f"storyboard has {len(storyboard.scenes)} scenes but story has {len(story.scenes)}",
    )
    for expected, (scene, board) in enumerate(zip(story.scenes, storyboard.scenes)):
        require(
            board.index == expected,
            "scene_order",
            f"storyboard scene at position {expected} has index {board.index}",
        )
        require(
            board.beat == scene.beat,
            "scene_mapping",
            f"scene {expected} beat {board.beat!r} does not match story beat {scene.beat!r}",
        )
        require(
            board.environment == scene.environment,
            "scene_mapping",
            f"scene {expected} environment {board.environment!r} does not match story {scene.environment!r}",
        )
        require(
            board.environment in environment_ids,
            "scene_mapping",
            f"scene {expected} references unknown environment {board.environment}",
        )

    # 3. Objectives and non-empty scenes.
    for board in storyboard.scenes:
        objective = board.objective
        require(
            objective.narrative_event_scene == board.index,
            "scene_objectives",
            f"scene {board.index} objective points at event scene {objective.narrative_event_scene}",
        )
        require(
            bool(objective.audience_understanding and objective.why_scene_exists and objective.visual_objective),
            "scene_objectives",
            f"scene {board.index} has an empty audience/why/visual objective",
        )
        if board.index > 0:
            require(
                bool(objective.relation_previous),
                "scene_objectives",
                f"scene {board.index} does not describe its relationship to the previous scene",
            )
        if board.index < len(storyboard.scenes) - 1:
            require(
                bool(objective.relation_next),
                "scene_objectives",
                f"scene {board.index} does not describe its relationship to the next scene",
            )
        require(
            bool(board.blocking and board.actions and board.camera),
            "empty_scenes",
            f"scene {board.index} is empty (blocking/actions/camera)",
        )
        require(
            len(board.visual_summary.strip()) >= 12,
            "empty_scenes",
            f"scene {board.index} has no useful visual summary",
        )

    # 4. Blocking and continuity.
    last_position: Dict[str, StagePoint] = {}
    for board in storyboard.scenes:
        scene = story.scenes[board.index]
        blocked = {item.character: item for item in board.blocking}
        for character_id in scene.characters:
            require(
                character_id in blocked,
                "blocking_presence",
                f"scene {board.index} is missing blocking for character {character_id}",
            )
            require(
                character_id in character_ids,
                "blocking_references",
                f"scene {board.index} blocks unknown character {character_id}",
            )
        require(
            story.protagonist_id in blocked,
            "protagonist_presence",
            f"scene {board.index} does not block the protagonist {story.protagonist_id}",
        )
        for character_id, item in blocked.items():
            require(
                item.layer == layer_for_y(item.end.y),
                "blocking_bounds",
                f"scene {board.index} blocking layer {item.layer!r} contradicts y={item.end.y}",
            )
            if character_id in last_position:
                previous = last_position[character_id]
                distance = math.dist((previous.x, previous.y), (item.start.x, item.start.y))
                require(
                    distance <= 0.05,
                    "blocking_continuity",
                    f"scene {board.index} teleports {character_id} by {distance:.2f} stage units",
                )
            last_position[character_id] = item.end
        for item in blocked.values():
            require(
                item.attention_target in character_ids or item.attention_target in props or item.attention_target in {"scene"},
                "blocking_references",
                f"scene {board.index} blocking targets unknown attention object {item.attention_target!r}",
            )

    # 5. Actions: references, targets, agency, coverage and repetition.
    previous_core: Dict[str, List[str]] = {}
    for board in storyboard.scenes:
        scene = story.scenes[board.index]
        scene_characters = set(scene.characters)
        protagonist_actions = [action for action in board.actions if action.actor == story.protagonist_id]
        require(
            bool(protagonist_actions),
            "action_agency",
            f"scene {board.index} has no action by the protagonist",
        )
        for action in board.actions:
            require(
                action.actor in scene_characters,
                "action_references",
                f"action {action.id} actor {action.actor} is not in scene {board.index}",
            )
            require(
                action.end <= scene.duration + 0.05 and action.start < scene.duration,
                "action_timing",
                f"action {action.id} runs outside scene {board.index} ({action.start}-{action.end}s)",
            )
            if action.action in TARGETED_ACTIONS:
                require(
                    bool(action.target_character or action.target_prop),
                    "action_targets",
                    f"action {action.id} ({action.action}) has no target",
                )
            if action.target_character:
                require(
                    action.target_character in scene_characters,
                    "action_targets",
                    f"action {action.id} targets character {action.target_character} not in scene {board.index}",
                )
            if action.target_prop:
                require(
                    action.target_prop in board.visible_props,
                    "action_targets",
                    f"action {action.id} targets prop {action.target_prop} not visible in scene {board.index}",
                )
        core = protagonist_actions[0].action if protagonist_actions else ""
        history = previous_core.setdefault(story.protagonist_id, [])
        history.append(core)
        if len(history) >= 3 and history[-1] == history[-2] == history[-3]:
            require(
                False,
                "generic_repetition",
                f"protagonist repeats the generic action {core!r} for three scenes ending at {board.index}",
            )
        else:
            require(True, "generic_repetition", "")

    for event in story.narrative_events:
        if not (0 <= event.scene < len(storyboard.scenes)):
            continue
        board = storyboard.scenes[event.scene]
        actor_actions = [action for action in board.actions if action.actor == event.actor]
        scene_events = [events[event_id] for event_id in board.environment_events if event_id in events]
        require(
            bool(actor_actions or scene_events),
            "narrative_event_coverage",
            f"narrative event in scene {event.scene} has no visual coverage by {event.actor} or an environment event",
        )
        require(
            bool(board.objective.change),
            "narrative_event_coverage",
            f"narrative event in scene {event.scene} has no visible change",
        )

    # 6. Props and continuity. Every prop a scene claims to show must be a
    # real prop with an appearance in that scene. This is the "unannounced
    # critical prop" rule: a renderer must never be handed a mystery object.
    for board in storyboard.scenes:
        for prop_id in board.visible_props:
            require(
                prop_id in props,
                "prop_continuity",
                f"scene {board.index} lists unknown prop {prop_id} as visible",
            )
            if prop_id in props:
                require(
                    board.index in [appearance.scene for appearance in props[prop_id].appearances],
                    "prop_continuity",
                    f"scene {board.index} lists prop {prop_id} as visible but it has no appearance there",
                )
    for prop in storyboard.props:
        scenes = [item.scene for item in prop.appearances]
        require(
            scenes == sorted(scenes) and scenes,
            "prop_continuity",
            f"prop {prop.id} appearances are not a non-empty ordered list",
        )
        require(
            prop.first_appearance == min(scenes),
            "prop_continuity",
            f"prop {prop.id} first_appearance does not match its appearances",
        )
        if prop.holder:
            require(
                prop.holder in character_ids,
                "prop_continuity",
                f"prop {prop.id} has unknown holder {prop.holder}",
            )
        for appearance in prop.appearances:
            require(
                0 <= appearance.scene < len(storyboard.scenes),
                "prop_continuity",
                f"prop {prop.id} appears in unknown scene {appearance.scene}",
            )
            if appearance.holder:
                require(
                    appearance.holder in story.scenes[appearance.scene].characters,
                    "prop_continuity",
                    f"prop {prop.id} is held by {appearance.holder} who is absent from scene {appearance.scene}",
                )
            require(
                prop.id in storyboard.scenes[appearance.scene].visible_props,
                "prop_continuity",
                f"prop {prop.id} appears in scene {appearance.scene} but is not in visible_props",
            )
        previous_scene: Optional[int] = None
        previous_holder: Optional[str] = None
        for appearance in sorted(prop.appearances, key=lambda item: item.scene):
            if previous_scene is not None and appearance.scene - previous_scene > 1:
                require(
                    bool(appearance.transition),
                    "prop_continuity",
                    f"prop {prop.id} disappears after scene {previous_scene} and reappears in "
                    f"scene {appearance.scene} without an explained transition",
                )
            if previous_holder != appearance.holder:
                require(
                    bool(appearance.transition) or appearance.scene == prop.first_appearance,
                    "prop_ownership",
                    f"prop {prop.id} changes holder in scene {appearance.scene} without explanation",
                )
            previous_scene = appearance.scene
            previous_holder = appearance.holder
        for change in prop.state_changes:
            require(
                change.scene in scenes,
                "prop_continuity",
                f"prop {prop.id} state change in scene {change.scene} has no appearance",
            )
        if prop.twist_related and story.twist is not None:
            require(
                prop.first_appearance < story.twist.reveal_scene,
                "prop_continuity",
                f"twist-related prop {prop.id} is introduced at/after the twist reveal "
                f"(scene {prop.first_appearance} >= {story.twist.reveal_scene})",
            )

    # 7. Environment events and contradictory states.
    for event in storyboard.environment_events:
        require(
            0 <= event.scene < len(storyboard.scenes),
            "environment_events",
            f"environment event {event.id} references unknown scene {event.scene}",
        )
        require(
            event.affected in environment_ids,
            "environment_events",
            f"environment event {event.id} affects unknown environment {event.affected}",
        )
        require(
            event.id in storyboard.scenes[event.scene].environment_events,
            "environment_events",
            f"environment event {event.id} is not attached to its scene",
        )
    seen_state: Dict[str, Tuple[str, str]] = {}
    for event in sorted(storyboard.environment_events, key=lambda item: item.scene):
        key = event.affected
        if key in seen_state:
            previous_state, previous_id = seen_state[key]
            if _contradicts(previous_state, event.state_after):
                require(
                    False,
                    "environment_contradictions",
                    f"environment {key} has contradictory states from {previous_id} "
                    f"({previous_state!r}) and {event.id} ({event.state_after!r})",
                )
            else:
                require(True, "environment_contradictions", "")
        seen_state[key] = (event.state_after, event.id)

    # 8. Narrative event coverage and causal connection (the event list itself
    # is validated by Phase B; here we prove each event reached the screen).
    for event in story.narrative_events:
        require(
            event.scene < len(storyboard.scenes),
            "narrative_event_coverage",
            f"narrative event references unknown scene {event.scene}",
        )
        if event.cause_scene is not None:
            require(
                event.cause_scene < event.scene,
                "narrative_event_coverage",
                f"narrative event in scene {event.scene} has a non-earlier cause",
            )

    # 9. Camera intent, framing and twist coverage.
    reveal_scene = story.twist.reveal_scene if story.twist is not None else -1
    for board in storyboard.scenes:
        require(
            bool(board.camera),
            "camera_intent",
            f"scene {board.index} has no camera intent",
        )
        for camera in board.camera:
            require(
                len(camera.shot_purpose) >= 6 and bool(camera.required_details),
                "camera_intent",
                f"camera {camera.id} lacks a shot purpose or required detail",
            )
            if camera.focus == "character":
                require(
                    camera.focus_id in story.scenes[board.index].characters,
                    "camera_intent",
                    f"camera {camera.id} focuses on absent character {camera.focus_id}",
                )
            elif camera.focus == "prop":
                require(
                    camera.focus_id in board.visible_props,
                    "camera_intent",
                    f"camera {camera.id} focuses on prop {camera.focus_id} not visible in scene {board.index}",
                )
            elif camera.focus == "environment":
                require(
                    camera.focus_id == board.environment,
                    "camera_intent",
                    f"camera {camera.id} focuses on a different environment {camera.focus_id}",
                )
        if board.index == reveal_scene:
            require(
                any(camera.needs_reveal and camera.framing in {"reveal", "insert"} for camera in board.camera),
                "reveal_framing",
                f"twist reveal scene {board.index} has no reveal/insert framing marked needs_reveal",
            )

    require(
        len(storyboard.twist_clues) == len(story.twist.clues),
        "twist_coverage",
        f"storyboard has {len(storyboard.twist_clues)} visual clues but story has {len(story.twist.clues)}",
    )
    for clue in story.twist.clues:
        matches = [
            visual
            for visual in storyboard.twist_clues
            if visual.planted_scene == clue.planted_scene
            and (_tokens(visual.clue) & _tokens(clue.clue))
        ]
        require(
            bool(matches),
            "twist_coverage",
            f"twist clue in scene {clue.planted_scene} has no matching visual clue",
        )
        for visual in matches:
            require(
                visual.payoff_scene == reveal_scene,
                "twist_coverage",
                f"visual clue in scene {visual.planted_scene} pays off at {visual.payoff_scene} "
                f"instead of the reveal scene {reveal_scene}",
            )
            require(
                bool(visual.evidence),
                "twist_coverage",
                f"visual clue in scene {visual.planted_scene} has no evidence",
            )
            for item in visual.evidence:
                kind, _, identifier = item.partition(":")
                if kind == "action":
                    require(
                        identifier in actions and actions[identifier][0] == visual.planted_scene,
                        "twist_coverage",
                        f"visual clue evidence action {identifier} is not in scene {visual.planted_scene}",
                    )
                elif kind == "prop":
                    require(
                        identifier in props
                        and visual.planted_scene in [appearance.scene for appearance in props[identifier].appearances],
                        "twist_coverage",
                        f"visual clue evidence prop {identifier} is not visible in scene {visual.planted_scene}",
                    )
                elif kind == "camera":
                    require(
                        identifier in cameras and cameras[identifier][0] == visual.planted_scene,
                        "twist_coverage",
                        f"visual clue evidence camera {identifier} is not in scene {visual.planted_scene}",
                    )
                else:
                    require(
                        False,
                        "twist_coverage",
                        f"visual clue evidence {item!r} is not a recognised reference",
                    )
            board = storyboard.scenes[visual.planted_scene]
            require(
                any(
                    _tokens(visual.visual) & _tokens(detail)
                    for camera in board.camera
                    for detail in camera.required_details
                ),
                "twist_coverage",
                f"visual clue in scene {visual.planted_scene} is not present in any camera required detail",
            )

    # 10. Climax-to-ending continuity.
    climax = next((board for board in storyboard.scenes if board.beat == "climax"), None)
    ending = next((board for board in storyboard.scenes if board.beat == "ending"), None)
    if climax is not None and ending is not None:
        climax_positions = {item.character: item.end for item in climax.blocking}
        for item in ending.blocking:
            if item.character in climax_positions:
                previous = climax_positions[item.character]
                require(
                    math.dist((previous.x, previous.y), (item.start.x, item.start.y)) <= 0.05,
                    "climax_continuity",
                    f"ending teleports {item.character} from the climax position",
                )

    # 11. Transitions: changing environments must be intentional.
    for index in range(1, len(storyboard.scenes)):
        previous = storyboard.scenes[index - 1]
        current = storyboard.scenes[index]
        if previous.environment != current.environment:
            require(
                bool(current.objective.relation_previous),
                "scene_transitions",
                f"scene {index} changes environment without a described transition",
            )

    report.passed = not report.issues
    report.checks = checks
    return report


# ---------------------------------------------------------------------------
# Public entry points
# ---------------------------------------------------------------------------


def assert_storyboard_valid(story: Story, storyboard: Storyboard) -> StoryboardReport:
    report = validate_storyboard(story, storyboard)
    if not report.passed:
        raise StoryboardError(report)
    return report


def generate_storyboard(story: Story, *, max_attempts: int = 3) -> StoryboardResult:
    """Build and validate a Phase C storyboard deterministically.

    Attempt 1 uses curated template hints. Attempt 2 uses narration/lexicon
    extraction. Attempt 3 drops optional props/events but keeps the required
    narrative and twist coverage. The first valid attempt wins; if none pass,
    every concrete validation issue is raised.
    """
    if not story.narrative_events or story.twist is None:
        raise StoryboardContractError(
            "story has no Phase B narrative contract (narrative_events/twist). "
            "Regenerate it with the Phase B generator; legacy schema 1.0 stories "
            "still load but cannot be storyboarded."
        )
    if not story.protagonist_id:
        raise StoryboardContractError("story has no protagonist_id")

    attempts = [
        ("storyboard-hints", True, True, True),
        ("storyboard-generic", False, True, True),
        ("storyboard-minimal", False, False, False),
    ][: max(1, min(3, max_attempts))]
    last_report: Optional[StoryboardReport] = None
    for attempt, (generator, use_hints, include_props, include_events) in enumerate(attempts, start=1):
        board = _build_storyboard(
            story,
            use_hints=use_hints,
            include_props=include_props,
            include_events=include_events,
            generator=generator,
        )
        report = validate_storyboard(story, board)
        if report.passed:
            return StoryboardResult(
                storyboard=board,
                report=report,
                generator=board.generator,
                attempts=attempt,
            )
        last_report = report

    assert last_report is not None
    raise StoryboardError(last_report)


def list_action_types() -> List[str]:
    return list(ACTION_TYPES)


def list_framings() -> List[str]:
    return list(FRAMINGS)
