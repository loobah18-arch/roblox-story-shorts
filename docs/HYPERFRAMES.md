# HyperFrames branch — code-rendered overlays over Blender footage

Branch: `hyperframes` (experiment; `main` keeps the Blender+ASS pipeline
unchanged and remains the production default).

## Idea

HyperFrames (heygen-com/hyperframes, Apache-2.0) renders deterministic MP4s
from HTML/CSS/JS compositions. In this repo it is used **only as the
post-production graphics layer**:

```
Blender render (no caption burn when HF on)
  → HyperFrames composition: <video> footage + hook title + karaoke captions
    + prop chips + twist reveal card (all code, timed from words.json /
    shot_plan.json / storyboard.json)
  → ffmpeg mux: HF video + original mix audio
  → existing categorised QC
```

Blender still owns characters, acting, camera and props. HyperFrames owns
presentation: the reference Shorts' signature karaoke captions, animated
hook titles, punch-in zooms and graphic inserts.

## Implementation

- `src/hyperframes_stage.py` — builds the project (`index.html`), phrase
  captions grouped from exact TTS word timings, per-word GSAP highlight
  tweens (`window.__timelines.main`, paused/seekable), hook-title and
  reveal-card pops, prop chips at storyboard first-appearance times,
  punch-in scale tweens on close/reaction/reveal/insert shots.
- Pipeline: `--hyperframes none|full` (workflow input `hyperframes`,
  default `none`). When `full` and Node/npx exist, assembly skips ASS burn
  and the HF stage composites; **any HF failure falls back** to re-assembling
  with ASS captions (manifest `stages.hyperframes.status=fallback_ass`).
  `main` never sets it, so production behaviour there is unchanged.
- CI: `actions/setup-node@v4` (Node 22) only when `hyperframes=full`.
  GSAP is loaded from the pinned jsDelivr CDN at render time (CI has network);
  Bangers font is bundled from `assets/fonts/`.
- Audio is never rendered by HF: the composition video is muted and the
  original mix is stream-copied back afterwards.

## Evidence

- V1 (clips-only captions, commit `92e1a81`): preview run 48819671307
  succeeded; extracted MP4 frames show hook title, DOOR/LETTER chips and
  keyword-highlighted captions.
- V2 (GSAP karaoke + animations, commit `217aa3e`): preview run 48827576028
  succeeded (`hyperframes.status=ok`, 68 captions, 4 chips, QC pass).
  Extracted frames show per-word highlights, animated hook title, and the
  twist reveal card at the reveal scene. Known minor issues: hook title
  overlaps the top of the head in shot 0; reveal card overlaps the caption
  line and LETTER chip for ~2s at the reveal.
- Branch final render v1 (run 48893227735): true 720x1280@24, HF ok.
- Upgraded branch final (run 48934686462, success 1h35m, commit ffadee4+):
  true 720x1280@24, 50.958s, 76.2MB; gate 0/25 extreme; QC all pass
  (prop visibility warn/uncertain); motion 25/25; HF ok (68 captions,
  4 chips, outfits_used=[dad,theo]). Extracted frames confirm hook title,
  karaoke captions, chips and reveal card at final resolution, with
  corrected limbs/hands/shoes and sculpted hair.
- Visual upgrade pass (commits `305aad3`, `409f5fd`, `2dacdc0`): corrected
  limb/head cube origins (arms hang, legs visible), cube-like heads,
  beveled parts, hands, fringe hair, outfit textures with name tags,
  lower prop plinths, plank floors/windows/posters/clouds, tuned walk
  cycle, consecutive-insert cap, floating number panel, saturation-aware
  skin mask. Gate sheets inspected for seeds 104 (bedroom), 101 (locker
  mystery), 105 (kindness numbers), 102 (comedy), 103 (ten words) — all
  pass the gate (extremes 0–6 warning-level) with recognisable characters,
  props and environments per scenario.

## Generic Three.js engine (same branch)

`src/threejs_engine.js` + `src/threejs_stage.py` render the whole scene
code-only from the pipeline JSON contracts (characters with canvas
face/outfit/pants textures, environments per type, storyboard props,
shot-plan camera/animation, puffs). Verified end-to-end: novel seed-777
story ("The Letter Picks You") rendered 10s in ~2 min CI time, QC pass.
Known limitation: insert/closeup framing can crop heads when the holder
stands between camera and prop — Blender framing remains the production
reference; treat the Three.js engine as the fast-iteration path.

Tuning toward the hand-composed prototype (`proto_threejs/`, run
48966877102) — the proto looked better because one scene was art-directed
by hand; the generic engine must reach the same quality automatically:

- Stationary characters are turned to a 3/4-front audience pose
  (lateral side preserved, `src/threejs_engine.js`) on
  medium/closeup/reaction/reveal shots — faces instead of backs.
  Wide, over-shoulder and insert shots keep planner facing (discovery
  beats; a front-facing insert put raised arms across the face).
  Moving characters keep travel direction (no moonwalking).
- Insert framing widened (dist 8.8) with holder/prop midpoint focus and
  a lower look height, so heads stay in frame.
- Per-environment camera bounds (rooms vs outdoor) keep the camera
  inside the set. A front-biased *camera* experiment was reverted: it
  placed the camera beyond the prop, occluding the character.
- Kid voice: `VOICE_PITCH_SEMITONES=1.5` (branch workflow env)
  pitch-shifts narration duration-preservingly, so word timings stay
  aligned; mux resamples audio to 48 kHz AAC.
- Evidence (novel seed 777, "The Letter Picks You"): 10s sample run
  48986945765 QC pass, heads in frame in inspected frames; full preview
  run 48987213320 (480x854@15, 43.5s, ~2.5 min CI) QC pass, visual
  extreme close-ups 1/24 (was 3/24). A 1080x1920@30 final (run
  48984001181) also completed on the pre-tuning code.

Daily automation: the branch workflow has a `17 6 * * *` UTC schedule
with branch defaults (threejs engine, novel stories, kid voice,
preview mode, uploads OFF). GitHub only fires schedules from the
default branch, so the cron stays dormant until this branch is merged
to `main` (not done — `main` untouched pending explicit approval).

## Enable (branch only)

Workflow dispatch from branch `hyperframes` with `hyperframes=full`
(mode `gate` does not run HF — it stops after Blender stills; use
`preview`/`final` to exercise the overlay render).

## Limits

- No character/acting improvement (Blender side, already fixed on main).
- Punch-zooms are subtle (1.12×); full-screen graphic inserts beyond the
  reveal card are future work.
- If Node/HF/CDN is unavailable in CI, fallback ASS keeps output valid.
