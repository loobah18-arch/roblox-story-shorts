"""Seed-driven novel story composer (branch experiment, offline).

Generates a genuinely new story payload per seed by combining banks of
world rules, objects, names, places and twist types, then sizing narration
to the Phase B spoken-word budget. The payload has exactly the shape
``_assemble_story`` expects from a provider, so novel stories pass the same
narrative gate and storyboard planner as templates. Deterministic per seed;
no network, no paid API.
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, List

_WORLDS = [
    ("In this town, ", "town", ["street_home", "town_square", "park"]),
    ("In this world, ", "town", ["home_room", "town_square", "street_home"]),
    ("At our school, ", "school", ["class_room", "school_yard", "class_room"]),
    ("In this village, ", "town", ["home_room", "street_home", "shop_front"]),
]

_OBJECTS = [
    "shadow", "voice", "locker", "door", "coin", "watch", "mirror",
    "key", "number", "letter", "diary", "backpack", "plant", "bell",
]

# (statement with {obj}, title fragment, consequence line)
_RULES = [
    ("every secret you say out loud turns into a tiny {obj} that follows you home",
     "Secrets Turn Into {Obj}", "the {obj} grew bigger every time somebody whispered"),
    ("your {obj} shows the person you are becoming",
     "Your {Obj} Shows Your Future", "nobody else's {obj} looked like mine"),
    ("nobody is allowed to touch the {obj} after dark",
     "Never Touch The {Obj} After Dark", "everyone in town watched me near the {obj}"),
    ("whenever the bell rings, everyone forgets one thing about their best friend",
     "The Bell Makes Everyone Forget", "I started writing everything down twice"),
    ("every {obj} in town is counting something, and it never stops",
     "Every {Obj} Is Counting", "mine started counting backwards"),
    ("the {obj} at the old shop grants one wish, but it always takes a memory",
     "The Wish Shop", "I wished for the one thing I was afraid to lose"),
    ("your voice only works five times a day, so every word has to count",
     "Only Five Words A Day", "I saved my words for the people who mattered"),
    ("when someone breaks a promise, their {obj} cracks a little",
     "Broken Promises Crack", "you could hear the whole classroom crack"),
]

_NAMES = [
    ("Milo", "milo"), ("Nia", "nia"), ("Kai", "kai"), ("Zoe", "zoe"),
    ("Theo", "theo"), ("Sam", "sam"), ("Maya", "maya"), ("Ren", "ren"),
    ("Finn", "finn"), ("Ada", "ada"), ("Leo", "leo"), ("Owen", "owen"),
    ("Ruby", "ruby"), ("Ezra", "ezra"), ("Ivy", "ivy"), ("Noah", "noah"),
]

_PLACES = [
    ("the old library on Fenwick Street", "town_square"),
    ("the pier at the end of our street", "street"),
    ("the clock tower in the town square", "town_square"),
    ("the empty shop next to the bakery", "shop"),
    ("the woods behind the school", "park"),
    ("the attic above the bookshop", "house"),
]

_SKINS = ["#F1C27D", "#E0AC69", "#8D5524", "#FFDBAC", "#C68642", "#F2C14E"]
_SHIRTS = ["#06D6A0", "#EF476F", "#3B82F6", "#FFD166", "#9B5DE5", "#F4A261", "#2A9D8F", "#E63946"]
_PANTS = ["#1D3557", "#22223B", "#3B2314", "#435560", "#5C374C"]
_HAIRS = ["#3B2314", "#111111", "#8A5A2B", "#D9C7A7", "#B5651D", "#2B2D42"]
_HAIR_STYLES = ["short", "spiky", "bob", "bun", "curly"]
_ACCESSORIES = ["none", "cap", "glasses", "headphones", "backpack", "crown"]
_VOICES = ["en-US-GuyNeural", "en-US-ChristopherNeural", "en-US-EricNeural", "en-US-GuyNeural"]

_TWISTS = [
    ("The {obj} was never punishing anyone — it was warning them, and {name} was the warning's keeper all along.",
     "The {obj} glowed at exactly the moments {name} was telling the truth, never when he lied"),
    ("The {obj} only works when two people believe the same thing about it, and {friend} had believed it first.",
     "{friend}'s name was already scratched inside the {obj} before {name} ever found it"),
    ("{friend} knew about the {obj} the whole time — and had been protecting {name} from it in secret.",
     "{friend} always changed the subject near the {obj}, every single time"),
    ("The {obj} was counting down to the festival, not judging anyone — everyone had misunderstood it.",
     "The counting always sped up as festival day got closer"),
]

# Sentence banks per beat. Slots: {name} {friend} {obj} {place} {rule}.
_BEAT_LINES: Dict[str, List[str]] = {
    "hook": [
        "{world}{rule}.",
        "Mine looked wrong from the first day.",
        "Everybody saw it except me at first.",
        "That was the day everything in {place} started to change.",
        "And I was the one person it picked.",
    ],
    "context": [
        "I tried to ignore the {obj} and act normal at {place}.",
        "{friend} told me to leave it alone, twice.",
        "I pretended it did not bother me, but it did.",
        "Mum said some things in this town are best left alone.",
    ],
    "escalation": [
        "Then the {obj} did something nobody expected.",
        "It happened right in front of {friend} in {place}.",
        "The whole street went quiet at once.",
        "That was when I knew hiding it would not work.",
    ],
    "climax": [
        "So I made the choice I had been avoiding all week.",
        "{friend} stood right behind me and said nothing.",
        "My hands were shaking, but I did it anyway.",
        "Then the {obj} answered back.",
    ],
    "ending": [
        "After that, {place} felt different in a good way.",
        "The {obj} is still here, but now we understand each other.",
        "And that is how I learned the rule nobody taught me.",
        "Some days it still surprises me.",
    ],
}

_TITLES = [
    "The {Obj} Nobody Was Allowed To Touch",
    "In This Town, The {Obj} Picks You",
    "My {Obj} Started Doing Something Impossible",
    "Never Say The {Obj}'s Name",
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", text.lower()).strip("_")[:32] or "story"


def _pick_character(rng: random.Random, name: str, cid: str, role: str) -> Dict[str, Any]:
    return {
        "id": cid,
        "name": name,
        "role": role,
        "skin": rng.choice(_SKINS),
        "shirt": rng.choice(_SHIRTS),
        "pants": rng.choice(_PANTS),
        "hair": rng.choice(_HAIRS),
        "hair_style": rng.choice(_HAIR_STYLES),
        "accessory": rng.choice(_ACCESSORIES),
        "height": round(rng.uniform(0.92, 1.08), 2),
        "voice": rng.choice(_VOICES),
        "seed": rng.randint(1, 99999),
    }


def _fill(text: str, slots: Dict[str, str]) -> str:
    out = text
    for key, value in slots.items():
        out = out.replace("{" + key + "}", value)
    return out


def compose_payload(
    *,
    topic: str,
    target_duration: int,
    seed: int,
    archetype: str,
    budget_words: int,
) -> Dict[str, Any]:
    """Build a complete novel story payload for ``_assemble_story``."""
    rng = random.Random(seed * 1000003 + 17)
    world_prefix, _world_kind, env_kinds = rng.choice(_WORLDS)
    obj = rng.choice(_OBJECTS)
    rule_template, title_fragment, _consequence = rng.choice(_RULES)
    place_name, place_kind = rng.choice(_PLACES)
    # Climax happens at the chosen place; other scenes cycle the world envs.
    scene_env_kinds = [
        env_kinds[i % len(env_kinds)] if i != 3 else place_kind for i in range(5)
    ]

    (p_name, p_id), (f_name, f_id) = rng.sample(_NAMES, 2)
    if f_name == p_name:
        f_name, f_id = _NAMES[(_NAMES.index((p_name, p_id)) + 1) % len(_NAMES)]
    protagonist = _pick_character(rng, p_name, p_id, "protagonist")
    friend = _pick_character(rng, f_name, f_id, "supporting")
    characters = [protagonist, friend]

    rule_statement = rule_template.format(obj=obj)
    premise = f"{world_prefix}{rule_statement}, and {p_name} is the one it will not leave alone."
    slots = {
        "name": p_name,
        "friend": f_name,
        "obj": obj,
        "place": place_name,
        "rule": rule_statement,
        "world": world_prefix,
    }
    twist_template, clue_a = rng.choice(_TWISTS)
    reveal_text = twist_template.format(obj=obj, name=p_name, friend=f_name)
    clues = [
        {"clue": clue_a.format(obj=obj, name=p_name, friend=f_name), "planted_scene": 0, "payoff_scene": 3},
        {"clue": f"{f_name} always changed the subject near the {obj}, every single time", "planted_scene": 1, "payoff_scene": 3},
        {"clue": f"The {obj} reacted to {p_name} differently than to anyone else in {place_name}", "planted_scene": 2, "payoff_scene": 3},
    ]

    beats = ["hook", "context", "escalation", "climax", "ending"]
    weights = [0.20, 0.18, 0.22, 0.22, 0.18]
    scenes: List[Dict[str, Any]] = []
    events: List[Dict[str, Any]] = []
    beat_purposes = {
        "hook": "Establish the town rule and show it working on someone else first",
        "context": "Show the protagonist trying to live around the rule",
        "escalation": "The rule breaks in public and the stakes become visible",
        "climax": "The protagonist makes the hard choice and the twist lands",
        "ending": "Show the new normal and pay off the opening image",
    }
    for index, beat in enumerate(beats):
        target_words = max(8, int(round(budget_words * weights[index] * 0.88)))
        bank = list(_BEAT_LINES[beat])
        rng.shuffle(bank)
        lines: List[str] = []
        word_total = 0
        cursor = 0
        while word_total < target_words and cursor < len(bank) * 3:
            sentence = _fill(bank[cursor % len(bank)], slots)
            cursor += 1
            if sentence in lines:
                continue
            lines.append(sentence)
            word_total += len(sentence.split())
        while lines and sum(len(line.split()) for line in lines) > target_words and len(lines) > 2:
            lines.pop()
        narration = " ".join(lines)
        scene_characters = [p_id, f_id] if index in (1, 3) else [p_id]
        titles = {
            "hook": "The Rule",
            "context": "Living With It",
            "escalation": "It Breaks",
            "climax": "The Choice",
            "ending": "A New Normal",
        }
        emotions = {"hook": "shocked", "context": "sad", "escalation": "surprised", "climax": "angry", "ending": "happy"}
        dialogue: List[Dict[str, Any]] = []
        if index == 3:
            dialogue = [{"character": f_id, "text": "You don't have to do this alone.", "emotion": "talking"}]
        scenes.append(
            {
                "beat": beat,
                "title": titles[beat],
                "environment": f"{scene_env_kinds[index]}_novel",
                "narration": narration,
                "emotion": emotions[beat],
                "characters": scene_characters,
                "dialogue": dialogue,
                "purpose": beat_purposes[beat],
                "decision": lines[-1][:120] if lines else beat_purposes[beat],
                "consequence": f"The {obj} situation changes for {p_name}",
            }
        )
        events.append(
            {
                "scene": index,
                "what": _fill(rng.choice(_BEAT_LINES[beat][:2]), slots)[:160],
                "why": beat_purposes[beat],
                "cause_scene": None if index == 0 else index - 1,
                "actor": f_id if index == 1 else p_id,
                "decision": scenes[-1]["decision"],
                "change": scenes[-1]["consequence"],
                "next": "The situation escalates" if index < 4 else "The story closes",
            }
        )

    palettes = [
        ["#8ED1FC", "#F6D365", "#F8B195", "#355C7D", "#7BC67E"],
        ["#FFD6A5", "#FDFFB6", "#CAFFBF", "#9BF6FF", "#A0C4FF"],
        ["#B8D9FF", "#FFC8DD", "#BDE0FE", "#FFAFCC", "#A2D2FF"],
    ]
    environments = []
    seen_env: set = set()
    for kind in dict.fromkeys(scene_env_kinds):
        env_id = f"{kind}_novel"
        if env_id in seen_env:
            continue
        seen_env.add(env_id)
        environments.append({"id": env_id, "type": kind, "palette": rng.choice(palettes)})

    # Precise budget fitting (Phase B gate: spoken words within the window).
    def _spoken_total() -> int:
        total = 0
        for scene in scenes:
            total += len(str(scene.get("narration", "")).split())
            for line in scene.get("dialogue", []) or []:
                total += len(str(line.get("text", "")).split())
        return total

    fillers = [
        "Nobody believed me at first.",
        "{friend} believed me straight away.",
        "I kept thinking about the {obj}.",
        "{place} felt different after that.",
        "It was watching me.",
    ]
    filler_cursor = 0
    guard = 0
    while _spoken_total() < int(budget_words * 0.82) and guard < 40:
        guard += 1
        target_scene = scenes[guard % len(scenes)]
        sentence = _fill(fillers[filler_cursor % len(fillers)], slots)
        filler_cursor += 1
        if sentence not in target_scene["narration"]:
            target_scene["narration"] = (target_scene["narration"] + " " + sentence).strip()
    guard = 0
    while _spoken_total() > int(budget_words * 1.05) and guard < 60:
        guard += 1
        # Trim the longest scene (keep at least two sentences).
        longest = max(scenes, key=lambda sc: len(str(sc.get("narration", "")).split()))
        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(longest.get("narration", ""))) if part.strip()]
        if len(sentences) <= 2:
            break
        longest["narration"] = " ".join(sentences[:-1])

    title_choice = rng.choice(_TITLES).format(Obj=obj.capitalize())
    if topic and topic.strip().lower() not in {"random", ""} and len(topic.strip()) <= 48:
        title_choice = f"{title_choice}: {topic.strip().title()}"

    return {
        "title": title_choice,
        "hook_thumbnail_text": f"THE {obj.upper()} PICKED ME",
        "story_archetype": archetype,
        "premise": premise,
        "protagonist_id": p_id,
        "objective": f"Understand the {obj} and stop it before it ruins life at {place_name}",
        "obstacle": f"{f_name} keeps warning {p_name} away, and the {obj} punishes anyone who ignores the rule",
        "stakes": f"If {p_name} fails, the {obj}'s rule spreads to everyone {p_name} loves",
        "resolution": f"{p_name} makes the hard choice, the twist pays off, and life at {place_name} finds a new normal",
        "twist": {"reveal": reveal_text, "reveal_scene": 3, "clues": clues, "resolves_conflict": True},
        "characters": characters,
        "environments": environments,
        "narrative_events": events,
        "scenes": scenes,
        "keywords": [obj, place_name.split()[0].lower() if place_name.split() else "town"],
    }
