"""Professional ASS subtitles synchronised to verified word timestamps.

Style: heavy uppercase display type, thick black outline, subtle shadow, gold
keyword highlighting, and a short scale-pop on every caption. Captions are kept
in the lower mobile-safe area (above the Shorts UI) and never exceed two words.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set

from .config import SubtitleSettings
from .utils import clamp, find_font

LOG = logging.getLogger("roblox_story.subtitles")

GOLD = "&H0000D7FF"  # ASS is AABBGGRR; this is #FFD700.
WHITE = "&H00FFFFFF"
BLACK = "&H00000000"
SHADOW = "&H80000000"


@dataclass
class Caption:
    start: float
    end: float
    words: List[Dict[str, Any]] = field(default_factory=list)
    text: str = ""
    scene: int = 0


@dataclass
class AssResult:
    path: Path
    captions: List[Caption]
    font_name: str
    font_path: Optional[Path]
    width: int
    height: int


def ass_time(seconds: float) -> str:
    seconds = max(0.0, float(seconds))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    remainder = seconds % 60
    return f"{hours}:{minutes:02d}:{remainder:05.2f}"


def _keyword_set(keywords: Iterable[str]) -> Set[str]:
    tokens: Set[str] = set()
    for keyword in keywords:
        for token in re.findall(r"[A-Za-z0-9']+", str(keyword).upper()):
            if len(token) >= 3:
                tokens.add(token)
    return tokens


def _clean_text(text: str) -> str:
    text = html.unescape(str(text or "")).replace("\\", "").replace("{", "(").replace("}", ")")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _word_text(word: str, keywords: Set[str], uppercase: bool) -> str:
    text = _clean_text(word)
    if uppercase:
        text = text.upper()
    if text.upper() in keywords:
        return f"{{\\c{GOLD}}}{text}{{\\c{WHITE}}}"
    return text


def build_captions(
    words: Sequence[Dict[str, Any]],
    settings: SubtitleSettings,
    duration: float,
    keywords: Optional[Iterable[str]] = None,
) -> List[Caption]:
    cleaned: List[Dict[str, Any]] = []
    for raw in words:
        word = _clean_text(raw.get("word", ""))
        if not word:
            continue
        start = max(0.0, float(raw.get("start", 0.0) or 0.0))
        end = max(start + 0.05, float(raw.get("end", start + 0.2) or start + 0.2))
        if start >= duration:
            continue
        cleaned.append(
            {
                "word": word,
                "start": start,
                "end": min(end, duration),
                "scene": int(raw.get("scene", 0) or 0),
                "speaker": raw.get("speaker", "Narrator"),
            }
        )
    cleaned.sort(key=lambda item: (item["start"], item["end"]))

    captions: List[Caption] = []
    current: List[Dict[str, Any]] = []
    keyword_tokens = _keyword_set(keywords or [])

    def flush() -> None:
        if not current:
            return
        start = current[0]["start"]
        end = max(current[-1]["end"] + 0.14, start + 0.22)
        text = " ".join(_word_text(item["word"], keyword_tokens, settings.uppercase) for item in current)
        captions.append(
            Caption(
                start=round(start, 3),
                end=round(end, 3),
                words=list(current),
                text=text,
                scene=current[0].get("scene", 0),
            )
        )
        current.clear()

    for word in cleaned:
        if not current:
            current.append(word)
            continue
        previous = current[-1]
        gap = word["start"] - previous["end"]
        same_scene = word["scene"] == previous["scene"]
        char_count = sum(len(item["word"]) + 1 for item in current)
        if (
            not same_scene
            or gap > 0.55
            or len(current) >= settings.max_words_per_caption
            or char_count + len(word["word"]) > settings.max_chars_per_caption
            or re.search(r"[.!?]$", previous["word"])
        ):
            flush()
            current.append(word)
        else:
            current.append(word)
    flush()

    # Prevent overlaps and excessive dwell time. Edge word boundaries can
    # overlap by a few centiseconds, so trim the earlier caption rather than
    # letting two lines render on top of each other.
    for index, caption in enumerate(captions):
        if index + 1 < len(captions):
            following = captions[index + 1]
            if following.start <= caption.start + 0.08:
                following.start = round(caption.start + 0.09, 3)
            if caption.end > following.start - 0.02:
                caption.end = following.start - 0.02
        caption.end = min(caption.end, duration)
        if caption.end - caption.start > 2.2:
            caption.end = caption.start + 2.2
    return [caption for caption in captions if caption.end > caption.start + 0.05]


def _scale(settings: SubtitleSettings, width: int, height: int) -> Dict[str, int]:
    factor = height / 1280.0
    return {
        "font_size": max(22, int(round(settings.font_size * factor))),
        "margin_v": max(40, int(round(settings.margin_v * factor))),
        "margin_lr": max(16, int(round(settings.margin_lr * factor))),
        "outline": max(2, int(round(settings.outline * factor))),
        "shadow": max(1, int(round(settings.shadow * factor))),
    }


def render_ass(
    captions: Sequence[Caption],
    output_path: Path,
    settings: SubtitleSettings,
    width: int,
    height: int,
    *,
    title: str = "",
    font_name: Optional[str] = None,
    verified_ratio: float = 0.0,
) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    scaled = _scale(settings, width, height)
    font = font_name or settings.font_name
    header = f"""[Script Info]
