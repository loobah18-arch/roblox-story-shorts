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
    """Draw one LARGE eye (readable at 720p). Coordinates are in the 4x canvas;
    features are ~2.5x the original sizes so eyes/mouth survive downsampling
    to the 512 texture and then to a ~250px face plane in the render."""
    black = (18, 18, 22)
    white = (250, 250, 250)

    if expression == "happy":
        draw.arc((cx - 115, cy - 30, cx + 115, cy + 150), 200, 340, fill=black, width=40)
        return
    if expression == "crying":
        draw.arc((cx - 110, cy + 5, cx + 110, cy + 145), 205, 335, fill=black, width=36)
        tear_x = cx - 60 * side
        draw.ellipse((tear_x - 24, cy + 135, tear_x + 24, cy + 260), fill=(120, 205, 255))
        draw.ellipse((tear_x + 4, cy + 230, tear_x + 34, cy + 320), fill=(120, 205, 255))
        return
    if expression in {"shocked", "surprised"}:
        draw.ellipse((cx - 118, cy - 132, cx + 118, cy + 142), fill=white, outline=black, width=18)
        pupil_y = cy - 20
        draw.ellipse((cx - 44, pupil_y - 54, cx + 44, pupil_y + 54), fill=black)
        draw.ellipse((cx - 20, pupil_y - 40, cx + 2, pupil_y - 8), fill=white)
        return
    if expression == "angry":
        draw.polygon(
            [
                (cx - 118, cy - 20 + 20 * side),
                (cx + 118, cy - 54 - 20 * side),
                (cx + 114, cy + 74),
                (cx - 114, cy + 74),
            ],
            fill=black,
        )
        draw.rectangle((cx - 74, cy + 6, cx + 74, cy + 34), fill=white)
        return
    if expression == "smug":
        draw.rounded_rectangle((cx - 108, cy - 44, cx + 108, cy + 84), radius=52, fill=white, outline=black, width=16)
        draw.rectangle((cx - 112, cy - 48, cx + 112, cy + 20), fill=skin)
        draw.rounded_rectangle((cx - 44, cy - 6, cx + 44, cy + 74), radius=34, fill=black)
        return
    if expression == "sad":
        draw.ellipse((cx - 88, cy - 82, cx + 88, cy + 112), fill=white, outline=black, width=16)
        draw.ellipse((cx - 42, pupil_y := cy + 6, cx + 42, pupil_y + 92), fill=black)
        draw.polygon(
            [
                (cx - 102, cy - 94),
                (cx + 102, cy - 74 - 24 * side),
                (cx + 102, cy - 20 - 10 * side),
                (cx - 102, cy - 38),
            ],
            fill=skin,
        )
        return
    if expression == "talking":
        draw.rounded_rectangle((cx - 86, cy - 94, cx + 86, cy + 104), radius=52, fill=white, outline=black, width=14)
        draw.rounded_rectangle((cx - 40, cy - 16, cx + 40, cy + 84), radius=30, fill=black)
        draw.ellipse((cx - 24, cy - 74, cx + 2, cy - 44), fill=white)
        return

    # Neutral default: big readable oval eyes.
    draw.rounded_rectangle((cx - 104, cy - 118, cx + 104, cy + 128), radius=64, fill=black)
    draw.ellipse((cx - 66, cy - 80, cx - 14, cy - 8), fill=white)
    draw.ellipse((cx - 12, cy + 54, cx + 38, cy + 104), fill=(70, 70, 80))



