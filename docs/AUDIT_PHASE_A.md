# Phase A Audit — Roblox Cinematic Storytelling Studio

Date: 2026-12-09
Baseline artifact: GitHub Actions run `48246517034`, preview `roblox-short-preview-3`
Baseline files: `final_short.mp4`, `story.json`, `words.json`, `manifest.json`, `quality_report.json`

## Method and limits

This audit used:

- The validated preview `story.json` and its full storyboard data.
- Real Edge TTS word timings (`words.json`, verified ratio 1.0).
- Code inspection of every pipeline stage.
- Programmatic video analysis (frame luminance, contrast, colourfulness, motion, scene
  detection, subtitle-region text detection) and audio analysis (EBU R128, speech vs.
  non-speech RMS, caption dwell/reading speed).
- The recorded QC report and manifests.

**Limits, stated honestly:** this model cannot visually watch the video or view the
contact sheet. No claim below says a frame "looks good" or "looks bad". Visual findings
are restricted to measurable frame statistics and to what the code and storyboard prove
is or is not rendered. Real 3D verification still requires a GitHub Actions render.

The audit is deliberately critical. The existing pipeline is functional and verified;
this document identifies what separates it from a professional cinematic Short.

---

## 1. Storytelling quality audit

### 1.1 Verified baseline facts

| Metric | Value |
|---|---|
| Title | The Boy Who Broke the World's Rule |
| Provider / archetype | Pollinations / `unexpected_twist` |
| Scenes | 5 (hook, context, escalation, climax, ending) |
| Narration length | 133 words |
| Output duration | **34.988 s** (target 30 s, +16.6%) |
| Measured narration rate | **~236 wpm** across the spoken span |
| Voiced time | 22.89 s of 33.78 s (68%); 32% pauses |
| Characters | 2 (Leo, Mara) |
| Environments | 2 (`town_square`, `park`) |
| Camera shots | 8 |
| Dialogue lines | 3 |
| SFX events | 8 |
| Captions | 69 |
| Caption dwell | median **0.36 s**; 32/69 below 0.35 s |
| Caption reading speed | median **28.4 chars/s**, p90 **49.1 chars/s** |

### 1.2 Beat-by-beat audit

| Beat | What the narration says | What the storyboard actually renders | Verdict |
|---|---|---|---|
| Hook | Steps over the town's red line; sky drops like a lid; every grown-up vanishes | Close-up on Leo doing `shock`, push-in; no red line, no sky event, no adults, no vanishing | Strong verbal hook, almost no visual hook |
| Context | Everyone obeys one rule; the line holds the world together; Leo thinks they are scared of nothing | Wide pull-out then medium pan on Leo walking to x=0.15; Mara idles; Mara says "Leo, don't!" | Rule is told, not shown; walk has no destination or obstacle |
| Escalation | Runs back; the line floats above him; houses tip sideways; Mara grabs his hand; the town slides toward the edge | Park/hill environment; Leo runs to x=0.7; Mara does `shock`; cut to Mara reaction | No line, no houses, no tipping, no hand grab, no town edge, no sliding |
| Climax | Leaps up, pushes the line back; sky lifts; sees tiny footprints—his, from the day he was born | Close-up on Leo doing `shock`; high-angle pull-out | The decisive action is not performed; no jump, no push, no line, no footprints, no sky lift; the twist has no visual evidence |
| Ending | Mara reappears, smiling through tears; the rule protected him from falling out of a breaking world | Leo `wave`, Mara `nod`; wide then medium orbit; Mara says "You came back." | Thematic payoff is spoken, not acted; no tears, no smile detail, no protective reveal |

### 1.3 Structural findings

1. **The premise is strong; the causal chain is thin.** "The rule protected me, not the
   town" is a genuinely good twist idea, but the story never plants the footprint/birth
   clue earlier, never shows what the line is physically, and never explains how a child
   can push a cosmic boundary back into place.
2. **The protagonist's objective is passive.** Leo crosses a line, then reacts to
   consequences. He has no stated want beyond curiosity and no cost to choosing it.
