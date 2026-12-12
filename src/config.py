"""Central configuration for the Roblox story Shorts pipeline.

Every default can be overridden with ``ROBLOX_STORY_*`` environment variables
so the phone-side runner and GitHub Actions share one code path.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value.strip() if value and value.strip() else default


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class RenderSettings:
    """Resolution / renderer settings for the two supported quality modes."""

    mode: str = "preview"  # preview | final
    width: int = 480
    height: int = 854
    fps: int = 15
    samples: int = 8
    engine: str = "cycles"  # cycles is the verified headless fallback
    max_bounces: int = 4

    @property
    def total_pixels(self) -> int:
        return self.width * self.height


@dataclass
class VoiceSettings:
    provider: str = "edge"  # edge | piper | espeak | silent
    narrator_voice: str = "en-US-AndrewNeural"
    narrator_rate: str = "+18%"
    narrator_pitch: str = "+6Hz"
    auto_rate: bool = True
    dialogue_rate: str = "+8%"
    dialogue_pitch: str = "+0Hz"
    timeout_seconds: int = 90
    retries: int = 3
    piper_bin: str = "piper"
    piper_model: str = ""
    espeak_bin: str = "espeak-ng"
    edge_enabled: bool = True
    pitch_semitones: float = 0.0  # >0 kid-ifies narration (duration preserved)


@dataclass
class NarrationSettings:
    """Duration-aware narration policy (Phase B)."""

    wpm: float = 178.0
    min_rate_percent: float = -10.0
    pause_ratio: float = 0.08
    min_word_ratio: float = 0.78
    max_word_ratio: float = 1.10


@dataclass
class AudioSettings:
    sample_rate: int = 44100
    channels: int = 2
    narration_gain: float = 1.0
    dialogue_gain: float = 0.92
    music_gain: float = 0.20
    sfx_gain: float = 0.55
    target_lufs: float = -14.0
    true_peak_db: float = -1.5
    loudness_range: float = 11.0


@dataclass
class SubtitleSettings:
    font_name: str = "Bangers"
    fallback_font: str = "DejaVu Sans"
    font_size: int = 84
    margin_v: int = 300
    margin_lr: int = 52
    outline: int = 5
    shadow: int = 2
    max_words_per_caption: int = 2
    max_chars_per_caption: int = 16
    uppercase: bool = True


@dataclass
class QCSettings:
    min_duration_ratio: float = 0.72
    max_duration_ratio: float = 1.25
    max_black_seconds: float = 0.45
    max_freeze_seconds: float = 3.0
    min_audio_mean_db: float = -42.0
    max_audio_peak_db: float = -0.15
    strict: bool = True


@dataclass
class PipelineConfig:
    project_root: Path = PROJECT_ROOT
    assets_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "assets")
    output_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "output")
    build_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "build")
    render: RenderSettings = field(default_factory=RenderSettings)
    voice: VoiceSettings = field(default_factory=VoiceSettings)
    narration: NarrationSettings = field(default_factory=NarrationSettings)
    audio: AudioSettings = field(default_factory=AudioSettings)
    subtitles: SubtitleSettings = field(default_factory=SubtitleSettings)
    qc: QCSettings = field(default_factory=QCSettings)
    target_duration: int = 60
    seed: Optional[int] = None
    topic: str = "random"
    blender_bin: str = field(default_factory=lambda: _env("BLENDER_BIN", "blender"))
    groq_api_key: str = field(default_factory=lambda: os.environ.get("GROQ_API_KEY", ""))
    groq_model: str = field(
        default_factory=lambda: _env("GROQ_MODEL", "llama-3.3-70b-versatile")
    )
    groq_timeout: int = field(default_factory=lambda: _env_int("GROQ_TIMEOUT", 45))
    pollinations_enabled: bool = field(
        default_factory=lambda: _env_bool("POLLINATIONS_ENABLED", True)
    )
    pollinations_timeout: int = field(
        default_factory=lambda: _env_int("POLLINATIONS_TIMEOUT", 25)
    )
    novel_stories: bool = field(default_factory=lambda: _env_bool("STORY_NOVEL", False))
    log_level: str = field(default_factory=lambda: _env("ROBLOX_STORY_LOG_LEVEL", "INFO"))

    @classmethod
    def build(
        cls,
        mode: str = "preview",
        output_dir: Optional[str] = None,
        topic: str = "random",
        duration: int = 60,
        seed: Optional[int] = None,
    ) -> "PipelineConfig":
        mode = (mode or "preview").lower()
        if mode not in {"preview", "final", "gate"}:
            raise ValueError(f"Unknown mode {mode!r}; use 'preview', 'final' or 'gate'.")

        if mode == "final":
            render = RenderSettings(
                mode="final",
                width=_env_int("ROBLOX_STORY_WIDTH", 1080),
                height=_env_int("ROBLOX_STORY_HEIGHT", 1920),
                fps=_env_int("ROBLOX_STORY_FPS", 30),
                samples=_env_int("ROBLOX_STORY_SAMPLES", 32),
                engine=_env("ROBLOX_STORY_ENGINE", "eevee-full" if False else "eevee"),
                max_bounces=_env_int("ROBLOX_STORY_MAX_BOUNCES", 4),
            )
        else:
            render = RenderSettings(
                mode=mode,
                width=_env_int("ROBLOX_STORY_PREVIEW_WIDTH", 480),
                height=_env_int("ROBLOX_STORY_PREVIEW_HEIGHT", 854),
                fps=_env_int("ROBLOX_STORY_PREVIEW_FPS", 15),
                samples=_env_int("ROBLOX_STORY_PREVIEW_SAMPLES", 8),
                engine=_env("ROBLOX_STORY_ENGINE", "cycles"),
                max_bounces=_env_int("ROBLOX_STORY_MAX_BOUNCES", 3),
            )

        out = Path(output_dir).expanduser().resolve() if output_dir else PROJECT_ROOT / "output"
        build = out / "build"

        voice = VoiceSettings(
            provider=_env("TTS_PROVIDER", "edge"),
            narrator_voice=_env("TTS_NARRATOR_VOICE", "en-US-AndrewNeural"),
            narrator_rate=_env("TTS_RATE", "+18%"),
            narrator_pitch=_env("TTS_PITCH", "+6Hz"),
            auto_rate=_env_bool("TTS_AUTO_RATE", True),
            dialogue_rate=_env("TTS_DIALOGUE_RATE", "+8%"),
            dialogue_pitch=_env("TTS_DIALOGUE_PITCH", "+0Hz"),
            timeout_seconds=_env_int("TTS_TIMEOUT_SECONDS", 90),
            retries=_env_int("TTS_RETRIES", 3),
            piper_bin=_env("PIPER_BIN", "piper"),
            piper_model=_env("PIPER_MODEL", ""),
            espeak_bin=_env("ESPEAK_BIN", "espeak-ng"),
            edge_enabled=_env_bool("EDGE_TTS_ENABLED", True),
            pitch_semitones=_env_float("VOICE_PITCH_SEMITONES", 0.0),
        )

        narration = NarrationSettings(
            wpm=_env_float("NARRATION_WPM", 178.0),
            min_rate_percent=_env_float("NARRATION_MIN_RATE_PERCENT", -10.0),
            pause_ratio=_env_float("NARRATION_PAUSE_RATIO", 0.08),
            min_word_ratio=_env_float("NARRATION_MIN_WORD_RATIO", 0.78),
            max_word_ratio=_env_float("NARRATION_MAX_WORD_RATIO", 1.10),
        )

        audio = AudioSettings(
            sample_rate=_env_int("AUDIO_SAMPLE_RATE", 44100),
            narration_gain=_env_float("NARRATION_GAIN", 1.0),
            dialogue_gain=_env_float("DIALOGUE_GAIN", 0.92),
            music_gain=_env_float("MUSIC_GAIN", 0.20),
            sfx_gain=_env_float("SFX_GAIN", 0.55),
            target_lufs=_env_float("TARGET_LUFS", -14.0),
            true_peak_db=_env_float("TRUE_PEAK_DB", -1.5),
            loudness_range=_env_float("LOUDNESS_RANGE", 11.0),
        )

        subtitle_settings = SubtitleSettings(
            font_size=_env_int("SUBTITLE_FONT_SIZE", 84),
            margin_v=_env_int("SUBTITLE_MARGIN_V", 300),
        )

        qc = QCSettings(
            strict=_env_bool("STRICT_QC", True),
            max_black_seconds=_env_float("MAX_BLACK_SECONDS", 0.45),
            max_freeze_seconds=_env_float("MAX_FREEZE_SECONDS", 3.0),
        )

        return cls(
            assets_dir=PROJECT_ROOT / "assets",
            output_dir=out,
            build_dir=build,
            render=render,
            voice=voice,
            narration=narration,
            audio=audio,
            subtitles=subtitle_settings,
            qc=qc,
            target_duration=max(20, min(90, int(duration))),
            seed=seed,
            topic=topic,
        )

    def ensure_dirs(self) -> None:
        for path in (
            self.output_dir,
            self.build_dir,
            self.build_dir / "faces",
            self.build_dir / "voice",
            self.build_dir / "render",
            self.build_dir / "render" / "frames",
            self.build_dir / "logs",
            self.assets_dir / "sound_effects",
            self.assets_dir / "music",
            self.assets_dir / "characters",
            self.assets_dir / "environments",
            self.assets_dir / "fonts",
        ):
            path.mkdir(parents=True, exist_ok=True)
