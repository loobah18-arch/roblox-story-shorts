# Production Pipeline — Storyboard-Driven Studio Upgrade

Date: 2026-12-10
Scope: Phases D–G foundations on top of completed Phase B (narrative) and
Phase C (storyboard). This document records the audit, the reference-derived
production principles, what was implemented, and — after the GitHub Actions
render — the measured comparison against the previous baseline video.

## Reference workflow principles adopted

Sources studied (principles only; no scripts, characters, assets or branding
copied):

- In This World Academy workflow page — hook-first script, voiceover timing
  drives shots, reusable sets/cast/captions, build → review shots → trim/edit.
- Roblox Creator Docs animation tutorial — key poses with interpolation,
  anticipation/contact/passing/high walk-cycle poses, personality through
  pose exaggeration, test from multiple angles.
- Umbrella Creators story-editing guide — lock script + voice first, cut the
  picture to narration line-by-line, reaction shot after important lines,
  one colour per character, score emotional beats, keep captions in safe
  areas, check loudness before upload.
- The two supplied YouTube breakdowns — page fetches returned only player
  chrome/rate-limit responses in this environment, so no claims are made
  about their contents beyond the techniques above that corroborate them.

Translated into this phone-only, GitHub-Actions-only pipeline:

1. **Voice-first.** Story → TTS word timings → shot plan segmentation follows
   narration sentences/speakers/action boundaries, never fixed intervals.
2. **Shot per beat.** Every shot carries narration text, global + scene-local
   timing, environment, characters, interpolated blocking positions, primary
   storyboard action, expression, visible props, environment events, camera
   framing/focus/move, emotional purpose and caption word range.
3. **Renderer consumes the plan.** Blender reads `storyboard.json`,
   `shot_plan.json` and `character_manifest.json` directly: blocking
   positions/facing, mapped action poses, prop geometry/visibility/state,
   event-driven light/door changes, and shot-plan camera direction.
4. **Contact-sheet gate before the full render.** Representative stills are
   rendered first, assembled into `contact_sheet.jpg`, and judged by pixel
   QC (extreme close-ups, dark/blown frames, repeated compositions). One
   bounded repair retry pulls the camera back; a second failure stops
   production instead of rendering a defective video.
5. **Audio follows the timeline.** Music mood segments per scene beat,
   SFX placed from visible actions/environment events, deliberate reveal
   pause, narration ducking retained.
6. **QC is categorised and honest.** `quality_report.json` now carries
   technical / visual / story-to-visual / audio / captions /
   upload-readiness categories. Pixel QC cannot prove named props are
   readable, so that sub-check is recorded as `uncertain`, not faked.
7. **Upload is guarded.** Metadata (title/description/chapters/tags/
   hashtags) is generated for every QC-passing render; upload only happens
   when explicitly requested, credentials are present in env/secrets, QC
   passed, and the file+title hash is not already in the upload state.

## Audit findings (verified in code, 2026-12-10)

- `blender/build_scene.py` previously read only `story.json`: positions came
  from `animate.scene_positions` presets, acting from legacy story actions,
  camera from story-generator shots. `storyboard.json` had **no effect** on
  any frame.
- `blender/camera.py` close-up distance was 2.55 units (interior squeeze
  0.78) — the direct cause of the face-filling baseline frames.
- `blender/environment.py` never collected built geometry (`geometry=[]`
  always), so environment visibility-keying only toggled lights and every
  environment’s geometry rendered in every scene.
- Storyboard actions (`look`, `reach`, `grab`, `give`, `protect`, …) had no
  pose mapping in `blender/animate.py`.
- No props existed in the 3D scene at all; door/guitar/diary/locker beats
  were narration-only.
- No YouTube uploader existed and the workflow referenced no `YOUTUBE_*`
  secrets (`gh secret list` returned no names). Upload support was therefore
  added as a new guarded module rather than “preserved”.

## What changed

### New modules

- `src/production.py` — character manifest (stable identity + hash), normalised
  voice timing, voice-first `build_shot_plan()` with validation, audio
  timeline (narration/dialogue/music segments/SFX/pauses), storyboard-action
  → renderer-pose mapping, representative-frame selection.
- `src/visual_qc.py` — frame metrics (skin-area close-up detection,
  brightness/edge/hash), contact-sheet builder, categorised QC evaluation
  with explicit uncertainty.
- `src/youtube_upload.py` — metadata builder (title, description with
  chapters, tags/hashtags), resumable-upload implementation using env
  credentials, duplicate prevention via SHA-256 state, thumbnail upload
  attempt, QC guard. Default privacy `unlisted`; upload disabled by default.