3. **The supporting character is a device, not a person.** Mara exists to say "don't"
   and "you came back", disappears for the entire climax, then reappears without a
   visible transition. Her emotional state is not carried across scenes.
4. **Escalation is asserted, not staged.** "Houses tipped", "town slid toward the edge",
   and "grabbed my hand" are the three strongest images in the script, and none has a
   corresponding prop, environment state, interaction, or action.
5. **The twist is under-set up.** A logical twist needs a fair clue. "Footprints from
   the day I was born" arrives as new information in the final two seconds of the
   climax. A viewer cannot retroactively feel clever because nothing earlier invited
   the inference.
6. **Pacing is inverted.** The hook is 4.7 s, context 8.2 s, escalation 8.0 s, climax
   6.1 s, ending 8.0 s. The ending—the least eventful scene—is the longest, while the
   most visual escalation gets one run and one reaction.
7. **Narration is too fast in the preview.** 133 words delivered at roughly 236 wpm is
   well above a comfortable 150–180 wpm Shorts range. At a 50–60 s target the auto-rate
   will slow down, but the preview proves the current rate logic can produce rushed
   delivery when the target is short.

### 1.4 Originality and requirement coverage

- The story is original and family-friendly; no copyrighted character or script is
  reproduced. This should be preserved.
- Archetype rotation is **not enforced**. The generator accepts any archetype, and
  topic matching can repeatedly select one template. The workflow has no rotation state.
- The preview has no comedy, no personal-drama texture, and only two environments.
  The required rotation (In This World, In This Town, personal drama, mystery/fantasy,
  comedy) is represented in the template file but never scheduled.
- The 120–150 word narration target is met (133), but word count alone does not create
  a 50–60 s story. The current 5-beat, 2-character, 2-environment structure is too thin
  to fill 55 s with escalating visual events.

---

## 2. Technical architecture audit

| Stage | Implementation | Strengths | Weaknesses found |
|---|---|---|---|
| Story generation | Groq → Pollinations → 12 templates (`src/story_generator.py`) | Deterministic offline fallback; validated contract | Prompt hardcodes "125–155 words" and "exactly 5 scenes" for every target; direction is generic beat recipes; no narrative quality gate; no archetype rotation |
| Story schema | Pydantic v1 (`src/models.py`) | Strong referential validation; Android-friendly | No storyboard fields: character positions, props, interactions, lighting, music intensity, shot purpose/visual objective, per-shot transition |
| Faces | Pillow expressions (`src/face_generator.py`) | 9 expressions, distinct identities | Expression is switched per action/dialogue only; no gaze, blink, tears, subtle emotional blends |
| Voice & timing | Edge TTS word boundaries, Piper/espeak/silent fallbacks (`src/voice_and_timing.py`) | Real verified timing (100% on preview); retimes scenes from actual narration | Rate clamp allows rushed 236 wpm; no performance direction (emphasis, pauses, breath); dialogue is inserted generically |
| Direction | `_build_actions`, `_build_camera`, `_build_sfx` (`src/story_generator.py`) | Always produces a renderable scene | Action vocabulary is 15 generic verbs; max 4 actions; no props/interactions; camera is a fixed recipe per beat; SFX is chosen by beat, not by event |
| Characters | Procedural R6 (`blender/r6.py`) | Consistent blocky Roblox look; hair/accessories/faces | Limited silhouette variety; no held props; hands cannot grip or reach a target; no eye/head look-at |
| Animation | Pose sampling at ~12 Hz (`blender/animate.py`) | Never frozen; simple walk/run/point/shock readable | No anticipation/follow-through; no prop manipulation; no two-character interaction; no secondary motion beyond idle sway; movement is straight-line interpolation with no path or obstacle |
| Environments | Procedural block sets (`blender/environment.py`) | Multiple types; per-environment light rig; deterministic | No story-critical set pieces (red line, floating line, tipping houses, town edge, footprints, sky lid); no environment animation except visibility cuts; no set dressing per beat |
| Camera | Shot poses and moves (`blender/camera.py`) | Purposeful vocabulary; push/pull/pan/orbit/follow implemented | Fixed framing per shot type; no lens/height/composition intent; no insert/reveal/over-shoulder coverage of props; cuts are not aligned to narration emphasis; only 8 shots for 5 scenes |
| Assembly | NumPy mix + FFmpeg (`src/assemble_video.py`) | Ducking, fades, limiter, loudnorm, faststart, cover | Music is a static 4-chord loop with no sections; generic SFX; no action-synced sound design; loudness range measured at only 3.0 LU |
| Subtitles | ASS generator (`src/subtitle_generator.py`) | Real timings, bold display font, keyword highlight, safe vertical margin | 2-word/0.3 s captions flash: 32/69 below 0.35 s, p90 49 chars/s; no reading-speed cap, no phrase grouping, no speaker differentiation, no right-side UI safe zone |
| QC | FFprobe/ffmpeg (`src/quality_control.py`) | Catches codec/resolution/black/freeze/silence/peak failures | No story, visual, animation, subtitle, music or ducking checks; freeze threshold 3 s lets a 2.9 s frozen shot pass; duration gate 0.72–1.25 of target would pass 43–75 s for a 60 s target |
| Orchestration | `run_pipeline.py`, Actions workflow | Honest failure reporting; artifact verification; preview/final modes | Workflow default duration is **30 s** for final too; no final 50–60 s gate; no post-render quality evaluation |

