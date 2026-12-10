# Reference Standards — measured from supplied YouTube Shorts

Date: 2026-12-10. Analysis method: `yt-dlp` metadata + English auto-captions,
240×426 analysis downloads, extracted frame contact sheets (25 + 16 frames),
ffmpeg scene-cut detection and volumedetect. Frames were inspected locally
only and are **not** committed to this repository. Techniques are summarised
in our own words; no scripts, characters or assets are copied.

## Measured specs

| Measure | Ref A — `nn3_MOuxoho` | Ref B — `3eL4UWdLGd8` | Ours (preview 48478781612) |
| --- | --- | --- | --- |
| Title/channel | "In This Town Secrets Turn To MICE" / R6Rants | "In This Town, You Forget Everything When You Turn 12" / In This Town | seed-104 template story |
| Duration | 100s | 49s | 50.9s |
| Resolution / fps (source) | 1080×1920 @ 60 | 1080×1920 @ 30 | 480×854 @ 15 (final target 720×1280 @ 24) |
| Views (at analysis) | ~8.25M | ~46.6k | — |
| Scene cuts (>0.35) | 54 cuts ≈ every 1.9s | 31 cuts ≈ every 1.6s | 14 shots ≈ every 3.6s |
| Mean / max volume | −17.5 dB / 0.0 dB | −17.7 dB / −0.1 dB | −18.5 dB / −0.8 dB |

## Production techniques observed (both references)

- **Premise-first hook.** First line states the world rule and its consequence
  ("every secret you say out loud… runs to the person", "you forget
  everything the night you turn 12"). No greeting/setup delay.
- **Literal visual rules.** Abstract narration becomes visible set pieces:
  secret-size mice swarms, a cafeteria full of mice, a blizzard search, a
  plush duck in bed, lantern men patrolling a night street, a dog sitting on
  a foot in frame while narration mentions it.
- **Shot density ≈1.6–1.9s.** Rapid alternation of wide establishing,
  two-character mediums, over-shoulder, prop inserts and deliberate reaction
  close-ups. Faces stay *fully* in frame even in close shots; bodies are
  cropped at most at the waist in mediums.
- **Distinct cast.** Each character has a recognisable outfit (printed
  jackets, striped shirt), hair and face; the audience tracks people by look.
- **Captions:** short karaoke-style phrases (2–4 words) burned in large,
  with keyword highlighting, placed upper/mid frame so they do not cover
  faces or the Shorts UI chrome.
- **Audio:** prominent music under narration (auto-captions tag `[music]`),
  mean level ≈ −17.5 dB with peaks near 0 dBFS — hot but intelligible.
- **Endings land a visual gag/twist** (fainting mouse, "I've been pretending"
  reveal) rather than fading out.

## Gap analysis vs our current pipeline

| Area | Reference standard | Ours today | Priority |
| --- | --- | --- | --- |
| Output spec | 1080×1920 @30/60 | final target 720×1280 @24 (runner-feasible compromise; 1080p60 would be ~4× the already 4h final render) | keep 720×1280@24 |
| Shot density | cut every 1.6–1.9s | every ~3.6s (Phase E cap is 5–6s) | **high** — cap shots ≈2.5s in planner, more reaction/insert variety |
| Character fidelity | textured outfits/hair, detailed faces | flat colours + procedural faces (readability improved in Phase E, still cruder) | medium — accessories/patterns per character |
| Props | detailed/interacted (duck, mice, lantern, dog) | readable but crude (guitar/door/diary shapes) | medium — scale/detail on critical props |
| Captions | large karaoke phrases, upper/mid frame | bottom Bangers 1–2 words | medium — raise into safe upper-third, 2–3 words, keep highlight |
| Story structure | premise hook → literal escalation → twist gag | Phase B contract already enforces premise/objective/escalation/twist | ok |

## Implication for next work

The largest measurable gap is **pacing density** (about 2× more cuts in the
references), followed by caption placement/size. Resolution beyond
720×1280@24 is not runner-feasible today and is explicitly *not* chased by
upscaling. Any future render should be judged against: cuts every ~2s,
full faces in frame, props interacting on screen, captions clear of faces/UI.
