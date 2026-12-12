"""Procedural Roblox-style environments built from coloured blocks.

Each environment is generated deterministically from its id and palette. The
builder returns geometry plus its own light rig so scenes using different
environments can be toggled with visibility keys instead of being deleted.
"""

from __future__ import annotations

import math
import random
import zlib
from typing import Dict, List, Tuple

import bpy

from r6 import add_cone, add_cube, add_cylinder, add_sphere, darken, hex_rgba, lighten, material

INTERIORS = {"classroom", "kitchen", "bedroom", "shop"}


def _seed_for(text: str) -> int:
    return zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF


def _colour(palette: List[str], index: int, fallback: str = "#8ED1FC") -> str:
    if not palette:
        return fallback
    return palette[index % len(palette)]



def _grass_material() -> bpy.types.Material:
    """Two-tone noisy grass (#3D8C21 -> #4FA32B) via a noise ramp."""
    mat = material("grass_noise", "#3D8C21", roughness=1.0)
    try:
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        principled = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].color = hex_rgba("#3D8C21")
        ramp.color_ramp.elements[1].color = hex_rgba("#4FA32B")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 6.0
        try:
            noise.inputs["Detail"].default_value = 3.0
        except Exception:
            pass
        texcoord = nodes.new("ShaderNodeTexCoord")
        links.new(texcoord.outputs["Generated"], noise.inputs["Vector"])
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], principled.inputs["Base Color"])
    except Exception:
        pass
    return mat

def _room(env, geometry: List[object], materials: Dict[str, bpy.types.Material], palette: List[str], rng: random.Random):
    floor_mat = materials["floor"]
    wall_mat = materials["wall"]
    accent_mat = materials["accent"]
    add_cube("room_floor", (26.0, 24.0, 0.3), (0.0, -1.0, -0.15), floor_mat)
    plank_mat = materials["dark"]
    for index in range(11):
        add_cube(f"floor_plank_{index}", (26.0, 0.09, 0.03), (0.0, -10.5 + index * 2.1, 0.02), plank_mat)
    add_cube("room_window", (4.6, 0.12, 2.7), (-6.2, 9.72, 5.7), materials["window"])
    add_cube("room_window_frame", (5.0, 0.1, 0.22), (-6.2, 9.7, 7.1), materials["accent"])
    add_cube("room_window_sill", (5.0, 0.22, 0.18), (-6.2, 9.62, 4.3), materials["accent"])
    for index, (px, pz, colour) in enumerate(((7.6, 5.9, "#FFD166"), (10.2, 5.4, "#06D6A0"))):
        add_cube(f"room_poster_{index}", (1.9, 0.08, 2.5), (px, 9.72, pz), material(f"room_poster_{index}", colour, roughness=0.85, emission=0.06))
    add_cube("room_back_wall", (26.0, 0.4, 9.0), (0.0, 10.0, 4.5), wall_mat)
    for side in (-1, 1):
        add_cube(f"room_side_wall_{side}", (0.4, 24.0, 9.0), (side * 12.8, -1.0, 4.5), wall_mat)
    add_cube("room_baseboard", (26.0, 0.2, 0.45), (0.0, 9.75, 0.22), accent_mat)


def _classroom(geometry, materials, palette, rng):
    board_mat = material("chalkboard", "#2C4A3B", roughness=0.9)
    add_cube("chalkboard", (8.2, 0.18, 3.2), (0.0, 9.68, 5.2), board_mat)
    add_cube("chalkboard_frame", (8.6, 0.12, 3.6), (0.0, 9.74, 5.2), materials["accent"])
    add_cube("teacher_desk", (3.4, 1.4, 0.18), (-5.8, 7.6, 1.55), materials["accent"])
    add_cube("teacher_desk_leg", (0.3, 1.0, 1.5), (-5.8, 7.6, 0.78), materials["dark"])
    for index, (x, y) in enumerate(((-4.6, 3.5), (0.0, 3.5), (4.6, 3.5), (-4.6, 6.4), (0.0, 6.4), (4.6, 6.4))):
        top_mat = material(f"desk_{index}", ["#DDB892", "#E09F3E", "#B08968"][index % 3], roughness=0.85)
        add_cube(f"desk_top_{index}", (2.5, 1.3, 0.16), (x, y, 1.55), top_mat)
        add_cube(f"desk_leg_{index}", (2.1, 1.0, 1.45), (x, y, 0.78), materials["dark"])
        add_cube(f"chair_{index}", (0.95, 0.95, 0.18), (x, y - 1.15, 1.0), materials["accent"])
        add_cube(f"chair_back_{index}", (0.95, 0.14, 1.0), (x, y - 1.55, 1.5), materials["accent"])
    for index, x in enumerate((-9.0, 9.0)):
        add_cube(f"poster_{index}", (2.3, 0.08, 2.6), (x, 9.7, 5.4), material(f"poster_{index}", ["#F4A261", "#2A9D8F"][index], roughness=0.7, emission=0.08))