def _draw_eyebrow(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    expression: str,
    side: int,
) -> None:
    brow = (28, 22, 20)
    width = 40
    if expression in {"angry"}:
        points = [(cx - 124, cy - 54), (cx + 114, cy - 132)] if side < 0 else [(cx - 114, cy - 132), (cx + 124, cy - 54)]
        draw.line(points, fill=brow, width=width)
    elif expression in {"sad", "crying"}:
        points = [(cx - 118, cy - 118), (cx + 108, cy - 58)] if side < 0 else [(cx - 108, cy - 58), (cx + 118, cy - 118)]
        draw.line(points, fill=brow, width=width)
    elif expression in {"shocked", "surprised"}:
        draw.arc((cx - 128, cy - 214, cx + 128, cy - 48), 200, 340, fill=brow, width=width)
    elif expression == "smug":
        points = [(cx - 108, cy - 84), (cx + 108, cy - 84)] if side < 0 else [(cx - 108, cy - 84), (cx + 108, cy - 84)]
        draw.line(points, fill=brow, width=width)
    elif expression == "happy":
        draw.arc((cx - 124, cy - 172, cx + 124, cy - 28), 205, 335, fill=brow, width=width)
    else:
        draw.line([(cx - 112, cy - 106), (cx + 112, cy - 106)], fill=brow, width=width)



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
        draw.ellipse((cx - 280, cy - 98, cx + 280, cy + 262), fill=black)
        draw.rectangle((cx - 218, cy - 88, cx + 218, cy + 28), fill=white)
        draw.ellipse((cx - 98, cy + 82, cx + 98, cy + 212), fill=tongue)
    elif expression == "shocked":
        draw.ellipse((cx - 118, cy - 102, cx + 118, cy + 222), fill=black)
        draw.ellipse((cx - 64, cy + 118, cx + 64, cy + 212), fill=tongue)
    elif expression == "surprised":
        draw.ellipse((cx - 84, cy - 58, cx + 84, cy + 162), fill=black)
    elif expression == "talking":
        draw.ellipse((cx - 152, cy - 54, cx + 152, cy + 190), fill=black)
        draw.rectangle((cx - 118, cy - 40, cx + 118, cy + 24), fill=white)
        draw.ellipse((cx - 74, cy + 88, cx + 74, cy + 176), fill=tongue)
    elif expression == "angry":
        draw.polygon(
            [(cx - 262, cy + 88), (cx - 156, cy - 48), (cx + 156, cy - 48), (cx + 262, cy + 88), (cx, cy + 54)],
            fill=black,
        )
        draw.rectangle((cx - 136, cy - 28, cx + 136, cy + 4), fill=white)
    elif expression == "sad":
        draw.arc((cx - 224, cy + 38, cx + 224, cy + 314), 200, 340, fill=black, width=44)
    elif expression == "crying":
        draw.ellipse((cx - 200, cy - 34, cx + 200, cy + 254), fill=black)
        draw.ellipse((cx - 118, cy + 92, cx + 118, cy + 210), fill=tongue)
    elif expression == "smug":
        draw.arc((cx - 214, cy - 68, cx + 214, cy + 204), 12, 150, fill=black, width=44)
        draw.ellipse((cx + 72, cy - 10, cx + 132, cy + 44), fill=(255, 255, 255))
    else:  # neutral
        draw.arc((cx - 170, cy - 58, cx + 170, cy + 140), 16, 164, fill=black, width=40)



def _draw_freckles(draw: ImageDraw.ImageDraw, seed: int, skin: Tuple[int, int, int]) -> None:
    rng = random.Random(seed * 13 + 7)
    if rng.random() > 0.45:
        return
    colour = _shade(skin, 0.78)
    for side in (-1, 1):
        for _ in range(7):
            x = CANVAS // 2 + side * rng.randint(360, 560) + rng.randint(-30, 30)
            y = int(CANVAS * 0.58) + rng.randint(-44, 54)
            radius = rng.randint(8, 15)
            draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=colour)


