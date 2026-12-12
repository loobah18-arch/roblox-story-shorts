"""Story generation with a guaranteed offline fallback.

Order of preference:
1. Groq (``llama-3.3-70b-versatile``) when ``GROQ_API_KEY`` exists.
2. Pollinations' free text endpoint when enabled and reachable.
3. Curated original templates in ``story_templates.py``.

Every provider is normalised into the same validated :class:`Story` contract,
and the direction layer adds concrete actions, cameras, dialogue timing and
sound effects so the Blender engine always receives a renderable scene.
"""

from __future__ import annotations

import json
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import requests

from .config import PipelineConfig
from .models import (
    NARRATIVE_ARCHETYPES,
    ActionSpec,
    CameraShot,
    Character,
    DialogueLine,
    Environment,
    Scene,
    SceneTiming,
    SFXEvent,
    Story,
    Twist,
    validate_story_dict,
)
from .narrative import (
    STOPWORDS,
    NarrativeError,
    NarrationPolicy,
    archetype_state_path,
    canonical_archetype,
    load_recent_archetypes,
    policy_from_config,
    remember_archetype,
    select_template,
    validate_narrative,
)
from .story_composer import compose_payload
from .story_templates import NARRATIVE_CONTRACTS, TEMPLATES
from .utils import clamp, count_words, json_dump, utc_now

LOG = logging.getLogger("roblox_story.story")

BEAT_WEIGHTS = {
    "hook": 0.0833,
    "context": 0.1667,
    "escalation": 0.3333,
    "climax": 0.2500,
    "ending": 0.1667,
}

BEAT_ORDER = ["hook", "context", "escalation", "climax", "ending"]

DEFAULT_SKIN = ["#F2C14E", "#C68642", "#8D5524", "#F1C27D", "#E0AC69", "#FFDBAC"]
DEFAULT_SHIRTS = ["#EF476F", "#3A86FF", "#06D6A0", "#FFB703", "#9B5DE5", "#F15BB5"]
DEFAULT_PANTS = ["#1D3557", "#264653", "#073B4C", "#2B2D42", "#3D405B"]
DEFAULT_HAIR = ["#3B2314", "#1B1B1B", "#6B4226", "#D4A373", "#5A3825"]

HAIR_STYLES = ["short", "spiky", "bob", "bun", "curly", "none"]
ACCESSORIES = ["none", "none", "cap", "glasses", "headphones"]
VOICE_POOL = [
    "en-US-GuyNeural",
    "en-US-JennyNeural",
    "en-US-ChristopherNeural",
    "en-US-AriaNeural",
    "en-US-EricNeural",
    "en-US-MichelleNeural",
]


@dataclass
class GenerationResult:
    story: Story
    provider: str
    notes: str = ""


def choose_template(
    topic: str,
    seed: int,
    *,
    archetype: Optional[str] = None,
    recent_archetypes: Sequence[str] = (),
) -> Dict[str, Any]:
    """Pick the most topical template; rotation handles generic topics."""
    selection = select_template(
        topic,
        seed,
        TEMPLATES,
        requested_archetype=archetype,
        recent_archetypes=recent_archetypes,
    )
    return selection.template


def _derive_keywords(topic: str, template: Dict[str, Any], title: str) -> List[str]:
    words: List[str] = []
    for raw in list(template.get("keywords", [])) + [topic, title]:
        for match in re.findall(r"[A-Za-z0-9']{3,}", raw or ""):
            if match.lower() in STOPWORDS:
                continue
            upper = match.upper()
            if upper not in words:
                words.append(upper)
    return words[:12]


def _thumbnail_text(hook: str, max_length: int = 58) -> str:
    sentence = re.split(r"(?<=[.!?])\s+", hook.strip())[0].strip()
    if len(sentence) <= max_length:
        return sentence
    cut = sentence[:max_length].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def _character_positions(character_ids: Sequence[str]) -> Dict[str, Tuple[float, float]]:
    presets = [(-1.75, 0.0), (1.75, 0.0), (0.0, 1.35), (-3.1, 0.9), (3.1, 0.9)]
    return {
        character_id: presets[index % len(presets)]
        for index, character_id in enumerate(character_ids)
    }


def _action_for_emotion(emotion: str) -> str:
    return {
        "shocked": "shock",
        "surprised": "shock",
        "happy": "laugh",
        "smug": "talk",
        "angry": "point",
        "sad": "cry",
        "crying": "cry",
        "talking": "talk",
        "neutral": "idle",
    }.get(emotion, "idle")