; Generated by roblox-story-shorts
; Title: {title}
; Resolution: {width}x{height}
; Verified word timing ratio: {verified_ratio:.2%}
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Shorts,{font},{scaled['font_size']},{WHITE},{GOLD},{BLACK},{SHADOW},-1,0,0,0,100,100,1,0,1,{scaled['outline']},{scaled['shadow']},2,{scaled['margin_lr']},{scaled['margin_lr']},{scaled['margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: List[str] = [header]
    for caption in captions:
        text = caption.text
        # Short pop-in; no bouncing, no distracting rotation.
        effect = r"{\fad(55,45)\fscx110\fscy110\t(0,75,\fscx100\fscy100)}" + text
        lines.append(
            f"Dialogue: 0,{ass_time(caption.start)},{ass_time(caption.end)},Shorts,,0,0,0,,{effect}\n"
        )
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write("".join(lines))
    return output_path


def generate_ass(
    words: Sequence[Dict[str, Any]],
    output_path: Path,
    settings: SubtitleSettings,
    width: int,
    height: int,
    duration: float,
    *,
    keywords: Optional[Iterable[str]] = None,
    title: str = "",
    verified_ratio: float = 0.0,
    assets_fonts: Optional[Path] = None,
) -> AssResult:
    captions = build_captions(words, settings, duration, keywords=keywords)
    if not captions:
        raise ValueError("no captions were generated from the word timeline")
    assets_fonts = assets_fonts or (Path(__file__).resolve().parent.parent / "assets" / "fonts")
    font_path = find_font(settings.font_name, assets_fonts, fallbacks=["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"])
    # If the bundled display font is missing, fall back to an installed family
    # instead of emitting a font name libass cannot resolve.
    font_name = settings.font_name
    if font_path is None and settings.font_name != settings.fallback_font:
        font_name = settings.fallback_font
        LOG.warning("Display font missing; falling back to %s", font_name)
    path = render_ass(
        captions,
        output_path,
        settings,
        width,
        height,
        title=title,
        font_name=font_name,
        verified_ratio=verified_ratio,
    )
    LOG.info("Wrote %s captions to %s using %s", len(captions), path, font_name)
    return AssResult(
        path=path,
        captions=captions,
        font_name=font_name,
        font_path=font_path,
        width=width,
        height=height,
    )


def parse_ass_events(path: Path) -> List[Dict[str, Any]]:
    """Read back the events for quality control."""
    events: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if not line.startswith("Dialogue:"):
                continue
            payload = line[len("Dialogue:") :].strip()
            parts = payload.split(",", 9)
            if len(parts) < 10:
                continue
            start, end = parts[1].strip(), parts[2].strip()
            text = parts[9].strip()
            clean = re.sub(r"\{[^}]*\}", "", text)
            events.append(
                {
                    "start": _parse_ass_time(start),
                    "end": _parse_ass_time(end),
                    "text": clean,
                    "raw": text,
                    "style": parts[3].strip(),
                }
            )
    return events


def _parse_ass_time(value: str) -> float:
    match = re.match(r"(\d+):(\d{2}):(\d{2}(?:\.\d+)?)", value)
    if not match:
        return 0.0
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def caption_manifest(captions: Sequence[Caption]) -> List[Dict[str, Any]]:
    return [
        {
            "start": caption.start,
            "end": caption.end,
            "text": re.sub(r"\{[^}]*\}", "", caption.text),
            "scene": caption.scene,
        }
        for caption in captions
    ]