def _kitchen(geometry, materials, palette, rng):
    add_cube("kitchen_counter", (11.0, 1.2, 1.9), (0.0, 8.9, 0.95), materials["accent"])
    add_cube("kitchen_counter_top", (11.4, 1.4, 0.18), (0.0, 8.85, 2.0), materials["light"])
    add_cube("kitchen_cabinets", (8.0, 0.9, 2.2), (0.0, 9.5, 6.4), materials["accent"])
    add_cube("kitchen_fridge", (2.4, 1.7, 4.6), (7.7, 8.7, 2.3), material("fridge", "#E8EDF2", roughness=0.4, metallic=0.2))
    add_cube("fridge_handle", (0.12, 0.12, 1.6), (6.9, 7.8, 2.6), materials["dark"])
    add_cube("kitchen_table", (4.2, 2.2, 0.2), (-4.2, 5.2, 1.6), materials["light"])
    add_cube("kitchen_table_leg", (0.4, 0.4, 1.5), (-4.2, 5.2, 0.8), materials["dark"])
    for index, x in enumerate((-6.2, -2.2)):
        add_cube(f"kitchen_chair_{index}", (0.95, 1.4, 0.16), (x, 3.6, 0.9), materials["accent"])
        add_cube(f"kitchen_chair_back_{index}", (0.95, 0.14, 1.2), (x, 3.0, 1.5), materials["accent"])
    add_cube("kitchen_window", (4.2, 0.12, 2.6), (-7.0, 9.72, 5.4), material("window_day", "#BDE0FE", roughness=0.15, emission=0.35))


def _bedroom(geometry, materials, palette, rng):
    add_cube("bed_base", (3.6, 5.6, 0.7), (5.3, 5.6, 0.35), materials["dark"])
    add_cube("bed_mattress", (3.4, 5.4, 0.7), (5.3, 5.6, 1.0), material("mattress", "#F7F3EE", roughness=0.9))
    add_cube("bed_blanket", (3.45, 3.4, 0.16), (5.3, 6.5, 1.42), material("blanket", _colour(palette, 1), roughness=0.9))
    add_cube("bed_pillow", (2.2, 0.9, 0.35), (5.3, 3.4, 1.5), material("pillow", "#FFFFFF", roughness=0.95))
    add_cube("bed_headboard", (3.8, 0.35, 2.6), (5.3, 8.55, 1.6), materials["accent"])
    add_cube("bedside_table", (1.5, 1.1, 1.15), (8.1, 3.4, 0.58), materials["accent"])
    add_cube("bedside_book_a", (0.85, 0.62, 0.16), (8.1, 3.4, 1.24), material("bedbook_a", "#EF476F", roughness=0.85))
    add_cube("bedside_book_b", (0.7, 0.52, 0.14), (8.15, 3.38, 1.39), material("bedbook_b", "#3A86FF", roughness=0.85))
    add_cube("bedroom_desk", (3.2, 1.4, 0.18), (-5.6, 7.4, 1.6), materials["accent"])
    add_cube("bedroom_desk_leg", (0.3, 1.0, 1.5), (-5.6, 7.4, 0.8), materials["dark"])
    add_cylinder("lamp_stand", 0.12, 0.9, (-6.6, 7.4, 2.0), materials["dark"], vertices=8)
    add_cone("lamp_shade", 0.55, 0.6, (-6.6, 7.4, 2.55), material("lamp_shade", "#FFD166", roughness=0.7, emission=0.5), vertices=10)
    add_cube("rug", (6.0, 5.0, 0.05), (1.0, 4.0, 0.03), material("rug", _colour(palette, 2), roughness=0.95))
    add_cube("shelf", (3.0, 0.7, 2.2), (8.8, 8.9, 4.2), materials["accent"])
    for index, x in enumerate((8.0, 8.8, 9.6)):
        add_cube(f"book_{index}", (0.35, 0.5, 1.4), (x, 8.5, 4.3), material(f"book_{index}", ["#EF476F", "#3A86FF", "#06D6A0"][index], roughness=0.8))


