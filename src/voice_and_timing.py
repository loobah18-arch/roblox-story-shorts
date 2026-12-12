"""Narration, character voices, real word timestamps and scene retiming.

Edge TTS is the preferred free provider and exposes WordBoundary events, which
are converted into verified word timings. Piper and espeak-ng are offline
fallbacks; their timings are explicitly labelled as estimated. If every voice
provider is unavailable the pipeline still produces a silent scratch track, but
quality control will reject it for a final render.
"""

from __future__ import annotations

import asyncio
import logging
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .config import PipelineConfig
from .models import Story
from .utils import CommandError, audio_duration, clamp, count_words, json_dump, run_command, write_silent_wav

LOG = logging.getLogger("roblox_story.voice")

EDGE_OFFSET_UNITS = 10_000_000.0  # Edge offsets are 100-nanosecond units.
BASE_WPM = 178.0


@dataclass
class VoiceClip:
    path: Path
    duration: float
    text: str
    provider: str
    verified: bool
    words: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class VoiceResult:
    story: Story
    manifest: Dict[str, Any]
    words: Dict[str, Any]
    provider: str
    verified: bool


# ---------------------------------------------------------------------------
# Word timing helpers
# ---------------------------------------------------------------------------


def _clean_word(text: str) -> str:
    cleaned = re.sub(r"^\W+", "", str(text or "").strip())
    cleaned = re.sub(r"\W+$", "", cleaned)
    return cleaned


def estimate_word_timings(
    text: str,
    duration: float,
    *,
    lead: float = 0.08,
    tail: float = 0.10,
    provider: str = "estimated",
) -> List[Dict[str, Any]]:
    """Syllable-weighted fallback alignment, explicitly marked unverified."""
    tokens = [token for token in re.split(r"\s+", text.strip()) if token]
    if not tokens:
        return []
    weights = [max(1, len(_clean_word(token))) + 1 for token in tokens]
    total_weight = float(sum(weights))
    usable = max(0.15, duration - lead - tail)
    cursor = lead
    words: List[Dict[str, Any]] = []
    for token, weight in zip(tokens, weights):
        span = usable * (weight / total_weight)
        start = cursor
        end = min(duration, cursor + span)
        words.append(
            {
                "word": _clean_word(token) or token,
                "start": round(start, 4),
                "end": round(end, 4),
                "verified": False,
                "provider": provider,
            }
        )
        cursor = end
    return words


def _normalise_edge_words(raw_words: Sequence[Dict[str, Any]], duration: float) -> List[Dict[str, Any]]:
    words: List[Dict[str, Any]] = []
    for raw in raw_words:
        word = _clean_word(raw.get("text", ""))
        if not word or not any(character.isalnum() for character in word):
            continue
        start = max(0.0, float(raw.get("offset", 0)) / EDGE_OFFSET_UNITS)
        length = max(0.04, float(raw.get("duration", 0)) / EDGE_OFFSET_UNITS)
        end = min(duration, start + length)
        if end <= start:
            end = min(duration, start + 0.08)
        words.append(
            {
                "word": word,
                "start": round(start, 4),
                "end": round(end, 4),
                "verified": True,
                "provider": "edge",
            }
        )
    words.sort(key=lambda item: item["start"])
    return words


def _read_wav_duration(path: Path) -> float:
    try:
        duration = audio_duration(path)
    except Exception:
        duration = 0.0
    if duration <= 0:
        raise RuntimeError(f"could not read audio duration for {path}")
    return duration


def _to_standard_wav(source: Path, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    run_command(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-i",
            str(source),
            "-ar",
            "44100",
            "-ac",
            "1",
            "-c:a",
            "pcm_s16le",
            str(destination),
        ]
    )
    return destination


# ---------------------------------------------------------------------------
# TTS providers
# ---------------------------------------------------------------------------


async def _edge_stream(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    output_mp3: Path,
) -> List[Dict[str, Any]]:
    import edge_tts  # imported lazily so offline modes do not need it

    communicate = edge_tts.Communicate(
        text,
        voice,
        rate=rate,
        pitch=pitch,
        boundary="WordBoundary",
    )
    words: List[Dict[str, Any]] = []
    with open(output_mp3, "wb") as handle:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                handle.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append(dict(chunk))
    return words



