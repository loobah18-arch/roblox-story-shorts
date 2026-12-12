"""Voice-first production planning (Phase D).

This module turns the already-validated story, the real voice timings and the
Phase C storyboard into the artifacts the renderer actually consumes:

- ``character_manifest``  stable visual identity for every character;
- ``voice_timing``        normalised word timings from TTS;
- ``shot_plan``           one directed shot per narration beat;
- ``audio_timeline``      narration/music/SFX events on the final timeline.

Nothing here opens Blender or touches the network. The functions are pure
transforms over the Phase B/C contracts so they can be unit-tested offline and
reused by the GitHub Actions pipeline.
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, List, Optional, Sequence

PRODUCTION_SCHEMA_VERSION = "1.0"

# Storyboard action -> renderer pose key. ``blender/animate.py`` implements
# every pose on the right-hand side; the test-suite asserts the two stay in
# sync. Story actions are included so legacy stories keep working.
ACTION_TO_POSE: Dict[str, str] = {
    # movement
    "walk": "walk",
    "run": "run",
    "escape": "run",
    "follow": "walk",
    "sad_walk": "sad_walk",
    # body/head orientation
    "stop": "stand",
    "stand": "stand",
    "turn": "turn",
    "look": "look",
    "point": "point",
    "sit": "sit",
    # arms / object interaction
    "reach": "reach",
    "grab": "grab",
    "hold": "hold",
    "lift": "lift",
    "drop": "drop",
    "push": "push",
    "pull": "pull",
    "give": "give",
    "receive": "receive",
    "protect": "protect",
    "interact_prop": "interact_prop",
    # reactions / dialogue (legacy story vocabulary)
    "react": "react",
    "shock": "shock",
    "cry": "cry",
    "laugh": "laugh",
    "talk": "talk",
    "talking": "talk",
    "nod": "nod",
    "shake_head": "shake_head",
    "wave": "wave",
    "celebrate": "celebrate",
    "jump": "jump",
    "idle": "idle",
}

MOVEMENT_ACTIONS = {"walk", "run", "escape", "follow", "sad_walk"}

# Camera framing guidance shared with the Blender camera. Distances are in
# character-height units; the important invariant is that even a close-up
# keeps the whole head plus shoulders in frame.
CAMERA_GUIDANCE: Dict[str, Dict[str, float]] = {
    "wide": {"distance": 10.5, "look_height": 0.52},
    "medium": {"distance": 7.6, "look_height": 0.58},
    "closeup": {"distance": 5.4, "look_height": 0.78},
    "reaction": {"distance": 7.2, "look_height": 0.62},
    "insert": {"distance": 7.6, "look_height": 0.45},
    "reveal": {"distance": 6.4, "look_height": 0.55},
    "tracking": {"distance": 6.8, "look_height": 0.62},
    "over_shoulder": {"distance": 5.6, "look_height": 0.66},
    "low_angle": {"distance": 6.2, "look_height": 0.70},
    "high_angle": {"distance": 7.4, "look_height": 0.45},
    "orbit": {"distance": 7.2, "look_height": 0.60},
}

_MUSIC_BY_BEAT = {
    "hook": ("curiosity", "marimba", 0.85),
    "context": ("ambient", "marimba", 1.0),
    "escalation": ("tension", "suspense", 0.82),
    "climax": ("tension", "suspense", 0.68),
    "ending": ("relief", "emotional", 0.58),
}
_COMEDY_BEATS = {"hook", "context", "ending"}

_ENV_SFX: Dict[str, List[str]] = {
    "door_open": ["pop"],
    "door_close": ["pop"],
    "lights_off": ["zip_shrink"],
    "lights_on": ["pop"],
    "fire": ["impact", "whoosh"],
    "object_fall": ["impact"],
    "ground_crack": ["impact"],
    "machine_activate": ["ding"],
    "environment_transform": ["sparkle"],
    "building_tilt": ["whoosh"],
    "flood": ["whoosh"],
    "weather_change": ["whoosh"],
    "bridge_break": ["impact"],
}
_ACTION_SFX: Dict[str, str] = {
    "run": "whoosh",
    "escape": "whoosh",
    "follow": "whoosh",
    "walk": "whoosh",
    "grab": "pop",
    "pull": "pop",
    "push": "pop",
    "interact_prop": "pop",
    "give": "pop",
    "receive": "pop",
    "drop": "impact",
    "lift": "pop",
    "protect": "whoosh",
}


def _as_dict(value: Any) -> Dict[str, Any]:
    if hasattr(value, "dict"):
        return value.dict()
    if isinstance(value, dict):
        return value
    raise TypeError(f"expected a model or dict, got {type(value).__name__}")


def _round(value: float, digits: int = 3) -> float:
    return round(float(value), digits)


def scene_global_starts(story: Any) -> List[float]:
    data = _as_dict(story)
    starts: List[float] = []
    cursor = 0.0
    for scene in data["scenes"]:
        starts.append(cursor)
        cursor += float(scene["duration"])
    return starts


def build_character_manifest(story: Any) -> Dict[str, Any]:
    """Stable visual identity per character (same cast in every scene)."""
    data = _as_dict(story)
    protagonist = data.get("protagonist_id")
    characters: List[Dict[str, Any]] = []
    for character in data.get("characters", []):
        identity = {
            "id": character["id"],
            "name": character.get("name"),
            "role": character.get("role", "supporting"),
            "is_protagonist": character["id"] == protagonist,
            "skin": character.get("skin"),
            "shirt": character.get("shirt"),
            "pants": character.get("pants"),
            "hair": character.get("hair"),
            "hair_style": character.get("hair_style", "short"),
            "accessory": character.get("accessory", "none"),
            "height": character.get("height", 1.0),
            "voice": character.get("voice"),
        }
        digest = hashlib.sha256(
            json.dumps(identity, sort_keys=True).encode("utf-8")
        ).hexdigest()
        identity["identity_hash"] = digest[:16]
        characters.append(identity)
    return {
        "schema_version": PRODUCTION_SCHEMA_VERSION,
        "story_title": data.get("title"),
        "story_seed": data.get("seed"),
        "protagonist_id": protagonist,
        "characters": characters,
    }


def normalize_voice_timing(words_payload: Any, story: Any = None) -> Dict[str, Any]:
    """Normalise ``words.json`` into the canonical voice-timing artifact."""
    data = _as_dict(words_payload) if not isinstance(words_payload, dict) else words_payload
    words = sorted(data.get("words", []), key=lambda item: float(item.get("start", 0.0)))
    starts = scene_global_starts(story) if story is not None else []
    durations: Dict[int, float] = {}
    if story is not None:
        durations = {scene["index"]: float(scene["duration"]) for scene in _as_dict(story)["scenes"]}
    normalised: List[Dict[str, Any]] = []
    for word in words:
        item = dict(word)
        item["start"] = _round(item.get("start", 0.0))
        item["end"] = _round(item.get("end", item["start"]))
        if "scene" not in item and starts:
            # Infer the scene from the global start time.
            index = 0
            for position, start in enumerate(starts):
                if item["start"] >= start:
                    index = position
            item["scene"] = index
        if "scene" in item and starts:
            scene_index = int(item["scene"])
            if 0 <= scene_index < len(starts):
                item["scene_start"] = _round(starts[scene_index])
                item["scene_relative_start"] = _round(item["start"] - starts[scene_index])
                item["scene_relative_end"] = _round(
                    item["end"] - starts[scene_index]
                )
            if scene_index in durations:
                item["scene_duration"] = durations[scene_index]
        normalised.append(item)
    return {
        "schema_version": PRODUCTION_SCHEMA_VERSION,
        "duration": data.get("duration"),
        "provider": data.get("provider"),
        "verified_ratio": data.get("verified_ratio"),
        "word_count": len(normalised),
        "words": normalised,
    }


def _words_by_scene(words: Sequence[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    grouped: Dict[int, List[Dict[str, Any]]] = {}
    for word in words:
        grouped.setdefault(int(word.get("scene", 0)), []).append(word)
    for items in grouped.values():
        items.sort(key=lambda item: float(item.get("start", 0.0)))
    return grouped


def _sentence_starts(words: Sequence[Dict[str, Any]]) -> set:
    """Word indexes that begin a new sentence/segment after punctuation."""
    starts = set()
    for index, word in enumerate(words[:-1]):
        text = str(word.get("word", "")).rstrip("\"'”’)")
        if text.endswith((".", "!", "?", "…")):
            starts.add(index + 1)
    return starts


def _segment_scene_words(
    scene_words: Sequence[Dict[str, Any]],
    scene_duration: float,
    scene_start: float,
    action_boundaries: Sequence[float],
) -> List[List[Dict[str, Any]]]:
    if not scene_words:
        return []
    sentence_starts = _sentence_starts(scene_words)
    boundary_indexes = set(sentence_starts)
    for boundary in action_boundaries:
        target = scene_start + float(boundary)
        best_index = None
        best_distance = None
        for index, word in enumerate(scene_words):
            distance = abs(float(word.get("end", 0.0)) - target)
            if best_distance is None or distance < best_distance:
                best_distance = distance
                best_index = index + 1
        if best_index is not None and 0 < best_index < len(scene_words) and (best_distance or 99) <= 0.35:
            boundary_indexes.add(best_index)

    segments: List[List[Dict[str, Any]]] = []
    current: List[Dict[str, Any]] = []
    seg_start = float(scene_words[0].get("start", scene_start))
    for index, word in enumerate(scene_words):
        if index in boundary_indexes and current:
            segments.append(current)
            current = []
            seg_start = float(word.get("start", seg_start))
        current.append(word)
        duration = float(word.get("end", seg_start)) - seg_start
        speaker_changed = (
            index + 1 < len(scene_words)
            and scene_words[index + 1].get("speaker") != word.get("speaker")
        )
        if current and ((duration >= 2.2 and len(current) >= 5) or speaker_changed):
            segments.append(current)
            current = []
            if index + 1 < len(scene_words):
                seg_start = float(scene_words[index + 1].get("start", seg_start))
    if current:
        segments.append(current)

    # Merge very short fragments into their neighbour; split over-long ones.
    merged: List[List[Dict[str, Any]]] = []
    for segment in segments:
        start = float(segment[0].get("start", scene_start))
        end = float(segment[-1].get("end", start))
        if merged and end - start < 1.6 and float(merged[-1][-1].get("end", start)) - float(merged[-1][0].get("start", start)) < 3.0:
            merged[-1].extend(segment)
        else:
            merged.append(list(segment))
    # A short opening fragment (e.g. an action boundary 0.5s into the scene)
    # belongs with the following beat, not in a sub-second shot of its own.
    if len(merged) > 1:
        first = merged[0]
        first_dur = float(first[-1].get("end", scene_start)) - float(first[0].get("start", scene_start))
        if first_dur < 1.0:
            merged[1] = first + merged[1]
            del merged[0]
    if len(merged) > 1:
        last = merged[-1]
        last_dur = float(last[-1].get("end", scene_start)) - float(last[0].get("start", scene_start))
        if last_dur < 0.9:
            merged[-2].extend(last)
            del merged[-1]

    # A shot runs from one segment's first word to the next segment's first
    # word (or to the end of the scene), so the pause after a line counts
    # towards its length. Measuring only the spoken words let a 2.4 s line
    # arrive as a 3.5 s shot and fail the pacing cap.
    split = [list(segment) for segment in merged]
    index = 0
    while index < len(split):
        start = scene_start if index == 0 else float(split[index][0].get("start", scene_start))
        if index + 1 < len(split):
            end = float(split[index + 1][0].get("start", scene_start + scene_duration))
        else:
            end = scene_start + scene_duration
        if end - start <= 3.2 or len(split[index]) <= 1:
            index += 1
            continue
        # Cut the longest shot at its middle and re-check both halves: the
        # word nearest the middle can sit well off-centre when the line has
        # a pause in the middle of it.
        midpoint = start + (end - start) / 2.0
        segment = split[index]
        cut = min(range(1, len(segment)), key=lambda i: abs(float(segment[i].get("start", midpoint)) - midpoint))
        split[index] = segment[:cut]
        split.insert(index + 1, segment[cut:])
    return split


def _join_words(words: Sequence[Dict[str, Any]]) -> str:
    text = " ".join(str(word.get("word", "")) for word in words)
    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    text = re.sub(r"\s+(['’])", r"\1", text)
    return text.strip()


def _blocking_at(
    blocking: Sequence[Dict[str, Any]],
    actions: Sequence[Dict[str, Any]],
    time_rel: float,
    scene_duration: float,
) -> List[Dict[str, Any]]:
    result: List[Dict[str, Any]] = []
    for item in blocking:
        start = item.get("start", {})
        end = item.get("end", item.get("start", {}))
        sx, sy = float(start.get("x", 0.0)), float(start.get("y", 0.0))
        ex, ey = float(end.get("x", sx)), float(end.get("y", sy))
        progress = 1.0
        actor_actions = [a for a in actions if a.get("actor") == item.get("character")]
        moving = [a for a in actor_actions if a.get("action") in MOVEMENT_ACTIONS]
        if moving:
            first = min(moving, key=lambda a: float(a.get("start", 0.0)))
            a_start = float(first.get("start", 0.0))
            a_end = float(first.get("end", a_start + 0.1))
            if time_rel <= a_start:
                progress = 0.0
            elif time_rel >= a_end:
                progress = 1.0
            else:
                raw = (time_rel - a_start) / max(0.01, a_end - a_start)
                progress = raw * raw * (3.0 - 2.0 * raw)
        elif sx != ex or sy != ey:
            window = max(0.5, scene_duration * 0.35)
            progress = min(1.0, max(0.0, time_rel / window))
        result.append(
            {
                "character": item.get("character"),
                "x": _round(sx + (ex - sx) * progress, 2),
                "y": _round(sy + (ey - sy) * progress, 2),
                "start": dict(start),
                "end": dict(end),
                "facing": item.get("facing"),
                "layer": item.get("layer"),
                "attention_target": item.get("attention_target"),
                "emotion_start": item.get("emotion_start"),
                "emotion_end": item.get("emotion_end")
                if progress >= 1.0
                else item.get("emotion_start"),
            }
        )
    return result


def _choose_camera(
    board_scene: Dict[str, Any],
    primary_action: Optional[Dict[str, Any]],
    segment_index: int,
    segment_count: int,
    speakers: Sequence[str],
    reveal_scene: Optional[int],
    speaker_to_id: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    intents = list(board_scene.get("camera", []))
    beat = board_scene.get("beat")
    intent = intents[segment_index % len(intents)] if intents else {}
    framing = intent.get("framing", "medium")
    focus_kind = intent.get("focus", "scene")
    focus_id = intent.get("focus_id", "scene")
    move = "static"

    is_reveal_segment = (
        reveal_scene is not None
        and int(board_scene.get("index", -1)) == int(reveal_scene)
        and primary_action is not None
        and bool(primary_action.get("target_prop"))
    )
    if is_reveal_segment:
        framing = "reveal"
        move = "push_in"
    elif primary_action is not None and primary_action.get("target_prop") and intent.get("focus") == "prop":
        framing = "insert"
        move = "push_in"
    elif primary_action is not None and primary_action.get("action") in MOVEMENT_ACTIONS:
        framing = "tracking"
        focus_kind, focus_id = "character", primary_action.get("actor")
        move = "follow"
    elif segment_index == 0 and beat in {"hook", "context"}:
        framing = "wide"
        focus_kind, focus_id = "environment", board_scene.get("environment", "scene")
    elif any(speaker and speaker != "Narrator" for speaker in speakers):
        framing = "medium"
        speaker = next(s for s in speakers if s and s != "Narrator")
        # Words carry display names ("Theo's Dad"); the renderer needs ids.
        focus_kind = "character"
        focus_id = (speaker_to_id or {}).get(str(speaker).lower(), speaker)
        move = "static"
    elif framing == "closeup" and beat not in {"climax"} and not intent.get("needs_reveal"):
        # Reserve true close-ups for reveals/reactions; the default beat shot
        # is a medium that keeps the body readable.
        framing = "medium"

    if framing == "reaction" and segment_index % 2 == 1 and beat != "hook":
        # Vary repeated reaction coverage with a medium two-shot feel.
        framing = "medium"
    if segment_index == segment_count - 1 and beat == "ending" and framing == "wide":
        move = "pull_out"
    return {
        "framing": framing,
        "focus": focus_kind,
        "focus_id": focus_id,
        "main_subject": intent.get("main_subject", "scene"),
        "camera_intent_id": intent.get("id"),
        "shot_purpose": intent.get("shot_purpose", board_scene.get("visual_summary", "")),
        "required_details": list(intent.get("required_details", [])),
        "needs_reveal": bool(intent.get("needs_reveal") or is_reveal_segment),
        "move": move,
        "distance_guidance": CAMERA_GUIDANCE.get(framing, CAMERA_GUIDANCE["medium"]),
    }


def build_shot_plan(story: Any, words_payload: Any, storyboard: Any) -> Dict[str, Any]:
    """Build the voice-first shot plan consumed by Blender and audio."""
    story_data = _as_dict(story)
    board = _as_dict(storyboard)
    timing = normalize_voice_timing(words_payload, story_data)
    starts = scene_global_starts(story_data)
    by_scene = _words_by_scene(timing["words"])
    board_by_index = {int(scene["index"]): scene for scene in board.get("scenes", [])}
    props_by_id = {prop["id"]: prop for prop in board.get("props", [])}
    speaker_to_id: Dict[str, str] = {}
    for character in story_data.get("characters", []):
        speaker_to_id[str(character.get("id", "")).lower()] = character.get("id")
        speaker_to_id[str(character.get("name", "")).lower()] = character.get("id")
    reveal_scene = None
    twist = story_data.get("twist") or {}
    if isinstance(twist, dict) and twist.get("reveal_scene") is not None:
        reveal_scene = int(twist["reveal_scene"])

    shots: List[Dict[str, Any]] = []
    for scene in story_data["scenes"]:
        index = int(scene["index"])
        scene_start = starts[index] if index < len(starts) else 0.0
        scene_duration = float(scene["duration"])
        board_scene = board_by_index.get(index, {})
        actions = list(board_scene.get("actions", []))
        boundaries: List[float] = []
        for action in actions:
            boundaries.extend([float(action.get("start", 0.0)), float(action.get("end", 0.0))])
        segments = _segment_scene_words(by_scene.get(index, []), scene_duration, scene_start, boundaries)
        if not segments:
            segments = [[{"word": scene.get("narration", scene.get("title", "")), "start": scene_start, "end": scene_start + scene_duration, "speaker": "Narrator"}]]

        raw_starts = [float(seg[0].get("start", scene_start)) for seg in segments]
        boundaries = [scene_start] + raw_starts[1:] + [scene_start + scene_duration]
        for segment_index, segment in enumerate(segments):
            start = boundaries[segment_index]
            end = boundaries[segment_index + 1]
            midpoint_rel = ((start + end) / 2.0) - scene_start
            overlapping = [
                action
                for action in actions
                if float(action.get("start", 0.0)) <= midpoint_rel <= float(action.get("end", 0.0))
            ]
            primary = None
            primary_source = None
            protagonist = board.get("protagonist_id") or story_data.get("protagonist_id")

            def _action_rank(action):
                return (
                    0 if action.get("target_prop") else 1,
                    0 if action.get("actor") == protagonist else 1,
                    float(action.get("start", 0.0)),
                )

            if overlapping:
                primary = sorted(overlapping, key=_action_rank)[0]
                primary_source = "storyboard_overlap"
            elif actions:
                # Phase E: a shot whose midpoint falls just outside a short
                # action still belongs to that action's beat. Assign the
                # nearest storyboard action in the scene (preferring targeted
                # / protagonist actions on ties) instead of leaving the shot
                # with no visual governor.
                def _distance(action):
                    a_start = float(action.get("start", 0.0))
                    a_end = float(action.get("end", a_start))
                    if midpoint_rel < a_start:
                        return a_start - midpoint_rel
                    if midpoint_rel > a_end:
                        return midpoint_rel - a_end
                    return 0.0

                primary = sorted(actions, key=lambda a: (_distance(a),) + _action_rank(a))[0]
                primary_source = "storyboard_nearest"
            speakers: List[str] = []
            for word in segment:
                speaker = word.get("speaker") or "Narrator"
                if speaker not in speakers:
                    speakers.append(speaker)
            camera = _choose_camera(board_scene, primary, segment_index, len(segments), speakers, reveal_scene, speaker_to_id)
            if (
                camera.get("framing") == "insert"
                and shots
                and (shots[-1].get("camera") or {}).get("framing") == "insert"
                and not camera.get("needs_reveal")
            ):
                # Reference pacing alternates inserts with character shots;
                # a run of prop inserts hides the actors. Downgrade repeats
                # to a medium on the acting character.
                camera = dict(camera)
                camera["framing"] = "medium"
                camera["focus"] = "character"
                camera["focus_id"] = (primary or {}).get("actor") or story_data.get("protagonist_id")
                camera["move"] = "static"
                camera["distance_guidance"] = CAMERA_GUIDANCE["medium"]
            visible_props = list(board_scene.get("visible_props", []))
            if primary is not None and primary.get("target_prop") and primary["target_prop"] not in visible_props:
                visible_props.append(primary["target_prop"])
            shots.append(
                {
                    "id": f"shot_s{index}_{segment_index}",
                    "scene": index,
                    "beat": scene.get("beat"),
                    "start": _round(start),
                    "end": _round(end),
                    "duration": _round(end - start),
                    "scene_relative_start": _round(start - scene_start),
                    "scene_relative_end": _round(end - scene_start),
                    "narration": _join_words(segment),
                    "speakers": speakers,
                    "word_start_index": timing["words"].index(segment[0]) if segment and segment[0] in timing["words"] else None,
                    "word_end_index": timing["words"].index(segment[-1]) if segment and segment[-1] in timing["words"] else None,
                    "environment": scene.get("environment"),
                    "characters": list(scene.get("characters", [])),
                    "blocking": _blocking_at(board_scene.get("blocking", []), actions, midpoint_rel, scene_duration),
                    "primary_action": primary,
                    "primary_action_source": primary_source,
                    "actions": overlapping,
                    "expression": (
                        (primary or {}).get("emotion")
                        or next(
                            (
                                item.get("emotion_end")
                                for item in board_scene.get("blocking", [])
                                if item.get("character") == (primary or {}).get("actor")
                            ),
                            scene.get("emotion", "neutral"),
                        )
                    ),
                    "visible_props": visible_props,
                    "prop_details": [props_by_id[p] for p in visible_props if p in props_by_id],
                    "environment_events": list(board_scene.get("environment_events", [])),
                    "camera": camera,
                    "emotional_purpose": (board_scene.get("objective") or {}).get("audience_understanding", scene.get("purpose", "")),
                    "visual_summary": board_scene.get("visual_summary", ""),
                }
            )

    plan = {
        "schema_version": PRODUCTION_SCHEMA_VERSION,
        "story_title": story_data.get("title"),
        "story_seed": story_data.get("seed"),
        "duration": story_data.get("duration"),
        "voice_provider": timing.get("provider"),
        "verified_ratio": timing.get("verified_ratio"),
        "shot_count": len(shots),
        "shots": shots,
    }
    issues = validate_shot_plan(story_data, plan)
    if issues:
        raise ValueError("invalid shot plan: " + "; ".join(issues[:6]))
    return plan


def validate_shot_plan(story: Any, shot_plan: Dict[str, Any]) -> List[str]:
    story_data = _as_dict(story)
    issues: List[str] = []
    shots = shot_plan.get("shots", [])
    if not shots:
        return ["shot plan has no shots"]
    starts = scene_global_starts(story_data)
    by_scene: Dict[int, List[Dict[str, Any]]] = {}
    for shot in shots:
        by_scene.setdefault(int(shot.get("scene", -1)), []).append(shot)
    for scene in story_data["scenes"]:
        index = int(scene["index"])
        scene_shots = sorted(by_scene.get(index, []), key=lambda s: float(s.get("start", 0.0)))
        if not scene_shots:
            issues.append(f"scene {index} has no shots")
            continue
        scene_start = starts[index]
        scene_end = scene_start + float(scene["duration"])
        if abs(float(scene_shots[0]["start"]) - scene_start) > 0.6:
            issues.append(f"scene {index} first shot starts at {scene_shots[0]['start']} not {scene_start}")
        if abs(float(scene_shots[-1]["end"]) - scene_end) > 0.6:
            issues.append(f"scene {index} last shot ends at {scene_shots[-1]['end']} not {scene_end}")
        for previous, current in zip(scene_shots, scene_shots[1:]):
            if abs(float(current["start"]) - float(previous["end"])) > 0.05:
                issues.append(f"scene {index} has a timing gap/overlap between shots")
                break
        for shot in scene_shots:
            if float(shot.get("duration", 0.0)) <= 0:
                issues.append(f"shot {shot.get('id')} has non-positive duration")
            if float(shot.get("duration", 0.0)) > 3.4:
                issues.append(f"shot {shot.get('id')} is longer than 3.4s (reference pacing cap)")
            camera = shot.get("camera") or {}
            if camera.get("framing") not in CAMERA_GUIDANCE and camera.get("framing") not in {"insert", "reveal"}:
                issues.append(f"shot {shot.get('id')} has unknown framing {camera.get('framing')!r}")
    return issues


def _music_segment_for_scene(story: Dict[str, Any], scene: Dict[str, Any], start: float) -> Dict[str, Any]:
    beat = scene.get("beat", "context")
    mood, style, gain = _MUSIC_BY_BEAT.get(beat, ("ambient", "marimba", 1.0))
    archetype = story.get("story_archetype") or story.get("narrative_archetype") or ""
    if archetype == "comedy" and beat in _COMEDY_BEATS:
        mood, style, gain = "playful", "comedy", 1.0
    emotion = scene.get("emotion", "")
    if beat == "ending":
        mood, style = "relief", "emotional"
    elif emotion in {"sad", "crying", "angry"} and beat in {"escalation", "climax"}:
        mood, style = "tension", "suspense"
    return {
        "scene": int(scene.get("index", 0)),
        "beat": beat,
        "mood": mood,
        "style": style,
        "start": _round(start),
        "end": _round(start + float(scene.get("duration", 0.0))),
        "duration": _round(float(scene.get("duration", 0.0))),
        "gain_multiplier": gain,
        "duck_under_narration": True,
    }


def build_audio_timeline(
    story: Any,
    words_payload: Any,
    storyboard: Any,
    shot_plan: Dict[str, Any],
) -> Dict[str, Any]:
    story_data = _as_dict(story)
    board = _as_dict(storyboard)
    timing = normalize_voice_timing(words_payload, story_data)
    starts = scene_global_starts(story_data)

    narration = [
        {
            "shot_id": shot["id"],
            "scene": shot["scene"],
            "speaker": shot["speakers"][0] if shot.get("speakers") else "Narrator",
            "text": shot["narration"],
            "start": shot["start"],
            "end": shot["end"],
        }
        for shot in shot_plan.get("shots", [])
    ]
    dialogue: List[Dict[str, Any]] = []
    for scene in story_data["scenes"]:
        index = int(scene["index"])
        base = starts[index] if index < len(starts) else 0.0
        for line in scene.get("dialogue", []) or []:
            dialogue.append(
                {
                    "scene": index,
                    "character": line.get("character"),
                    "text": line.get("text"),
                    "start": _round(base + float(line.get("start", 0.0))),
                    "end": _round(base + float(line.get("end", 0.0))),
                    "emotion": line.get("emotion", "talking"),
                }
            )

    music_segments = [
        _music_segment_for_scene(story_data, scene, starts[int(scene["index"])])
        for scene in story_data["scenes"]
    ]

    sfx_events: List[Dict[str, Any]] = []
    seen = set()

    def add_sfx(name: str, start: float, gain: float, source: str, scene: int) -> None:
        key = (name, int(round(float(start) * 2)))
        if key in seen:
            return
        seen.add(key)
        sfx_events.append(
            {
                "name": name,
                "start": _round(start),
                "gain": gain,
                "source": source,
                "scene": scene,
            }
        )

    for scene in story_data["scenes"]:
        index = int(scene["index"])
        base = starts[index] if index < len(starts) else 0.0
        for event in scene.get("sound_effects", []) or []:
            add_sfx(str(event.get("name")), base + float(event.get("start", 0.0)), float(event.get("gain", 0.5)), "story", index)

    board_by_index = {int(s["index"]): s for s in board.get("scenes", [])}
    events_by_id = {e["id"]: e for e in board.get("environment_events", [])}
    for scene in story_data["scenes"]:
        index = int(scene["index"])
        base = starts[index] if index < len(starts) else 0.0
        board_scene = board_by_index.get(index, {})
        for action in board_scene.get("actions", []):
            sfx_name = _ACTION_SFX.get(str(action.get("action")))
            if sfx_name:
                add_sfx(sfx_name, base + float(action.get("start", 0.0)), 0.45, f"action:{action.get('id')}", index)
        for event_id in board_scene.get("environment_events", []):
            event = events_by_id.get(event_id)
            if not event:
                continue
            for sfx_name in _ENV_SFX.get(str(event.get("type")), []):
                add_sfx(sfx_name, base + 0.15, 0.55, f"environment:{event_id}", index)

    twist = story_data.get("twist") or {}
    pauses: List[Dict[str, Any]] = []
    if isinstance(twist, dict) and twist.get("reveal_scene") is not None:
        reveal = int(twist["reveal_scene"])
        if 0 <= reveal < len(starts):
            add_sfx("sparkle", starts[reveal] + 0.1, 0.6, "twist_reveal", reveal)
            pauses.append(
                {
                    "scene": reveal,
                    "type": "deliberate_reveal_pause",
                    "start": _round(starts[reveal]),
                    "end": _round(starts[reveal] + 0.4),
                    "music_gain_multiplier": 0.25,
                }
            )

    sfx_events.sort(key=lambda item: item["start"])
    return {
        "schema_version": PRODUCTION_SCHEMA_VERSION,
        "duration": story_data.get("duration"),
        "voice_timing": {
            "provider": timing.get("provider"),
            "verified_ratio": timing.get("verified_ratio"),
            "word_count": timing.get("word_count"),
        },
        "narration": narration,
        "dialogue": dialogue,
        "music_segments": music_segments,
        "sfx_events": sfx_events,
        "pauses": pauses,
    }


def representative_shot_frames(shot_plan: Dict[str, Any], fps: int, max_frames: int = 28) -> List[int]:
    shots = shot_plan.get("shots", [])
    if not shots:
        return []
    chosen = shots
    if len(shots) > max_frames:
        step = len(shots) / float(max_frames)
        chosen = [shots[min(len(shots) - 1, int(i * step))] for i in range(max_frames)]
    frames: List[int] = []
    for shot in chosen:
        midpoint = (float(shot["start"]) + float(shot["end"])) / 2.0
        frame = max(1, int(round(midpoint * fps)))
        if frame not in frames:
            frames.append(frame)
    return frames


def shot_midpoint_frame_map(shot_plan: Dict[str, Any], fps: int) -> Dict[str, int]:
    return {
        str(shot["id"]): max(1, int(round(((float(shot["start"]) + float(shot["end"])) / 2.0) * fps)))
        for shot in shot_plan.get("shots", [])
    }