def _shop(geometry, materials, palette, rng):
    add_cube("shop_counter", (7.0, 1.4, 1.8), (-3.6, 8.4, 0.9), materials["accent"])
    add_cube("shop_counter_top", (7.3, 1.6, 0.18), (-3.6, 8.35, 1.9), materials["light"])
    add_cube("shop_register", (1.0, 0.8, 0.7), (-5.6, 8.2, 2.3), materials["dark"])
    for index, y in enumerate((5.0, 7.4)):
        add_cube(f"shop_shelf_{index}", (10.0, 0.6, 3.0), (3.2, y, 2.2), materials["accent"])
        for row in range(3):
            for column in range(6):
                add_cube(
                    f"product_{index}_{row}_{column}",
                    (0.55, 0.5, 0.6),
                    (3.2 - 3.6 + column * 1.3, y - 0.36, 1.2 + row * 0.95),
                    material(
                        f"product_{index}_{row}_{column}",
                        ["#EF476F", "#FFD166", "#06D6A0", "#3A86FF", "#9B5DE5", "#F15BB5"][(row + column) % 6],
                        roughness=0.6,
                    ),
                )
    add_cube("shop_sign", (6.0, 0.15, 1.4), (-3.6, 9.7, 6.6), material("shop_sign", "#FFD166", roughness=0.5, emission=0.3))


def _town(geometry, materials, palette, rng, time_of_day):
    add_cube("sidewalk", (40.0, 8.0, 0.16), (0.0, 2.5, 0.08), materials["light"])
    add_cube("road", (40.0, 10.0, 0.12), (0.0, -8.0, 0.02), material("road", "#3A3F47", roughness=0.95))
    for index in range(7):
        add_cube(f"road_line_{index}", (2.0, 0.3, 0.04), (-16.0 + index * 5.4, -8.0, 0.1), material("road_line", "#F4D35E", roughness=0.7))
    colours = [_colour(palette, i) for i in range(5)]
    for index, x in enumerate((-15.0, -8.0, 0.0, 8.0, 15.0)):
        width = rng.uniform(5.0, 7.2)
        depth = rng.uniform(5.0, 7.0)
        height = rng.uniform(7.0, 13.0)
        y = rng.uniform(11.0, 14.5)
        body_mat = material(f"building_town_{index}", colours[index % len(colours)], roughness=0.9)
        roof_mat = material(f"roof_town_{index}", darken(colours[index % len(colours)], 0.65), roughness=0.9)
        add_cube(f"building_{index}", (width, depth, height), (x, y, height / 2.0), body_mat)
        add_cube(f"roof_{index}", (width + 0.7, depth + 0.7, 0.5), (x, y, height + 0.25), roof_mat)
        window_cols = max(2, int(width / 1.8))
        window_rows = max(2, int(height / 3.0))
        window_mat = materials["window_night"] if time_of_day == "night" else materials["window"]
        for row in range(window_rows):
            for column in range(window_cols):
                wx = x - width / 2.0 + (column + 0.5) * width / window_cols
                wz = 1.6 + row * 2.6
                if wz > height - 1.0:
                    continue
                add_cube(
                    f"window_{index}_{row}_{column}",
                    (1.0, 0.16, 1.3),
                    (wx, y - depth / 2.0 - 0.09, wz),
                    window_mat,
                )
        add_cube(f"door_{index}", (1.5, 0.2, 2.8), (x, y - depth / 2.0 - 0.11, 1.4), materials["dark"])
    _fountain(geometry, materials)
    _skyline(materials, palette, rng)
    _clouds(materials, rng)
    _tree(geometry, -9.0, 5.5, rng, materials)
    _tree(geometry, 9.0, 5.5, rng, materials)
    _tree(geometry, -18.0, 7.0, rng, materials)
    _bench(geometry, materials, -4.5, 6.5, 0.0)
    _bench(geometry, materials, 5.0, 6.5, 0.0)