### 2.1 Architecture verdict

The architecture is sound and should be preserved. The failures are not structural:
they are missing **storyboard depth, story-specific assets, acting vocabulary,
cinematography intent, and quality gates**. The right strategy is to extend the
existing contracts and modules, not rebuild the pipeline.

---

## 3. The five biggest quality problems (ranked)

### Problem 1 — The story is not visualized (highest impact)

The narration describes a red line, a falling sky, vanishing adults, floating line,
tipping houses, a town sliding to an edge, a hand grab, a leap/push, and footprints.
The render contains a generic town square and park, two characters, a run, a shock
pose, a wave and a nod. There is no prop, environment state, interaction, or effect
for any of the story's defining images.

**Why it matters:** the viewer hears a cinematic story but sees two blocky characters
standing in generic sets. Retention depends on the image matching the promise of the
hook.

**Evidence:** `story.json` scenes 0–4; `blender/build_scene.py` (no prop system);
`blender/environment.py` (generic type builders); `blender/animate.py` action list.

### Problem 2 — The story engine cannot reliably produce a strong 50–60 s story

The prompt asks for 125–155 words and exactly 5 scenes regardless of target duration.
The direction layer assigns one or two generic actions per scene. There is no gate for
premise, objective, obstacle, escalation, twist setup, payoff, character agency, or
visual specificity. Archetype rotation is not scheduled. Supporting characters can
vanish for a whole act.

**Why it matters:** a weak or under-staged story cannot be rescued by rendering.

**Evidence:** `src/story_generator.py` lines 757–776 (prompt), 292–328 (actions),
214–253 (camera), 314–380 (`src/models.py` validation is structural only).

### Problem 3 — Acting and animation cannot perform the story

The system has 15 actions and samples poses at roughly 12 Hz. It can walk, run, point,
wave, shock, cry, laugh, nod and jump. It cannot reach, grab, hold hands, push, pull,
lift, turn to look, recoil, shield its eyes, kneel, inspect a prop, or interact with a
second character. Poses have envelopes but no anticipation, overshoot/follow-through,
weight transfer, gaze targets, or secondary motion. The climax of the preview is
`shock` instead of `jump` + `push`.

**Why it matters:** even a perfect storyboard will read as stiff mannequins if the
action vocabulary cannot express cause and effect.

**Evidence:** `src/models.py` lines 155–183; `blender/animate.py` lines 40–139,
209–262; preview scene 3 action is `shock`.

### Problem 4 — Cinematography is template-driven, not story-driven