- `blender/props.py` — blocky prop builders keyed from storyboard
  appearances/state changes (door with swinging hinged panel, locker,
  guitar, diary/letter/book, teddy, cat, lamp, phone, coin, key, trophy,
  microphone, bench, cart, shadow, generic fallback), mapped from stage
  coordinates to Blender world coordinates.

### Blender renderer

- `blender/animate.py` — poses for every storyboard action
  (look/turn/reach/grab/hold/lift/drop/push/pull/give/receive/protect/
  interact_prop/react/stand…), `animate_character_scene_from_plan()` using
  storyboard blocking start/end + facing + emotion, stage→Blender mapping.
- `blender/camera.py` — safe framing distances (close-up 4.8 units instead
  of 2.55; medium 7.2; wide 10.8), gentler push/pan moves,
  `animate_camera_from_plan()` driven by shot-plan framing/focus/move with
  prop-focus support and a repair `distance_scale`.
- `blender/environment.py` — geometry snapshot fix so per-scene visibility
  actually toggles each location’s geometry.
- `blender/build_scene.py` — `--storyboard/--shot-plan/--character-manifest/
  --still-frames/--camera-distance-scale` args, manifest character merge,
  prop building, light-event keying, storyboard acting/camera with legacy
  fallback, still-frame rendering for the gate, richer render manifest.

### Pipeline / workflow

- `run_pipeline.py` — generates `shot_plan.json`, `audio_timeline.json`,
  `character_manifest.json`, `voice_timing.json` after voice+storyboard;
  pre-render contact-sheet gate with one camera-distance repair retry;
  passes production artifacts into Blender; mixes audio from the timeline;
  merges visual/category QC into `quality_report.json`; writes
  `thumbnail.png` + `youtube_metadata.json`; guarded `--upload` step;
  copies all production artifacts to `output/`.
- `src/assemble_video.py` — per-scene mood music segments + timeline SFX
  (de-duplicated against story SFX) + reveal-pause ducking.
- `src/sfx_generator.py` — music mapping completed for canonical
  `comedy`/`emotional_story`/`secret_identity` archetypes.
- Workflow — `upload` dispatch input (default `none`), `YOUTUBE_*` secret
  env wiring, artifact verification and upload list extended with
  shot plan / audio timeline / voice timing / character manifest /
  contact sheet / thumbnail / metadata / visual QC / render manifest.

## Verification evidence

### Local (phone, no Blender)

- Full suite: **103 passed** (90 pre-existing + 13 Phase D production tests).
- Phase D tests cover: shot-plan timeline contiguity/coverage, determinism,
  reveal framing, audio-timeline music/SFX/reveal cues, character-manifest
  stability, representative-frame bounds, pixel-QC extreme-close-up detection
  and contact-sheet building, YouTube metadata + QC/duplicate/missing-credential
  guards (fake HTTP, no network), storyboard-action→pose sync with
  `blender/animate.py`, structural renderer-consumption checks, legacy loads.
- Real local pipeline stage (seed 104, 60s, offline templates + Edge TTS)
  reproduced the baseline story/timings exactly (132 words, 50.94s) and
  generated `shot_plan.json` (14 shots), `audio_timeline.json` (5 music
  segments, 11 SFX events), `voice_timing.json`, `character_manifest.json`.
- Baseline quantified with the new pixel QC at the same 14 shot midpoints:
  **10/14 extreme close-ups**, skin area up to 98% — i.e. the old video
  would now be rejected by the gate.

### GitHub Actions renders (real, same story/seed 104, preview 60s)

1. **Run 48474784893 — gate correctly rejected.** Blender consumed the
   storyboard (props built, storyboard acting/camera used), but the gate
   measured 7/14 extreme close-ups on attempt 1 and 4/14 after the 1.35×
   camera repair, then stopped production before the full render.
2. **Run 48475228033 — success (26m26s).** Gate passed on attempt 1 with a
   warning (3/14 extreme). Contact-sheet inspection then showed insert
   shots occluded by the holder standing in front of the prop.
3. **Run 48478781612 — success (39m07s), current best.** Commit `1136357`
   widened insert framing (6.2 units, higher look point, stronger side
   offset). Gate passed attempt 1 (3/14 extreme as warning, 0 duplicates).

Final run verification (downloaded artifact `roblox-short-preview-7`):

- ffprobe: H.264 `480x854` 15fps yuv420p, AAC 48kHz stereo, `50.933333s`,
  `9,960,757` bytes — preview specs, **not** final 720×1280/24.