def _build_camera(
    scene: Dict[str, Any],
    duration: float,
    character_ids: Sequence[str],
    index: int,
) -> List[CameraShot]:
    beat = scene["beat"]
    protagonist = character_ids[0]
    supporter = character_ids[1] if len(character_ids) > 1 else None
    shots: List[CameraShot] = []

    if beat == "hook":
        if supporter:
            shots.append(CameraShot(shot="closeup", target=protagonist, start=0.0, duration=round(duration * 0.55, 3), move="push_in", side=1.0))
            shots.append(CameraShot(shot="reaction", target=supporter, start=round(duration * 0.55, 3), duration=round(duration * 0.45, 3), move="static", side=-1.0))
        else:
            shots.append(CameraShot(shot="closeup", target=protagonist, start=0.0, duration=round(duration, 3), move="push_in", side=1.0))
    elif beat == "context":
        shots.append(CameraShot(shot="wide", target="scene", start=0.0, duration=round(duration * 0.5, 3), move="pull_out", side=1.0))
        shots.append(CameraShot(shot="medium", target=protagonist, start=round(duration * 0.5, 3), duration=round(duration * 0.5, 3), move="pan_right", side=-1.0))
    elif beat == "escalation":
        shots.append(CameraShot(shot="tracking", target=protagonist, start=0.0, duration=round(duration * 0.55, 3), move="follow", side=1.0))
        if supporter:
            shots.append(CameraShot(shot="reaction", target=supporter, start=round(duration * 0.55, 3), duration=round(duration * 0.45, 3), move="push_in", side=-1.0))
        else:
            shots.append(CameraShot(shot="low_angle", target=protagonist, start=round(duration * 0.55, 3), duration=round(duration * 0.45, 3), move="static", side=1.0))
    elif beat == "climax":
        shots.append(CameraShot(shot="closeup", target=protagonist, start=0.0, duration=round(duration * 0.55, 3), move="push_in", side=1.0))
        if supporter:
            shots.append(CameraShot(shot="reaction", target=supporter, start=round(duration * 0.55, 3), duration=round(duration * 0.45, 3), move="push_in", side=-1.0))
        else:
            shots.append(CameraShot(shot="high_angle", target=protagonist, start=round(duration * 0.55, 3), duration=round(duration * 0.45, 3), move="pull_out", side=1.0))
    else:  # ending
        shots.append(CameraShot(shot="wide", target="scene", start=0.0, duration=round(duration * 0.45, 3), move="pull_out", side=1.0))
        shots.append(CameraShot(shot="medium", target=protagonist, start=round(duration * 0.45, 3), duration=round(duration * 0.55, 3), move="orbit", side=-1.0))

    # Clamp the final shot to the exact scene duration; tiny float drift is fine.
    last = shots[-1]
    last.duration = round(max(0.5, duration - last.start), 3)
    return shots


def _build_actions(
    scene: Dict[str, Any],
    duration: float,
    character_ids: Sequence[str],
    index: int,
) -> List[ActionSpec]:
    beat = scene["beat"]
    emotion = scene.get("emotion", "neutral")
    positions = _character_positions(character_ids)
    protagonist = character_ids[0]
    supporter = character_ids[1] if len(character_ids) > 1 else None
    actions: List[ActionSpec] = []

    def add(
        character: str,
        action: str,
        start: float,
        length: float,
        target: Optional[Tuple[float, float]] = None,
        action_emotion: Optional[str] = None,
    ) -> None:
        if len(actions) >= 4:
            return
        start = clamp(start, 0.0, max(0.0, duration - 0.4))
        length = clamp(length, 0.4, max(0.4, duration - start))
        actions.append(
            ActionSpec(
                character=character,
                action=action,
                start=round(start, 3),
                duration=round(length, 3),
                target={"x": round(target[0], 3), "y": round(target[1], 3)} if target else None,
                emotion=action_emotion,
            )
        )

    if beat == "hook":
        add(protagonist, _action_for_emotion(emotion), 0.25, min(2.8, duration - 0.4), action_emotion=emotion)
        if supporter:
            add(supporter, "shock" if emotion in {"shocked", "surprised"} else "idle", 0.5, min(2.2, duration - 0.6))
    elif beat == "context":
        start_pos = positions.get(protagonist, (-1.75, 0.0))
        target = (0.15, 0.0) if start_pos[0] < 0 else (-0.15, 0.0)
        add(protagonist, "walk", 0.3, min(3.2, duration - 0.4), target=target, action_emotion=emotion)
        if supporter:
            add(supporter, "idle", 0.4, min(2.0, duration - 0.5), action_emotion="neutral")
    elif beat == "escalation":
        moving = emotion in {"shocked", "surprised", "angry"} or any(
            word in scene.get("narration", "").lower()
            for word in ("ran", "run", "chased", "climbed", "pulled", "grabbed")
        )
        if moving:
            start_pos = positions.get(protagonist, (-1.75, 0.0))
            target = (0.7, 0.25) if start_pos[0] < 0 else (-0.7, 0.25)
            add(protagonist, "run", 0.2, min(3.4, duration - 0.4), target=target, action_emotion=emotion)
        else:
            add(protagonist, "point" if emotion in {"angry", "smug"} else "talk", 0.3, min(3.0, duration - 0.4), action_emotion=emotion)
        if supporter:
            add(supporter, "shock" if emotion in {"shocked", "surprised"} else "talk", 0.7, min(2.2, duration - 0.8), action_emotion=scene.get("emotion", "neutral"))
    elif beat == "climax":
        add(protagonist, _action_for_emotion(emotion), 0.3, min(3.2, duration - 0.4), action_emotion=emotion)
        if supporter:
            add(supporter, "cry" if emotion in {"sad", "crying"} else "celebrate" if emotion == "happy" else "shock", 0.6, min(2.4, duration - 0.7))
    else:
        add(protagonist, "wave" if emotion == "happy" else "nod", 0.4, min(2.6, duration - 0.5), action_emotion=emotion)
        if supporter:
            add(supporter, "nod", 0.5, min(2.0, duration - 0.6))

    # New characters should not inherit a pose from a previous scene.
    for character_id in character_ids[2:]:
        add(character_id, "idle", 0.3, min(2.0, duration - 0.4))

    return actions