def pitch_factor(semitones: float) -> float:
    return (2.0 ** (float(semitones) / 12.0))


def _pitch_shift_mp3(path: Path, semitones: float) -> None:
    """Kid-ify a TTS clip: asetrate up + atempo back (duration unchanged,
    so Edge word timings stay aligned). No-op when semitones == 0."""
    if not semitones:
        return
    import subprocess

    factor = pitch_factor(semitones)
    tmp = path.with_suffix(".pitch.mp3")
    result = subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(path),
            "-af", f"asetrate=24000*{factor:.6f},atempo={1.0 / factor:.6f},aresample=24000",
            "-b:a", "128k", str(tmp),
        ],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
        tmp.replace(path)
    else:
        LOG.warning("pitch shift failed for %s: %s", path, (result.stderr or "")[-200:])

def _edge_tts(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    output_wav: Path,
    config: PipelineConfig,
) -> Optional[VoiceClip]:
    if not config.voice.edge_enabled:
        return None
    try:
        import edge_tts  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        LOG.warning("edge-tts is not installed: %s", exc)
        return None

    output_wav = Path(output_wav)
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    mp3_path = output_wav.with_suffix(".mp3")

    last_error: Optional[Exception] = None
    for attempt in range(1, max(1, config.voice.retries) + 1):
        try:
            raw_words = asyncio.run(
                asyncio.wait_for(
                    _edge_stream(text, voice, rate, pitch, mp3_path),
                    timeout=config.voice.timeout_seconds,
                )
            )
            if not mp3_path.exists() or mp3_path.stat().st_size < 1200:
                raise RuntimeError("edge-tts returned no audio")
            _pitch_shift_mp3(mp3_path, float(getattr(config.voice, "pitch_semitones", 0.0) or 0.0))
            _to_standard_wav(mp3_path, output_wav)
            duration = _read_wav_duration(output_wav)
            words = _normalise_edge_words(raw_words, duration)
            verified = len(words) >= max(1, count_words(text) * 0.6)
            if not verified:
                LOG.warning("Edge TTS returned too few word boundaries; marking timings estimated")
                words = estimate_word_timings(text, duration, provider="edge-estimated")
            return VoiceClip(
                path=output_wav,
                duration=duration,
                text=text,
                provider="edge" if verified else "edge-estimated",
                verified=verified,
                words=words,
            )
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            LOG.warning("edge-tts attempt %s/%s failed: %s", attempt, config.voice.retries, exc)
    LOG.warning("edge-tts gave up: %s", last_error)
    return None