def _school(geometry, materials, palette, rng):
    add_cube("school_ground", (32.0, 10.0, 0.16), (0.0, 3.0, 0.08), materials["light"])
    add_cube("school_body", (26.0, 8.5, 9.5), (0.0, 13.0, 4.75), material("school_body", "#D9C7A7", roughness=0.9))
    add_cube("school_roof", (27.2, 9.4, 0.7), (0.0, 13.0, 9.85), material("school_roof", "#7F5539", roughness=0.9))
    add_cube("school_door", (3.2, 0.2, 4.2), (0.0, 8.72, 2.1), materials["dark"])
    add_cube("school_door_sign", (5.2, 0.18, 0.9), (0.0, 8.62, 5.1), material("school_sign", "#F4D35E", roughness=0.5, emission=0.2))
    for row in range(2):
        for column in range(7):
            if column == 3 and row == 0:
                continue
            add_cube(
                f"school_window_{row}_{column}",
                (2.0, 0.16, 1.7),
                (-10.5 + column * 3.5, 8.72, 3.1 + row * 3.0),
                materials["window"],
            )
    add_cube("school_step", (7.0, 2.2, 0.3), (0.0, 7.0, 0.15), materials["light"])
    add_cylinder("flagpole", 0.1, 7.0, (-10.0, 6.5, 3.5), materials["dark"], vertices=8)
    add_cube("flag", (2.4, 0.08, 1.4), (-8.8, 6.5, 6.3), material("flag", "#EF476F", roughness=0.8))
    _tree(geometry, -13.0, 5.0, rng, materials)
    _tree(geometry, 13.0, 5.0, rng, materials)
    _tree(geometry, -16.5, 8.0, rng, materials)


def _street(geometry, materials, palette, rng):
    add_cube("street_road", (44.0, 13.0, 0.14), (0.0, -1.0, 0.0), material("street_road", "#3D424A", roughness=0.95))
    add_cube("street_sidewalk", (44.0, 5.5, 0.18), (0.0, 8.2, 0.09), materials["light"])
    for index in range(9):
        add_cube(f"street_line_{index}", (2.2, 0.28, 0.05), (-19.0 + index * 5.2, -1.0, 0.1), material("street_line", "#F4D35E", roughness=0.7))
    for index, (x, y) in enumerate(((-14.0, 12.0), (-4.0, 13.0), (7.0, 12.5), (16.0, 13.0))):
        width = rng.uniform(6.0, 8.0)
        height = rng.uniform(6.0, 9.0)
        add_cube(f"house_{index}", (width, 7.0, height), (x, y, height / 2.0), material(f"house_{index}", _colour(palette, index), roughness=0.9))
        add_cone(f"house_roof_{index}", width * 0.82, 3.0, (x, y, height + 1.4), material(f"house_roof_{index}", darken(_colour(palette, 3), 0.7), roughness=0.9), vertices=4)
        add_cube(f"house_door_{index}", (1.6, 0.2, 2.7), (x, y - 3.55, 1.35), materials["dark"])
        add_cube(f"house_window_{index}", (1.8, 0.16, 1.5), (x + width * 0.25, y - 3.55, height * 0.55), materials["window"])
    _skyline(materials, palette, rng)
    _clouds(materials, rng)
    _car(geometry, materials, -7.0, 2.0, "#EF476F")
    _car(geometry, materials, 8.0, 4.0, "#3A86FF")
    for x in (-20.0, -11.0, 11.0, 20.0):
        add_cylinder(f"lamp_post_{x}", 0.09, 3.6, (x, 8.0, 1.8), materials["dark"], vertices=8)
        add_cube(f"lamp_head_{x}", (0.5, 0.5, 0.35), (x, 8.0, 3.7), materials["window_night"])