def render_face(character: Character, expression: str, size: int = SIZE) -> Image.Image:
    """Render one expression as an RGB image."""
    if expression not in EXPRESSIONS:
        raise ValueError(f"Unknown expression {expression!r}")
    skin = hex_to_rgb(character.skin)
    image = Image.new("RGB", (CANVAS, CANVAS), skin)
    draw = ImageDraw.Draw(image)

    # Flat clean skin (Roblox-style): no cheek blobs.

    eye_y = int(CANVAS * 0.41)
    eye_dx = 360
    for side, cx in ((-1, CANVAS // 2 - eye_dx), (1, CANVAS // 2 + eye_dx)):
        _draw_eye(draw, cx, eye_y, expression, side, skin)
        _draw_eyebrow(draw, cx, eye_y - 72, expression, side)

    # Nose: a tiny shaded block, readable even at 720p.
    nose = _shade(skin, 0.86)
    draw.rounded_rectangle(
        (CANVAS // 2 - 42, int(CANVAS * 0.545), CANVAS // 2 + 42, int(CANVAS * 0.60)),
        radius=20,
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

OUTFIT_SIZE = 256


def _star_points(cx, cy, outer, inner):
    points = []
    for index in range(10):
        radius = outer if index % 2 == 0 else inner
        angle = -1.5708 + index * 0.6283
        points.append((cx + radius * __import__("math").cos(angle), cy + radius * __import__("math").sin(angle)))
    return points


def outfit_pattern_for(character: Character) -> str:
    """Deterministic outfit pattern per character (stable identity)."""
    seed = (int(character.seed or 0) * 2654435761 + sum(ord(c) for c in character.id) * 97) % 5
    return ["stripes", "jacket", "plain_collar", "dots", "star"][seed]


def render_outfit(character: Character, size: int = OUTFIT_SIZE) -> Image.Image:
    """Generated shirt texture: flat colour + one readable pattern.

    Applied to the torso cube so characters are recognisable by outfit.
    Patterns are drawn for the front/back faces (cube UVs); sides stretch
    acceptably at blocky scale.
    """
    base = hex_to_rgb(character.shirt)
    accent = _shade(base, 1.35)
    dark = _shade(base, 0.62)
    white = (250, 250, 248)
    image = Image.new("RGB", (size, size), base)
    draw = ImageDraw.Draw(image)
    pattern = outfit_pattern_for(character)
    if pattern == "stripes":
        for y in range(18, size, 44):
            draw.rectangle((0, y, size, y + 16), fill=white)
    elif pattern == "jacket":
        draw.rectangle((0, 0, 26, size), fill=dark)
        draw.rectangle((size - 26, 0, size, size), fill=dark)
        draw.line((size // 2, 0, size // 2, size), fill=white, width=7)
        for x in range(size // 2 - 10, size // 2 + 11, 20):
            draw.line((x, 30, x, size - 30), fill=dark, width=4)
        draw.rectangle((28, size - 78, 86, size - 30), outline=white, width=6)
        draw.rectangle((size - 86, size - 78, size - 28, size - 30), outline=white, width=6)
    elif pattern == "dots":
        step = 52
        for row, y in enumerate(range(26, size, step)):
            offset = step // 2 if row % 2 else 0
            for x in range(26 + offset, size, step):
                draw.ellipse((x - 13, y - 13, x + 13, y + 13), fill=accent)
    elif pattern == "star":
        draw.polygon(_star_points(size // 2, int(size * 0.48), 62, 26), fill=white)
        draw.polygon(_star_points(size // 2, int(size * 0.48), 40, 17), fill=accent)
    # Chest name tag (references use name-tagged outfits): white tag with
    # the character's first name in dark letters, readable at render scale.
    tag_w, tag_h = int(size * 0.52), int(size * 0.17)
    tag_x0, tag_y0 = (size - tag_w) // 2, int(size * 0.30)
    draw.rounded_rectangle((tag_x0, tag_y0, tag_x0 + tag_w, tag_y0 + tag_h), radius=10, fill=white, outline=dark, width=5)
    label = (character.name or character.id).split()[0].upper()
    try:
        from PIL import ImageFont as _IF
        try:
            tag_font = _IF.truetype("DejaVuSans-Bold.ttf", int(tag_h * 0.52))
        except Exception:
            tag_font = _IF.load_default()
    except Exception:
        tag_font = None
    if tag_font is not None:
        bbox = draw.textbbox((0, 0), label, font=tag_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text(((size - tw) // 2, tag_y0 + (tag_h - th) // 2 - 2), label, font=tag_font, fill=(17, 19, 24))
    # plain_collar (and shared finishing): collar band + buttons.
    draw.rectangle((0, 0, size, 20), fill=dark)
    for y in range(48, size, 42):
        draw.ellipse((size // 2 - 6, y - 6, size // 2 + 6, y + 6), fill=white)
    return image


def generate_outfit_texture(character: Character, output_dir: Path) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{character.id}.png"
    render_outfit(character).save(path, format="PNG", optimize=True)
    return path


def generate_all_outfits(characters: Iterable[Character], output_dir: Path) -> Dict[str, Path]:
    output_dir = Path(output_dir)
    return {character.id: generate_outfit_texture(character, output_dir) for character in characters}

def render_pants(character: Character, size: int = OUTFIT_SIZE) -> Image.Image:
    """Generated pants texture: seams/pockets/cuffs so legs are not flat."""
    base = hex_to_rgb(character.pants)
    dark = _shade(base, 0.62)
    light = _shade(base, 1.22)
    image = Image.new("RGB", (size, size), base)
    draw = ImageDraw.Draw(image)
    draw.line((size // 2, 0, size // 2, size), fill=dark, width=6)
    for side in (-1, 1):
        cx = size // 2 + side * int(size * 0.26)
        draw.rounded_rectangle((cx - 26, 22, cx + 26, 74), radius=8, outline=light, width=5)
    draw.rectangle((0, size - 26, size, size), fill=dark)
    draw.line((0, size - 26, size, size - 26), fill=light, width=5)
    return image


def generate_pants_texture(character: Character, output_dir: Path) -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{character.id}.png"
    render_pants(character).save(path, format="PNG", optimize=True)
    return path


def generate_all_pants(characters: Iterable[Character], output_dir: Path) -> Dict[str, Path]:
    output_dir = Path(output_dir)
    return {character.id: generate_pants_texture(character, output_dir) for character in characters}