`_build_camera` maps the five beats to fixed recipes. It produces wide/medium/close-up/
reaction/tracking/high-angle/orbit shots, but a shot is chosen because of its beat, not
because of what the scene must reveal. There is no insert shot for the red line, the
floating line, the footprints, or the tipping houses; no over-shoulder for the rule
being explained; no low-angle for the leap; no reveal shot for the sky lifting. Only
8 shots cover 5 scenes, and 2 of the 4 internal shot cuts were not detected as strong
visual changes.

**Why it matters:** camera language is how a short directs attention and emotion. Fixed
recipes make every story look the same and miss the exact image the narration names.

**Evidence:** `src/story_generator.py` lines 214–253; `blender/camera.py` lines 46–166;
scene detection found cuts at 4.73, 12.93, 13.13, 15.60, 20.93, 24.20, 27.00 s.

### Problem 5 — The finish is technically passing but not professionally judged

Subtitles are 2-word flashes with median 0.36 s dwell and p90 49 chars/s. Music is a
static 4-chord loop with no section arc; measured loudness range is only 3.0 LU. SFX are
chosen by beat, not by action. QC checks only container/codec/black/freeze/silence/
volume, so a visually empty or narratively broken video can pass. The preview's 35 s
runtime passed a 30 s target because the duration gate is 0.72–1.25.

**Why it matters:** viewers judge the finish in the first two seconds. Unreadable
captions, flat audio and a permissive QC gate silently ship a weak video.

**Evidence:** `src/subtitle_generator.py` lines 105–160; caption metrics above;
`src/sfx_generator.py` lines 305–446; `src/quality_control.py` lines 129–274;
`quality_report.json` (`passed: true`, 0 issues, 0 warnings).

---

## 4. Prioritized implementation plan (Phases B–J)

The plan preserves the existing pipeline and adds depth in dependency order. Each phase
ends with tests, a doc update, and a commit. No phase is complete until its exit checks
actually run.

### Phase B — Narrative contract and story engine

**Goal:** every generated story has a filmable premise, an active protagonist, a clear
objective/obstacle, escalating complications, a planted twist, and a visual payoff
sized for 50–60 s.

Changes:

- Extend the story contract with a `storyboard` block per scene: `purpose`, `objective`,
  `obstacle`, `turn`, `visual_objective`, `key_prop`, `lighting`, `music_intensity`,
  `transition`, `positions`, `interactions`.
- Add a narrative quality validator/gate: premise, agency, setup/payoff, beat coverage,
  word budget vs. target duration, character continuity, prop continuity.
- Make the prompt duration-aware (word budget derived from target, not hardcoded
  125–155), require a planted clue before the twist, and require visual specificity.
- Enforce archetype rotation (In This World, In This Town, personal drama,
  mystery/fantasy, comedy) using seed/date/state, and avoid repeating the last archetype.
- Give templates the same storyboard fields and add/strengthen comedy and personal-drama
  entries; ensure a 55 s template has enough beats (6 scenes allowed).
- Tighten schema: scene count 5–7 for 50–60 s, supporting characters cannot disappear
  without a story reason, every named prop must be used.

Exit checks: offline template generation at 50/55/60 s produces 5–7 scenes, 120–160
words, an archetype rotation sequence with all five families, and passes the new
narrative gate; invalid stories fail with actionable messages.

### Phase C — Storyboard and story-specific direction

**Goal:** convert each scene's narrative into concrete, filmable blocking.

Changes:

- Replace generic beat recipes with a storyboard builder that reads scene narration,
  objectives, props, and interactions and emits:
  - character start/end positions and facing;
  - 3–6 timed actions per scene, including reactions and interactions;
  - prop states and who holds/touches them;
  - camera shot list with purpose (`establish`, `insert`, `reaction`, `reveal`,
    `tracking`, `payoff`) and subject;
  - lighting and music intensity ramps;
  - SFX tied to action/prop events;
  - transitions tied to story turns.