def _park(geometry, materials, palette, rng):
    add_cube("park_grass", (44.0, 30.0, 0.3), (0.0, 4.0, -0.1), _grass_material())
    add_cube("park_path", (5.0, 24.0, 0.1), (0.0, 4.0, 0.06), material("path", "#E8D6B0", roughness=0.95))
    _fountain(geometry, materials)
    for index, (x, y) in enumerate(((-11.0, 7.0), (11.0, 7.0), (-14.0, 12.0), (14.0, 12.0), (-7.0, 14.0), (7.0, 14.0))):
        _tree(geometry, x, y, rng, materials, scale=0.9 + index * 0.04)
    _bench(geometry, materials, -6.0, 5.0, 0.0)
    _bench(geometry, materials, 6.0, 5.0, 0.0)
    for index, x in enumerate((-16.0, 16.0)):
        add_cylinder(f"park_lamp_{index}", 0.1, 3.4, (x, 3.0, 1.7), materials["dark"], vertices=8)
        add_cube(f"park_lamp_head_{index}", (0.45, 0.45, 0.35), (x, 3.0, 3.6), materials["window_night"])


def _house(geometry, materials, palette, rng):
    add_cube("house_lawn", (34.0, 24.0, 0.28), (0.0, 4.0, -0.1), _grass_material())
    add_cube("house_body", (14.0, 10.0, 7.0), (0.0, 9.0, 3.5), material("house_body", _colour(palette, 1), roughness=0.9))
    add_cone("house_roof", 10.4, 4.2, (0.0, 9.0, 8.8), material("house_roof", darken(_colour(palette, 3), 0.65), roughness=0.9), vertices=4)
    add_cube("front_door", (2.2, 0.2, 3.4), (0.0, 3.88, 1.7), materials["dark"])
    for side in (-1, 1):
        add_cube(f"front_window_{side}", (2.4, 0.18, 1.8), (side * 3.9, 3.86, 3.3), materials["window"])
    add_cube("house_step", (5.0, 2.0, 0.28), (0.0, 2.0, 0.14), materials["light"])
    _tree(geometry, -10.0, 5.0, rng, materials)
    _tree(geometry, 10.0, 5.0, rng, materials)
    _bench(geometry, materials, 6.0, 3.0, 0.0)


def _square(geometry, materials, palette, rng):
    add_cube("square_ground", (44.0, 34.0, 0.24), (0.0, 5.0, -0.08), material("square_stone", "#E9E4D8", roughness=0.95))
    add_cube("square_inlay", (18.0, 18.0, 0.06), (0.0, 5.0, 0.07), material("square_inlay", "#CDBFA5", roughness=0.9))
    _fountain(geometry, materials)
    for index, x in enumerate((-17.0, -8.0, 8.0, 17.0)):
        add_cylinder(f"square_lamp_{index}", 0.11, 4.0, (x, 2.0, 2.0), materials["dark"], vertices=8)
        add_cube(f"square_lamp_head_{index}", (0.55, 0.55, 0.4), (x, 2.0, 4.2), materials["window_night"])
    for index, (x, y) in enumerate(((-12.0, 10.0), (12.0, 10.0), (-14.0, 15.0), (14.0, 15.0))):
        add_cube(f"square_building_{index}", (8.0, 7.0, 9.0), (x, y + 4.0, 4.5), material(f"square_building_{index}", _colour(palette, index), roughness=0.9))
        add_cube(f"square_roof_{index}", (8.7, 7.7, 0.5), (x, y + 4.0, 9.25), material(f"square_roof_{index}", darken(_colour(palette, 3), 0.7), roughness=0.9))
        for row in range(2):
            for column in range(3):
                add_cube(
                    f"square_window_{index}_{row}_{column}",
                    (1.1, 0.16, 1.3),
                    (x - 2.6 + column * 2.6, y + 0.47, 2.6 + row * 3.1),
                    materials["window"],
                )
    _bench(geometry, materials, -5.5, 2.0, 0.0)
    _bench(geometry, materials, 5.5, 2.0, 0.0)


def _clouds(materials, rng):
    cloud_mat = material("cloud", "#FFFFFF", roughness=1.0, emission=0.18)
    for index, (x, y, z, sx) in enumerate(((-14.0, 26.0, 17.0, 5.2), (4.0, 30.0, 20.0, 7.0), (16.0, 25.0, 16.0, 4.2))):
        add_sphere(f"cloud_{index}_a", sx * 0.42, (x, y, z), cloud_mat, scale=(1.5, 0.8, 0.45))
        add_sphere(f"cloud_{index}_b", sx * 0.3, (x + sx * 0.75, y, z + 0.5), cloud_mat, scale=(1.4, 0.75, 0.4))
        add_sphere(f"cloud_{index}_c", sx * 0.26, (x - sx * 0.7, y, z + 0.35), cloud_mat, scale=(1.3, 0.7, 0.38))


