"""Narrative intelligence for Phase B.

This module owns the story-quality contract, duration-aware narration budgets,
archetype rotation and the narrative validator. It deliberately has no Blender,
audio or subtitle dependencies: it answers "is this story filmable and does it
make causal sense?" before any renderer runs.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .models import (
    ARCHETYPE_ALIASES,
    NARRATIVE_ARCHETYPES,
    Story,
)
from .utils import count_words

DEFAULT_WPM = 178.0
DEFAULT_MIN_RATE_PERCENT = -10.0
DEFAULT_PAUSE_RATIO = 0.08
DEFAULT_MIN_WORD_RATIO = 0.78
DEFAULT_MAX_WORD_RATIO = 1.10

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "of",
    "for", "with", "my", "me", "i", "you", "we", "he", "she", "it", "is",
    "was", "are", "were", "be", "been", "that", "this", "who", "what",
    "when", "where", "why", "how", "not", "no", "so", "then", "than",
    "as", "by", "from", "into", "over", "under", "day", "world", "town",
    "story", "short", "roblox", "about", "random",
}


# ---------------------------------------------------------------------------
# Archetypes
# ---------------------------------------------------------------------------


def canonical_archetype(value: Any) -> str:
    """Return a canonical Phase B archetype name, or '' when unknown."""
    text = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
    text = ARCHETYPE_ALIASES.get(text, text)
    return text if text in NARRATIVE_ARCHETYPES else ""


def template_archetype(template: Dict[str, Any]) -> str:
    return canonical_archetype(template.get("archetype")) or "unexpected_consequences"


def archetype_order(archetypes: Iterable[str]) -> List[str]:
    present = {canonical_archetype(item) for item in archetypes}
    return [name for name in NARRATIVE_ARCHETYPES if name in present]


# ---------------------------------------------------------------------------
# Topic matching
# ---------------------------------------------------------------------------


def topic_tokens(topic: str) -> List[str]:
    tokens = re.findall(r"[a-z0-9']+", (topic or "").lower())
    return [token for token in tokens if token not in STOPWORDS and len(token) > 1]


def score_template(topic: str, template: Dict[str, Any]) -> int:
    """Score a template against a topic without letting rotation override it."""
    lowered = (topic or "").lower().strip()
    if not lowered or lowered in {"random", "surprise me", "any"}:
        return 0
    score = 0
    for alias in template.get("topic_aliases", []):
        if alias and alias in lowered:
            score += 8
    haystack = " ".join(
        [
            str(template.get("id", "")),
            str(template.get("title", "")),
            str(template.get("archetype", "")),
            " ".join(str(item) for item in template.get("keywords", [])),
            " ".join(str(item) for item in template.get("topic_aliases", [])),
        ]
    ).lower()
    for token in topic_tokens(topic):
        if token in haystack:
            score += 3
    return score


@dataclass
class TemplateSelection:
    template: Dict[str, Any]
    archetype: str
    reason: str
    recent: List[str] = field(default_factory=list)


def select_template(
    topic: str,
    seed: int,
    templates: Sequence[Dict[str, Any]],
    *,
    requested_archetype: Optional[str] = None,
    recent_archetypes: Sequence[str] = (),
) -> TemplateSelection:
    """Select a template using topic relevance first, then rotation.

    Rules, in priority order:
    1. An explicit archetype selection always wins (intentional override).
    2. A topical topic match always wins over rotation, so a story about a
       locker does not become a comedy merely because comedy is next in line.
    3. Otherwise rotate deterministically across the 12 canonical archetypes,
       avoiding the two most recently used families.
    """
    if not templates:
        raise ValueError("no story templates are available")

    recent = [name for name in (canonical_archetype(item) for item in recent_archetypes) if name]
    requested = canonical_archetype(requested_archetype) if requested_archetype else ""

    if requested_archetype and not requested:
        raise ValueError(
            f"unknown archetype {requested_archetype!r}; choose one of {NARRATIVE_ARCHETYPES}"
        )

    if requested:
        candidates = [item for item in templates if template_archetype(item) == requested]
        if not candidates:
            raise ValueError(f"no template implements archetype {requested!r}")
        best = max(score_template(topic, item) for item in candidates)
        top = [item for item in candidates if score_template(topic, item) == best]
        selected = top[seed % len(top)]
        reason = "explicit_archetype" if not best else "explicit_archetype_topic"
        return TemplateSelection(selected, requested, reason, recent)

    scored = [(score_template(topic, item), item) for item in templates]
    best_score = max(score for score, _ in scored)
    if best_score > 0:
        top = [item for score, item in scored if score == best_score]
        selected = top[seed % len(top)]
        return TemplateSelection(
            selected,
            template_archetype(selected),
            "topic_relevance",
            recent,
        )

    available = archetype_order(template_archetype(item) for item in templates)
    chosen = choose_archetype(seed, available, recent=recent)
    candidates = [item for item in templates if template_archetype(item) == chosen]
    selected = candidates[seed % len(candidates)]
    return TemplateSelection(selected, chosen, "rotation", recent)


def choose_archetype(
    seed: int,
    available: Sequence[str],
    *,
    recent: Sequence[str] = (),
    requested: Optional[str] = None,
) -> str:
    """Deterministically pick an archetype without immediately repeating."""
    pool = archetype_order(available)
    if not pool:
        raise ValueError("no archetypes are available")
    if requested is not None:
        requested_name = canonical_archetype(requested)
        if requested_name not in pool:
            raise ValueError(f"archetype {requested!r} is not available")
        return requested_name

    recent_names = [name for name in (canonical_archetype(item) for item in recent) if name]
    avoid_count = 2 if len(pool) > 3 else 1
    blocked = set(recent_names[-avoid_count:])
    candidates = [name for name in pool if name not in blocked] or list(pool)
    return candidates[int(seed) % len(candidates)]


# ---------------------------------------------------------------------------
# Rotation state (a small JSON file; no database is needed)
# ---------------------------------------------------------------------------


def archetype_state_path(config: Any = None) -> Optional[Path]:
    explicit = os.environ.get("ARCHETYPE_STATE_PATH")
    if explicit:
        return Path(explicit).expanduser()
    if config is not None and getattr(config, "build_dir", None):
        configured = os.environ.get("ARCHETYPE_STATE")
        if configured and configured.lower() not in {"", "0", "false", "off"}:
            return Path(config.build_dir) / "archetype_state.json"
    return None


def load_recent_archetypes(path: Optional[Path]) -> List[str]:
    if path is None or not Path(path).exists():
        return []
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    recent = payload.get("recent", []) if isinstance(payload, dict) else []
    return [name for name in (canonical_archetype(item) for item in recent) if name]


def remember_archetype(path: Optional[Path], archetype: str, *, keep: int = 8) -> List[str]:
    """Append an archetype to the rotation history and return the new history."""
    name = canonical_archetype(archetype)
    if path is None or not name:
        return []
    path = Path(path)
    history = load_recent_archetypes(path)
    history = [item for item in history if item != name] + [name]
    history = history[-keep:]
    counts: Dict[str, int] = {}
    if path.exists():
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("counts"), dict):
                counts = {str(key): int(value) for key, value in payload["counts"].items()}
        except (OSError, ValueError, TypeError):
            counts = {}
    counts[name] = counts.get(name, 0) + 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"recent": history, "counts": counts}, indent=2) + "\n",
        encoding="utf-8",
    )
    return history


# ---------------------------------------------------------------------------
# Duration-aware narration budget
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class NarrationPolicy:
    """How narration words map onto a target video duration.

    ``wpm`` is the natural speaking speed; ``min_rate_percent`` is the slowest
    rate the TTS layer will use (Edge is clamped at -10%). A small pause budget
    keeps room for visual storytelling instead of forcing words into every
    second.
    """

    wpm: float = DEFAULT_WPM
    min_rate_percent: float = DEFAULT_MIN_RATE_PERCENT
    pause_ratio: float = DEFAULT_PAUSE_RATIO
    min_word_ratio: float = DEFAULT_MIN_WORD_RATIO
    max_word_ratio: float = DEFAULT_MAX_WORD_RATIO

    @property
    def effective_wpm(self) -> float:
        return max(80.0, self.wpm * (1.0 + self.min_rate_percent / 100.0))

    def budget(self, target_duration: float) -> "NarrationBudget":
        target = max(1.0, float(target_duration))
        speech_seconds = target * (1.0 - self.pause_ratio)
        words = max(20, int(round(speech_seconds * self.effective_wpm / 60.0)))
        return NarrationBudget(
            target_duration=target,
            wpm=self.wpm,
            effective_wpm=self.effective_wpm,
            pause_ratio=self.pause_ratio,
            words=words,
            speech_seconds=round(words / self.effective_wpm * 60.0, 3),
            min_words=max(20, int(round(words * self.min_word_ratio))),
            max_words=max(20, int(round(words * self.max_word_ratio))),
        )


@dataclass(frozen=True)
class NarrationBudget:
    target_duration: float
    wpm: float
    effective_wpm: float
    pause_ratio: float
    words: int
    speech_seconds: float
    min_words: int
    max_words: int

    def as_dict(self) -> Dict[str, Any]:
        return {
            "target_duration": self.target_duration,
            "wpm": round(self.wpm, 2),
            "effective_wpm": round(self.effective_wpm, 2),
            "pause_ratio": self.pause_ratio,
            "words": self.words,
            "speech_seconds": self.speech_seconds,
            "min_words": self.min_words,
            "max_words": self.max_words,
        }


def policy_from_config(config: Any = None) -> NarrationPolicy:
    settings = getattr(config, "narration", None) if config is not None else None
    if settings is None:
        return NarrationPolicy()
    return NarrationPolicy(
        wpm=float(getattr(settings, "wpm", DEFAULT_WPM)),
        min_rate_percent=float(getattr(settings, "min_rate_percent", DEFAULT_MIN_RATE_PERCENT)),
        pause_ratio=float(getattr(settings, "pause_ratio", DEFAULT_PAUSE_RATIO)),
        min_word_ratio=float(getattr(settings, "min_word_ratio", DEFAULT_MIN_WORD_RATIO)),
        max_word_ratio=float(getattr(settings, "max_word_ratio", DEFAULT_MAX_WORD_RATIO)),
    )


def spoken_words(story: Story) -> int:
    narration = count_words(story.narration)
    dialogue = sum(count_words(line.text) for line in story.dialogue)
    return narration + dialogue


def estimate_speech_seconds(words: int, policy: NarrationPolicy, *, at_min_rate: bool = True) -> float:
    wpm = policy.effective_wpm if at_min_rate else policy.wpm
    return round(max(0, words) / max(1.0, wpm) * 60.0, 3)


def measured_speech_seconds(words_payload: Any) -> Dict[str, float]:
    """Measure real narration duration from a ``words.json`` payload.

    ``span`` is first-word-start to last-word-end (including pauses).
    ``speech`` is the union of word intervals (excluding pauses). Both are
    reported because a video may intentionally leave room for visual beats.
    """
    words = words_payload.get("words", []) if isinstance(words_payload, dict) else words_payload
    intervals: List[Tuple[float, float]] = []
    for word in words or []:
        try:
            start = float(word["start"])
            end = float(word["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if end > start:
            intervals.append((start, end))
    if not intervals:
        return {"span": 0.0, "speech": 0.0, "first_start": 0.0, "last_end": 0.0}
    intervals.sort()
    merged: List[Tuple[float, float]] = []
    for start, end in intervals:
        if not merged or start > merged[-1][1] + 0.02:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    return {
        "span": round(intervals[-1][1] - intervals[0][0], 3),
        "speech": round(sum(end - start for start, end in merged), 3),
        "first_start": round(intervals[0][0], 3),
        "last_end": round(intervals[-1][1], 3),
    }


# ---------------------------------------------------------------------------
# Narrative validation
# ---------------------------------------------------------------------------


class NarrativeError(ValueError):
    """Raised when a story does not satisfy the narrative contract."""

    def __init__(self, report: "NarrativeReport") -> None:
        self.report = report
        detail = "; ".join(report.issues) if report.issues else "narrative contract failed"
        super().__init__(detail)


@dataclass
class NarrativeReport:
    passed: bool
    issues: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checks: Dict[str, bool] = field(default_factory=dict)
    budget: Dict[str, Any] = field(default_factory=dict)
    spoken_words: int = 0
    estimated_speech_seconds: float = 0.0
    measured: Dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "issues": list(self.issues),
            "warnings": list(self.warnings),
            "checks": dict(self.checks),
            "budget": dict(self.budget),
            "spoken_words": self.spoken_words,
            "estimated_speech_seconds": self.estimated_speech_seconds,
            "measured": dict(self.measured),
        }

    def raise_for_issues(self) -> None:
        if not self.passed:
            raise NarrativeError(self)


def validate_narrative(
    story: Story,
    *,
    policy: Optional[NarrationPolicy] = None,
    recent_archetypes: Sequence[str] = (),
    measured_words: Any = None,
    require_twist: bool = True,
) -> NarrativeReport:
    """Validate the Phase B story-quality contract.

    The checks are intentionally explicit and actionable. Nothing here claims a
    render passed; this gate only proves the *story data* is coherent.
    """
    policy = policy or NarrationPolicy()
    budget = policy.budget(story.target_duration)
    report = NarrativeReport(passed=True, budget=budget.as_dict())
    issues = report.issues
    warnings = report.warnings
    checks = report.checks

    def require(condition: bool, key: str, message: str) -> None:
        # Repeated checks on the same key must AND together: one broken scene
        # cannot be hidden by a later scene that happens to pass.
        checks[key] = checks.get(key, True) and bool(condition)
        if not condition:
            issues.append(message)

    def warn(condition: bool, key: str, message: str) -> None:
        checks[key] = checks.get(key, True) and bool(condition)
        if not condition:
            warnings.append(message)

    def has_text(value: str, minimum: int = 6) -> bool:
        return len((value or "").strip()) >= minimum

    # --- archetype ---------------------------------------------------------
    canonical = canonical_archetype(story.narrative_archetype or story.story_archetype)
    require(bool(canonical), "archetype_supported", f"unsupported archetype {story.story_archetype!r}")
    recent = [name for name in (canonical_archetype(item) for item in recent_archetypes) if name]
    if recent and canonical:
        require(canonical != recent[-1], "archetype_not_repeated", f"archetype {canonical!r} repeats the previous story")
        warn(canonical not in recent[-2:], "archetype_fresh", f"archetype {canonical!r} was used recently")
    if canonical and story.story_archetype != canonical:
        warnings.append(
            f"story_archetype {story.story_archetype!r} should be canonical {canonical!r}"
        )

    # --- premise, protagonist, objective, obstacle -------------------------
    require(has_text(story.premise, 12), "premise", "missing a clear central premise")
    require(has_text(story.objective), "objective", "protagonist has no stated objective")
    require(has_text(story.obstacle), "obstacle", "story has no meaningful obstacle")
    require(has_text(story.stakes), "stakes", "story has no stated stakes")
    require(has_text(story.resolution), "resolution", "story has no conclusion on the contract")

    characters = {character.id: character for character in story.characters}
    protagonist = story.protagonist_id
    require(protagonist in characters, "protagonist", f"protagonist_id {protagonist!r} is not a character")
    if protagonist in characters:
        require(
            characters[protagonist].role == "protagonist",
            "protagonist_role",
            f"character {protagonist!r} is not marked as the protagonist",
        )

    # --- beat structure ----------------------------------------------------
    beats = [scene.beat for scene in story.scenes]
    require(len(story.scenes) >= 5, "scene_count", "story needs at least five scenes (hook..ending)")
    require(len(story.scenes) <= 8, "scene_count_max", "story has more than eight scenes")
    if 50.0 <= story.target_duration <= 60.0:
        require(
            len(story.scenes) <= 7,
            "scene_count_50_60",
            "a 50-60s story should use 5-7 scenes, not more",
        )
    require(beats[0] == "hook", "hook_first", "scene 0 must be the hook")
    require(beats[-1] == "ending", "ending_last", "the final scene must be the ending")
    require("context" in beats, "context", "story has no context scene")
    require("escalation" in beats, "escalation", "story has no escalation scene")
    require("climax" in beats, "climax", "story has no climax scene")
    if "escalation" in beats and "climax" in beats:
        require(
            beats.index("escalation") < beats.index("climax"),
            "escalation_before_climax",
            "escalation must come before the climax",
        )

    # --- protagonist presence and agency -----------------------------------
    for scene in story.scenes:
        require(
            protagonist in scene.characters,
            f"protagonist_scene_{scene.index}",
            f"protagonist {protagonist!r} is absent from scene {scene.index}",
        )
        require(
            count_words(scene.narration) >= 6,
            f"scene_not_empty_{scene.index}",
            f"scene {scene.index} has too little narration to be a story beat",
        )
        require(bool(scene.purpose.strip()), f"scene_purpose_{scene.index}", f"scene {scene.index} has no purpose")
        require(
            bool(scene.consequence.strip()),
            f"scene_consequence_{scene.index}",
            f"scene {scene.index} has no consequence",
        )

    decision_scenes = [scene for scene in story.scenes if scene.decision.strip()]
    require(len(decision_scenes) >= 2, "protagonist_decisions", "protagonist makes fewer than two meaningful decisions")

    # --- causal event chain ------------------------------------------------
    events = list(story.narrative_events)
    require(len(events) >= len(story.scenes), "events_cover_scenes", "every scene needs a causal event")
    seen_events: Dict[int, int] = {}
    for event in events:
        require(0 <= event.scene < len(story.scenes), "event_scene", f"event references invalid scene {event.scene}")
        if event.scene in seen_events:
            issues.append(f"scene {event.scene} has more than one narrative event")
        seen_events[event.scene] = event.scene
        require(bool(event.what.strip()), "event_what", f"event in scene {event.scene} has no 'what happens'")
        require(bool(event.why.strip()), "event_why", f"event in scene {event.scene} has no 'why'")
        require(bool(event.change.strip()), "event_change", f"event in scene {event.scene} has no change")
        require(bool(event.next.strip()), "event_next", f"event in scene {event.scene} has no 'what next'")
        require(event.actor in characters, "event_actor", f"event in scene {event.scene} has unknown actor {event.actor!r}")
        if event.scene == 0:
            require(event.cause_scene is None, "event_first_cause", "the first event must be the inciting action, not caused by a later scene")
        else:
            require(
                event.cause_scene is not None and 0 <= event.cause_scene < event.scene,
                "event_cause",
                f"event in scene {event.scene} needs an earlier cause_scene",
            )
    require(
        len({event.scene for event in events}) == len(story.scenes),
        "event_one_per_scene",
        "narrative events must map one-to-one onto scenes",
    )

    protagonist_agency = [
        event for event in events if event.actor == protagonist and event.decision.strip()
    ]
    require(
        len(protagonist_agency) >= 2,
        "causal_agency",
        "protagonist must cause at least two events with a decision",
    )

    # --- twist and payoff --------------------------------------------------
    if require_twist:
        require(story.twist is not None, "twist_present", "story has no twist")
        if story.twist is not None:
            twist = story.twist
            require(bool(twist.reveal.strip()), "twist_reveal", "twist has no reveal")
            require(0 <= twist.reveal_scene < len(story.scenes), "twist_scene", "twist reveal uses an invalid scene")
            require(bool(twist.resolves_conflict), "twist_resolves", "twist does not resolve the main conflict")
            require(len(twist.clues) >= 1, "twist_clues", "twist has no planted clues")
            for clue in twist.clues:
                require(bool(clue.clue.strip()), "twist_clue_text", "twist clue has no description")
                require(
                    0 <= clue.planted_scene < twist.reveal_scene,
                    "twist_foreshadowed",
                    f"clue {clue.clue!r} is not planted before the reveal in scene {twist.reveal_scene}",
                )
            require(
                twist.reveal_scene <= len(story.scenes) - 1,
                "twist_inside_story",
                "twist reveal is outside the story",
            )
            require(
                story.scenes[-1].beat == "ending",
                "twist_payoff",
                "story must end on the payoff beat",
            )

    # --- duration ----------------------------------------------------------
    spoken = spoken_words(story)
    report.spoken_words = spoken
    report.estimated_speech_seconds = estimate_speech_seconds(spoken, policy)
    require(
        spoken >= budget.min_words,
        "narration_not_too_short",
        f"narration is {spoken} spoken words; {story.target_duration:.0f}s needs at least {budget.min_words}",
    )
    require(
        spoken <= budget.max_words,
        "narration_not_too_long",
        f"narration is {spoken} spoken words; {story.target_duration:.0f}s allows at most {budget.max_words}",
    )
    require(
        story.target_duration >= 20.0,
        "duration_supported",
        "target duration must be at least 20 seconds",
    )
    if story.duration > story.target_duration * 1.25:
        warnings.append(
            f"actual story duration {story.duration:.1f}s is far above the {story.target_duration:.0f}s target; "
            "the voice retiming stage will need to correct it"
        )

    # --- measured real narration, when the caller has words.json -----------
    if measured_words is not None:
        measured = measured_speech_seconds(measured_words)
        report.measured = measured
        require(
            measured["span"] <= story.target_duration * 1.02,
            "measured_narration_fits",
            f"measured narration span {measured['span']:.2f}s exceeds the {story.target_duration:.0f}s target",
        )
        require(
            measured["span"] >= story.target_duration * 0.40,
            "measured_narration_substantial",
            f"measured narration span {measured['span']:.2f}s leaves too little story for a {story.target_duration:.0f}s video",
        )

    # --- contradictory environment / character references are structural --
    # Pydantic already rejects unknown ids and out-of-order causes. Here we
    # only report the causal checks above, never a render result.
    report.passed = not issues
    return report


def assert_narrative_valid(story: Story, **kwargs: Any) -> NarrativeReport:
    report = validate_narrative(story, **kwargs)
    report.raise_for_issues()
    return report