- Add an interaction model (`giver`, `receiver`, `contact`, `prop`) so "Mara grabs my
  hand" becomes two coordinated characters and a contact point.
- Add a prop registry and `PropSpec` schema.
- Validate coverage: every narration clause with a visible noun/verb must map to an
  action, prop, camera insert, or environment event; otherwise fail or regenerate.

Exit checks: a unit test over the preview story proves the red line, sky drop, hand
grab, leap/push, footprints and sky lift each have a mapped visual event; no orphan
narration clauses.

### Phase D — Character identity and expression

**Goal:** characters read as distinct people and their faces carry the beat.

Changes:

- Expand silhouette/identity options (body proportion, hair, accessories, outfit
  layers) while staying R6.
- Add face states for gaze direction, blink, tears, worry, determination, relief,
  forced smile, and micro-expressions; blend rather than hard-switch.
- Map expressions to scene beats and interaction outcomes, not just action names.
- Add a face/identity contact-sheet QC check.

Exit checks: generated faces include the required expressions per character; expression
changes are visible in the render manifest; no character shares the same silhouette and
palette.

### Phase E — Acting and animation system

**Goal:** animation performs the story with weight, intent, and interaction.

Changes:

- Expand the action vocabulary: `reach`, `grab`, `hold`, `pull`, `push`, `lift`,
  `place`, `turn`, `look_at`, `step_back`, `recoil`, `shield_eyes`, `kneel`, `inspect`,
  `point_at`, `hand_hold`, `comfort`, `struggle`, `land`, `stagger`.
- Add anticipation, action, follow-through, overshoot, settle, and secondary motion
  (head, torso, arms) to every action.
- Add gaze/head look-at targets and interaction contact points.
- Add prop attachment and two-character coordination.
- Add movement paths with turn-to-face and stop/start weight, not straight-line slides.
- Sync key action beats to narration word timings and SFX.

Exit checks: Blender-independent pose tests for each new action; a scripted two-character
hand-grab and leap/push sequence; no action starts or ends with a visible pop; motion
metrics show no unintended frozen interval.

### Phase F — Environments, props, lighting and effects

**Goal:** the set contains and animates the story's defining images.

Changes:

- Build story-critical props: painted line, floating line, tipping houses, town edge,
  footprints, sky lid, hand-held objects, doors, lockers, etc.
- Add environment states and keyframed events (line rises, houses tilt, ground slides,
  sky lowers/lifts, lights react).
- Add per-beat colour scripts and practical lights; use warm/cool contrast, rim light,
  and motivated sources.
- Add depth layers (foreground, midground, background) and set dressing.
- Add controlled VFX (dust, sparkle, impact rings) only where motivated.

Exit checks: prop/event manifest proves every key story image exists; environment
variety check for 50–60 s (at least 3 distinct sets or meaningful set states); light
intensity range check; no scene reuses an unrelated environment for a key event.

### Phase G — Cinematography and editing

**Goal:** every shot has a purpose and cuts land on story beats.

Changes:

- Add lens, height, distance, angle, and composition intent to shots.
- Add insert/reveal/over-shoulder/point-of-view shots for props and clues.
- Enforce shot coverage: establish, subject, reaction, detail, payoff.
- Cut on narration emphasis and action beats; enforce minimum/maximum shot lengths and
  avoid weak internal cuts.
- Add match cuts, whip transitions, and fades only where motivated.
- Add continuity checks (screen direction, eyeline, character positions).

Exit checks: shot manifest covers every storyboard beat; no scene has only one shot
unless intentional; cuts align within tolerance to word timings; continuity validator
passes.

### Phase H — Layered audio design

**Goal:** voice, music and SFX form a professional, dynamic mix.

Changes:

- Split music into sections (intro, build, climax, resolve) with intensity from the
  storyboard; add transitions and stems.
- Improve ducking with attack/release and a target gain reduction; keep speech dominant.
- Sync SFX to action/prop events with per-event variation and panning.
- Add room tone/ambience per environment.
- Target -14 LUFS integrated, true peak ≤ -1.5 dBTP, meaningful LRA; verify with
  EBU R128 measurements, not just mean/peak.
