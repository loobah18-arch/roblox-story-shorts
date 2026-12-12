"""Audio mixing, FFmpeg video assembly and cover generation."""

from __future__ import annotations

import logging
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .config import PipelineConfig
from .models import Story
from .sfx_generator import generate_music, generate_music_for_story, generate_sfx, write_wav
from .subtitle_generator import AssResult
from .utils import CommandError, audio_duration, clamp, find_font, hex_to_rgb, json_dump, run_command

LOG = logging.getLogger("roblox_story.assemble")


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------


def _decode_audio(path: Path, sample_rate: int, channels: int = 1) -> np.ndarray:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"audio file missing: {path}")
    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(path),
            "-f",
            "f32le",
            "-acodec",
            "pcm_f32le",
            "-ac",
            str(channels),
            "-ar",
            str(sample_rate),
            "-",
        ],
        capture_output=True,
    )
    if result.returncode != 0:
        raise CommandError(["ffmpeg", "-i", str(path)], result.returncode, result.stderr.decode("utf-8", "replace"))
    audio = np.frombuffer(result.stdout, dtype="<f4").astype(np.float64)
    if channels > 1:
        audio = audio.reshape(-1, channels)
    if audio.size == 0:
        raise RuntimeError(f"decoded zero samples from {path}")
    return audio


def _to_stereo(audio: np.ndarray) -> np.ndarray:
    if audio.ndim == 1:
        return np.column_stack([audio, audio])
    if audio.shape[1] == 1:
        return np.repeat(audio, 2, axis=1)
    return audio[:, :2]


def _fit(audio: np.ndarray, length: int) -> np.ndarray:
    if len(audio) >= length:
        return audio[:length]
    pad = np.zeros((length - len(audio), audio.shape[1] if audio.ndim == 2 else 1))
    return np.vstack([audio, pad])


def _add_at(buffer: np.ndarray, audio: np.ndarray, start_sample: int) -> None:
    if start_sample < 0:
        audio = audio[-start_sample:]
        start_sample = 0
    if start_sample >= len(buffer) or len(audio) == 0:
        return
    end = min(len(buffer), start_sample + len(audio))
    buffer[start_sample:end] += audio[: end - start_sample]


def _smooth_envelope(signal: np.ndarray, sample_rate: int, window_seconds: float = 0.12) -> np.ndarray:
    window = max(1, int(window_seconds * sample_rate))
    kernel = np.ones(window, dtype=np.float64) / window
    envelope = np.convolve(np.abs(signal), kernel, mode="same")
    maximum = float(np.max(envelope)) if envelope.size else 0.0
    if maximum > 1e-9:
        envelope /= maximum
    return envelope


