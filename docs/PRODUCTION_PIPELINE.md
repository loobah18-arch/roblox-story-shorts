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

PENDING_RUN_EVIDENCE

## Comparable render vs baseline

PENDING_RUN_EVIDENCE

## Honest limitations

PENDING_RUN_EVIDENCE

## Next steps

- Consume shot-plan camera/acting in a **final** 720×1280/24fps render once
  the preview contact sheet passes inspection.
- Enable YouTube secrets (`YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN`) and run
  the first upload as `unlisted`; only then consider scheduled/public.
- If pixel QC flags appear in real renders, tune framing distances from the
  contact-sheet evidence rather than guessing.