- `quality_report.json`: `passed=true`, issues `[]`, warnings `[]`;
  categories — technical pass, visual pass (3/14 extreme warning),
  story-to-visual **warn** (only 7/14 shots have a primary storyboard
  action; prop readability recorded `uncertain`), audio pass
  (mean −18.5 dB, max −0.8 dB), captions pass, upload-readiness pass.
- Blender manifest: `storyboard_loaded=true`, `shot_plan_shots=14`,
  `props_built=[diary, door, guitar, letter]`, `storyboard_acting_used=true`,
  `camera_plan_used=true`, 764/764 frames.
- Artifacts preserved: MP4, story, storyboard, shot plan, audio timeline,
  voice timing, character manifest, contact sheet, thumbnail, metadata,
  mix/subtitles, visual QC + gate JSON, render manifest, logs.

## Comparable render vs baseline

Same story and seed (104, bedroom-door template) in all renders, so the
comparison isolates the renderer/planner changes:

| Measure | Baseline 48266533506 | Final 48478781612 |
| --- | --- | --- |
| Gate (new pixel QC, 14 shot midpoints) | 10/14 extreme close-ups, skin ≤98% | 3/14 extreme (warn), 0 duplicates |
| Props in frames | none visible (narration only) | door panel/frame, guitar body, diary/letter on plinths visible in bedroom shots |
| Camera | legacy close-up dominant, face fills frame | wide/medium/insert/tracking mix from shot plan; insert repair after run 48475228033 |
| Acting | legacy story actions/presets | storyboard blocking + mapped poses (look/reach/react/…) |
| Environments | all geometry always visible | per-scene visibility actually toggles (snapshot fix) |
| Audio | one music bed + story SFX | per-scene mood segments + timeline SFX (door pop, reveal sparkle) |
| Runtime | 46m26s | 39m07s (previous iteration 26m26s; runner variance) |
| QC | technical pass only | categorised pass (story-to-visual warn) |

Contact-sheet inspection (14 labelled shot frames, full motion not watched):
the opening wide shows the full character beside the door; the repaired
door insert shows panel/frame beside the holder; guitar and diary are
recognisable in scene 1–2 inserts; crying/smile expressions read in
scenes 3–4. Remaining flaws are recorded below rather than hidden.

## Honest limitations

- **Preview only.** No final 720×1280/24fps render was run in this task;
  the comparable render intentionally matches the baseline preview specs.
- **Full motion was not watched.** Inspection = the 14-frame contact sheet
  plus metrics. Sub-second acting quality cannot be claimed from stills.
- **Framing still imperfect.** Some inserts still crop the holder at the
  top of frame; scene-3 reactions remain tight; raised-arm poses can look
  abrupt in stills; facial features are small on the wide head plane.
- **Story-to-visual coverage is partial.** Pixel QC marks prop readability
  `uncertain`; the planner warns only 7/14 shots have a primary storyboard
  action overlapping the shot midpoint (others rely on scene actions).
- **Audio peak varied by run** (one run warned `audio peak is hot (0.0 dB)`;
  final run max −0.8 dB, no warning). Loudnorm is applied, but newly layered
  timeline SFX should keep being watched.
- **YouTube upload was not executed.** Credential source is the sister repo
  `loobah18-arch/roblox-auto-shorts` (secrets `CLIENT_ID`/`CLIENT_SECRET`/
  `REFRESH_TOKEN` + encrypted `analytics/token.enc`). The uploader and
  workflow now implement exactly that scheme (same env names, stored-token
  decryption via OpenSSL, token fetched from the sister repo at runtime).
  GitHub secret values are write-only and cannot be copied repo-to-repo via
  any API, so the owner must mirror `CLIENT_ID`/`CLIENT_SECRET` (and
  optionally `REFRESH_TOKEN`) into this repo's secrets once; then a first
  `upload=unlisted` dispatch is a real test. The decrypt unit test runs on
  GitHub runners (OpenSSL present) and skips on the phone (no OpenSSL).
- **Schedule remains disabled** (commented cron) to avoid surprise runner
  cost/uploads; enable deliberately once upload secrets exist.

## Next steps

- Consume shot-plan camera/acting in a **final** 720×1280/24fps render once
  the preview contact sheet passes inspection.
- Enable YouTube secrets (`YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN`) and run
  the first upload as `unlisted`; only then consider scheduled/public.
- If pixel QC flags appear in real renders, tune framing distances from the
  contact-sheet evidence rather than guessing.