- Add a mix QC check for speech-to-bed ratio, ducking depth, and section dynamics.

Exit checks: measured integrated loudness, true peak and LRA within spec; speech median
at least 8–10 dB above non-speech bed; music intensity changes across acts; no clipping.

### Phase I — Subtitles and quality control

**Goal:** captions are readable on a phone and QC rejects weak output.

Changes:

- Group captions by phrase and reading speed, not fixed 2 words; target ≤ 17 chars/s
  and ≥ 0.8 s dwell where possible, with a hard maximum.
- Add line breaks, speaker colours, keyword emphasis, and a right-side UI safe zone.
- Add a caption readability report (dwell, chars/s, overlap, safe-area violations).
- Extend QC with story coverage, visual event presence, motion/acting checks, shot
  variety, subtitle readability, audio loudness/ducking, and a strict 50–60 s final
  duration gate.
- Make QC fail honestly when a required stage was skipped or a metric is missing.

Exit checks: synthetic videos with known defects fail for the right reasons; the preview
passes the technical checks and reports its known weaknesses; final duration gate only
accepts 50.0–60.0 s.

### Phase J — Final production and acceptance

**Goal:** produce and evaluate one original 50–60 s Short at 720×1280/24 FPS.

Changes:

- Set the final workflow default to 55 or 60 s (preview can remain 30 s).
- Run a real Actions final render.
- Verify the artifact (codec, resolution, fps, duration, faststart, loudness).
- Evaluate the 12 acceptance questions below with evidence, not claims.
- Update `PROJECT_STATUS.md`, `TEST_REPORT.md` and the README.

Exit checks: the final artifact exists, is 50–60 s, and every acceptance answer is backed
by measured data, the storyboard manifest, or an explicit limitation.

---

## 5. Specific files to modify

| File | Phase | Purpose |
|---|---|---|
| `src/models.py` | B, C | Storyboard, prop, interaction, lighting, music-intensity and shot-purpose contracts |
| `src/story_generator.py` | B, C | Duration-aware prompt, narrative gate, storyboard builder, rotation, prop/interaction mapping |
| `src/story_templates.py` | B | Storyboard fields, stronger comedy/personal-drama templates, 6-scene support |
| `src/voice_and_timing.py` | B, E, H | Performance-aware rate limits, emphasis/pause metadata, action-beat alignment |
| `src/face_generator.py` | D | New expressions, gaze/blink/tear states, contact sheet |
| `src/subtitle_generator.py` | I | Phrase grouping, reading-speed cap, safe zones, speaker styling |
| `src/sfx_generator.py` | H | Sectioned music, stems, richer event sounds |
| `src/assemble_video.py` | H, I | Section mixing, ducking attack/release, loudness verification, caption burn checks |
| `src/quality_control.py` | I | Story/visual/acting/subtitle/audio gates and strict duration |
| `blender/animate.py` | E | Expanded actions, anticipation/follow-through, gaze, interaction, props |
| `blender/camera.py` | G | Lens/height/composition, inserts/reveals, coverage and cut timing |
| `blender/environment.py` | F | Story props, environment states/events, lighting and depth |
| `blender/r6.py` | D, E | Identity variety, prop attachment points, hand/gaze rig hooks |
| `blender/build_scene.py` | C, E, F | Prop/event orchestration, storyboard wiring, render manifest checks |
| `run_pipeline.py` | B, I, J | New stages/gates, final duration enforcement, honest reporting |
| `.github/workflows/generate-roblox-short.yml` | J | Final default duration and final acceptance artifacts |
| `tests/` | B–I | New unit/integration tests listed below |
| `PROJECT_STATUS.md`, `TEST_REPORT.md`, `README.md` | every phase | Record evidence and limits |

---

## 6. Required tests

### Unit and contract tests

1. **Storyboard schema:** valid/invalid storyboards; required fields; prop/interaction
   references resolve; scene and prop continuity.