def _build_dialogue(
    scene: Dict[str, Any],
    duration: float,
    characters_by_id: Dict[str, Character],
    index: int,
) -> List[DialogueLine]:
    lines: List[DialogueLine] = []
    raw_lines = scene.get("dialogue", []) or []
    count = len(raw_lines)
    for position, raw in enumerate(raw_lines):
        character_id = raw.get("character") or scene["characters"][0]
        if character_id not in characters_by_id:
            character_id = scene["characters"][0]
        text = " ".join(str(raw.get("text", "")).split())
        if not text:
            continue
        if count == 1:
            start = duration * 0.58
        else:
            start = duration * (0.5 + 0.36 * position / max(1, count - 1))
        start = clamp(start, 0.2, max(0.2, duration - 1.4))
        estimated = clamp(0.55 + count_words(text) * 0.34, 1.0, duration - start - 0.15)
        end = min(duration - 0.1, start + estimated)
        if end <= start + 0.35:
            end = min(duration - 0.05, start + 1.2)
        emotion = raw.get("emotion", "talking")
        from .models import EMOTIONS

        if emotion not in EMOTIONS:
            emotion = "talking"
        lines.append(
            DialogueLine(
                character=character_id,
                text=text,
                start=round(start, 3),
                end=round(end, 3),
                emotion=emotion,
                voice=characters_by_id[character_id].voice,
            )
        )
    return lines


def _build_sfx(scene: Dict[str, Any], duration: float, index: int) -> List[SFXEvent]:
    beat = scene["beat"]
    emotion = scene.get("emotion", "neutral")
    events: List[SFXEvent] = []
    if beat == "hook":
        events.append(SFXEvent(name="whoosh", start=0.05, gain=0.45))
        if emotion in {"shocked", "surprised"}:
            events.append(SFXEvent(name="impact", start=min(0.9, duration - 0.2), gain=0.35))
    elif beat == "context":
        events.append(SFXEvent(name="pop", start=0.3, gain=0.3))
    elif beat == "escalation":
        events.append(SFXEvent(name="whoosh", start=0.15, gain=0.45))
        if emotion in {"shocked", "surprised", "angry"}:
            events.append(SFXEvent(name="impact", start=min(duration * 0.6, duration - 0.2), gain=0.4))
    elif beat == "climax":
        if emotion == "happy":
            events.append(SFXEvent(name="sparkle", start=0.35, gain=0.5))
        elif emotion in {"shocked", "surprised", "angry"}:
            events.append(SFXEvent(name="impact", start=0.25, gain=0.45))
        else:
            events.append(SFXEvent(name="ding", start=0.4, gain=0.4))
    else:
        events.append(SFXEvent(name="ding", start=0.5, gain=0.4))
    return [event for event in events if event.start < duration]


def _beat_weights(count: int) -> List[float]:
    if count == 5:
        return [BEAT_WEIGHTS[beat] for beat in BEAT_ORDER]
    if count == 4:
        return [0.10, 0.22, 0.40, 0.28]
    if count == 3:
        return [0.16, 0.48, 0.36]
    if count == 6:
        return [0.08, 0.16, 0.24, 0.24, 0.16, 0.12]
    return [1.0 / count] * count


def _normalise_emotion(value: Any) -> str:
    allowed = {
        "neutral",
        "happy",
        "shocked",
        "smug",
        "angry",
        "sad",
        "crying",
        "talking",
        "surprised",
    }
    text = str(value or "neutral").lower().strip()
    aliases = {
        "scared": "shocked",
        "afraid": "shocked",
        "excited": "happy",
        "upset": "sad",
        "crying": "crying",
        "surprise": "surprised",
    }
    text = aliases.get(text, text)
    return text if text in allowed else "neutral"


def _normalise_character(raw: Dict[str, Any], index: int, seed: int) -> Dict[str, Any]:
    rng = random.Random(seed + index * 101)
    char_id = re.sub(r"[^a-z0-9_]", "_", str(raw.get("id") or f"char_{index}").lower())
    if not char_id or not char_id[0].isalpha():
        char_id = f"char_{index}"
    return {
        "id": char_id[:32],
        "name": str(raw.get("name") or f"Character {index + 1}")[:40],
        "role": str(raw.get("role") or ("protagonist" if index == 0 else "supporting"))[:40],
        "skin": raw.get("skin") if str(raw.get("skin", "")).startswith("#") else rng.choice(DEFAULT_SKIN),
        "shirt": raw.get("shirt") if str(raw.get("shirt", "")).startswith("#") else rng.choice(DEFAULT_SHIRTS),
        "pants": raw.get("pants") if str(raw.get("pants", "")).startswith("#") else rng.choice(DEFAULT_PANTS),
        "hair": raw.get("hair") if str(raw.get("hair", "")).startswith("#") else rng.choice(DEFAULT_HAIR),
        "hair_style": raw.get("hair_style") if raw.get("hair_style") in HAIR_STYLES else rng.choice(HAIR_STYLES),
        "accessory": raw.get("accessory") if raw.get("accessory") in ACCESSORIES else rng.choice(ACCESSORIES),
        "height": clamp(float(raw.get("height", 1.0) or 1.0), 0.8, 1.2),
        "voice": raw.get("voice") if str(raw.get("voice", "")).startswith("en-") else VOICE_POOL[index % len(VOICE_POOL)],
        "seed": seed + index * 37,
    }


