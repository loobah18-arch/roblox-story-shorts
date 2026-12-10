"""Original cartoon sound effects and background music, generated with NumPy.

No sample libraries and no copyrighted music. Every sound is synthesised from
oscillators, noise and envelopes, written as 16-bit 44.1 kHz WAV.
"""

from __future__ import annotations

import math
import random
import wave
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np

SAMPLE_RATE = 44100


# ---------------------------------------------------------------------------
# WAV helpers
# ---------------------------------------------------------------------------


def write_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> Path:
    """Write mono or stereo float audio to a 16-bit PCM WAV file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.asarray(samples, dtype=np.float64)
    if data.ndim == 1:
        data = np.column_stack([data, data])
    if data.shape[1] != 2:
        raise ValueError("audio must be mono or stereo")
    peak = float(np.max(np.abs(data))) if data.size else 0.0
    if peak > 0.99:
        data = data / peak * 0.99
    pcm = np.clip(data, -1.0, 1.0)
    pcm = (pcm * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(2)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return path


def _t(duration: float, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    return np.arange(int(max(0.001, duration) * sample_rate), dtype=np.float64) / sample_rate


def _env(length: int, attack: float = 0.01, decay: float = 0.3, power: float = 2.0) -> np.ndarray:
    attack_samples = max(1, int(attack * SAMPLE_RATE))
    decay_samples = max(1, int(decay * SAMPLE_RATE))
    env = np.ones(length, dtype=np.float64)
    if attack_samples < length:
        env[:attack_samples] = np.linspace(0.0, 1.0, attack_samples)
    remaining = max(0, length - attack_samples)
    if remaining:
        curve = np.linspace(1.0, 0.0, remaining, dtype=np.float64) ** power
        env[attack_samples:] = curve
    if decay_samples < length:
        env[decay_samples:] *= 0.4
    return env


def _normalise(signal: np.ndarray, peak: float = 0.85) -> np.ndarray:
    maximum = float(np.max(np.abs(signal))) if signal.size else 0.0
    if maximum <= 1e-9:
        return signal
    return signal / maximum * peak


def _noise(duration: float, rng: random.Random) -> np.ndarray:
    length = int(duration * SAMPLE_RATE)
    return np.array([rng.uniform(-1.0, 1.0) for _ in range(length)], dtype=np.float64)


def _lowpass(signal: np.ndarray, alpha: float) -> np.ndarray:
    output = np.empty_like(signal)
    state = 0.0
    for index, sample in enumerate(signal):
        state += alpha * (sample - state)
        output[index] = state
    return output


def _highpass(signal: np.ndarray, alpha: float) -> np.ndarray:
    return signal - _lowpass(signal, alpha)


def _sweep(start_hz: float, end_hz: float, duration: float) -> np.ndarray:
    time = _t(duration)
    frequencies = np.linspace(start_hz, end_hz, len(time))
    phase = 2.0 * np.pi * np.cumsum(frequencies) / SAMPLE_RATE
    return np.sin(phase)


# ---------------------------------------------------------------------------
# Effects
# ---------------------------------------------------------------------------


def effect_zip_shrink(seed: int = 1) -> np.ndarray:
    rng = random.Random(seed)
    duration = 0.38
    tone = _sweep(1700, 150, duration) * _env(int(duration * SAMPLE_RATE), 0.005, 0.3, 2.4)
    air = _highpass(_noise(duration, rng), 0.15) * 0.18
    return _normalise(tone + air, 0.8)


def effect_boing_grow(seed: int = 2) -> np.ndarray:
    duration = 0.55
    time = _t(duration)
    frequencies = np.linspace(180, 820, len(time)) + 38 * np.sin(2 * np.pi * 13 * time)
    phase = 2.0 * np.pi * np.cumsum(frequencies) / SAMPLE_RATE
    tone = np.sin(phase) + 0.3 * np.sin(phase * 2.01)
    env = np.exp(-3.2 * time) * np.clip(time * 45, 0, 1)
    return _normalise(tone * env, 0.8)


def effect_poof_teleport(seed: int = 3) -> np.ndarray:
    rng = random.Random(seed)
    duration = 0.5
    noise = _noise(duration, rng)
    body = _lowpass(noise, 0.08)
    body = _highpass(body, 0.01)
    env = np.exp(-7.5 * _t(duration)) * np.clip(_t(duration) * 100, 0, 1)
    tail = _sweep(300, 70, duration) * 0.35
    return _normalise((body + tail) * env, 0.8)


def effect_whoosh(seed: int = 4) -> np.ndarray:
    rng = random.Random(seed)
    duration = 0.6
    time = _t(duration)
    noise = _noise(duration, rng)
    shaped = _highpass(noise, 0.04) * np.sin(np.pi * np.clip(time / duration, 0, 1)) ** 1.7
    low = _lowpass(_noise(duration, rng), 0.03) * 0.3
    pan = np.linspace(0.85, 0.35, len(time))
    left = shaped * pan + low
    right = shaped * (1.0 - pan * 0.5) + low
    stereo = np.column_stack([left, right])
    return _normalise(stereo, 0.72)


def effect_ding(seed: int = 5) -> np.ndarray:
    duration = 0.85
    time = _t(duration)
    tone = (
        np.sin(2 * np.pi * 880 * time)
        + 0.55 * np.sin(2 * np.pi * 1320 * time)
        + 0.28 * np.sin(2 * np.pi * 1760 * time)
    )
    env = np.exp(-4.8 * time)
    return _normalise(tone * env, 0.75)


def effect_pop(seed: int = 6) -> np.ndarray:
    duration = 0.16
    time = _t(duration)
    click = np.exp(-70 * time) * np.sin(2 * np.pi * 1400 * time)
    body = np.exp(-24 * time) * np.sin(2 * np.pi * 520 * time)
    return _normalise(click + 0.7 * body, 0.8)


def effect_impact(seed: int = 7) -> np.ndarray:
    rng = random.Random(seed)
    duration = 0.4
    time = _t(duration)
    body = np.sin(2 * np.pi * (95 * np.exp(-2.4 * time))) * np.exp(-7 * time)
    noise = _lowpass(_noise(duration, rng), 0.12) * np.exp(-18 * time) * 0.7
    return _normalise(body + noise, 0.85)


def effect_sparkle(seed: int = 8) -> np.ndarray:
    duration = 1.0
    notes = [1046.50, 1318.51, 1567.98, 2093.00]
    output = np.zeros(int(duration * SAMPLE_RATE), dtype=np.float64)
    rng = random.Random(seed)
    for index, frequency in enumerate(notes):
        start = int(index * 0.075 * SAMPLE_RATE)
        segment = _t(0.55)
        tone = np.sin(2 * np.pi * frequency * segment) + 0.25 * np.sin(2 * np.pi * frequency * 2.01 * segment)
        env = np.exp(-6 * segment)
        end = min(len(output), start + len(segment))
        output[start:end] += (tone * env)[: end - start]
    shimmer = _highpass(_noise(duration, rng), 0.2) * 0.08 * np.exp(-5 * _t(duration))
    return _normalise(output + shimmer, 0.7)


EFFECT_BUILDERS = {
    "zip_shrink": effect_zip_shrink,
    "boing_grow": effect_boing_grow,
    "poof_teleport": effect_poof_teleport,
    "whoosh": effect_whoosh,
    "ding": effect_ding,
    "pop": effect_pop,
    "impact": effect_impact,
    "sparkle": effect_sparkle,
}


def generate_sfx(name: str, output_path: Path, sample_rate: int = SAMPLE_RATE) -> Path:
    if name not in EFFECT_BUILDERS:
        raise KeyError(f"Unknown sound effect {name!r}")
    samples = EFFECT_BUILDERS[name]()
    if sample_rate != SAMPLE_RATE:
        # Resample with linear interpolation for non-default project rates.
        target_length = int(len(samples) * sample_rate / SAMPLE_RATE)
        source_x = np.linspace(0, 1, len(samples), endpoint=False)
        target_x = np.linspace(0, 1, target_length, endpoint=False)
        if samples.ndim == 2:
            samples = np.column_stack(
                [np.interp(target_x, source_x, samples[:, channel]) for channel in range(2)]
            )
        else:
            samples = np.interp(target_x, source_x, samples)
    return write_wav(output_path, samples, sample_rate)


def generate_all_sfx(output_dir: Path, force: bool = False) -> Dict[str, Path]:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}
    for name in EFFECT_BUILDERS:
        path = output_dir / f"{name}.wav"
        if force or not path.exists():
            generate_sfx(name, path)
        paths[name] = path
    return paths


# ---------------------------------------------------------------------------
# Background music
# ---------------------------------------------------------------------------


def midi_to_hz(note: int) -> float:
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def _note(
    frequency: float,
    duration: float,
    *,
    timbre: str = "marimba",
    amplitude: float = 0.5,
    attack: float = 0.005,
) -> np.ndarray:
    time = _t(duration)
    if timbre == "chiptune":
        phase = (frequency * time) % 1.0
        tone = np.where(phase < 0.5, 1.0, -1.0)
        tone = tone * 0.22 + np.sin(2 * np.pi * frequency * time) * 0.18
        env = _env(len(time), attack, duration * 0.8, 1.2)
    elif timbre == "pad":
        tone = (
            np.sin(2 * np.pi * frequency * time)
            + 0.35 * np.sin(2 * np.pi * frequency * 2.0 * time)
            + 0.2 * np.sin(2 * np.pi * frequency * 0.5 * time)
        )
        env = np.clip(time / max(0.01, attack), 0, 1) * np.clip((duration - time) / 0.25, 0, 1)
    elif timbre == "suspense":
        tone = np.sin(2 * np.pi * frequency * time) + 0.4 * np.sin(2 * np.pi * (frequency * 1.005) * time)
        env = np.exp(-2.2 * time) * np.clip(time * 30, 0, 1)
    else:  # marimba / soft mallet
        tone = (
            np.sin(2 * np.pi * frequency * time)
            + 0.4 * np.sin(2 * np.pi * frequency * 2.0 * time)
            + 0.15 * np.sin(2 * np.pi * frequency * 3.01 * time)
        )
        env = np.exp(-3.6 * time) * np.clip(time * 120, 0, 1)
    return tone * env * amplitude


def _add_at(buffer: np.ndarray, signal: np.ndarray, start_sample: int) -> None:
    if start_sample < 0:
        signal = signal[-start_sample:]
        start_sample = 0
    end = min(len(buffer), start_sample + len(signal))
    if end > start_sample:
        buffer[start_sample:end] += signal[: end - start_sample]


def _kick() -> np.ndarray:
    time = _t(0.22)
    frequency = 120 * np.exp(-18 * time) + 45
    return np.sin(2 * np.pi * np.cumsum(frequency) / SAMPLE_RATE) * np.exp(-15 * time) * 0.8


def _snare(rng: random.Random) -> np.ndarray:
    duration = 0.18
    noise = _highpass(_noise(duration, rng), 0.25) * np.exp(-22 * _t(duration))
    body = np.sin(2 * np.pi * 190 * _t(duration)) * np.exp(-20 * _t(duration)) * 0.3
    return noise + body


def _hat(rng: random.Random) -> np.ndarray:
    duration = 0.06
    return _highpass(_noise(duration, rng), 0.5) * np.exp(-55 * _t(duration)) * 0.4


STYLE_CONFIG = {
    "comedy": {
        "tempo": 112,
        "chords": [[60, 64, 67], [57, 60, 64], [53, 57, 60], [55, 59, 62]],
        "timbre": "marimba",
        "drums": True,
        "pad": False,
        "pattern": [0, 1, 2, 1, 2, 1, 0, 2],
    },
    "chiptune": {
        "tempo": 128,
        "chords": [[60, 64, 67], [57, 60, 64], [65, 69, 72], [63, 67, 70]],
        "timbre": "chiptune",
        "drums": True,
        "pad": False,
        "pattern": [0, 2, 1, 0, 1, 2, 1, 0],
    },
    "suspense": {
        "tempo": 74,
        "chords": [[57, 60, 63], [58, 61, 64], [57, 60, 63], [60, 63, 66]],
        "timbre": "suspense",
        "drums": False,
        "pad": True,
        "pattern": [0, 2, 0, 1],
    },
    "emotional": {
        "tempo": 72,
        "chords": [[60, 64, 67], [57, 60, 64], [53, 57, 60], [55, 59, 62]],
        "timbre": "pad",
        "drums": False,
        "pad": True,
        "pattern": [0, 1, 2, 1],
    },
    "marimba": {
        "tempo": 104,
        "chords": [[60, 64, 67], [65, 69, 72], [67, 71, 74], [65, 69, 72]],
        "timbre": "marimba",
        "drums": True,
        "pad": False,
        "pattern": [0, 1, 2, 1, 2, 1, 0, 1],
    },
    "fantasy": {
        "tempo": 92,
        "chords": [[60, 64, 67], [62, 65, 69], [64, 67, 71], [67, 71, 74]],
        "timbre": "marimba",
        "drums": False,
        "pad": True,
        "pattern": [0, 2, 1, 2, 0, 2, 1, 2],
    },
}

MUSIC_ALIASES = {
    "light_comedy": "comedy",
    "funny": "comedy",
    "light": "marimba",
    "sad": "emotional",
    "emotional_ambient": "emotional",
    "mystery": "suspense",
    "ambient": "emotional",
    "chiptune": "chiptune",
    "marimba": "marimba",
    "comedy": "comedy",
    "suspense": "suspense",
    "emotional": "emotional",
    "fantasy": "fantasy",
}


def generate_music(
    style: str,
    duration: float,
    output_path: Path,
    seed: int = 0,
    sample_rate: int = SAMPLE_RATE,
) -> Path:
    """Generate a seamless, original stereo music bed of at least ``duration``."""
    style = MUSIC_ALIASES.get((style or "marimba").lower(), "marimba")
    config = STYLE_CONFIG[style]
    rng = random.Random(seed or 1)
    target_length = int((max(8.0, duration) + 1.2) * sample_rate)
    left = np.zeros(target_length, dtype=np.float64)
    right = np.zeros(target_length, dtype=np.float64)
    beat = 60.0 / config["tempo"]
    bar = beat * 4
    pattern = config["pattern"]
    step = bar / len(pattern)

    bar_index = 0
    position = 0.0
    while position < duration + 0.8:
        chord = config["chords"][bar_index % len(config["chords"])]
        # Arpeggio / melody.
        for pattern_index, chord_index in enumerate(pattern):
            note = chord[chord_index % len(chord)] + (12 if style in {"fantasy", "chiptune"} and pattern_index % 4 == 3 else 0)
            start = position + pattern_index * step
            length = min(beat * 0.9, 0.8)
            signal = _note(
                midi_to_hz(note),
                length,
                timbre=config["timbre"],
                amplitude=0.30 if style != "emotional" else 0.20,
                attack=0.35 if style == "emotional" else 0.01,
            )
            _add_at(left, signal, int(start * sample_rate))
            _add_at(right, signal * 0.98, int((start + 0.012) * sample_rate))

        # Bass.
        for beat_index in (0, 2):
            bass = _note(
                midi_to_hz(chord[0] - 12),
                beat * 1.6,
                timbre="pad" if config["pad"] else "marimba",
                amplitude=0.22,
                attack=0.02,
            )
            _add_at(left, bass, int((position + beat_index * beat) * sample_rate))
            _add_at(right, bass, int((position + beat_index * beat) * sample_rate))

        # Sustained pad for emotional / suspense / fantasy.
        if config["pad"]:
            for note in chord:
                pad = _note(
                    midi_to_hz(note),
                    bar * 1.02,
                    timbre="pad",
                    amplitude=0.055,
                    attack=bar * 0.35,
                )
                _add_at(left, pad, int(position * sample_rate))
                _add_at(right, pad * 0.96, int(position * sample_rate))

        if config["drums"]:
            _add_at(left, _kick(), int(position * sample_rate))
            _add_at(right, _kick(), int(position * sample_rate))
            _add_at(left, _snare(rng), int((position + beat) * sample_rate))
            _add_at(right, _snare(rng), int((position + beat) * sample_rate))
            _add_at(left, _snare(rng), int((position + beat * 3) * sample_rate))
            _add_at(right, _snare(rng), int((position + beat * 3) * sample_rate))
            for eighth in range(8):
                _add_at(left, _hat(rng), int((position + eighth * step) * sample_rate))
                _add_at(right, _hat(rng), int((position + eighth * step) * sample_rate))

        position += bar
        bar_index += 1

    # Gentle fade-in/out and level control.
    fade = int(0.6 * sample_rate)
    if fade * 2 < target_length:
        ramp = np.linspace(0.0, 1.0, fade)
        left[:fade] *= ramp
        right[:fade] *= ramp
        left[-fade:] *= ramp[::-1]
        right[-fade:] *= ramp[::-1]

    stereo = np.column_stack([left, right])
    stereo = _normalise(stereo, 0.62)
    desired = int(duration * sample_rate)
    if desired > 0:
        stereo = stereo[:desired]
        if len(stereo) < desired:
            pad = np.zeros((desired - len(stereo), 2))
            stereo = np.vstack([stereo, pad])
    return write_wav(output_path, stereo, sample_rate)


MUSIC_FOR_ARCHETYPE = {
    "in_this_world": "fantasy",
    "in_this_town": "comedy",
    "school_drama": "suspense",
    "friendship_betrayal": "emotional",
    "poor_vs_rich": "emotional",
    "unexpected_consequences": "comedy",
    "funny_misunderstanding": "comedy",
    "mystery": "suspense",
    "emotional": "emotional",
    "fantasy": "fantasy",
    "social_experiment": "chiptune",
    "unexpected_twist": "suspense",
    "comedy": "comedy",
    "emotional_story": "emotional",
    "secret_identity": "chiptune",
}


def music_style_for_archetype(archetype: str) -> str:
    return MUSIC_FOR_ARCHETYPE.get(archetype, "marimba")


def generate_music_for_story(
    archetype: str,
    duration: float,
    output_path: Path,
    seed: int = 0,
) -> Path:
    return generate_music(music_style_for_archetype(archetype), duration, output_path, seed=seed)


def validate_wav(path: Path) -> Tuple[int, int, float]:
    """Return (channels, sample_rate, duration) for a WAV file."""
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        rate = handle.getframerate()
        frames = handle.getnframes()
    return channels, rate, frames / float(rate)


if __name__ == "__main__":  # tiny manual smoke test
    out = Path("assets/sound_effects")
    print(generate_all_sfx(out, force=True))
    print(generate_music("comedy", 10, out / "music_test.wav"))