def mix_audio(
    story: Story,
    voice_manifest: Dict[str, Any],
    build_dir: Path,
    config: PipelineConfig,
    audio_timeline: Optional[Dict[str, Any]] = None,
    duration_override: Optional[float] = None,
) -> Dict[str, Any]:
    build_dir = Path(build_dir)
    sample_rate = config.audio.sample_rate
    duration = max(1.0, float(duration_override or story.duration))
    total_samples = int(math.ceil(duration * sample_rate))
    voice = np.zeros(total_samples, dtype=np.float64)
    effects = np.zeros((total_samples, 2), dtype=np.float64)
    dialogue_events: List[Dict[str, Any]] = []
    sfx_events: List[Dict[str, Any]] = []

    scene_starts: List[float] = []
    cursor = 0.0
    for scene in story.scenes:
        scene_starts.append(cursor)
        cursor += scene.duration

    for record in voice_manifest.get("scenes", []):
        scene_index = int(record.get("scene", 0))
        scene_start = scene_starts[scene_index] if scene_index < len(scene_starts) else float(record.get("start", 0.0))
        narration = _decode_audio(Path(record["narration_file"]), sample_rate, channels=1)
        _add_at(voice, narration * config.audio.narration_gain, int(scene_start * sample_rate))
        for line in record.get("dialogue", []):
            clip = _decode_audio(Path(line["file"]), sample_rate, channels=1)
            start = scene_start + float(line["start"])
            _add_at(voice, clip * config.audio.dialogue_gain, int(start * sample_rate))
            dialogue_events.append(
                {
                    "character": line.get("character"),
                    "start": round(start, 3),
                    "end": round(start + float(line.get("duration", 0.0)), 3),
                }
            )

    # Music bed. When a Phase D audio timeline is present, each scene gets
    # its own mood segment (generated with the existing procedural music
    # engine) so curiosity/tension/relief actually change under the story.
    music_segments = (audio_timeline or {}).get("music_segments") if audio_timeline else None
    if music_segments:
        music = np.zeros((total_samples, 2), dtype=np.float64)
        segments_dir = build_dir / "music_segments"
        segments_dir.mkdir(parents=True, exist_ok=True)
        for segment in music_segments:
            scene_index = int(segment.get("scene", 0))
            seg_duration = float(segment.get("duration", 0.0))
            if seg_duration <= 0:
                continue
            style = str(segment.get("style", "marimba"))
            seg_path = segments_dir / f"scene_{scene_index:02d}_{style}.wav"
            if not seg_path.exists():
                generate_music(style, seg_duration + 0.6, seg_path, seed=int(story.seed or 0) + scene_index)
            clip = _to_stereo(_decode_audio(seg_path, sample_rate, channels=2))
            seg_samples = int(round(seg_duration * sample_rate))
            clip = _fit(clip, seg_samples) * float(segment.get("gain_multiplier", 1.0))
            fade = min(int(0.12 * sample_rate), max(1, seg_samples // 4))
            if fade > 1 and seg_samples > 2 * fade:
                ramp = np.linspace(0.0, 1.0, fade)[:, None]
                clip[:fade] *= ramp
                clip[-fade:] *= ramp[::-1]
            _add_at(music, clip, int(float(segment.get("start", 0.0)) * sample_rate))
        for pause in (audio_timeline.get("pauses", []) if audio_timeline else []):
            start_sample = max(0, int(float(pause.get("start", 0.0)) * sample_rate))
            end_sample = min(total_samples, int(float(pause.get("end", 0.0)) * sample_rate))
            if end_sample > start_sample:
                music[start_sample:end_sample] *= float(pause.get("music_gain_multiplier", 0.25))
    else:
        music_path = build_dir / "music.wav"
        if not music_path.exists():
            generate_music_for_story(
                story.story_archetype,
                duration + 1.0,
                music_path,
                seed=story.seed,
            )
        music = _to_stereo(_decode_audio(music_path, sample_rate, channels=2))
        music = _fit(music, total_samples)
    envelope = _smooth_envelope(voice, sample_rate)
    # Duck music to roughly 35% while narration/dialogue is active, with a
    # smooth envelope so it never sounds like a hard gate.
    duck = 1.0 - 0.65 * np.clip(envelope * 2.8, 0.0, 1.0)
    duck = np.convolve(duck, np.ones(max(1, int(0.18 * sample_rate))) / max(1, int(0.18 * sample_rate)), mode="same")
    music = music * duck[:, None] * config.audio.music_gain

    # Sound effects at the exact scene-relative action times.
    sfx_cache: Dict[str, np.ndarray] = {}
    sfx_dir = config.assets_dir / "sound_effects"
    for scene in story.scenes:
        scene_start = scene_starts[scene.index] if scene.index < len(scene_starts) else 0.0
        for event in scene.sound_effects:
            path = sfx_dir / f"{event.name}.wav"
            if not path.exists():
                generate_sfx(event.name, path)
            if event.name not in sfx_cache:
                sfx_cache[event.name] = _to_stereo(_decode_audio(path, sample_rate, channels=2))
            clip = sfx_cache[event.name]
            start = scene_start + event.start
            gain = config.audio.sfx_gain * (0.45 + event.gain)
            _add_at(effects, clip * gain, int(start * sample_rate))
            sfx_events.append({"name": event.name, "start": round(start, 3), "gain": round(gain, 3)})

    # Phase D timeline SFX: storyboard actions/environment events (door,
    # reveal, phone, impact...) on the final timeline. De-duplicated against
    # the story-level effects above so nothing is doubled.
    if audio_timeline:
        existing = {(item["name"], int(round(float(item["start"]) * 2))) for item in sfx_events}
        for event in audio_timeline.get("sfx_events", []):
            name = str(event.get("name", ""))
            start = float(event.get("start", 0.0))
            key = (name, int(round(start * 2)))
            if key in existing or not name:
                continue
            path = sfx_dir / f"{name}.wav"
            if not path.exists():
                generate_sfx(name, path)
            if name not in sfx_cache:
                sfx_cache[name] = _to_stereo(_decode_audio(path, sample_rate, channels=2))
            gain = config.audio.sfx_gain * (0.45 + float(event.get("gain", 0.5)))
            _add_at(effects, sfx_cache[name] * gain, int(start * sample_rate))
            sfx_events.append({"name": name, "start": round(start, 3), "gain": round(gain, 3), "source": event.get("source")})
            existing.add(key)
        sfx_events.sort(key=lambda item: item["start"])

    voice_stereo = np.column_stack([voice, voice])
    mix = voice_stereo + music + effects

    # Gentle fades and a soft limiter, then peak-normalise before loudnorm.
    fade = int(0.20 * sample_rate)
    if fade * 2 < total_samples:
        ramp = np.linspace(0.0, 1.0, fade)
        mix[:fade] *= ramp[:, None]
        mix[-fade:] *= ramp[::-1, None]
    mix = np.tanh(mix * 1.15) / 1.15
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.96:
        mix = mix / peak * 0.96

    output_path = build_dir / "mix.wav"
    write_wav(output_path, mix, sample_rate=sample_rate)
    report = {
        "path": str(output_path),
        "duration": round(duration, 3),
        "sample_rate": sample_rate,
        "voice_peak": round(float(np.max(np.abs(voice))) if voice.size else 0.0, 4),
        "music_peak": round(float(np.max(np.abs(music))) if music.size else 0.0, 4),
        "sfx_peak": round(float(np.max(np.abs(effects))) if effects.size else 0.0, 4),
        "dialogue_events": dialogue_events,
        "sfx_events": sfx_events,
        "music_style": story.story_archetype,
    }
    json_dump(report, build_dir / "audio_mix.json")
    LOG.info("Mixed audio: %s (%.2fs, %s dialogue, %s SFX)", output_path, duration, len(dialogue_events), len(sfx_events))
    return report


# ---------------------------------------------------------------------------
# Video
# ---------------------------------------------------------------------------


def _frame_files(frames_dir: Path) -> List[Path]:
    frames = sorted(Path(frames_dir).glob("*.png"))
    return [path for path in frames if path.stat().st_size > 0]


def _escape_filter_path(path: Path) -> str:
    text = str(path).replace("\\", "/")
    if "'" in text:
        raise ValueError("filter paths must not contain single quotes")
    return text


def render_video(
    frames_dir: Path,
    audio_path: Path,
    ass_path: Optional[Path],
    output_path: Path,
    config: PipelineConfig,
    duration: float,
) -> Path:
    frames = _frame_files(frames_dir)
    if not frames:
        raise FileNotFoundError(f"no rendered frames in {frames_dir}")
    expected = max(1, int(round(duration * config.render.fps)))
    if abs(len(frames) - expected) > max(3, int(expected * 0.02)):
        LOG.warning("Frame count %s differs from expected %s", len(frames), expected)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fonts_dir = config.assets_dir / "fonts"
    ass_filter = (
        f"ass=filename='{_escape_filter_path(ass_path)}':fontsdir='{_escape_filter_path(fonts_dir)}'"
        if ass_path is not None
        else None
    )
    command = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "warning",
        "-framerate",
        str(config.render.fps),
        "-start_number",
        "1",
        "-i",
        str(Path(frames_dir) / "frame_%04d.png"),
        "-i",
        str(audio_path),
        *(["-vf", ass_filter] if ass_filter else []),
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "slow" if config.render.mode == "final" else "medium",
        "-crf",
        "16" if config.render.mode == "final" else "23",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "256k" if config.render.mode == "final" else "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-af",
        f"loudnorm=I={config.audio.target_lufs}:TP={config.audio.true_peak_db}:LRA={config.audio.loudness_range}",
        "-movflags",
        "+faststart",
        "-shortest",
        str(output_path),
    ]
    result = run_command(command, check=False, timeout=1800)
    if result.returncode != 0 and ass_filter:
        # Retry once without the fontsdir option in case libass is picky about
        # the bundled font directory; the font is also installed system-wide.
        LOG.warning("ASS burn failed, retrying with system font lookup")
        fallback_filter = f"ass=filename='{_escape_filter_path(ass_path)}'"
        command[command.index("-vf") + 1] = fallback_filter
        result = run_command(command, check=False, timeout=1800)
    if result.returncode != 0:
        raise CommandError(command, result.returncode, result.stderr)
    LOG.info("Rendered video: %s", output_path)
    return output_path


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    words = text.upper().split()
    lines: List[str] = []
    current: List[str] = []
    for word in words:
        candidate = " ".join(current + [word])
        if draw.textlength(candidate, font=font) <= max_width or not current:
            current.append(word)
        else:
            lines.append(" ".join(current))
            current = [word]
    if current:
        lines.append(" ".join(current))
    return lines


def generate_cover(
    frame_path: Path,
    story: Story,
    output_path: Path,
    config: PipelineConfig,
    width: int = 720,
    height: int = 1280,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        frame = Image.open(frame_path).convert("RGB")
    except Exception:
        frame = Image.new("RGB", (width, height), (24, 28, 40))
    frame = frame.resize((width, height), Image.Resampling.LANCZOS)

    # Darken the top and bottom so the type stays readable on any frame.
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw_overlay = ImageDraw.Draw(overlay)
    for y in range(height):
        if y < height * 0.34:
            alpha = int(150 * (1 - y / (height * 0.34)))
            draw_overlay.line((0, y, width, y), fill=(8, 10, 18, alpha))
        elif y > height * 0.62:
            alpha = int(190 * ((y - height * 0.62) / (height * 0.38)))
            draw_overlay.line((0, y, width, y), fill=(8, 10, 18, min(210, alpha)))
    frame = Image.alpha_composite(frame.convert("RGBA"), overlay).convert("RGB")

    font_path = find_font(
        config.subtitles.font_name,
        config.assets_dir / "fonts",
        fallbacks=["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"],
    )
    hook_size = int(height * 0.075)
    title_size = int(height * 0.033)
    label_size = int(height * 0.022)
    try:
        hook_font = ImageFont.truetype(str(font_path), hook_size) if font_path else ImageFont.load_default()
        title_font = ImageFont.truetype(str(font_path), title_size) if font_path else ImageFont.load_default()
        label_font = ImageFont.truetype(str(font_path), label_size) if font_path else ImageFont.load_default()
    except Exception:
        hook_font = title_font = label_font = ImageFont.load_default()

    draw = ImageDraw.Draw(frame)
    margin = int(width * 0.075)
    hook_lines = _wrap_text(draw, story.hook_thumbnail_text, hook_font, width - margin * 2)
    line_height = int(hook_size * 1.08)
    block_height = len(hook_lines) * line_height
    y = int(height * 0.14)
    for line in hook_lines[:3]:
        bbox = draw.textbbox((0, 0), line, font=hook_font)
        x = (width - (bbox[2] - bbox[0])) // 2
        draw.text((x, y), line, font=hook_font, fill=(255, 255, 255), stroke_width=max(2, width // 140), stroke_fill=(10, 10, 14))
        y += line_height

    # Gold accent bar.
    bar_y = y + int(height * 0.025)
    draw.rounded_rectangle(
        (width // 2 - int(width * 0.11), bar_y, width // 2 + int(width * 0.11), bar_y + max(4, height // 240)),
        radius=max(4, height // 480),
        fill=(255, 205, 40),
    )

    label = "A ROBLOX STORY"
    bbox = draw.textbbox((0, 0), label, font=label_font)
    draw.text(
        ((width - (bbox[2] - bbox[0])) // 2, bar_y + int(height * 0.018)),
        label,
        font=label_font,
        fill=(255, 215, 64),
        stroke_width=2,
        stroke_fill=(0, 0, 0),
    )

    title_lines = _wrap_text(draw, story.title, title_font, width - margin * 2)
    ty = int(height * 0.88) - len(title_lines[:2]) * int(title_size * 1.15)
    for line in title_lines[:2]:
        bbox = draw.textbbox((0, 0), line, font=title_font)
        draw.text(
            ((width - (bbox[2] - bbox[0])) // 2, ty),
            line,
            font=title_font,
            fill=(255, 255, 255),
            stroke_width=2,
            stroke_fill=(0, 0, 0),
        )
        ty += int(title_size * 1.15)

    frame.save(output_path, format="PNG", optimize=True)
    LOG.info("Wrote cover: %s", output_path)
    return output_path


def assemble(
    story: Story,
    build_dir: Path,
    output_dir: Path,
    voice_manifest: Dict[str, Any],
    ass_result: AssResult,
    config: PipelineConfig,
    audio_timeline: Optional[Dict[str, Any]] = None,
    burn_subtitles: bool = True,
    duration_override: Optional[float] = None,
) -> Dict[str, Any]:
    build_dir = Path(build_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    audio_report = mix_audio(story, voice_manifest, build_dir, config, audio_timeline=audio_timeline, duration_override=duration_override)
    frames_dir = build_dir / "render" / "frames"
    video_path = output_dir / "final_short.mp4"
    render_video(
        frames_dir=frames_dir,
        audio_path=Path(audio_report["path"]),
        ass_path=ass_result.path if burn_subtitles else None,
        output_path=video_path,
        config=config,
        duration=float(duration_override or story.duration),
    )

    frames = _frame_files(frames_dir)
    effective_duration = float(duration_override or story.duration)
    cover_frame = frames[min(len(frames) - 1, max(0, int(effective_duration * 0.16 * config.render.fps)))]
    cover_path = generate_cover(
        cover_frame,
        story,
        output_dir / "cover.png",
        config,
        width=720,
        height=1280,
    )
    return {
        "video": str(video_path),
        "cover": str(cover_path),
        "audio": audio_report,
        "frame_count": len(frames),
        "fps": config.render.fps,
        "width": config.render.width,
        "height": config.render.height,
    }