def _normalise_environment(raw: Dict[str, Any], index: int, seed: int) -> Dict[str, Any]:
    env_types = [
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
    palette = raw.get("palette")
    if not isinstance(palette, list) or len(palette) < 2:
        from .story_templates import PALETTES

        palette = PALETTES.get("town_day", ["#8ED1FC", "#F6D365", "#F8B195", "#355C7D", "#7BC67E"])
    palette = [str(colour) if str(colour).startswith("#") else "#8ED1FC" for colour in palette[:6]]
    env_type = raw.get("type") if raw.get("type") in env_types else "town"
    env_id = re.sub(r"[^a-z0-9_]", "_", str(raw.get("id") or f"env_{index}").lower())[:32]
    if not env_id or not env_id[0].isalpha():
        env_id = f"env_{index}"
    return {
        "id": env_id,
        "type": env_type,
        "palette": palette,
        "time_of_day": raw.get("time_of_day") if raw.get("time_of_day") in {"day", "sunset", "night"} else "day",
    }


def _narrative_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
    value = raw.get("narrative")
    return value if isinstance(value, dict) else {}


def _pick_narrative(
    raw: Dict[str, Any],
    contract: Dict[str, Any],
    key: str,
    default: Any = "",
) -> Any:
    for source in (raw, _narrative_payload(raw)):
        if key in source and source[key] not in (None, "", []):
            return source[key]
    return contract.get(key, default)


def _raw_events(raw: Dict[str, Any], contract: Dict[str, Any]) -> List[Dict[str, Any]]:
    candidates = [
        raw.get("narrative_events"),
        raw.get("events"),
        _narrative_payload(raw).get("events"),
        contract.get("events"),
    ]
    for candidate in candidates:
        if isinstance(candidate, list) and candidate:
            return [item for item in candidate if isinstance(item, dict)]
    return []


def _raw_twist(raw: Dict[str, Any], contract: Dict[str, Any]) -> Any:
    for candidate in (raw.get("twist"), _narrative_payload(raw).get("twist")):
        if candidate:
            return candidate
    return contract.get("twist")


def _normalise_event(
    raw_event: Dict[str, Any],
    scene_index: int,
    contract_event: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    source = raw_event if isinstance(raw_event, dict) else {}
    fallback = contract_event if isinstance(contract_event, dict) else {}
    if "cause_scene" in source:
        cause = source.get("cause_scene")
    else:
        cause = fallback.get("cause_scene")

    def value(key: str, default: str = "") -> str:
        for candidate in (source.get(key), fallback.get(key)):
            if candidate not in (None, ""):
                return str(candidate).strip()
        return default

    return {
        "scene": int(source.get("scene", fallback.get("scene", scene_index))),
        "what": value("what"),
        "why": value("why"),
        "cause_scene": cause,
        "actor": value("actor"),
        "decision": value("decision"),
        "change": value("change"),
        "next": value("next"),
    }


def _assemble_story(
    raw: Dict[str, Any],
    *,
    topic: str,
    target_duration: int,
    seed: int,
    provider: str,
    template: Optional[Dict[str, Any]] = None,
    policy: Optional[NarrationPolicy] = None,
    recent_archetypes: Sequence[str] = (),
) -> Story:
    """Turn a template or AI payload into a fully directed, validated Story."""
    rng = random.Random(seed)
    template = template or {}
    policy = policy or NarrationPolicy()
    contract: Dict[str, Any] = NARRATIVE_CONTRACTS.get(str(template.get("id", "")), {})

    raw_characters = raw.get("characters") or template.get("characters") or []
    if not raw_characters:
        raise ValueError("story has no characters")
    characters = [
        Character.parse_obj(_normalise_character(character, index, seed))
        for index, character in enumerate(raw_characters[:8])
    ]
    # Unique ids are mandatory.
    seen = set()
    for character in characters:
        if character.id in seen:
            character.id = f"{character.id}_{len(seen)}"
        seen.add(character.id)
    characters_by_id = {character.id: character for character in characters}

    protagonist_id = str(_pick_narrative(raw, contract, "protagonist_id", characters[0].id))
    if protagonist_id not in characters_by_id:
        raise ValueError(f"narrative contract references unknown protagonist {protagonist_id!r}")
    characters_by_id[protagonist_id].role = "protagonist"

    raw_environments = raw.get("environments") or template.get("environments") or [
        {"id": "town_default", "type": "town", "palette": ["#8ED1FC", "#F6D365", "#F8B195", "#355C7D", "#7BC67E"]}
    ]
    environments = [
        Environment.parse_obj(_normalise_environment(environment, index, seed))
        for index, environment in enumerate(raw_environments[:10])
    ]
    seen_env = set()
    for environment in environments:
        if environment.id in seen_env:
            environment.id = f"{environment.id}_{len(seen_env)}"
        seen_env.add(environment.id)
    environments_by_id = {environment.id: environment for environment in environments}

    contract_events = {
        int(item.get("scene", index)): item
        for index, item in enumerate(contract.get("events", []))
        if isinstance(item, dict)
    }
    raw_events = _raw_events(raw, contract)
    narrative_events: List[Dict[str, Any]] = []
    events_by_scene: Dict[int, Dict[str, Any]] = {}
    for position, raw_event in enumerate(raw_events):
        raw_index = int(raw_event.get("scene", position))
        normalized_event = _normalise_event(raw_event, position, contract_events.get(raw_index))
        narrative_events.append(normalized_event)
        events_by_scene[normalized_event["scene"]] = normalized_event

    twist_raw = _raw_twist(raw, contract)
    twist: Optional[Twist] = None
    if isinstance(twist_raw, dict):
        twist = Twist.parse_obj(twist_raw)
    elif twist_raw not in (None, ""):
        raise ValueError("twist must be an object with reveal, reveal_scene and clues")

    raw_scenes = raw.get("scenes") or template.get("scenes") or []
    if len(raw_scenes) < 3:
        raise ValueError("story must contain at least three scenes")
    raw_scenes = raw_scenes[:8]
    weights = _beat_weights(len(raw_scenes))
    nominal_durations = [max(2.0, target_duration * weight) for weight in weights]
    # Correct rounding drift so the nominal total stays equal to the target.
    drift = target_duration - sum(nominal_durations)
    nominal_durations[-1] += drift

    scenes: List[Scene] = []
    for index, (raw_scene, duration) in enumerate(zip(raw_scenes, nominal_durations)):
        scene_characters = [
            character_id
            for character_id in (raw_scene.get("characters") or [])
            if character_id in characters_by_id
        ]
        if not scene_characters:
            scene_characters = [protagonist_id]
        if protagonist_id not in scene_characters:
            scene_characters.insert(0, protagonist_id)

        environment_id = raw_scene.get("environment")
        if environment_id not in environments_by_id:
            # Pick a plausible existing environment, or create one from the type.
            env_type = str(environment_id or "town")
            valid_types = {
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
            }
            if env_type not in valid_types:
                env_type = "town"
            environment_id = f"{env_type}_{index}"
            environments_by_id[environment_id] = Environment(
                id=environment_id,
                type=env_type,  # type: ignore[arg-type]
                palette=environments[0].palette,
            )
            environments.append(environments_by_id[environment_id])

        beat = raw_scene.get("beat")
        if beat not in BEAT_ORDER:
            beat = BEAT_ORDER[min(index, len(BEAT_ORDER) - 1)]
        emotion = _normalise_emotion(raw_scene.get("emotion"))
        scene_dict = {
            "beat": beat,
            "emotion": emotion,
            "characters": scene_characters,
            "narration": raw_scene.get("narration", ""),
            "dialogue": raw_scene.get("dialogue") or [],
        }
        dialogue = _build_dialogue(scene_dict, duration, characters_by_id, index)
        actions = _build_actions(scene_dict, duration, scene_characters, index)
        camera = _build_camera(scene_dict, duration, scene_characters, index)
        sound_effects = _build_sfx(scene_dict, duration, index)
        event = events_by_scene.get(index, {})
        scene = Scene(
            index=index,
            beat=beat,
            title=str(raw_scene.get("title") or f"Scene {index + 1}")[:80],
            environment=environment_id,
            duration=round(duration, 3),
            narration=raw_scene.get("narration", ""),
            characters=scene_characters,
            emotion=emotion,
            actions=actions,
            camera=camera,
            dialogue=dialogue,
            sound_effects=sound_effects,
            transition="cut" if beat not in {"climax"} else "fade",
            purpose=str(raw_scene.get("purpose") or event.get("what") or "")[:240],
            decision=str(raw_scene.get("decision") or event.get("decision") or "")[:240],
            consequence=str(raw_scene.get("consequence") or event.get("change") or "")[:240],
        )
        scenes.append(scene)

    # Ensure environments only contains things actually referenced (plus lookups).
    used_env_ids = {scene.environment for scene in scenes}
    environments = [environment for environment in environments if environment.id in used_env_ids]

    cursor = 0.0
    timings: List[SceneTiming] = []
    for scene in scenes:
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

    title = str(raw.get("title") or template.get("title") or f"A Roblox Story: {topic}")[:90]
    hook = str(
        raw.get("hook_thumbnail_text")
        or template.get("hook")
        or scenes[0].narration.split(".")[0]
    )
    archetype = canonical_archetype(
        raw.get("story_archetype")
        or raw.get("narrative_archetype")
        or template.get("archetype")
    )
    if not archetype:
        raise ValueError(
            f"unknown story archetype; expected one of {NARRATIVE_ARCHETYPES}"
        )

    budget = policy.budget(target_duration)
    data = {
        "schema_version": "1.1",
        "title": title,
        "topic": topic.strip() or "random",
        "hook_thumbnail_text": _thumbnail_text(hook),
        "duration": round(cursor, 3),
        "target_duration": float(target_duration),
        "story_archetype": archetype,
        "narrative_archetype": archetype,
        "premise": str(_pick_narrative(raw, contract, "premise", "")).strip(),
        "protagonist_id": protagonist_id,
        "objective": str(_pick_narrative(raw, contract, "objective", "")).strip(),
        "obstacle": str(_pick_narrative(raw, contract, "obstacle", "")).strip(),
        "stakes": str(_pick_narrative(raw, contract, "stakes", "")).strip(),
        "resolution": str(_pick_narrative(raw, contract, "resolution", "")).strip(),
        "twist": twist.dict() if twist is not None else None,
        "narrative_events": narrative_events,
        "narration_budget_words": budget.words,
        "narration_wpm": policy.wpm,
        "narration": " ".join(scene.narration for scene in scenes),
        "characters": [character.dict() for character in characters],
        "environments": [environment.dict() for environment in environments],
        "scenes": [scene.dict() for scene in scenes],
        "dialogue": [line.dict() for scene in scenes for line in scene.dialogue],
        "camera_directions": [
            f"scene {scene.index}: {shot.shot} / {shot.move} on {shot.target}"
            for scene in scenes
            for shot in scene.camera
        ],
        "animation_actions": [
            f"scene {scene.index}: {action.character} {action.action} @ {action.start:.1f}s"
            for scene in scenes
            for action in scene.actions
        ],
        "emotion": scenes[2].emotion if len(scenes) > 2 else scenes[0].emotion,
        "sound_effects": [event.name for scene in scenes for event in scene.sound_effects],
        "scene_timing": [timing.dict() for timing in timings],
        "keywords": _derive_keywords(topic, template, title),
        "seed": seed,
        "generator": provider,
        "created_utc": utc_now(),
    }
    story = validate_story_dict(data)
    report = validate_narrative(
        story,
        policy=policy,
        recent_archetypes=recent_archetypes,
    )
    if not report.passed:
        raise NarrativeError(report)
    return story


_SENTENCE_END = re.compile(r"[.!?][\"'”’)]?(?=\s|$)")


def _trim_text_to_words(text: str, max_words: int) -> str:
    normalized = " ".join((text or "").split())
    words = normalized.split()
    if len(words) <= max_words:
        return normalized
    # Prefer dropping whole trailing sentences. This keeps the scene readable
    # and avoids cutting a line of dialogue in half or leaving an open quote.
    minimum_words = 6
    best = ""
    after = ""
    for match in _SENTENCE_END.finditer(normalized):
        prefix = normalized[: match.end()].strip()
        prefix_words = len(prefix.split())
        if prefix_words > max_words:
            if prefix_words <= max_words * 1.15:
                after = prefix
            break
        if prefix_words >= minimum_words:
            best = prefix
    # If the last complete sentence is far short of the allowance, a word-level
    # cut keeps a short preview from losing its beat. A sentence that only
    # slightly overshoots is better than a cut mid-clause.
    if best and len(best.split()) >= max(6, int(round(max_words * 0.6))):
        return best
    if after:
        return after
    trimmed = " ".join(words[:max_words]).rstrip(",;:")
    return trimmed + "..."


def _fit_template_to_duration(
    template: Dict[str, Any],
    target_duration: int,
    policy: Optional[NarrationPolicy] = None,
) -> Dict[str, Any]:
    """Trim template narration to the duration-aware spoken-word budget."""
    policy = policy or NarrationPolicy()
    template = json.loads(json.dumps(template))
    scenes = template.get("scenes", [])
    if not scenes:
        return template

    budget = policy.budget(target_duration)

    # Short previews keep one short dialogue line per scene so the story still
    # has a human voice, but the narration must pay for those words.
    if target_duration <= 35:
        for scene in scenes:
            dialogue = scene.get("dialogue") or []
            if len(dialogue) > 1:
                scene["dialogue"] = dialogue[:1]
            for line in scene.get("dialogue") or []:
                line["text"] = _trim_text_to_words(line.get("text", ""), 8)

    dialogue_words = sum(
        count_words(line.get("text", ""))
        for scene in scenes
        for line in (scene.get("dialogue") or [])
    )
    total_words = sum(count_words(scene.get("narration", "")) for scene in scenes) + dialogue_words
    if total_words <= budget.words:
        return template

    def trimmed_copy(narration_limit: int) -> Dict[str, Any]:
        candidate = json.loads(json.dumps(template))
        candidate_scenes = candidate.get("scenes", [])
        narration_allowance = max(len(candidate_scenes) * 6, narration_limit - dialogue_words)
        current_narration = sum(
            count_words(scene.get("narration", "")) for scene in candidate_scenes
        )
        scale = narration_allowance / max(1, current_narration)
        for scene in candidate_scenes:
            words = count_words(scene.get("narration", ""))
            scene_budget = max(6, int(round(words * scale)))
            scene["narration"] = _trim_text_to_words(scene.get("narration", ""), scene_budget)
        return candidate

    def spoken_total(candidate: Dict[str, Any]) -> int:
        return sum(
            count_words(scene.get("narration", ""))
            for scene in candidate.get("scenes", [])
        ) + sum(
            count_words(line.get("text", ""))
            for scene in candidate.get("scenes", [])
            for line in (scene.get("dialogue") or [])
        )

    # Sentence-boundary trimming can undershoot. Try the ideal budget first,
    # then restore any truncated scene that still fits inside the hard maximum,
    # then a slightly larger window, so the result never falls below the
    # documented minimum or leaves the story too short to fill 60 seconds.
    def restored(candidate: Dict[str, Any]) -> Dict[str, Any]:
        polished = json.loads(json.dumps(candidate))
        total = spoken_total(polished)
        deltas = []
        for index, (scene, original_scene) in enumerate(
            zip(polished.get("scenes", []), template.get("scenes", []))
        ):
            # Only repair scenes that were cut mid-sentence. Scenes already
            # shortened at a clean sentence boundary stay inside the budget.
            if not scene.get("narration", "").rstrip().endswith("..."):
                continue
            original_words = count_words(original_scene.get("narration", ""))
            current_words = count_words(scene.get("narration", ""))
            if original_words > current_words:
                deltas.append(
                    (original_words - current_words, index, original_scene.get("narration", ""))
                )
        for delta, index, original in sorted(deltas):
            if total + delta <= budget.max_words:
                polished["scenes"][index]["narration"] = original
                total += delta
        return polished

    ideal = restored(trimmed_copy(budget.words))
    if spoken_total(ideal) >= budget.min_words:
        return ideal
    generous = trimmed_copy(budget.max_words)
    if spoken_total(generous) >= budget.min_words:
        return generous
    return template


def build_from_template(
    topic: str,
    target_duration: int,
    seed: int,
    *,
    archetype: Optional[str] = None,
    recent_archetypes: Sequence[str] = (),
    policy: Optional[NarrationPolicy] = None,
    template: Optional[Dict[str, Any]] = None,
) -> GenerationResult:
    policy = policy or NarrationPolicy()
    selection = None
    if template is None:
        selection = select_template(
            topic,
            seed,
            TEMPLATES,
            requested_archetype=archetype,
            recent_archetypes=recent_archetypes,
        )
        template = selection.template
    template = _fit_template_to_duration(template, target_duration, policy)
    story = _assemble_story(
        {},
        topic=topic,
        target_duration=target_duration,
        seed=seed,
        provider="template",
        template=template,
        policy=policy,
        recent_archetypes=recent_archetypes,
    )
    reason = selection.reason if selection else "explicit_template"
    return GenerationResult(
        story=story,
        provider="template",
        notes=f"template={template['id']} archetype={story.story_archetype} reason={reason}",
    )


def _strip_json_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]
    return text


def _loads_provider_json(content: str) -> Dict[str, Any]:
    """Parse provider JSON tolerantly (fences, trailing commas, control chars)."""
    text = _strip_json_fences(content)
    try:
        return json.loads(text, strict=False)
    except Exception:
        repaired = re.sub(r",\s*([}\]])", r"\1", text)
        return json.loads(repaired, strict=False)


def _story_prompt(
    topic: str,
    target_duration: int,
    archetype: str,
    budget: Any,
) -> str:
    archetype_list = "|".join(NARRATIVE_ARCHETYPES)
    return f"""You write original, family-friendly 3D Roblox R6 story Shorts.
Write ONE complete story about this topic: {topic!r}.
Intended archetype: {archetype}.
Target video length: {target_duration} seconds.
SPOKEN BUDGET: at most {budget.words} spoken words total (narration + dialogue). Do not rush the story to fit more words.
Use 5-7 scenes with these beats in order: hook, context, escalation, climax, ending.
The hook must create a clear question or threat in the first sentence.
The protagonist must want something, face a concrete obstacle, and make at least two real decisions.
Escalation must change the situation through visible events, not just narration.
The twist must be surprising but fair: plant at least two clues in earlier scenes.
The ending must resolve the main conflict and pay off the twist.
No copyrighted characters, brands, or copied scripts. Keep dialogue short and natural.
Return ONLY a JSON object with this exact shape:
{{
  "title": "string",
  "hook_thumbnail_text": "short uppercase-friendly hook under 55 characters",
  "story_archetype": "{archetype_list}",
  "premise": "one sentence with the central conflict",
  "protagonist_id": "protagonist character id",
  "objective": "what the protagonist wants",
  "obstacle": "what blocks them",
  "stakes": "what they lose if they fail",
  "resolution": "how the main conflict ends",
  "twist": {{"reveal":"what the audience learns","reveal_scene":3,"clues":[{{"clue":"earlier clue","planted_scene":1,"payoff_scene":3}}],"resolves_conflict":true}},
  "characters": [{{"id":"lowercase_id","name":"string","role":"protagonist|supporting|antagonist","skin":"#RRGGBB","shirt":"#RRGGBB","pants":"#RRGGBB","hair":"#RRGGBB","hair_style":"short|spiky|bob|bun|curly|none","accessory":"none|cap|glasses|headphones|crown|backpack","voice":"en-US-GuyNeural"}}],
  "environments": [{{"id":"lowercase_id","type":"town|school|classroom|kitchen|bedroom|house|street|park|shop|town_square","palette":["#RRGGBB","#RRGGBB","#RRGGBB"]}}],
  "narrative_events": [
    {{"scene":0,"what":"what happens","why":"why it happens","cause_scene":null,"actor":"character_id","decision":"the choice made","change":"what changes","next":"what happens next"}}
  ],
  "scenes": [
    {{"beat":"hook","title":"string","environment":"environment_id","narration":"short first-person narration","emotion":"neutral|happy|shocked|smug|angry|sad|crying|surprised","characters":["character_id"],"dialogue":[{{"character":"character_id","text":"short line","emotion":"talking"}}],"purpose":"why this beat exists","decision":"what the protagonist decides","consequence":"what changes because of it"}}
  ]
}}
Every narrative event after scene 0 must set cause_scene to an earlier scene. Narration is first-person voiceover. Do not add markdown or commentary."""


def _call_groq(prompt: str, config: PipelineConfig) -> Dict[str, Any]:
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {config.groq_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": config.groq_model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a precise story architect. Output strict JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.9,
            "max_tokens": 3500,
            "response_format": {"type": "json_object"},
        },
        timeout=config.groq_timeout,
    )
    response.raise_for_status()
    payload = response.json()
    content = payload["choices"][0]["message"]["content"]
    return _loads_provider_json(content)