def _piper_tts(
    text: str,
    voice: str,
    rate: str,
    output_wav: Path,
    config: PipelineConfig,
) -> Optional[VoiceClip]:
    model = Path(config.voice.piper_model) if config.voice.piper_model else None
    if not model or not model.exists():
        return None
    binary = config.voice.piper_bin
    raw_path = output_wav.with_suffix(".raw.wav")
    try:
        result = subprocess.run(
            [binary, "--model", str(model), "--output_file", str(raw_path)],
            input=text,
            capture_output=True,
            text=True,
            timeout=config.voice.timeout_seconds,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        LOG.warning("piper unavailable: %s", exc)
        return None
    if result.returncode != 0 or not raw_path.exists():
        LOG.warning("piper failed: %s", (result.stderr or "").strip()[-300:])
        return None
    try:
        _to_standard_wav(raw_path, output_wav)
        duration = _read_wav_duration(output_wav)
    except Exception as exc:  # noqa: BLE001
        LOG.warning("piper produced invalid audio: %s", exc)
        return None
    finally:
        raw_path.unlink(missing_ok=True)
    return VoiceClip(
        path=output_wav,
        duration=duration,
        text=text,
        provider="piper",
        verified=False,
        words=estimate_word_timings(text, duration, provider="piper"),
    )


def _espeak_tts(
    text: str,
    voice: str,
    rate: str,
    output_wav: Path,
    config: PipelineConfig,
) -> Optional[VoiceClip]:
    # Convert the Edge-style rate percentage into espeak words-per-minute.
    match = re.search(r"([+-]?\d+)", rate or "")
    percent = int(match.group(1)) if match else 0
    wpm = int(clamp(BASE_WPM * (1 + percent / 100.0), 110, 260))
    raw_path = output_wav.with_suffix(".raw.wav")
    try:
        result = subprocess.run(
            [config.voice.espeak_bin, "-v", "en-us+m3", "-s", str(wpm), "-w", str(raw_path), text],
            capture_output=True,
            text=True,
            timeout=config.voice.timeout_seconds,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        LOG.warning("espeak-ng unavailable: %s", exc)
        return None
    if result.returncode != 0 or not raw_path.exists():
        LOG.warning("espeak-ng failed: %s", (result.stderr or "").strip()[-300:])
        return None
    try:
        _to_standard_wav(raw_path, output_wav)
        duration = _read_wav_duration(output_wav)
    except Exception as exc:  # noqa: BLE001
        LOG.warning("espeak-ng produced invalid audio: %s", exc)
        return None
    finally:
        raw_path.unlink(missing_ok=True)
    return VoiceClip(
        path=output_wav,
        duration=duration,
        text=text,
        provider="espeak",
        verified=False,
        words=estimate_word_timings(text, duration, provider="espeak"),
    )


def _silent_clip(text: str, output_wav: Path, config: PipelineConfig) -> VoiceClip:
    estimated = max(1.2, count_words(text) / 2.7 + 0.4)
    write_silent_wav(output_wav, estimated, sample_rate=config.audio.sample_rate)
    return VoiceClip(
        path=output_wav,
        duration=estimated,
        text=text,
        provider="silent",
        verified=False,
        words=estimate_word_timings(text, estimated, provider="silent"),
    )


def _provider_chain(config: PipelineConfig) -> List[str]:
    preferred = (config.voice.provider or "edge").lower()
    chains = {
        "edge": ["edge", "piper", "espeak", "silent"],
        "piper": ["piper", "espeak", "silent"],
        "espeak": ["espeak", "silent"],
        "silent": ["silent"],
    }
    return chains.get(preferred, ["edge", "piper", "espeak", "silent"])


def synthesize_clip(
    text: str,
    voice: str,
    output_wav: Path,
    config: PipelineConfig,
    *,
    is_narration: bool = False,
) -> VoiceClip:
    rate = config.voice.narrator_rate if is_narration else config.voice.dialogue_rate
    pitch = config.voice.narrator_pitch if is_narration else config.voice.dialogue_pitch
    for provider in _provider_chain(config):
        if provider == "edge":
            clip = _edge_tts(text, voice, rate, pitch, output_wav, config)
        elif provider == "piper":
            clip = _piper_tts(text, voice, rate, output_wav, config)
        elif provider == "espeak":
            clip = _espeak_tts(text, voice, rate, output_wav, config)
        else:
            clip = _silent_clip(text, output_wav, config)
        if clip is not None:
            LOG.info(
                "voice %-12s %5.2fs %s %r",
                clip.provider,
                clip.duration,
                "verified" if clip.verified else "estimated",
                text[:52],
            )
            return clip
    return _silent_clip(text, output_wav, config)


# ---------------------------------------------------------------------------
# Timing
# ---------------------------------------------------------------------------


def choose_narration_rate(story: Story, target_duration: int, config: PipelineConfig) -> str:
    if not config.voice.auto_rate:
        return config.voice.narrator_rate
    words = count_words(story.narration)
    # Real scene duration ends up as narration + a small tail, plus any dialogue.
    dialogue_count = sum(len(scene.dialogue) for scene in story.scenes)
    padding = 0.55 * len(story.scenes) + 0.45 * dialogue_count + 0.4
    usable = max(8.0, float(target_duration) - padding)
    desired_wpm = words / usable * 60.0
    percent = int(round((desired_wpm / BASE_WPM - 1.0) * 100))
    percent = int(clamp(percent, -10, 50))
    rate = f"{percent:+d}%"
    LOG.info(
        "narration target %ss, %s words, %s dialogue lines -> %s (%s wpm, usable %.1fs)",
        target_duration,
        words,
        dialogue_count,
        rate,
        round(desired_wpm),
        usable,
    )
    return rate


def _find_gap(
    narration_words: Sequence[Dict[str, Any]],
    narration_duration: float,
    occupied: Sequence[Tuple[float, float]],
    needed: float,
    preferred_start: float,
) -> Optional[float]:
    """Find a comfortable pause for a dialogue clip, avoiding narration/other lines."""
    intervals: List[Tuple[float, float]] = [(0.0, 0.0)]
    for word in narration_words:
        intervals.append((float(word["start"]), float(word["end"])))
    intervals.append((narration_duration, narration_duration + 0.01))
    for start, end in occupied:
        intervals.append((start, end))
    intervals.sort()

    # Merge overlapping intervals.
    merged: List[Tuple[float, float]] = []
    for start, end in intervals:
        if not merged or start > merged[-1][1] + 0.01:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))

    candidates: List[Tuple[float, float]] = []
    for (_, previous_end), (next_start, _) in zip(merged, merged[1:]):
        gap = next_start - previous_end
        if gap >= needed and previous_end >= preferred_start:
            candidates.append((previous_end, gap))
    if not candidates:
        return None
    # Prefer the widest gap, then the earliest one after the preferred point.
    candidates.sort(key=lambda item: (-item[1], item[0]))
    return round(candidates[0][0] + 0.12, 3)


