"""Procedural, crisp 512x512 Roblox-style face textures.

Faces are generated with Pillow at 4x resolution and downsampled with Lanczos,
which keeps the blocky R6 look sharp on a 720x1280 render. The same character
seed and geometry are used for every expression so the identity never drifts.
"""

from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from PIL import Image, ImageDraw

from .models import Character
from .utils import hex_to_rgb

EXPRESSIONS = [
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

SIZE = 512
SCALE = 4
CANVAS = SIZE * SCALE


def _shade(colour: Tuple[int, int, int], factor: float) -> Tuple[int, int, int]:
    return tuple(max(0, min(255, int(channel * factor))) for channel in colour)  # type: ignore[return-value]


def _draw_eye(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    expression: str,
    side: int,
    skin: Tuple[int, int, int],
) -> None:
    """Draw one eye. Coordinates are in the 4x canvas."""
    black = (18, 18, 22)
    white = (250, 250, 250)

    if expression == "happy":
        # Classic closed, upward-curved happy eyes.
        draw.arc((cx - 46, cy - 12, cx + 46, cy + 62), 200, 340, fill=black, width=17)
        return
    if expression == "crying":
        draw.arc((cx - 44, cy + 2, cx + 44, cy + 58), 205, 335, fill=black, width=15)
        # Tear drops.
        tear_x = cx - 24 * side
        draw.ellipse((tear_x - 10, cy + 55, tear_x + 14, cy + 108), fill=(120, 205, 255))
        draw.ellipse((tear_x + 2, cy + 95, tear_x + 18, cy + 132), fill=(120, 205, 255))
        return

    if expression in {"shocked", "surprised"}:
        # Wide white eye with a small pupil.
        draw.ellipse((cx - 48, cy - 54, cx + 48, cy + 58), fill=white, outline=black, width=8)
        pupil_y = cy - 8
        draw.ellipse((cx - 18, pupil_y - 22, cx + 18, pupil_y + 22), fill=black)
        draw.ellipse((cx - 8, pupil_y - 16, cx + 2, pupil_y - 6), fill=white)
        return

    if expression == "angry":
        # Narrow eyes with an inward slant.
        draw.polygon(
            [
                (cx - 48, cy - 8 + 8 * side),
                (cx + 48, cy - 22 - 8 * side),
                (cx + 46, cy + 30),
                (cx - 46, cy + 30),
            ],
            fill=black,
        )
        draw.rectangle((cx - 30, cy + 2, cx + 32, cy + 11), fill=white)
        return

    if expression == "smug":
        # Half-lidded eye.
        draw.rounded_rectangle((cx - 44, cy - 18, cx + 44, cy + 34), radius=22, fill=white, outline=black, width=7)
        draw.rectangle((cx - 48, cy - 18, cx + 48, cy + 8), fill=skin)
        draw.rounded_rectangle((cx - 18, cy - 2, cx + 18, cy + 30), radius=14, fill=black)
        return

    if expression == "sad":
        draw.ellipse((cx - 36, cy - 34, cx + 36, cy + 46), fill=white, outline=black, width=7)
        draw.ellipse((cx - 17, cy + 2, cx + 17, cy + 38), fill=black)
        # Droopy upper lid.
        draw.polygon(
            [
                (cx - 42, cy - 38),
                (cx + 42, cy - 30 - 10 * side),
                (cx + 42, cy - 8 - 4 * side),
                (cx - 42, cy - 16),
            ],
            fill=skin,
        )
        return

    if expression == "talking":
        draw.rounded_rectangle((cx - 35, cy - 38, cx + 35, cy + 42), radius=22, fill=white, outline=black, width=6)
        draw.rounded_rectangle((cx - 16, cy - 6, cx + 16, cy + 34), radius=13, fill=black)
        draw.ellipse((cx - 10, cy - 30, cx - 1, cy - 18), fill=white)
        return

    # Neutral default.
    draw.rounded_rectangle((cx - 32, cy - 38, cx + 32, cy + 42), radius=22, fill=black)
    draw.ellipse((cx - 20, cy - 26, cx - 5, cy - 8), fill=white)
    draw.ellipse((cx - 4, cy + 18, cx + 8, cy + 30), fill=(70, 70, 80))


def _draw_eyebrow(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    expression: str,
    side: int,
) -> None:
    brow = (28, 22, 20)
    width = 17
    if expression in {"angry"}:
        points = [(cx - 50, cy - 22), (cx + 46, cy - 54)] if side < 0 else [(cx - 46, cy - 54), (cx + 50, cy - 22)]
        draw.line(points, fill=brow, width=width)
    elif expression in {"sad", "crying"}:
        points = [(cx - 48, cy - 48), (cx + 44, cy - 24)] if side < 0 else [(cx - 44, cy - 24), (cx + 48, cy - 48)]
        draw.line(points, fill=brow, width=width)
    elif expression in {"shocked", "surprised"}:
        draw.arc((cx - 52, cy - 88, cx + 52, cy - 20), 200, 340, fill=brow, width=width)
    elif expression == "smug":
        points = [(cx - 44, cy - 34), (cx + 44, cy - 46)] if side < 0 else [(cx - 44, cy - 46), (cx + 44, cy - 34)]
        draw.line(points, fill=brow, width=width)
    elif expression == "happy":
        draw.arc((cx - 50, cy - 70, cx + 50, cy - 12), 205, 335, fill=brow, width=width)
    else:
        draw.line((cx - 46, cy - 44, cx + 44, cy - 44), fill=brow, width=width)


def _draw_mouth(
    draw: ImageDraw.ImageDraw,
    expression: str,
    skin: Tuple[int, int, int],
) -> None:
    cx, cy = CANVAS // 2, int(CANVAS * 0.69)
    black = (24, 18, 20)
    white = (252, 252, 248)
    tongue = (225, 92, 102)

    if expression == "happy":
        draw.ellipse((cx - 112, cy - 40, cx + 112, cy + 108), fill=black)
        draw.rectangle((cx - 90, cy - 36, cx + 90, cy + 12), fill=white)
        draw.ellipse((cx - 40, cy + 34, cx + 40, cy + 88), fill=tongue)
    elif expression == "shocked":
        draw.ellipse((cx - 48, cy - 42, cx + 48, cy + 92), fill=black)
        draw.ellipse((cx - 26, cy + 48, cx + 26, cy + 86), fill=tongue)
    elif expression == "surprised":
        draw.ellipse((cx - 34, cy - 24, cx + 34, cy + 66), fill=black)
    elif expression == "talking":
        draw.ellipse((cx - 62, cy - 22, cx + 62, cy + 78), fill=black)
        draw.rectangle((cx - 48, cy - 16, cx + 48, cy + 10), fill=white)
        draw.ellipse((cx - 30, cy + 36, cx + 30, cy + 68), fill=tongue)
    elif expression == "angry":
        draw.polygon(
            [(cx - 106, cy + 36), (cx - 64, cy - 20), (cx + 64, cy - 20), (cx + 106, cy + 36), (cx, cy + 22)],
            fill=black,
        )
        draw.rectangle((cx - 56, cy - 12, cx + 56, cy + 2), fill=white)
    elif expression == "sad":
        draw.arc((cx - 92, cy + 16, cx + 92, cy + 130), 200, 340, fill=black, width=18)
    elif expression == "crying":
        draw.ellipse((cx - 82, cy - 14, cx + 82, cy + 104), fill=black)
        draw.ellipse((cx - 48, cy + 38, cx + 48, cy + 86), fill=tongue)
    elif expression == "smug":
        draw.arc((cx - 88, cy - 28, cx + 88, cy + 84), 12, 150, fill=black, width=18)
        draw.ellipse((cx + 30, cy - 4, cx + 54, cy + 18), fill=(255, 255, 255))
    else:  # neutral
        draw.arc((cx - 70, cy - 24, cx + 70, cy + 58), 16, 164, fill=black, width=16)


def _draw_freckles(draw: ImageDraw.ImageDraw, seed: int, skin: Tuple[int, int, int]) -> None:
    rng = random.Random(seed * 13 + 7)
    if rng.random() > 0.45:
        return
    colour = _shade(skin, 0.78)
    for side in (-1, 1):
        for _ in range(7):
            x = CANVAS // 2 + side * rng.randint(145, 225) + rng.randint(-12, 12)
            y = int(CANVAS * 0.58) + rng.randint(-18, 22)
            radius = rng.randint(3, 6)
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=colour)