def _call_pollinations(prompt: str, config: PipelineConfig) -> Dict[str, Any]:
    response = requests.post(
        "https://text.pollinations.ai/openai",
        headers={"Content-Type": "application/json"},
        json={
            "model": "openai",
            "messages": [
                {
                    "role": "system",
                    "content": "You are a precise story architect. Output strict JSON only.",
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.9,
        },
        timeout=config.pollinations_timeout,
    )
    response.raise_for_status()
    payload = response.json()
    content = payload["choices"][0]["message"]["content"]
    return _loads_provider_json(content)


def generate_story(
    topic: str = "random",
    target_duration: int = 60,
    seed: Optional[int] = None,
    config: Optional[PipelineConfig] = None,
    *,
    allow_network: bool = True,
    save_debug_payload: Optional[Any] = None,
    archetype: Optional[str] = None,
    recent_archetypes: Sequence[str] = (),
    archetype_state: Optional[str] = None,
) -> GenerationResult:
    """Generate a validated story, falling back deterministically on any failure.

    Rotation order is topic first, explicit archetype second, and deterministic
    rotation last. A JSON history file is used only when configured through
    ``archetype_state`` or ``ARCHETYPE_STATE_PATH``; isolated CI runs remain
    deterministic from the seed.
    """
    config = config or PipelineConfig.build(duration=target_duration, topic=topic, seed=seed)
    policy = policy_from_config(config)
    actual_seed = int(seed if seed is not None else random.SystemRandom().randint(1, 2_147_483_647))
    state_file = Path(archetype_state).expanduser() if archetype_state else archetype_state_path(config)
    recent = list(recent_archetypes) or load_recent_archetypes(state_file)

    selection = select_template(
        topic,
        actual_seed,
        TEMPLATES,
        requested_archetype=archetype,
        recent_archetypes=recent,
    )
    budget = policy.budget(target_duration)
    prompt = _story_prompt(topic, target_duration, selection.archetype, budget)

    if getattr(config, "novel_stories", False) and archetype is None:
        try:
            LOG.info("Composing novel story (seed=%s)", actual_seed)
            payload = compose_payload(
                topic=topic,
                target_duration=target_duration,
                seed=actual_seed,
                archetype=selection.archetype,
                budget_words=budget.words,
            )
            story = _assemble_story(
                payload,
                topic=topic,
                target_duration=target_duration,
                seed=actual_seed,
                provider="composer",
                policy=policy,
                recent_archetypes=recent,
            )
            remember_archetype(state_file, story.narrative_archetype)
            return GenerationResult(
                story=story,
                provider="composer",
                notes=f"novel seed={actual_seed} archetype={story.story_archetype} reason={selection.reason}",
            )
        except Exception as exc:  # noqa: BLE001 - fall through to providers/templates
            LOG.warning("Novel composer failed, falling back: %s", exc)

    if allow_network and config.groq_api_key:
        try:
            LOG.info("Generating story with Groq (%s)", config.groq_model)
            payload = dict(_call_groq(prompt, config))
            payload.setdefault("story_archetype", selection.archetype)
            if save_debug_payload:
                json_dump(payload, save_debug_payload)
            story = _assemble_story(
                payload,
                topic=topic,
                target_duration=target_duration,
                seed=actual_seed,
                provider="groq",
                policy=policy,
                recent_archetypes=recent,
            )
            remember_archetype(state_file, story.narrative_archetype)
            LOG.info("Groq story validated: %s", story.title)
            return GenerationResult(
                story=story,
                provider="groq",
                notes=f"archetype={story.story_archetype} reason={selection.reason}",
            )
        except Exception as exc:  # noqa: BLE001 - graceful provider fallback
            LOG.warning("Groq story generation failed: %s", exc)

    if allow_network and config.pollinations_enabled:
        try:
            LOG.info("Trying Pollinations story fallback")
            payload = dict(_call_pollinations(prompt, config))
            payload.setdefault("story_archetype", selection.archetype)
            if save_debug_payload:
                json_dump(payload, save_debug_payload)
            story = _assemble_story(
                payload,
                topic=topic,
                target_duration=target_duration,
                seed=actual_seed,
                provider="pollinations",
                policy=policy,
                recent_archetypes=recent,
            )
            remember_archetype(state_file, story.narrative_archetype)
            LOG.info("Pollinations story validated: %s", story.title)
            return GenerationResult(
                story=story,
                provider="pollinations",
                notes=f"archetype={story.story_archetype} reason={selection.reason}",
            )
        except Exception as exc:  # noqa: BLE001
            LOG.warning("Pollinations story generation failed: %s", exc)

    LOG.info("Using built-in deterministic story templates")
    result = build_from_template(
        topic,
        target_duration,
        actual_seed,
        policy=policy,
        template=selection.template,
    )
    result.notes = (
        f"template={selection.template['id']} "
        f"archetype={result.story.story_archetype} reason={selection.reason}"
    )
    result.story.generator = "template"
    remember_archetype(state_file, result.story.narrative_archetype)
    return result


def list_archetypes() -> List[str]:
    return list(NARRATIVE_ARCHETYPES)


def supported_topics() -> List[str]:
    return [template["title"] for template in TEMPLATES]