2. **Narrative gate:** weak premise, passive protagonist, missing obstacle, unplanted
   twist, missing payoff, disappearing supporter, and over/under word budget all fail
   with specific errors; a strong story passes.
3. **Duration targeting:** 50, 55 and 60 s targets produce 5–7 scenes and expected word
   budgets; final gate rejects 49.9 s and 60.1 s.
4. **Archetype rotation:** a sequence of N generations covers all five families and never
   repeats the immediately previous archetype; deterministic with a fixed seed.
5. **Narration-to-visual coverage:** every visible clause maps to an action, prop, insert,
   environment event, or explicit off-screen justification.
6. **Action vocabulary:** every action has a deterministic pose curve; anticipation/
   follow-through frames exist; no NaN/zero-length; start/end continuity.
7. **Interaction:** hand grab, hand hold, push, pull and prop handoff produce coordinated
   character transforms and contact points.
8. **Camera coverage:** each scene has establish/subject/detail/payoff coverage; shot
   durations are positive and within scene bounds; cut times align to word timings.
9. **Continuity:** screen direction, eyeline, character positions and prop states remain
   consistent across cuts.
10. **Subtitle readability:** chars/s ≤ cap, dwell ≥ floor where possible, no overlaps,
    no unsafe-zone violations, speaker styling.
11. **Audio spec:** integrated loudness, true peak, LRA, speech/bed ratio, ducking depth;
    synthetic clipping and silent-bed cases fail.
12. **QC negative cases:** black, freeze, silence, wrong codec, wrong resolution, wrong
    fps, wrong duration, missing subtitles, missing story events, and missing motion each
    fail for the right reason.
13. **Prop/environment events:** each key story image produces a prop/event keyframe and
    appears in the render manifest.
14. **Determinism:** same seed and inputs produce identical story, storyboard, captions
    and mix decisions.

### Integration tests

15. **Dry-run 55 s:** full non-Blender pipeline produces story, faces, voice, subtitles,
    audio, manifest, and passes all non-render gates.
16. **Actions preview:** real Blender preview with a storyboard-heavy story; verify frame
    count, motion, scene variety, subtitle readability and audio spec.
17. **Actions final:** real 720×1280/24 FPS 50–60 s render; verify artifact spec,
    faststart, loudness, duration gate, and all QC checks.
18. **Regression:** the existing 5 tests continue to pass; preview artifact remains
    reproducible.

---

## 7. Final acceptance rubric (12 questions)

These are the 12 questions the final Short must answer with evidence:

1. Is the story original, coherent, and free of copied assets or scripts?
2. Does the hook create a clear question or threat in the first 2 seconds?
3. Is the protagonist relatable, with a visible want and agency?
4. Is the obstacle concrete, and does it force a choice?
5. Does escalation raise the stakes through visible events, not just narration?
6. Is the twist fairly planted and logically consistent?
7. Does the ending deliver a satisfying emotional or thematic payoff?
8. Does every major narration image appear on screen as an action, prop, environment
   event, or shot?
9. Is the acting expressive, with anticipation, follow-through, interaction and
   secondary motion?
10. Is the camera purposeful, with varied coverage that reveals the story?
11. Are environments, props and lighting cinematic and story-specific?
12. Are the mix and subtitles professional: clear voice, dynamic music, synced SFX,
    readable captions, and a passing technical/quality report?

---

## 8. Phase A conclusion

The pipeline is real, end-to-end, and honest. The preview proves the technical spine
works. The quality gap is concentrated in five places: visualizing the story, deepening
the narrative engine, acting, cinematography, and finish/QC. The next phase should start
with the narrative and storyboard contracts, because every later phase depends on knowing
what must appear on screen.

**Baseline test result:** `python3 -m pytest -q` → **5 passed**.
**Baseline artifact:** 480×854, 15 FPS, H.264/AAC, 34.988 s, QC passed.
**Known limitation:** no visual playback or frame-by-frame human review was possible in
this environment; final visual acceptance requires the Actions artifact.