def render_face(character: Character, expression: str, size: int = SIZE) -> Image.Image:
    """Render one expression as an RGB image."""
    if expression not in EXPRESSIONS:
        raise ValueError(f"Unknown expression {expression!r}")
    skin = hex_to_rgb(character.skin)
    image = Image.new("RGB", (CANVAS, CANVAS), skin)
    draw = ImageDraw.Draw(image)

    # Very subtle warm/cool cheek shading keeps the flat R6 look from feeling dead.
    blush = _shade(skin, 1.06)
    draw.ellipse((90, 300, 410, 610), fill=blush)
    draw.rectangle((0, 0, CANVAS, 230), fill=skin)
    draw.rectangle((0, 610, CANVAS, CANVAS), fill=skin)

    eye_y = int(CANVAS * 0.41)
    eye_dx = 142
    for side, cx in ((-1, CANVAS // 2 - eye_dx), (1, CANVAS // 2 + eye_dx)):
        _draw_eye(draw, cx, eye_y, expression, side, skin)
        _draw_eyebrow(draw, cx, eye_y - 72, expression, side)

    # Nose: a tiny shaded block, readable even at 720p.
    nose = _shade(skin, 0.86)
    draw.rounded_rectangle(
        (CANVAS // 2 - 16, int(CANVAS * 0.55), CANVAS // 2 + 16, int(CANVAS * 0.585)),
        radius=8,
        fill=nose,
    )

    _draw_freckles(draw, character.seed, skin)
    _draw_mouth(draw, expression, skin)

    return image.resize((size, size), Image.Resampling.LANCZOS).convert("RGB")


def generate_face(
    character: Character,
    expression: str,
    output_dir: Path,
    size: int = SIZE,
) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{expression}.png"
    render_face(character, expression, size=size).save(path, format="PNG", optimize=True)
    return path


def generate_all_faces(
    characters: Iterable[Character],
    output_dir: Path,
    size: int = SIZE,
) -> Dict[str, Dict[str, Path]]:
    """Generate every expression for every character.

    Returns ``{character_id: {expression: path}}``.
    """
    output_dir = Path(output_dir)
    manifest: Dict[str, Dict[str, Path]] = {}
    for character in characters:
        char_dir = output_dir / character.id
        manifest[character.id] = {
            expression: generate_face(character, expression, char_dir, size=size)
            for expression in EXPRESSIONS
        }
    return manifest


def generate_contact_sheet(
    character: Character,
    output_path: Path,
    size: int = 256,
) -> Path:
    """Create a 3x3 expression sheet for quick visual review."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (size * 3, size * 3), (24, 26, 32))
    for index, expression in enumerate(EXPRESSIONS):
        tile = render_face(character, expression, size=size)
        sheet.paste(tile, ((index % 3) * size, (index // 3) * size))
    sheet.save(output_path, format="PNG")
    return output_path


def face_manifest_dict(manifest: Dict[str, Dict[str, Path]]) -> Dict[str, Dict[str, str]]:
    return {
        character_id: {expression: str(path) for expression, path in expressions.items()}
        for character_id, expressions in manifest.items()
    }