def _skyline(materials, palette, rng):
    far_mat = material("skyline_far", darken(_colour(palette, 3, "#355C7D"), 0.45), roughness=1.0)
    for index, x in enumerate((-22.0, -13.0, -4.0, 6.0, 15.0, 23.0)):
        height = rng.uniform(10.0, 19.0)
        add_cube(f"skyline_{index}", (6.5, 4.0, height), (x, 30.0, height / 2.0), far_mat)


def _fountain(geometry, materials):
    add_cylinder("fountain_base", 3.2, 0.8, (0.0, 10.0, 0.4), material("fountain_stone", "#C9C2B4", roughness=0.8), vertices=20)
    add_cylinder("fountain_water", 2.75, 0.16, (0.0, 10.0, 0.82), material("water", "#58B4D1", roughness=0.15, metallic=0.1, emission=0.08), vertices=20)
    add_cylinder("fountain_pillar", 0.42, 2.2, (0.0, 10.0, 1.7), materials["light"], vertices=10)
    add_sphere("fountain_top", 0.55, (0.0, 10.0, 2.9), material("fountain_top", "#8ED1FC", roughness=0.2, emission=0.12))


def _tree(geometry, x, y, rng, materials, scale: float = 1.0):
    trunk_mat = material("trunk", "#7A5230", roughness=0.95)
    leaf_colours = ["#3F9142", "#52B788", "#74C69D"]
    height = rng.uniform(2.6, 3.6) * scale
    add_cylinder(f"tree_trunk_{x}_{y}", 0.26 * scale, height, (x, y, height / 2.0), trunk_mat, vertices=8)
    for index in range(3):
        radius = rng.uniform(0.9, 1.35) * scale
        offset_x = rng.uniform(-0.55, 0.55) * scale
        offset_y = rng.uniform(-0.55, 0.55) * scale
        add_sphere(
            f"tree_leaves_{x}_{y}_{index}",
            radius,
            (x + offset_x, y + offset_y, height + rng.uniform(-0.1, 0.5) * scale),
            material(f"leaves_{index}", leaf_colours[index % 3], roughness=0.95),
            scale=(1.0, 1.0, 0.82),
        )


def _bench(geometry, materials, x, y, rotation):
    add_cube(f"bench_seat_{x}_{y}", (3.0, 1.0, 0.18), (x, y, 0.9), materials["accent"])
    add_cube(f"bench_back_{x}_{y}", (3.0, 0.18, 1.1), (x, y + 0.5, 1.5), materials["accent"])
    for side in (-1, 1):
        add_cube(f"bench_leg_{x}_{y}_{side}", (0.2, 0.8, 0.9), (x + side * 1.2, y, 0.45), materials["dark"])


def _car(geometry, materials, x, y, colour):
    body = material(f"car_body_{colour}", colour, roughness=0.45, metallic=0.25)
    add_cube(f"car_body_{x}", (4.6, 2.2, 1.1), (x, y, 0.85), body)
    add_cube(f"car_cabin_{x}", (2.4, 2.0, 1.0), (x - 0.2, y, 1.85), material(f"car_glass_{colour}", "#BDE0FE", roughness=0.15))
    for dx in (-1.5, 1.5):
        for dy in (-1.05, 1.05):
            wheel = add_cylinder(f"wheel_{x}_{dx}_{dy}", 0.55, 0.4, (x + dx, y + dy, 0.55), materials["dark"], vertices=12)
            wheel.rotation_euler = (math.pi / 2.0, 0.0, 0.0)