def _scale_scene_direction(scene, new_duration: float) -> None:
    old_duration = max(0.1, scene.duration)
    factor = new_duration / old_duration
    for action in scene.actions:
        action.start = round(clamp(action.start * factor, 0.0, max(0.0, new_duration - 0.3)), 3)
        action.duration = round(clamp(action.duration * factor, 0.35, max(0.35, new_duration - action.start)), 3)
    for shot in scene.camera:
        shot.start = round(clamp(shot.start * factor, 0.0, max(0.0, new_duration - 0.3)), 3)
        shot.duration = round(clamp(shot.duration * factor, 0.35, max(0.35, new_duration - shot.start)), 3)
    if scene.camera:
        last = scene.camera[-1]
        last.duration = round(max(0.35, new_duration - last.start), 3)
    for event in scene.sound_effects:
        event.start = round(clamp(event.start * factor, 0.0, max(0.0, new_duration - 0.15)), 3)
    scene.duration = round(new_duration, 3)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def synthesize_story_voice(
    story: Story,
    build_dir: Path,
    config: PipelineConfig,
) -> VoiceResult:
    build_dir = Path(build_dir)
    voice_dir = build_dir / "voice"
    voice_dir.mkdir(parents=True, exist_ok=True)

    rate = choose_narration_rate(story, int(story.target_duration), config)
    config.voice.narrator_rate = rate

    provider_counts: Dict[str, int] = {}
    scene_records: List[Dict[str, Any]] = []
    global_words: List[Dict[str, Any]] = []
    scene_start = 0.0

    for scene in story.scenes:
        old_duration = scene.duration
        narration_text = scene.narration.strip()
        narration_path = voice_dir / f"scene_{scene.index:02d}_narration.wav"
        LOG.info("Synthesising scene %s narration", scene.index)
        narration_clip = synthesize_clip(
            narration_text,
            config.voice.narrator_voice,
            narration_path,
            config,
            is_narration=True,
        )
        provider_counts[narration_clip.provider] = provider_counts.get(narration_clip.provider, 0) + 1

        dialogue_records: List[Dict[str, Any]] = []
        occupied: List[Tuple[float, float]] = []
        placed_dialogue: List[Dict[str, Any]] = []

        for line_index, line in enumerate(scene.dialogue):
            character = next((item for item in story.characters if item.id == line.character), None)
            voice = line.voice or (character.voice if character else config.voice.narrator_voice)
            dialogue_path = voice_dir / f"scene_{scene.index:02d}_line_{line_index:02d}.wav"
            clip = synthesize_clip(line.text, voice, dialogue_path, config)
            provider_counts[clip.provider] = provider_counts.get(clip.provider, 0) + 1
            preferred = old_duration * (0.5 + 0.18 * line_index)
            start = _find_gap(
                narration_clip.words,
                narration_clip.duration,
                occupied,
                clip.duration + 0.18,
                preferred,
            )
            if start is None:
                start = max(
                    narration_clip.duration + 0.25,
                    max((end for _, end in occupied), default=0.0) + 0.25,
                )
            start = round(start, 3)
            end = round(start + clip.duration, 3)
            occupied.append((start, end))
            placed_dialogue.append(
                {
                    "character": line.character,
                    "voice": voice,
                    "text": line.text,
                    "file": str(clip.path),
                    "start": start,
                    "end": end,
                    "duration": round(clip.duration, 3),
                    "provider": clip.provider,
                    "verified": clip.verified,
                    "words": clip.words,
                }
            )
            dialogue_records.append(placed_dialogue[-1])

        latest_dialogue_end = max((record["end"] for record in placed_dialogue), default=0.0)
        # Follow the real narration length. The target duration was already used
        # to choose the speaking rate; keeping the nominal beat length would
        # leave long silent holds whenever a line is spoken faster than planned.
        new_duration = max(
            narration_clip.duration + 0.55,
            latest_dialogue_end + 0.35,
            2.5,
        )
        _scale_scene_direction(scene, new_duration)

        # Apply the placed dialogue back onto the scene for downstream stages.
        for line, record in zip(scene.dialogue, placed_dialogue):
            line.start = record["start"]
            line.end = record["end"]
            line.voice = record["voice"]
            line.emotion = line.emotion or "talking"

        # Global word timeline.
        for word in narration_clip.words:
            global_words.append(
                {
                    "word": word["word"],
                    "start": round(scene_start + word["start"], 4),
                    "end": round(scene_start + word["end"], 4),
                    "scene": scene.index,
                    "speaker": "Narrator",
                    "voice": config.voice.narrator_voice,
                    "provider": word["provider"],
                    "verified": bool(word["verified"]),
                }
            )
        for line, record in zip(scene.dialogue, placed_dialogue):
            for word in record.get("words", []):
                global_words.append(
                    {
                        "word": word["word"],
                        "start": round(scene_start + record["start"] + word["start"], 4),
                        "end": round(scene_start + record["start"] + word["end"], 4),
                        "scene": scene.index,
                        "speaker": next(
                            (character.name for character in story.characters if character.id == line.character),
                            line.character,
                        ),
                        "voice": record["voice"],
                        "provider": word["provider"],
                        "verified": bool(word["verified"]),
                    }
                )

        scene_records.append(
            {
                "scene": scene.index,
                "title": scene.title,
                "start": round(scene_start, 3),
                "duration": round(new_duration, 3),
                "narration_text": narration_text,
                "narration_file": str(narration_clip.path),
                "narration_duration": round(narration_clip.duration, 3),
                "narration_provider": narration_clip.provider,
                "narration_verified": narration_clip.verified,
                "narration_words": narration_clip.words,
                "dialogue": dialogue_records,
            }
        )
        scene_start += new_duration

    story = story.retimed()
    # Retiming can move dialogue starts only if scaling would be required; our
    # placements already fit the new scene durations, so preserve them.
    global_words.sort(key=lambda item: (item["start"], item["end"]))

    verified_count = sum(1 for word in global_words if word["verified"])
    total_words = max(1, len(global_words))
    overall_provider = max(provider_counts, key=provider_counts.get) if provider_counts else "silent"

    manifest = {
        "provider": overall_provider,
        "provider_counts": provider_counts,
        "narrator_voice": config.voice.narrator_voice,
        "narration_rate": config.voice.narrator_rate,
        "verified_word_timings": verified_count == len(global_words) and len(global_words) > 0,
        "verified_ratio": round(verified_count / total_words, 4),
        "duration": round(story.duration, 3),
        "scenes": scene_records,
    }
    words = {
        "duration": round(story.duration, 3),
        "provider": overall_provider,
        "verified_ratio": round(verified_count / total_words, 4),
        "word_count": len(global_words),
        "words": global_words,
    }

    json_dump(manifest, build_dir / "voice_manifest.json")
    json_dump(words, build_dir / "words.json")
    LOG.info(
        "Voice complete: %s words, %s verified (%.0f%%), provider=%s",
        len(global_words),
        verified_count,
        100.0 * verified_count / total_words,
        overall_provider,
    )
    return VoiceResult(
        story=story,
        manifest=manifest,
        words=words,
        provider=overall_provider,
        verified=verified_count == len(global_words) and len(global_words) > 0,
    )