def _light_rig(env, time_of_day: str) -> List[object]:
    lights: List[object] = []
    day = time_of_day == "day"
    sunset = time_of_day == "sunset"
    night = time_of_day == "night"
    interior = env["type"] in INTERIORS

    sun_data = bpy.data.lights.new(f"sun_{env['id']}", type="SUN")
    sun_data.energy = 0.45 if night else (2.2 if sunset else 3.5)
    sun_data.angle = math.radians(18.0)
    sun_data.color = (1.0, 0.72, 0.5) if sunset else ((0.55, 0.66, 0.95) if night else (1.0, 0.96, 0.9))
    sun = bpy.data.objects.new(f"sun_{env['id']}", sun_data)
    bpy.context.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(42.0), 0.0, math.radians(35.0))
    lights.append(sun)

    fill_data = bpy.data.lights.new(f"fill_{env['id']}", type="AREA")
    fill_data.energy = 1100.0 if interior else 480.0
    fill_data.shape = "DISK"
    fill_data.size = 12.0
    fill_data.color = (1.0, 0.93, 0.82) if not night else (0.7, 0.8, 1.0)
    fill = bpy.data.objects.new(f"fill_{env['id']}", fill_data)
    bpy.context.collection.objects.link(fill)
    if interior:
        fill.location = (0.0, 1.0, 8.6)
    else:
        fill.location = (0.0, -9.0, 7.0)
        fill.rotation_euler = (math.radians(58.0), 0.0, 0.0)
    lights.append(fill)

    if night:
        for index, x in enumerate((-10.0, 10.0)):
            point_data = bpy.data.lights.new(f"lamp_{env['id']}_{index}", type="POINT")
            point_data.energy = 220.0
            point_data.color = (1.0, 0.78, 0.45)
            point_data.shadow_soft_size = 0.4
            point = bpy.data.objects.new(f"lamp_{env['id']}_{index}", point_data)
            bpy.context.collection.objects.link(point)
            point.location = (x, 4.0, 5.0)
            lights.append(point)
    return lights


def build_environment(env: Dict, time_of_day: str = "day", scene_index: int = 0) -> Dict:
    # Snapshot existing objects: the block builders return objects but do not
    # append them to the geometry list, so collect everything created here.
    # Without this, every environment stayed visible in every scene.
    _pre_existing = set(bpy.data.objects)
    env_id = env["id"]
    palette = list(env.get("palette") or ["#8ED1FC", "#F6D365", "#F8B195", "#355C7D", "#7BC67E"])
    rng = random.Random(_seed_for(env_id))
    geometry: List[object] = []

    materials = {
        "floor": material(f"floor_{env_id}", darken(_colour(palette, 2, "#DDB892"), 0.55), roughness=0.95),
        "wall": material(f"wall_{env_id}", lighten(_colour(palette, 0), 0.35), roughness=0.95),
        "accent": material(f"accent_{env_id}", _colour(palette, 1, "#F6D365"), roughness=0.85),
        "dark": material(f"dark_{env_id}", darken(_colour(palette, 3, "#3D405B"), 0.55), roughness=0.9),
        "light": material(f"light_{env_id}", lighten(_colour(palette, 2, "#F4F1DE"), 0.45), roughness=0.9),
        "window": material(f"window_{env_id}", "#BDE0FE", roughness=0.15, emission=0.18),
        "window_night": material(f"window_night_{env_id}", "#FFD166", roughness=0.3, emission=1.4, emission_colour="#FFC94A"),
    }

    env_type = env["type"]
    if env_type in INTERIORS:
        _room(env, geometry, materials, palette, rng)
        if env_type == "classroom":
            _classroom(geometry, materials, palette, rng)
        elif env_type == "kitchen":
            _kitchen(geometry, materials, palette, rng)
        elif env_type == "bedroom":
            _bedroom(geometry, materials, palette, rng)
        elif env_type == "shop":
            _shop(geometry, materials, palette, rng)
    elif env_type == "town":
        _town(geometry, materials, palette, rng, time_of_day)
    elif env_type == "school":
        _school(geometry, materials, palette, rng)
    elif env_type == "street":
        _street(geometry, materials, palette, rng)
    elif env_type == "park":
        _park(geometry, materials, palette, rng)
    elif env_type == "house":
        _house(geometry, materials, palette, rng)
    elif env_type == "town_square":
        _square(geometry, materials, palette, rng)
    else:
        _town(geometry, materials, palette, rng, time_of_day)

    geometry = [obj for obj in bpy.data.objects if obj not in _pre_existing and obj.type != "LIGHT"]
    lights = _light_rig(env, time_of_day)
    return {
        "id": env_id,
        "type": env_type,
        "palette": palette,
        "time_of_day": time_of_day,
        "geometry": geometry,
        "lights": lights,
    }
